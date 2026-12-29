# Manual Post-Restore Steps

After running `./restore.sh` on a fresh Omarchy install, complete these one-time interactive steps.

---

## 1. System (Hibernation, Passwordless Boot, OneDrive)

```bash
# 1. Encrypted Btrfs swapfile + kernel resume for hibernation
omarchy hibernation setup

# 2. Passwordless boot & wake via TPM2
omarchy setup security passwordless login always

# 3. Sign in to OneDrive and enable background sync to ~/OneDrive
onedrive && systemctl --user enable --now onedrive
```

Reboot once after `omarchy hibernation setup` so the new `resume=` kernel parameter and lid-close hibernate rule take effect.

---

## 2. Samsung TV (Remote, Moonlight Casting, Launch Nuvio)

### A. Pair the Top-Bar TV Remote (`omarchy-frame`)
1. Make sure your laptop and Samsung TV are on the same Wi-Fi/LAN and the TV is on.
2. Click the **TV icon** in the top bar → **Setup** → discover/select your TV (or enter its IP).
3. Approve the one-time pairing prompt on the TV screen.
4. *(Optional, for Wake-on-LAN)* On the TV: **Settings → General → Network → Expert Settings → Power On with Mobile → On**.

### B. Enable Developer Mode on the Samsung TV (needed for Moonlight & Launch Nuvio)
1. On the TV, open the **Apps** screen.
2. Press **`1` `2` `3` `4` `5`** on the TV remote.
3. Turn **Developer Mode** **On** and set **Host PC IP** to your laptop's LAN IP (`ip -4 addr show wlp2s0`).
4. **Restart the TV** by holding the power button on the TV remote for ~5 seconds until it reboots.

### C. Sideload Moonlight onto the Samsung TV (if not already installed on the TV)
```bash
sudo systemctl start docker
sudo docker run --rm --network host ghcr.io/oneliberty/moonlight-chrome-tizen:samsung_wasm \
  bash -c 'sdb connect <TV_IP> && sleep 1 && sdb devices && wgt=$(ls *.wgt | head -n1) && tizen install -n "$wgt"'
sudo systemctl stop docker docker.socket
```

### D. Pair Moonlight on the TV with Sunshine on the Laptop
1. Start Sunshine temporarily (`systemctl --user start app-dev.lizardbyte.app.Sunshine.service`).
2. Open **Sunshine Admin** (`SUPER + D` → *Sunshine Admin*, or `https://localhost:47990`) and create a local username & password.
3. Open **Moonlight** on the Samsung TV, select your laptop (or add its LAN IP), and note the **4-digit PIN**.
4. In Sunshine Admin, open the **PIN** tab (`https://localhost:47990/pin`), enter the 4-digit PIN, and click **Send**.
5. Stop Sunshine (`systemctl --user stop app-dev.lizardbyte.app.Sunshine.service`).

### E. Everyday TV Usage
- **`SUPER + Alt + C`** — Starts Sunshine, launches Moonlight on the TV, auto-selects **Desktop**, and shows a **red TV icon** in the top-right bar.
- **Click the red TV icon** (or press `SUPER + Alt + C` again) — Stops Sunshine completely (0% background battery drain).
- **TV icon → Navigate → Launch Nuvio** — Launches `NuvioTV001.NuvioTV` directly on the TV via `sdb`.

---

## 3. Brainrot Mode (Pinned TikTok Sidebar)

Because Chrome profiles/cookies are not committed to Git, load the extension once on a fresh install:

1. Launch Chrome with the dedicated Brainrot profile:
   ```bash
   google-chrome-stable --user-data-dir="$HOME/.local/share/brainrot-tiktok" https://www.tiktok.com/foryou
   ```
2. Sign in to TikTok if desired.
3. Open `chrome://extensions` in that same window, turn on **Developer mode** (top right), click **Load unpacked**, and select:
   ```text
   ~/Documents/brainrot-tiktok-ext
   ```
4. Close Chrome.

### Brainrot Controls (work without stealing focus)
| Shortcut | Action |
|---|---|
| `SUPER + Alt + B` | Toggle TikTok 25% left sidebar on/off |
| `SUPER + Alt + J` | Next video |
| `SUPER + Alt + K` | Previous video |
| `SUPER + Alt + M` | Mute / unmute |
| `SUPER + Alt + P` | Play / pause |
