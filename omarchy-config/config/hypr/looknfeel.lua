-- Change the default Omarchy look'n'feel.

hl.config({
  general = {
    gaps_in = 2,
    gaps_out = 2,
    border_size = 1,
  },

  decoration = {
    rounding = 5,
  },

  scrolling = {
    column_width = 0.5,
  },
})

-- Ultra-snappy window animations (~6x faster than default).
hl.animation({ leaf = "windows",     enabled = true, speed = 0.6, bezier = "easeOutQuint" })
hl.animation({ leaf = "windowsIn",   enabled = true, speed = 0.5, bezier = "easeOutQuint", style = "popin 92%" })
hl.animation({ leaf = "windowsOut",  enabled = true, speed = 0.4, bezier = "linear",       style = "popin 92%" })
hl.animation({ leaf = "windowsMove", enabled = true, speed = 0.6, bezier = "easeOutQuint" })
hl.animation({ leaf = "fadeIn",      enabled = true, speed = 0.5, bezier = "almostLinear" })
hl.animation({ leaf = "fadeOut",     enabled = true, speed = 0.4, bezier = "almostLinear" })

-- Opt another application in to Omarchy's standard transparency.
-- Find its class with: hyprctl clients
-- o.transparent_window("my-app")
-- o.transparent_window("my-app", "0.9 0.85") -- Custom active/inactive opacity.

-- https://wiki.hypr.land/Configuring/Basics/Variables/#general
-- hl.config({
--   general = {
--     -- No gaps between windows or borders.
--     gaps_in = 0,
--     gaps_out = 0,
--     border_size = 0,
--
--     -- Change to niri-like side-scrolling layout.
--     layout = "scrolling",
--   },
-- })

-- https://wiki.hypr.land/Configuring/Basics/Variables/#decoration
-- hl.config({
--   decoration = {
--     -- Use round window corners.
--     rounding = 8,
--
--     -- Dim unfocused windows (0.0 = no dim, 1.0 = fully dimmed).
--     dim_inactive = true,
--     dim_strength = 0.15,
--   },
-- })

-- https://wiki.hypr.land/Configuring/Basics/Variables/#animations
-- hl.config({
--   animations = {
--     -- Disable all animations.
--     enabled = false,
--   },
-- })

-- https://wiki.hypr.land/Configuring/Basics/Variables/#layout
-- hl.config({
--   layout = {
--     -- Avoid overly wide single-window layouts on wide screens.
--     single_window_aspect_ratio = { 1, 1 },
--   },
-- })

-- https://wiki.hypr.land/Configuring/Layouts/Scrolling-Layout/
-- hl.config({
--   scrolling = {
--     -- See only one column per screen instead of two.
--     column_width = 0.97,
--   },
-- })
