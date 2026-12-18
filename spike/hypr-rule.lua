-- Runtime-only rule for the Phase 0 overlay spike (applied with `hyprctl eval`, gone on config reload).
hl.window_rule({
  name  = "alice-spike-overlay",
  match = { class = "^(alice-spike)$" },
  float = true, pin = true, no_initial_focus = true,
  move = { 0, 0 }, size = { "monitor_w", "monitor_h" },
  border_size = 0, rounding = 0, no_shadow = true, no_blur = true, no_dim = true,
  no_anim = true, no_wobble = true, no_glow = true, decorate = false,
  opacity = "1.0 override 1.0 override",
})
