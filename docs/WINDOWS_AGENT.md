# Windows Agent Setup Instructions

This guide is for an AI coding agent (or user) running on the **Windows** side of this dual-boot laptop (**Lenovo 82KD**, AMD Ryzen 5 5500U, 16 GB RAM).

## What Is Already Done on Linux (Omarchy)

- **Disk 0 (`KINGSTON SA400S37480G`, 447 GB SATA):** Windows (`Boot0000* Windows Boot Manager`).
- **Disk 1 (`SAMSUNG MZALQ256HBJD-00BL2`, 238 GB NVMe):** Omarchy Arch Linux (`Boot0002* Omarchy Boot`, `\EFI\systemd\systemd-bootx64.efi`), LUKS-encrypted with TPM2 passwordless unlock and Btrfs swapfile hibernation.
- **UEFI boot order:** `Omarchy Boot` is first by default; Secure Boot is disabled.
- **Linux → Windows switching is complete:** pressing `SUPER + Alt + W` in Omarchy runs `/usr/local/bin/to-windows`, which verifies no NTFS partition is mounted, sets `efibootmgr --bootnext` to `Windows Boot Manager`, temporarily enables `HibernateMode=reboot` via `/run/systemd/sleep.conf.d/`, and hibernates Linux straight into Windows.

## Tasks to Run on Windows (Elevated PowerShell)

Run the following steps from the root of this `dual_boot` repository in an **Administrator** PowerShell session:

### 1. Enable Hibernation & Disable Fast Startup
Fast Startup must be off so normal Windows shutdowns cleanly unmount NTFS; hibernation itself must stay on so `shutdown /h` works:

```powershell
powercfg /h on
Set-ItemProperty -Path "HKLM:\SYSTEM\CurrentControlSet\Control\Session Manager\Power" -Name HiberbootEnabled -Value 0
```

Verify both:
```powershell
(Get-ItemProperty -Path "HKLM:\SYSTEM\CurrentControlSet\Control\Session Manager\Power").HiberbootEnabled
# Expected: 0
```

### 2. Verify Omarchy UEFI Entry Is Visible
Confirm `bcdedit` can see `Omarchy Boot` (or `systemd-bootx64.efi`):

```powershell
bcdedit /enum firmware | Select-String -Pattern "identifier|description|path" -Context 0,1
```

You should see an entry whose description is `Omarchy Boot` and path is `\EFI\systemd\systemd-bootx64.efi`. `scripts\windows\to-linux.ps1` matches either string automatically to extract its `{GUID}`.

### 3. Create the Elevated "Switch to Omarchy" Shortcut
Run the helper script to create an elevated Desktop shortcut pointing to `scripts\windows\to-linux.ps1`:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\windows\create-shortcut.ps1
```

This creates `Desktop\Switch to Omarchy.lnk` with the `RunAsAdministrator` flag already set. *(Optional: the user can assign a Windows shortcut key like `Ctrl + Alt + L` in the `.lnk` Properties dialog.)*

### 4. Test the Round-Trip
1. Save any open work in Windows.
2. Double-click **Switch to Omarchy** on the Desktop (or run `.\scripts\windows\to-linux.ps1` as Administrator).
3. Windows will set UEFI `bootsequence` to `Omarchy Boot` and hibernate (`shutdown /h`).
4. Once the power LED turns off, press the **power button** — the laptop should boot directly back into the hibernated Omarchy session.

### 5. Update Repo Checklist
Once verified, check off the Windows item in `README.md` and commit/push the update.

## Safety Rules

- **Never touch or format Disk 1** (`SAMSUNG 238 GB NVMe`) from Windows.
- **Do not re-enable Secure Boot** in BIOS — Linux kernel lockdown blocks hibernation when Secure Boot is enabled.
- **Do not write to Linux partitions from Windows** (or Windows NTFS partitions from Linux while Windows is hibernated). Use Git or OneDrive to share files between OSes.
