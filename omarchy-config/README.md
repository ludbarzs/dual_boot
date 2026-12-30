# Omarchy Desktop Config Backup

Everything needed to recreate this exact Omarchy setup on a fresh install.

## Quick Restore

```bash
./restore.sh
```

Then follow [SETUP_MANUAL.md](SETUP_MANUAL.md) for the one-time interactive steps (hibernation, TPM2 passwordless boot, OneDrive sign-in, Samsung TV / Moonlight pairing, and loading the Brainrot TikTok Chrome extension).

## What's Included

- **`config/hypr/`** — Hyprland keybindings (`SUPER+D`, `SUPER+Shift+D/U/R/S`, `SUPER+H/J/K/L` Vim focus, `SUPER+/` keybindings menu, `SUPER+Alt+W` Windows switch, `SUPER+Alt+C` TV cast, `SUPER+Alt+B/J/K/M/P` Brainrot mode, `workspace_back_and_forth`), touchpad natural scroll & precision curve, 2px gaps, 1px borders, `0.5` scrolling column width, snappy animations, autostart & workspace/TikTok window rules.
- **`config/omarchy/shell.json`** — Top bar layout with all custom widgets.
- **`config/omarchy/plugins/`** — Custom/cloned shell plugins:
  - `arvils.workspaces` — Shows all 10 workspaces (`1`–`9`, `0`).
  - `arvils.agents` — Shows live AI usage percentages next to the bar icon.
  - `arvils.power` — Shows remaining battery hours + percentage (`2.0h · 68%`).
  - `arvils.tv-cast` — Red bar indicator while casting to TV; click to stop.
  - `arvils.phone-battery` — Live KDE Connect phone battery in bar; click to ring phone.
  - `arvils.study-mode` — Active graduation cap indicator while Hardcore Study Mode is on; click to exit.
  - `arvils.radial-wheel` — Spider-Man style circular quick-action wheel (`SUPER+Z`).
  - `arvils.notifications` — Cloned notification daemon with 10s auto-dismiss for critical/sticky alerts.
- **`config/omarchy/themes/`** — All 6 custom themes (`1-autumn-cottage` through `6-summer-horizon`) with `colors.toml` palettes and all 14 wallpapers, sorted ahead of stock themes.
- **`config/{foot,alacritty,ghostty}/`** — Terminal configs (font size `12`).
- **`config/omasnap/omasnap.conf`** — Windows-style copy + preview without auto-saving (`autosave = false`).
- **`config/sunshine/apps.json`** — Desktop-only Moonlight entry.
- **`local/bin/`** — `tv-stream`, `tv-hdmi`, `tv-nuvio`, `brainrot-mode`, `study-mode`, `ytm-search`, `yt-search`, `nuvio-quick`, `school-find`, `todo-float`, `gemini-quick`, `whiteboard-ask`, `sys-ai-quick`, `phone-import`, `phone-pdf`, `phone-push-url`, `phone-clipboard`, `phone-send`, `phone-gallery`, `leader-menu`, `my-tour`, `my-tour-hud`.
- **`documents/brainrot-tiktok-ext/`** — Unpacked Chrome extension for Brainrot mode (hides TikTok's left nav ribbon and enables native Auto scroll).
- **`patches/omarchy-frame-RemotePage.qml`** — Adds the 3-button **Quick Switch** row (`Cast PC`, `HDMI PC`, `Nuvio`) to the `omarchy-frame` TV remote panel.
- **`system/`** — `40-lid-hibernate.conf` (hibernate on lid close) & `study-hosts-block` (social-site blocker for Hardcore Study Mode, leaves YouTube untouched).

## Excluded (Secrets / Machine-Local)

- `~/.ssh/id_*`
- `~/.config/onedrive/` auth tokens
- `~/.config/sunshine/credentials` & `portal_token`
- `~/.local/state/omarchy-frame/config.json` (TV pairing token)
- `~/.local/share/brainrot-tiktok/` (Chrome profile/cookies) & `~/.local/state/brainrot-mode.monitor`
