-- ~/.config/themes/carino/hypr.lua -- Hyprland rules for the Carino theme only.
-- Read by ~/.config/hypr/lua/display.lua (its "Theme rules" comment explains
-- the contract): each rule is created once, by name, and enabled only while
-- carino is the current theme, after every rule in lua/rules.lua. Rule names
-- are unique across themes (`theme.py check`).
--
-- No Files rule: gtk4.css next to this file is OPAQUE, so there is nothing
-- for a "<theme>-nautilus-glass" rule to frost.
---@module 'hl'

return {
    window_rules = {
        -- mpv in a gold frame: Sharp Gold into the hairline grey at 3 px, a
        -- touch thicker than the 2 px windows; unfocused, the greys alone.
        -- Settings > Theme > Video player "Theme" is this; any other preset
        -- there (lua/mpvframe.lua) wins over it.
        {
            name         = "carino-mpv-frame",
            match        = { class = "^(mpv)$" },
            border_size  = 3,
            border_color = "rgb(eab308) rgb(262626) 45deg rgb(262626) rgb(191919) 45deg",
            rounding     = 10,
        },
    },
}
