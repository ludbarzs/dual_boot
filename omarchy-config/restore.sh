#!/usr/bin/env bash
# Restore Arvils' full Omarchy desktop configuration on a fresh install.
# Safe to re-run; does not touch SSH keys, OneDrive tokens, or TV pairing tokens.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

echo "==> 1. Restoring ~/.config files (Hyprland, Omarchy, terminals, Omasnap, Sunshine)..."
mkdir -p \
  "$HOME/.config/hypr" \
  "$HOME/.config/omarchy/plugins" \
  "$HOME/.config/omarchy/themes" \
  "$HOME/.config/foot" \
  "$HOME/.config/alacritty" \
  "$HOME/.config/ghostty" \
  "$HOME/.config/omasnap" \
  "$HOME/.config/sunshine" \
  "$HOME/.config/onlyoffice" \
  "$HOME/.config/systemd/user" \
  "$HOME/.local/bin"

cp -a "$SCRIPT_DIR/config/hypr/." "$HOME/.config/hypr/"
cp "$SCRIPT_DIR/config/omarchy/shell.json" "$HOME/.config/omarchy/shell.json"
cp -a "$SCRIPT_DIR/config/omarchy/plugins/." "$HOME/.config/omarchy/plugins/"
cp -a "$SCRIPT_DIR/config/omarchy/themes/." "$HOME/.config/omarchy/themes/"
cp "$SCRIPT_DIR/config/foot/foot.ini" "$HOME/.config/foot/foot.ini"
cp "$SCRIPT_DIR/config/alacritty/alacritty.toml" "$HOME/.config/alacritty/alacritty.toml"
cp "$SCRIPT_DIR/config/ghostty/config" "$HOME/.config/ghostty/config"
cp "$SCRIPT_DIR/config/omasnap/omasnap.conf" "$HOME/.config/omasnap/omasnap.conf"
cp "$SCRIPT_DIR/config/sunshine/apps.json" "$HOME/.config/sunshine/apps.json"
cp "$SCRIPT_DIR/config/onlyoffice/DesktopEditors.conf" "$HOME/.config/onlyoffice/DesktopEditors.conf"
cp "$SCRIPT_DIR/config/mimeapps.list" "$HOME/.config/mimeapps.list"
if [[ -d "$SCRIPT_DIR/config/systemd/user" ]]; then
  cp -a "$SCRIPT_DIR/config/systemd/user/." "$HOME/.config/systemd/user/"
fi

echo "==> 2. Restoring ~/.local/bin scripts, ~/.local/share engines & ~/Documents/brainrot-tiktok-ext..."
for bin in "$SCRIPT_DIR/local/bin/"*; do
  [[ -f "$bin" ]] || continue
  install -m 0755 "$bin" "$HOME/.local/bin/$(basename "$bin")"
done
mkdir -p "$HOME/.local/share/gemini-voice" "$HOME/.local/share/nuvio-tv-remote" "$HOME/.config/gemini-voice"
cp "$SCRIPT_DIR/local/share/gemini-voice/assistant.py" "$HOME/.local/share/gemini-voice/assistant.py"
chmod 0755 "$HOME/.local/share/gemini-voice/assistant.py"
cp "$SCRIPT_DIR/local/share/nuvio-tv-remote/lan-cast.js" "$HOME/.local/share/nuvio-tv-remote/lan-cast.js"
if [[ ! -f "$HOME/.config/gemini-voice/config.json" ]]; then
  install -m 0600 "$SCRIPT_DIR/config/gemini-voice/config.example.json" "$HOME/.config/gemini-voice/config.json"
fi
if command -v uv >/dev/null 2>&1 && [[ ! -x "$HOME/.local/share/gemini-voice/.venv/bin/python" ]]; then
  (cd "$HOME/.local/share/gemini-voice" && (uv venv --python 3.12 2>/dev/null || uv venv) && uv pip install --upgrade google-genai pillow) || true
