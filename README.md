# dual_boot

Personal setup, scripts, and notes for running **Windows** (for school / SOLIDWORKS) and **Omarchy (Arch + Hyprland)** natively side-by-side with **hibernation-based state preservation**, fast OS switching, and **AI-assisted ricing**.

---

## Goal

- **Both OSes native (bare metal)** — no VM overhead, full GPU access for SOLIDWORKS on Windows and smooth Hyprland on Linux.
- **State-preserving fast switching** — hibernate the current OS to disk and boot directly into the other OS's hibernated session via UEFI `BootNext` (no manually fighting GRUB, pick up right where you left off in ~10–15 s).
- **Safe AI ricing** — track `~/.config` dotfiles in Git + use Btrfs snapshots so any experimental AI tweak can be rolled back in seconds.

---

## Hardware Snapshot

| Component | Details |
| --- | --- |
| **Laptop** | Lenovo `82KD` |
| **CPU / GPU** | AMD Ryzen 5 5500U with Radeon Graphics (`amdgpu` — great Linux/Hyprland support) |
| **RAM** | 16 GB total (~13.8 GB usable after iGPU) → **plan ≥ 16–20 GB disk swap** for Linux hibernation |
| **Disk 0 (Windows)** | `KINGSTON SA400S37480G` (447.1 GB, GPT) — `C:` NTFS (271.9 GB free) |
| **Disk 1 (Secondary NVMe)** | `SAMSUNG MZALQ256HBJD-00BL2` (238.5 GB, GPT) — `G:` NTFS ("New Volume", 58.3 GB free) |
| **Boot USB** | `Kingston DataTraveler 3.0` (28.9 GB) — `D: Ventoy` already set up |
| **Power States** | `Standby (S3)`, `Hibernate`, `Fast Startup` available |

---

## Critical Safety Rules

1. **Back up `G:` before touching Disk 1** — Omarchy's default installer wipes its target disk. Either back up/move data off `G:` (`SAMSUNG 256 GB NVMe`) to dedicate Disk 1 to Omarchy, *or* shrink `C:` / `G:` and install Arch + Omarchy onto a dedicated partition.
2. **Disable Windows Fast Startup** (`powercfg /h on`, disable Fast Startup in Control Panel → Power Options) so normal Windows shutdowns cleanly unmount NTFS.
3. **Never mount/write to a hibernated OS's drive from the other OS** — mounting `C:` from Linux while Windows is hibernated will corrupt NTFS on resume. Share files via Git / OneDrive / cloud instead.
4. **Disable Secure Boot in BIOS** — Linux kernel lockdown blocks hibernation when Secure Boot is enabled.

---

## Switching Architecture (Target)

- **Linux → Windows (1 keybind, hands-free):**
  - Configure `/etc/systemd/sleep.conf` with `HibernateMode=reboot`.
  - Script sets `sudo efibootmgr --bootnext <WIN_BOOT_ID>` and runs `systemctl hibernate` → freezes Linux to swap, reboots straight into hibernated Windows.
- **Windows → Linux (1 shortcut + power button):**
  - Script sets Linux as the next UEFI boot entry (`bcdedit /set {fwbootmgr} bootsequence {LINUX_GUID}`) and runs `shutdown /h` → freezes Windows to `hiberfil.sys`, next power-on wakes Linux.

---

## Progress Checklist

- [x] Create `ludbarzs/dual_boot` repo and configure SSH (`github-ludbarzs`)
- [x] Audit hardware, disks, RAM, and sleep states
- [ ] Decide target drive/partition for Omarchy (dedicated Disk 1 `G:` after backup vs. shrinking `C:` / `G:`)
- [ ] Disable Windows Fast Startup & disable Secure Boot in BIOS
- [ ] Put Omarchy ISO onto Ventoy USB (`D:`) and install Omarchy with ≥ 16–20 GB swap for hibernation
- [ ] Verify Linux `systemctl hibernate` + `HibernateMode=reboot` works cleanly
- [ ] Add `scripts/linux/to-windows.sh` and `scripts/windows/to-linux.ps1`
- [ ] Set up Git-tracked dotfiles + Btrfs snapshots for AI ricing

---

## Planned Repo Layout

```text
dual_boot/
├── README.md                 # Persistent project state, hardware specs, and checklist
├── docs/
│   └── INSTALL.md            # Step-by-step Windows + Omarchy 4.6.3 dual-drive install guide
└── scripts/
    ├── windows/              # Windows → Linux hibernate + UEFI bootnext scripts
    └── linux/                # Linux → Windows hibernate-reboot + efibootmgr scripts
```

See [docs/INSTALL.md](docs/INSTALL.md) for the exact step-by-step install procedure.
