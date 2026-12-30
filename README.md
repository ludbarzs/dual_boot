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

## Switching Architecture

- **Linux → Windows (`SUPER + Alt + W`, hands-free):**
  - `scripts/linux/to-windows.sh` (installed to `/usr/local/bin/to-windows` with a narrow `sudoers` rule) verifies no NTFS partition is mounted, sets `efibootmgr --bootnext <WIN_BOOT_ID>`, writes a temporary `/run/systemd/sleep.conf.d/99-hibernate-reboot.conf` (`HibernateMode=reboot`), and runs `systemctl hibernate`.
  - Linux freezes to `/swap/swapfile` and reboots straight into Windows. On later Linux resume, the script's `EXIT` trap removes the temporary drop-in so normal lid-close / manual hibernation still powers off.
- **Windows → Linux (1 shortcut + power button):**
  - `scripts/windows/to-linux.ps1` finds `Omarchy Boot` in UEFI firmware entries, runs `bcdedit /set {fwbootmgr} bootsequence <LINUX_GUID>`, and hibernates Windows (`shutdown /h`).
  - Run `scripts/windows/create-shortcut.ps1` once on Windows to create an elevated Desktop shortcut ("Switch to Omarchy").

---

## Progress Checklist

- [x] Create `ludbarzs/dual_boot` repo and configure SSH (`github-ludbarzs`)
- [x] Audit hardware, disks, RAM, and sleep states
- [x] Dedicated Disk 1 (`SAMSUNG 238 GB NVMe`) to Omarchy; Windows on Disk 0 (`KINGSTON 447 GB SATA`)
- [x] Disable Secure Boot in BIOS
- [x] Install Omarchy on Disk 1 and configure LUKS-encrypted swapfile hibernation (`omarchy hibernation setup`)
- [x] Add `scripts/linux/to-windows.sh`, `scripts/windows/to-linux.ps1`, and `scripts/windows/create-shortcut.ps1`
- [x] Install `/usr/local/bin/to-windows` + Hyprland keybind (`SUPER + Alt + W`)
- [ ] Reboot once and verify Linux `systemctl hibernate` + `SUPER + Alt + W` round-trip into Windows
- [x] On Windows: follow [docs/WINDOWS_AGENT.md](docs/WINDOWS_AGENT.md) (disable Fast Startup, `powercfg /h on`, run `scripts/windows/create-shortcut.ps1`)
- [x] Save full Omarchy desktop config, custom themes, shell plugins, and `restore.sh` in [omarchy-config/](omarchy-config/README.md)

---

## Planned Repo Layout

```text
dual_boot/
├── README.md                 # Persistent project state, hardware specs, and checklist
├── docs/
│   ├── INSTALL.md            # Step-by-step Windows + Omarchy dual-drive install guide
│   ├── OMARCHY_AGENT.md      # Full reinstall instructions for an AI agent on Omarchy
│   └── WINDOWS_AGENT.md      # Setup instructions for an AI agent on Windows
├── omarchy-config/           # Complete Omarchy configs, themes, plugins, scripts & restore.sh
└── scripts/
    ├── windows/              # Windows → Linux hibernate + UEFI bootsequence scripts
    └── linux/                # Linux → Windows hibernate-reboot + efibootmgr scripts
```

- **Reinstalling Omarchy with an AI agent:** point it at [docs/OMARCHY_AGENT.md](docs/OMARCHY_AGENT.md).
- **Setting up Windows with an AI agent:** point it at [docs/WINDOWS_AGENT.md](docs/WINDOWS_AGENT.md).
- **Manual two-drive install steps:** see [docs/INSTALL.md](docs/INSTALL.md).
