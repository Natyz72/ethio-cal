-- ethio-cal native Omarchy 4.x (Lua) Hyprland rules & keybinding.
-- Add the o.window(...) call to ~/.config/hypr/hyprland.lua (or require this file)
-- and the o.bind(...) line to ~/.config/hypr/bindings.lua, then run:
--   hyprctl reload && hyprctl configerrors
--
-- Window class `org.omarchy.ethio-cal` automatically matches Omarchy's `+terminal`
-- tag rule in /usr/share/omarchy/default/hypr/apps/terminals.lua.

o.window("^org\\.omarchy\\.ethio-cal$", {
  float = true,
  size = "850 600",
  center = true,
})

-- Conflict-free binding verified against Omarchy 4.6.3 defaults and ~/.config/hypr/bindings.lua.
-- (SUPER + C is already bound to "Universal copy".)
o.bind(
  "SUPER + ALT + C",
  "Ethiopian Calendar",
  "foot --app-id=org.omarchy.ethio-cal -e ethio-cal"
)
