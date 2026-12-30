<#
.SYNOPSIS
    Watches OneDrive for .handoff-meta.json written by Omarchy and copies
    .handoff-clipboard.txt into the Windows clipboard with a balloon notification.
.DESCRIPTION
    Designed to run hidden at Windows sign-in (installed by create-shortcut.ps1).
    Uses FileSystemWatcher for ~0% idle CPU.
#>

$ErrorActionPreference = "SilentlyContinue"

Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing

$oneDrive = $env:OneDrive
if (-not $oneDrive) { $oneDrive = $env:OneDriveConsumer }
if (-not $oneDrive) { $oneDrive = $env:OneDriveCommercial }
if (-not $oneDrive) {
    $candidate = Join-Path $env:USERPROFILE "OneDrive"
    if (Test-Path $candidate) { $oneDrive = $candidate }
}

if (-not $oneDrive -or -not (Test-Path $oneDrive)) {
    exit 0
}

$metaPath  = Join-Path $oneDrive ".handoff-meta.json"
$txtPath   = Join-Path $oneDrive ".handoff-clipboard.txt"
$stateFile = Join-Path $env:LOCALAPPDATA "dual-boot-handoff-last-ts"

function Apply-Handoff {
    if (-not (Test-Path $metaPath) -or -not (Test-Path $txtPath)) { return }
    try {
        Start-Sleep -Milliseconds 300
        $meta = Get-Content -Path $metaPath -Raw -Encoding UTF8 | ConvertFrom-Json
        if ($meta.from -ne "omarchy" -or -not $meta.ts) { return }

        $tsStr = "$($meta.ts)"
        if (Test-Path $stateFile) {
            $lastTs = (Get-Content -Path $stateFile -Raw).Trim()
            if ($lastTs -eq $tsStr) { return }
        }

        $text = [System.IO.File]::ReadAllText($txtPath, [System.Text.Encoding]::UTF8)
        if (-not $text) { return }

        Set-Clipboard -Value $text
        [System.IO.File]::WriteAllText($stateFile, $tsStr)

        $preview = if ($meta.preview) { "$($meta.preview)" } else { $text.Substring(0, [Math]::Min(80, $text.Length)) }
        $notify = New-Object System.Windows.Forms.NotifyIcon
        $notify.Icon = [System.Drawing.SystemIcons]::Information
        $notify.Visible = $true
        $notify.ShowBalloonTip(4000, "Clipboard from Omarchy", $preview, [System.Windows.Forms.ToolTipIcon]::Info)
        Start-Sleep -Seconds 5
        $notify.Dispose()
    } catch {
        # Ignore transient OneDrive file-lock errors; next change event will retry
    }
}

# Check once on startup in case Omarchy wrote a handoff before Windows started
Apply-Handoff

$watcher = New-Object System.IO.FileSystemWatcher
$watcher.Path = $oneDrive
$watcher.Filter = ".handoff-meta.json"
$watcher.NotifyFilter = [System.IO.NotifyFilters]::LastWrite -bor [System.IO.NotifyFilters]::FileName -bor [System.IO.NotifyFilters]::CreationTime
$watcher.EnableRaisingEvents = $true

while ($true) {
    $result = $watcher.WaitForChanged([System.IO.WatcherChangeTypes]::All, 15000)
    if (-not $result.TimedOut) {
        Apply-Handoff
    }
}
