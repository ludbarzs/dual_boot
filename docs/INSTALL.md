# Dual-Boot Install Steps (Windows + Omarchy 4.6.3)

Step-by-step guide for a clean two-SSD dual-boot on **Lenovo 82KD** (AMD Ryzen 5 5500U, 16 GB RAM).

- **Disk 0 — `KINGSTON SA400S37480G` (~447 GB):** Windows (school / SOLIDWORKS)
- **Disk 1 — `SAMSUNG MZALQ256HBJD-00BL2` (~238 GB NVMe):** Omarchy (`x86 PCs` — `Omarchy x86 ISO` 4.6.3)

---

## 1. Prep the Ventoy USB (`D:`)
- Download **Omarchy x86 ISO** (`x86 PCs`, v4.6.3) and copy it onto your `D: Ventoy` USB.
- *(Optional)* Copy a **Windows 11 ISO** onto `D: Ventoy` if doing a clean USB install instead of Windows' built-in Reset.
- Save any license keys you'll need after resetting Windows (e.g., **SOLIDWORKS** serial/license).

## 2. Install / Reset Windows FIRST on Disk 0 (`~447 GB Kingston`)
- Always install/reset Windows before Linux so Windows does not overwrite the Linux bootloader.
- Leave Disk 1 (`~238 GB Samsung NVMe`) untouched during Windows setup.
- Once booted into fresh Windows:
  1. **Disable Fast Startup:** *Control Panel → Power Options → Choose what the power buttons do → Change settings that are currently unavailable → uncheck "Turn on fast startup"*.
  2. **Ensure Hibernate is enabled:** open an admin PowerShell/CMD and run:
     ```powershell
     powercfg /h on
     ```

## 3. BIOS Settings (before installing Omarchy)
- Reboot into Lenovo BIOS (`F2` or Novo button).
- **Disable Secure Boot** *(required so Linux kernel lockdown doesn't block hibernation)*.
- Keep **UEFI** mode enabled (do not switch to Legacy/CSM).

## 4. Install Omarchy on Disk 1 (`~238 GB Samsung NVMe`)
- Boot from the **Ventoy USB** and select **`Omarchy x86 ISO`**.
- Choose **ONLY the ~238 GB Samsung NVMe** as the target drive *(double-check the size: ~238 GB Samsung vs ~447 GB Kingston so Windows stays untouched)*.
- Finish the Omarchy installer and reboot into your new Omarchy desktop.

## 5. Post-Install (State-Preserving Fast Switching + AI Ricing)
Once booted into Omarchy (or Windows), clone this repo to pick up where we left off:

```bash
git clone https://github.com/ludbarzs/dual_boot.git
cd dual_boot
```

Next steps to configure inside this repo:
1. Create a **≥ 20 GB swap** (Btrfs swapfile or swap partition) and verify `systemctl hibernate`.
2. Enable `HibernateMode=reboot` in `/etc/systemd/sleep.conf`.
3. Add **`scripts/linux/to-windows.sh`** (`efibootmgr --bootnext` + `systemctl hibernate`) and bind it to a Hyprland hotkey.
4. Add **`scripts/windows/to-linux.ps1`** (`bcdedit /set {fwbootmgr} bootsequence` + `shutdown /h`) as a Windows shortcut.
5. Track `~/.config` dotfiles in Git + verify Btrfs snapshots for safe AI ricing.
