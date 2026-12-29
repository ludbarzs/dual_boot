#Requires -RunAsAdministrator
<#
.SYNOPSIS
    Hibernate Windows to hiberfil.sys and queue Omarchy (Linux) as the next UEFI boot target.
.DESCRIPTION
    Finds the UEFI firmware entry for "Omarchy Boot" (or systemd-bootx64.efi),
    sets it as the one-shot UEFI bootsequence via bcdedit, and hibernates Windows.
    On the next power-on, the laptop boots straight into your hibernated Omarchy session.
#>

$ErrorActionPreference = "Stop"

# Query UEFI firmware boot entries.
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
