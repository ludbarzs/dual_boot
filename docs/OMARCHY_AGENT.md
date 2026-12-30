# Omarchy Reinstall Guide (For the Next AI Agent)

This guide is for an AI coding agent setting up a **fresh Omarchy Linux install** on this laptop (**Lenovo 82KD**, AMD Ryzen 5 5500U, 16 GB RAM, dual-booted with Windows on `sda` and Omarchy on `nvme0n1`).

Everything from the previous install is backed up in [`../omarchy-config/`](../omarchy-config/README.md) and [`../scripts/linux/`](../scripts/linux/).

---

## Part 1 — What You (the AI) Should Do Automatically

> Read the `omarchy` and `omarchy-make-plugin` skills first before editing anything in `~/.config/`. Never edit files under `/usr/share/omarchy/`.

### 1. Run the Restore Script
Run [`../omarchy-config/restore.sh`](../omarchy-config/restore.sh) inside a visible/floating terminal (it needs `sudo` for packages, UFW, `/usr/local/bin/to-windows`, and `/etc/systemd/logind.conf.d/40-lid-hibernate.conf`):

```bash
cd ~/source-code/dual_boot
./omarchy-config/restore.sh
```

What `restore.sh` automatically restores:
- **Hyprland configs (`~/.config/hypr/`):** `hyprland.lua` (WS 1 Firefox, WS 2 startup terminal, WS 3 Antigravity, WS 4 startup `agy`, WS 5 Folio + maximized files/ONLYOFFICE, TikTok pinned sidebar rule), `bindings.lua` (custom shortcuts, Vim `SUPER+H/J/K/L`, `SUPER+Shift+T` OCR, `SUPER+Alt+O` Study Mode, `SUPER+Alt+W` Windows switch, `SUPER+Alt+C` TV cast, `SUPER+Alt+N` Launch Nuvio, `SUPER+Alt+V/X/I` phone bridge, `SUPER+Vol` TV volume, `workspace_back_and_forth = true`), `input.lua` (touchpad `natural_scroll = true`, custom precision accel curve), `looknfeel.lua` (2px gaps, 1px borders, 5px rounding, `0.5` scrolling column width, ~6x faster animations), `autostart.lua` (Firefox, startup `foot`, Antigravity, startup `agy`, `kdeconnectd`, WS 5 Folio in `~/OneDrive/School`).
- **Omarchy shell & custom plugins (`~/.config/omarchy/`):**
  - `shell.json` (with `crmne.omastats` in `ring` circle-only mode for CPU+RAM, boolean `"showPercentage": true` on `arvils.power`).
  - `plugins/arvils.workspaces` (all 10 workspaces `1`–`9`, `0`).
  - `plugins/arvils.agents` (AI usage percentages next to bar icon).
  - `plugins/arvils.power` (`2.0h · 68%` time remaining + percentage).
  - `plugins/arvils.tv-cast` (red TV icon only while casting; click to stop).
  - `plugins/arvils.onedrive-sync` (cloud icon only while OneDrive is syncing/failed).
  - `plugins/arvils.to-windows` (top-bar Windows icon with confirmation popup).
  - Community plugins: `omarchy.media` (enabled), `io.github.surreptitiousfabric.omarchy-frame` (patched with `patches/omarchy-frame-RemotePage.qml` for the **Launch Nuvio** button), `crmne.omastats`, `community.pomodoro`.
- **6 Custom Themes (`~/.config/omarchy/themes/1-*` .. `6-*`):** All 14 wallpapers and `colors.toml` palettes, prefixed `1-`..`6-` so they sort ahead of stock themes.
- **Apps & Configs:** `antigravity`, `sunshine` (disabled on boot for 0% idle battery drain, Sunshine Admin web app added), `kdeconnect`, `sshfs`, `onlyoffice-bin`, `onedrive-abraunegg`, `nuvio-desktop-bin`; terminal font size `12` (`foot`, `alacritty`, `ghostty`), `omasnap.conf` (`autosave = false`), `onlyoffice/DesktopEditors.conf` (`titlebar=system` to remove CSD shadow halo), `mimeapps.list` (ONLYOFFICE default for `.docx/.xlsx/.pptx`), `sunshine/apps.json` (`Desktop` only).
- **Local Scripts (`~/.local/bin/`):** `tv-stream`, `tv-nuvio`, `brainrot-mode`, `study-mode`, `phone-clipboard`, `phone-gallery`, `phone-import`, plus standalone `sdb` extracted from the Moonlight Tizen Docker image.
- **System Rules:** `/usr/local/bin/to-windows` (`root:root 0755`), `/etc/sudoers.d/dual-boot-to-windows` (`NOPASSWD` only for `/usr/local/bin/to-windows`), `/etc/systemd/system-sleep/99-to-windows-cleanup`, `/etc/systemd/logind.conf.d/40-lid-hibernate.conf`, and UFW LAN/Tailscale rules for Sunshine (`47984–48010`) and KDE Connect (`1714–1764`).

