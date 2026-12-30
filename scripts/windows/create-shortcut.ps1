# Creates:
#   1. Elevated Desktop shortcut "Switch to Omarchy" -> to-linux.ps1
#   2. Hidden Startup shortcut "Omarchy Clipboard Handoff" -> handoff-watch.ps1

$ErrorActionPreference = "Stop"

$scriptPath = Join-Path $PSScriptRoot "to-linux.ps1"
if (-not (Test-Path $scriptPath)) {
    Write-Error "Could not find $scriptPath"
    exit 1
}

$desktop = [Environment]::GetFolderPath("Desktop")
$lnkPath = Join-Path $desktop "Switch to Omarchy.lnk"

$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut($lnkPath)
$shortcut.TargetPath = "powershell.exe"
$shortcut.Arguments = "-NoProfile -ExecutionPolicy Bypass -File `"$scriptPath`""
$shortcut.WorkingDirectory = $PSScriptRoot
$shortcut.Description = "Hibernate Windows and boot Omarchy on next power-on"
$shortcut.IconLocation = "%SystemRoot%\System32\shell32.dll,27"
$shortcut.Save()

# Flip the RunAsAdministrator flag (byte 0x15, bit 0x20) in the .lnk header.
$bytes = [System.IO.File]::ReadAllBytes($lnkPath)
$bytes[0x15] = $bytes[0x15] -bor 0x20
[System.IO.File]::WriteAllBytes($lnkPath, $bytes)

Write-Host "Created elevated shortcut at: $lnkPath"

# Register hidden Startup watcher for cross-OS clipboard handoff from Omarchy
$watchPath = Join-Path $PSScriptRoot "handoff-watch.ps1"
if (Test-Path $watchPath) {
    $startupDir = [Environment]::GetFolderPath("Startup")
    $watchLnk = Join-Path $startupDir "Omarchy Clipboard Handoff.lnk"
    $wShortcut = $shell.CreateShortcut($watchLnk)
    $wShortcut.TargetPath = "powershell.exe"
    $wShortcut.Arguments = "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$watchPath`""
    $wShortcut.WorkingDirectory = $PSScriptRoot
    $wShortcut.WindowStyle = 7
    $wShortcut.Description = "Syncs cross-OS clipboard handoff from Omarchy via OneDrive"
    $wShortcut.Save()
    Write-Host "Created Startup clipboard watcher at: $watchLnk"

    # Start it right away so it's active without needing a re-login
    Start-Process powershell.exe -WindowStyle Hidden -ArgumentList "-NoProfile -ExecutionPolicy Bypass -File `"$watchPath`""
    Write-Host "Started Omarchy Clipboard Handoff watcher."
}
