#Requires -RunAsAdministrator
<#
.SYNOPSIS
    Save Windows clipboard to OneDrive handoff, hibernate Windows, and queue Omarchy as next UEFI boot target.
.DESCRIPTION
    1. Saves the current Windows text clipboard to OneDrive (.handoff-clipboard.txt + .handoff-meta.json)
       and waits briefly for OneDrive to upload it.
    2. Finds the UEFI firmware entry for "Omarchy Boot" (or systemd-bootx64.efi),
       sets it as the next UEFI boot target via bcdedit, and hibernates Windows.
    On the next power-on, the laptop boots straight into your hibernated Omarchy session.
#>

$ErrorActionPreference = "Stop"

# 1. Save Windows text clipboard to OneDrive handoff before hibernating
try {
    $oneDrive = $env:OneDrive
    if (-not $oneDrive) { $oneDrive = $env:OneDriveConsumer }
    if (-not $oneDrive) { $oneDrive = $env:OneDriveCommercial }
    if (-not $oneDrive) {
        $candidate = Join-Path $env:USERPROFILE "OneDrive"
        if (Test-Path $candidate) { $oneDrive = $candidate }
    }

    if ($oneDrive -and (Test-Path $oneDrive)) {
        $clipText = Get-Clipboard -Raw -ErrorAction SilentlyContinue
        if ($clipText -and $clipText.Length -gt 0) {
            if ($clipText.Length -gt 524288) {
                $clipText = $clipText.Substring(0, 524288)
            }
            $utf8NoBom = New-Object System.Text.UTF8Encoding($false)
            $txtPath = Join-Path $oneDrive ".handoff-clipboard.txt"
            $metaPath = Join-Path $oneDrive ".handoff-meta.json"
            [System.IO.File]::WriteAllText($txtPath, $clipText, $utf8NoBom)

            $ts = [int64][DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
            $preview = (($clipText -replace "[\r\n\t]+", " ") -replace "\s{2,}", " ").Trim()
            if ($preview.Length -gt 80) { $preview = $preview.Substring(0, 80) }
            $metaJson = @{
                from    = "windows"
                ts      = $ts
                preview = $preview
            } | ConvertTo-Json -Compress
            [System.IO.File]::WriteAllText($metaPath, $metaJson, $utf8NoBom)

            # Record ts locally so handoff-watch.ps1 won't re-apply our own write
            $stateFile = Join-Path $env:LOCALAPPDATA "dual-boot-handoff-last-ts"
            [System.IO.File]::WriteAllText($stateFile, "$ts", $utf8NoBom)

            Write-Host "Saved clipboard to OneDrive handoff. Waiting 4s for OneDrive to upload..."
            Start-Sleep -Seconds 4
        }
    }
} catch {
    Write-Warning "Clipboard handoff skipped: $_"
}

# 2. Query UEFI firmware boot entries.
$fwOutput = bcdedit /enum firmware 2>&1 | Out-String
if ($LASTEXITCODE -ne 0) {
    Write-Error "Failed to enumerate UEFI firmware entries via bcdedit.`n$fwOutput"
    exit 1
}

# Split into per-entry blocks and find the one matching Omarchy Boot / systemd-boot.
$blocks = $fwOutput -split "(\r?\n){2,}"
$linuxGuid = $null

foreach ($block in $blocks) {
    if ($block -match "Omarchy Boot" -or $block -match "systemd-bootx64\.efi") {
        if ($block -match "identifier\s+(\{[0-9a-fA-F\-]+\})") {
            $linuxGuid = $Matches[1]
            break
        }
    }
}

if (-not $linuxGuid) {
    Write-Error "Could not find 'Omarchy Boot' (or systemd-bootx64.efi) in UEFI firmware entries."
    exit 1
}

Write-Host "Setting next UEFI boot entry to Omarchy ($linuxGuid)..."
# Move Omarchy to the front of BootOrder (displayorder) AND set bootsequence,
# because Lenovo UEFI firmware can ignore one-shot BootNext/bootsequence.
bcdedit /set "{fwbootmgr}" displayorder $linuxGuid /addfirst | Out-Null
bcdedit /set "{fwbootmgr}" bootsequence $linuxGuid | Out-Null
if ($LASTEXITCODE -ne 0) {
    Write-Error "bcdedit failed to set bootsequence to $linuxGuid."
    exit 1
}

Write-Host "Hibernating Windows... Press the power button after shutdown to wake Omarchy."
shutdown /h