### 2. Verify After `restore.sh`
Check these known gotchas before handing off to the user:
1. **Hyprland validation:** Run `hyprctl reload && hyprctl configerrors` — must be completely clean.
2. **Shell QML cache:** Always run `omarchy restart shell` (not just `reloadPlugins`) after restoring plugins, then check `journalctl --user -t omarchy-shell -n 25 --no-pager` for errors.
3. **Boolean `showPercentage`:** Confirm `jq '.bar.layout.right[] | select(.id=="arvils.power")' ~/.config/omarchy/shell.json` has boolean `true` (not string `"true"`).
4. **Sunshine service name:** The package ships `app-dev.lizardbyte.app.Sunshine.service` (not `sunshine.service`). Confirm it is **disabled** on boot so it doesn't drain battery.
5. **Dual-boot switch gotcha:** Never move `to-windows.sh` cleanup into a bash `EXIT` trap—`systemctl hibernate` returns asynchronously before `systemd-sleep` runs. Cleanup *must* stay in `/etc/systemd/system-sleep/99-to-windows-cleanup` (`post`).
6. **Note on `autostart.lua` conversation ID:** Update or remove the `--resume <id>` flag on `agy` in `~/.config/hypr/autostart.lua` if the user wants a fresh conversation on WS 4 instead.

---

## Part 2 — Interactive Steps the User Must Complete (Walk Them Through These)

The AI cannot complete OAuth logins, hardware pairing prompts, or Chrome unpacked extension clicks alone. Guide the user through these one by one:

### 1. GitHub SSH Key (if not restored from backup)
- Generate `~/.ssh/id_ed25519` (`ssh-keygen -t ed25519`), copy `~/.ssh/id_ed25519.pub` with `wl-copy`, and have the user add it to GitHub (**Settings → SSH and GPG keys**).

### 2. Hibernation & Passwordless Boot (Requires Reboot)
Run in a floating terminal (user enters `sudo` / LUKS passphrase):
```bash
omarchy hibernation setup
omarchy setup security passwordless login always
```
- **Reboot once** so the `resume=` kernel parameter and `40-lid-hibernate.conf` take effect.
- *(Note: Secure Boot must stay disabled in Lenovo BIOS for Linux hibernation.)*

### 3. OneDrive Login & Sync
Run in a floating terminal (user opens Microsoft OAuth URL and pastes the blank redirect URL):
```bash
onedrive && systemctl --user enable --now onedrive
```

### 4. Tailscale Login (Needed for Phone Over Mobile Data)
Run in a floating terminal (user completes Tailscale browser login):
```bash
omarchy install service tailscale
tailscale ip -4   # Save this 100.x.x.x IP for Poco KDE Connect below
```

### 5. Samsung Q60AA TV (`omarchy-frame` + Moonlight + Launch Nuvio)
1. **Top-bar remote:** Click the **TV icon** in the top bar → **Setup** → discover/connect the Samsung TV and approve the one-time pairing prompt on the TV screen.
2. **TV Developer Mode (for Moonlight & Launch Nuvio):** On the TV go to **Apps → press `1 2 3 4 5` → Developer Mode ON** → update **Host PC IP** if the laptop's LAN IP changed → hold the TV remote power button 5 seconds to reboot the TV.
3. **Moonlight pairing:**
   - Start Sunshine temporarily: `systemctl --user start app-dev.lizardbyte.app.Sunshine.service`
   - Have the user open **Sunshine Admin** (`https://localhost:47990`), create a local username & password, then open the **PIN** tab.
   - Open **Moonlight** on the Samsung TV (if Moonlight was ever uninstalled from the TV, sideload it using the Docker command in [`../omarchy-config/SETUP_MANUAL.md`](../omarchy-config/SETUP_MANUAL.md)), select the laptop, and enter the 4-digit PIN in Sunshine Admin.
   - Stop Sunshine afterward: `systemctl --user stop app-dev.lizardbyte.app.Sunshine.service`.

### 6. Poco Phone (Gallery + Clipboard + Photo Import Over Mobile Data)
1. On the Poco: ensure **Tailscale** is signed in and **On**.
2. Open **KDE Connect** on the Poco → **☰ → Pair new device → ⋮ → Add devices by IP** → enter the laptop's `tailscale ip -4` (`100.x.x.x`) → pair with the laptop.
3. On the Poco KDE Connect device screen → tap **Filesystem access** (under *"Some Plugins need permissions to work"*) → **Add storage location** → select `DCIM` (or internal storage) → **Use this folder → Allow**.
4. Test **`SUPER + Alt + V`** (send clipboard text/image to phone), **`SUPER + Alt + X`** (browse phone gallery in Folio), and **`SUPER + Alt + I`** (import latest *N* photos to `~/OneDrive/School`).

### 7. Brainrot Mode TikTok Extension (One-Time Chrome Unpacked Load)
Chrome profile/cookies are intentionally excluded from Git, so the user must load the unpacked extension once:
1. Launch the dedicated profile:
   ```bash
   google-chrome-stable --user-data-dir="$HOME/.local/share/brainrot-tiktok" https://www.tiktok.com/foryou
   ```
2. Sign in to TikTok in that window (optional).
3. Open `chrome://extensions` in that same window → toggle **Developer mode** (top-right) → click **Load unpacked** → select **`~/Documents/brainrot-tiktok-ext`**.
4. Close Chrome and test **`SUPER + Alt + B`** (toggle), **`J/K`** (next/prev), **`M`** (mute), **`P`** (play/pause).