fi
mkdir -p "$HOME/Documents"
rm -rf "$HOME/Documents/brainrot-tiktok-ext"
cp -a "$SCRIPT_DIR/documents/brainrot-tiktok-ext" "$HOME/Documents/brainrot-tiktok-ext"

echo "==> 3. Installing packages (Antigravity, Sunshine, KDE Connect, sshfs, yt-dlp, ImageMagick, ONLYOFFICE, OneDrive, Nuvio, Pear Desktop)..."
omarchy-pkg-add-curated antigravity || omarchy pkg add antigravity
omarchy pkg add sunshine kdeconnect sshfs yt-dlp imagemagick
omarchy pkg aur add onlyoffice-bin onedrive-abraunegg nuvio-desktop-bin pear-desktop-bin

echo "==> 4. Installing & patching community/built-in Omarchy plugins..."
omarchy plugin enable omarchy.media || true
omarchy plugin enable arvils.radial-wheel || true
omarchy plugin enable arvils.notifications || true
if [[ ! -d "$HOME/.config/omarchy/plugins/io.github.surreptitiousfabric.omarchy-frame" ]]; then
  omarchy plugin add https://github.com/SurreptitiousFabric/omarchy-frame.git --enable --yes
fi
cp "$SCRIPT_DIR/patches/omarchy-frame-RemotePage.qml" \
  "$HOME/.config/omarchy/plugins/io.github.surreptitiousfabric.omarchy-frame/components/RemotePage.qml"
if [[ ! -d "$HOME/.config/omarchy/plugins/crmne.omastats" ]]; then
  omarchy plugin add https://github.com/crmne/omastats.git --enable --yes
fi
if [[ ! -d "$HOME/.config/omarchy/plugins/community.pomodoro" ]]; then
  omarchy plugin add https://github.com/devmobasa/omarchy-pomodoro.git --enable --yes
fi

echo "==> 5. Installing Sunshine Admin web app (keeping Sunshine off on boot for battery)..."
systemctl --user daemon-reload
systemctl --user enable --now handoff-clipboard.path 2>/dev/null || true
systemctl --user disable app-dev.lizardbyte.app.Sunshine.service 2>/dev/null || true
omarchy-webapp-install "Sunshine Admin" "https://localhost:47990" \
  "/usr/share/sunshine/web/images/logo-sunshine-45.png" \
  "omarchy-launch-webapp https://localhost:47990 --ignore-certificate-errors" || true

echo "==> 6. Applying Omarchy defaults (browser, monitor scale, theme, power profiles)..."
omarchy default browser firefox
omarchy hyprland monitor scaling --monitor eDP-1 1 || true
omarchy theme set "3 Forest Mist" || true
omarchy powerprofiles set battery power-saver || true
omarchy powerprofiles set ac balanced || true
printf '0\n' >"${XDG_RUNTIME_DIR:-/tmp}/tv-cast.state"

echo "==> 7. Installing system-level rules (requires sudo: to-windows, lid-hibernate, Sunshine UFW)..."
sudo install -o root -g root -m 0755 "$REPO_ROOT/scripts/linux/to-windows.sh" /usr/local/bin/to-windows
sudo install -d -m 0755 /etc/systemd/system-sleep
sudo install -o root -g root -m 0755 "$REPO_ROOT/scripts/linux/99-to-windows-cleanup" /etc/systemd/system-sleep/99-to-windows-cleanup
printf '%s ALL=(root) NOPASSWD: /usr/local/bin/to-windows\n' "$USER" \
  | sudo tee /etc/sudoers.d/dual-boot-to-windows >/dev/null
sudo chmod 0440 /etc/sudoers.d/dual-boot-to-windows
sudo visudo -cf /etc/sudoers.d/dual-boot-to-windows

