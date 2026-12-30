-- Keep only your personal keybinding overrides here. Add new bindings with
-- o.bind or replace defaults with o.rebind.

-- See current bindings and descriptions:
--   omarchy menu keybindings --print

-- To disable every Omarchy default binding, set this in
-- ~/.config/hypr/hyprland.lua before require("default.hypr.omarchy"), then add
-- only the bindings you want below:
--   omarchy_default_bindings = false

-- To disable only the preinstalled app/webapp bindings, set this in the same
-- place in ~/.config/hypr/hyprland.lua:
--   omarchy_preinstalled_bindings = false

-- Add a new binding. xdg-terminal-exec opens the default terminal.
-- o.bind("SUPER + SHIFT + R", "SSH", "xdg-terminal-exec -e ssh your-server")

-- Change an existing binding. o.rebind takes the same arguments as o.bind.
-- This example replaces the default file manager with Flea.
-- o.rebind("SUPER + SHIFT + F", "File manager", { launch = "flea" })

-- Disable a default binding without replacing it.
-- hl.unbind("SUPER + SHIFT + B")

-- Logitech MX Keys examples:
-- o.bind("SUPER + H", nil, "voxtype record toggle")
-- o.bind("SUPER + PERIOD", nil, { panel = "omarchy.emojis" })

-- Personal bindings
-- Note: SUPER + RETURN is already bound by Omarchy defaults to the default terminal.
o.bind("SUPER + D", "Apps", { menu = "apps" })
o.bind("SUPER + SHIFT + D", "File manager", { omarchy = "files" })
o.bind("SUPER + SHIFT + U", "Hibernate", "systemctl hibernate")
o.bind("SUPER + SHIFT + R", "Reload Hyprland", "hyprctl reload")
-- Replace SUPER + SHIFT + S (was: Google Maps) with region screenshot.
o.rebind("SUPER + SHIFT + S", "Screenshot (region)", "omarchy-capture-screenshot region")
o.bind("SUPER + ALT + W", "Hibernate & Switch to Windows", "sudo /usr/local/bin/to-windows")
o.bind("SUPER + ALT + C", "Cast screen to Samsung TV (Sunshine + Moonlight)", "/home/arvils/.local/bin/tv-stream")
o.bind("SUPER + ALT + N", "Launch Nuvio on TV & open remote", "/home/arvils/.local/bin/tv-nuvio --remote")
-- Replace SUPER + SHIFT + T (was: Activity / btop) with OCR text capture; move Activity to SUPER + ALT + T.
o.rebind("SUPER + SHIFT + T", "Extract text (OCR) from screen region", "omarchy-capture-text")
o.bind("SUPER + ALT + T", "Activity", { tui = "btop" })
o.bind("SUPER + ALT + O", "Toggle Study Mode (DND + WS 5 + Pomodoro)", "/home/arvils/.local/bin/study-mode")
o.bind("SUPER + ALT + V", "Send clipboard to phone", "/home/arvils/.local/bin/phone-clipboard")
o.bind("SUPER + ALT + X", "Open phone gallery in Folio", "/home/arvils/.local/bin/phone-gallery")
o.bind("SUPER + ALT + I", "Import latest N photos from phone to OneDrive", "foot --app-id=TUI.float -e /home/arvils/.local/bin/phone-import")

-- Samsung TV volume controls (hold SUPER + volume keys)
local tv_ctl = os.getenv("HOME") .. "/.config/omarchy/plugins/io.github.surreptitiousfabric.omarchy-frame/bin/frame-controller"
o.bind("SUPER + XF86AudioRaiseVolume", "TV volume up", tv_ctl .. " key KEY_VOLUP", { locked = true, repeating = true })
o.bind("SUPER + XF86AudioLowerVolume", "TV volume down", tv_ctl .. " key KEY_VOLDOWN", { locked = true, repeating = true })
o.bind("SUPER + XF86AudioMute", "TV mute", tv_ctl .. " key KEY_MUTE", { locked = true })
o.bind("SUPER + ALT + B", "Brainrot mode (TikTok)", "/home/arvils/.local/bin/brainrot-mode")

-- Control TikTok sidebar without leaving your current window
local function send_to_tiktok(key)
  return function()
    for _, w in ipairs(hl.get_windows()) do
      if w.class and w.class:match("^chrome%-www%.tiktok%.com__") then
        hl.dispatch(hl.dsp.send_key_state({ mods = "", key = key, state = "down", window = w }))
        hl.timer(function()
          hl.dispatch(hl.dsp.send_key_state({ mods = "", key = key, state = "up", window = w }))
        end, { timeout = 50, type = "oneshot" })
        return
      end
    end
  end
end

o.bind("SUPER + ALT + J", "Next TikTok", send_to_tiktok("Down"))
-- Replace SUPER + ALT + K (was: Tmux keybindings) with Previous TikTok.
o.rebind("SUPER + ALT + K", "Previous TikTok", send_to_tiktok("Up"))
o.bind("SUPER + ALT + M", "Mute/unmute TikTok", send_to_tiktok("M"))
o.bind("SUPER + ALT + P", "Play/pause TikTok", send_to_tiktok("space"))

-- Replace SUPER + / (was: Monitor scaling up) with Keybindings list.
o.rebind("SUPER + SLASH", "Keybindings", { menu = "learn.keybindings" })

-- Vim-style window focus (replaces SUPER+J: Toggle window split, SUPER+K: Keybindings, SUPER+L: Cycle workspace layout)
o.bind("SUPER + H", "Focus on left window", hl.dsp.focus({ direction = "l" }))
o.rebind("SUPER + J", "Focus on below window", hl.dsp.focus({ direction = "d" }))
o.rebind("SUPER + K", "Focus on above window", hl.dsp.focus({ direction = "u" }))
o.rebind("SUPER + L", "Focus on right window", hl.dsp.focus({ direction = "r" }))

-- Pressing the current workspace's shortcut again jumps back to the previous workspace.
hl.config({
  binds = {
    workspace_back_and_forth = true,
  },
})
