-- Keep only your personal keybinding overrides here. Add new bindings with
-- o.bind or replace defaults with o.rebind.
-- See current bindings: omarchy menu keybindings --print

-- =============================================================================
-- Personal Radial Wheel (SUPER + Z -> click a slice OR tap one letter!)
-- =============================================================================
o.bind("SUPER + Z", "Personal Radial Wheel", "omarchy-shell -q arvils.radial-wheel toggle")

-- =============================================================================
-- Gemini Live Voice Assistant
-- =============================================================================
o.bind("SUPER + ALT + V", "Gemini Voice (toggle)", "/home/arvils/.local/bin/gemini-voice toggle")
o.bind("SUPER + ALT + SHIFT + V", "Gemini Voice (screen share)", "/home/arvils/.local/bin/gemini-voice toggle-screen")

-- =============================================================================
-- Core Navigation, Apps & Capture
-- =============================================================================
o.bind("SUPER + D", "Apps", { menu = "apps" })
o.bind("SUPER + SHIFT + D", "File manager", { omarchy = "files" })
o.bind("SUPER + SHIFT + U", "Hibernate", "systemctl hibernate")
o.bind("SUPER + SHIFT + R", "Reload Hyprland", "hyprctl reload")
-- Replace SUPER + SHIFT + S (was: Google Maps) with region screenshot.
o.rebind("SUPER + SHIFT + S", "Screenshot (region)", "omarchy-capture-screenshot region")
-- Replace SUPER + SHIFT + T (was: Activity / btop) with OCR text capture; move Activity to SUPER + ALT + T.
o.rebind("SUPER + SHIFT + T", "Extract text (OCR) from screen region", "omarchy-capture-text")
o.bind("SUPER + ALT + T", "Activity", { tui = "btop" })
-- Replace SUPER + / (was: Monitor scaling up) with Keybindings list.
o.rebind("SUPER + SLASH", "Keybindings", { menu = "learn.keybindings" })

-- =============================================================================
-- Instant Reflex Media Controls (YouTube Music, TikTok, Samsung TV Volume)
-- =============================================================================
-- Replace SUPER + SHIFT + P (was: Google Photos) with Play/Pause YouTube Music (Pear Desktop).
o.rebind("SUPER + SHIFT + P", "Play/Pause YouTube Music", "curl -sf -X POST http://127.0.0.1:26538/api/v1/toggle-play", { locked = true })
o.bind("SUPER + SHIFT + PERIOD", "Next song (YouTube Music)", "curl -sf -X POST http://127.0.0.1:26538/api/v1/next", { locked = true })
o.bind("SUPER + ALT + PERIOD", "Previous song (YouTube Music)", "curl -sf -X POST http://127.0.0.1:26538/api/v1/previous", { locked = true })

-- Samsung TV volume controls (hold SUPER + volume keys)
local tv_ctl = os.getenv("HOME") .. "/.config/omarchy/plugins/io.github.surreptitiousfabric.omarchy-frame/bin/frame-controller"
o.bind("SUPER + XF86AudioRaiseVolume", "TV volume up", tv_ctl .. " key KEY_VOLUP", { locked = true, repeating = true })
o.bind("SUPER + XF86AudioLowerVolume", "TV volume down", tv_ctl .. " key KEY_VOLDOWN", { locked = true, repeating = true })
o.bind("SUPER + XF86AudioMute", "TV mute", tv_ctl .. " key KEY_MUTE", { locked = true })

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

-- =============================================================================
-- Vim-style Window Focus & Workspace Back-and-Forth
-- =============================================================================
-- Replaces SUPER+J (Toggle window split), SUPER+K (Keybindings), SUPER+L (Cycle workspace layout)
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