sudo install -o root -g root -m 0755 "$SCRIPT_DIR/system/study-hosts-block" /usr/local/bin/study-hosts-block
printf '%s ALL=(root) NOPASSWD: /usr/local/bin/study-hosts-block on, /usr/local/bin/study-hosts-block off\n' "$USER" \
  | sudo tee /etc/sudoers.d/study-hosts-block >/dev/null
sudo chmod 0440 /etc/sudoers.d/study-hosts-block
sudo visudo -cf /etc/sudoers.d/study-hosts-block

sudo install -o root -g root -m 0644 "$SCRIPT_DIR/system/40-lid-hibernate.conf" \
  /etc/systemd/logind.conf.d/40-lid-hibernate.conf

if command -v ufw >/dev/null 2>&1; then
  for p in 47984 47989 48010; do
    sudo ufw allow in proto tcp from 192.168.0.0/16 to any port "$p" comment omarchy-sunshine >/dev/null
  done
  for p in 5353 47998 47999 48000 48002 48010; do
    sudo ufw allow in proto udp from 192.168.0.0/16 to any port "$p" comment omarchy-sunshine >/dev/null
  done
  sudo ufw allow in proto tcp from 192.168.0.0/16 to any port 1714:1764 comment 'KDE Connect' >/dev/null
  sudo ufw allow in proto udp from 192.168.0.0/16 to any port 1714:1764 comment 'KDE Connect' >/dev/null
  sudo ufw allow in on tailscale0 to any port 1714:1764 proto tcp comment 'KDE Connect (Tailscale)' >/dev/null
  sudo ufw allow in on tailscale0 to any port 1714:1764 proto udp comment 'KDE Connect (Tailscale)' >/dev/null
  sudo ufw allow in proto tcp from 192.168.0.0/16 to any port 11479 comment 'Nuvio TV LAN Cast' >/dev/null
  sudo ufw reload
fi

echo "==> 8. Extracting standalone sdb binary for TV app launching (optional, uses Docker)..."
if [[ ! -x "$HOME/.local/bin/sdb" ]] && command -v docker >/dev/null 2>&1; then
  sudo systemctl start docker
  sdb_path="$(sudo docker run --rm ghcr.io/oneliberty/moonlight-chrome-tizen:samsung_wasm which sdb)"
  cid="$(sudo docker create ghcr.io/oneliberty/moonlight-chrome-tizen:samsung_wasm)"
  sudo docker cp "$cid:$sdb_path" "$HOME/.local/bin/sdb"
  sudo docker rm "$cid" >/dev/null
  sudo chown "$USER:$USER" "$HOME/.local/bin/sdb"
  chmod 0755 "$HOME/.local/bin/sdb"
  sudo systemctl stop docker docker.socket 2>/dev/null || true
fi

echo "==> 9. Reloading Hyprland and Omarchy shell..."
hyprctl reload || true
omarchy restart shell || true

cat <<'EOF'

======================================================================
Restore complete! Run these interactive one-time steps when ready:

  1. Hibernation (encrypted Btrfs swapfile + kernel resume):
       omarchy hibernation setup

  2. Passwordless boot via TPM2:
       omarchy setup security passwordless login always

  3. OneDrive sign-in & background sync:
       onedrive && systemctl --user enable --now onedrive

  4. Pair Samsung TV:
       - Click the TV icon in the top bar -> Setup -> connect your TV
       - Open Sunshine Admin (https://localhost:47990) to set credentials & pair Moonlight

  5. Brainrot TikTok extension (one-time):
       - Launch Chrome with --user-data-dir="$HOME/.local/share/brainrot-tiktok"
       - Open chrome://extensions, enable Developer mode, and Load unpacked:
         ~/Documents/brainrot-tiktok-ext

  6. Poco phone over mobile data (Tailscale + KDE Connect):
       - Run: omarchy install service tailscale
       - Pair KDE Connect on Poco (add laptop Tailscale IP under Add devices by IP)
       - Enable 'Filesystem access' in Poco KDE Connect and add DCIM / internal storage
======================================================================
EOF
