-- Learn how to configure Hyprland: https://wiki.hypr.land/Configuring/Start/

-- Omarchy's bootstrap keeps path setup out of this user config.
dofile((os.getenv("OMARCHY_PATH") or "/usr/share/omarchy") .. "/default/hypr/bootstrap.lua")

-- Disable all Omarchy default bindings. Add your own in hypr/bindings.lua.
-- omarchy_default_bindings = false
--
-- Or disable only bindings for Omarchy's preinstalled apps/web apps while
-- keeping core window-manager bindings:
-- omarchy_preinstalled_bindings = false
--
-- Disable Omarchy's default touchpad gestures. Add your own in hypr/input.lua.
-- omarchy_default_gestures = false

-- Load Omarchy defaults.
require("default.hypr.omarchy")

-- Put your personal overrides in these files. They're loaded after Omarchy's
-- defaults so package updates can improve the defaults without rewriting your
-- ~/.config/hypr files.
require("hypr.monitors")
require("hypr.input")
require("hypr.bindings")
require("hypr.looknfeel")
require("hypr.autostart")

-- Toggle config flags dynamically.
require("default.hypr.toggles")

-- Add any other personal Hyprland configuration below.
-- o.window("qemu", { workspace = "5" })
o.window("firefox", { workspace = "1" })
o.window("org\\.omarchy\\.terminal\\.startup", { workspace = "2 silent" })
o.window("antigravity", { workspace = "3" })
o.window("org\\.omarchy\\.agent\\.startup", { workspace = "4 silent" })
o.window("^(ONLYOFFICE|DesktopEditors|onlyoffice-desktopeditors)$", { workspace = "5" })
o.window("^com-nuvio-app-MainKt$", { workspace = "6" })
o.window("^com\\.github\\.th-ch\\.youtube-music$", { workspace = "10 silent" })

-- Any non-floating file/app opened on Workspace 5 (other than Folio) opens maximized (keeps top bar visible).
hl.on("window.open", function(window)
  if not window or window.floating then
    return
  end
  local ws = window.workspace and window.workspace.id
  local class = (window.class or ""):lower()
  if ws == 5 and class ~= "folio" and (window.fullscreen or 0) == 0 then
    hl.dispatch(hl.dsp.window.fullscreen({ mode = "maximized", action = "set", window = window }))
  end
end)

-- Brainrot mode: pinned TikTok sidebar on the left (25% width, below top bar)
o.window({ class = "^chrome-www\\.tiktok\\.com__.*$" }, {
  float = true,
  pin = true,
  size = { "(monitor_w*0.25)", "(monitor_h-26)" },
  move = { 0, 26 },
  border_size = 0,
  no_initial_focus = true,
  no_dim = true,
})

-- Quick Ask Gemini scratchpad (uses browser Gemini login, no API tokens)
o.window({ class = "^chrome-gemini\\.google\\.com__.*$" }, {
  float = true,
  center = true,
  size = { "(monitor_w*0.52)", "(monitor_h*0.75)" },
  workspace = "special:gemini",
})

-- Floating, expandable Vim-mode Todo scratchpad (SUPER+F to expand/shrink)
o.window({ class = "^org\\.arvils\\.todo$" }, {
  float = true,
  center = true,
  size = { "(monitor_w*0.42)", "(monitor_h*0.58)" },
  workspace = "special:todo",
})

-- Floating top-dropdown System AI overlay (Antigravity CLI, SUPER+F to expand/shrink)
o.window({ class = "^org\\.arvils\\.sysai$" }, {
  float = true,
  size = { "(monitor_w*0.55)", "(monitor_h*0.48)" },
  move = { "(monitor_w*0.225)", 34 },
  workspace = "special:sysai",
})

-- Interactive Guided Tutorial HUD (pinned bottom-right across all workspaces, never steals focus)
o.window({ class = "^org\\.arvils\\.tour$" }, {
  float = true,
  pin = true,
  size = { 490, 155 },
  move = { "(monitor_w-510)", "(monitor_h-175)" },
  no_initial_focus = true,
  no_dim = true,
})

-- Personal Leader Key (SUPER + Z) Which-Key strip at bottom-center
o.window({ class = "^org\\.arvils\\.leader$" }, {
  float = true,
  pin = true,
  size = { 840, 250 },
  move = { "(monitor_w-840)/2", "(monitor_h-280)" },
  no_dim = true,
})
