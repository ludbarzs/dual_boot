# Creates a Desktop shortcut "Switch to Omarchy" that runs to-linux.ps1 elevated.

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
