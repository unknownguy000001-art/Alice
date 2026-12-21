# Hyprland 0.57.2 and Noctalia: verified facts

Checked on this machine (2026-12-18 to 2026-12-21). Don't re-derive these; re-check only after a Hyprland or Noctalia update.

## Click-through (why she is a layer surface)

- `src/desktop/state/ViewHitTester.cpp` (tag v0.57.2) hit-tests **normal windows** (xdg or XWayland, floating or pinned)
  by their **bounding box only**: their input region is ignored, so a transparent fullscreen window eats every click.
- **Layer-shell surfaces** are hit-tested against `effectiveInputRegion()`. So she is a layer surface whose input region is
  her body box (plus the settings panel while it is open), set with `Gdk.Surface.set_input_region(cairo.Region(...))`
  whenever she moves.
- Windows with the `no_focus` prop are skipped by the hit test (the fallback the Electron/Godot spikes used).
- `liblayer-shell-preload.so` does not work for Electron (bundled libwayland) or Godot (crashes).

## Her layer surface

- Layer OVERLAY, anchored to all four edges, exclusive zone -1 (covers the bar area), namespace `alice`
  (spike: `alice-spike`). Keyboard mode NONE; ON_DEMAND only while the settings panel is open. Never EXCLUSIVE.
- A layer surface needs no window rules: the user's blur, 0.85 inactive opacity, wobble and shadows only touch
  normal windows. If a layer rule is ever needed: `hl.layer_rule({ match = { namespace = "^alice" }, … })`.
- Globals offered: `zwlr_layer_shell_v1` v5, `zwlr_virtual_pointer_manager_v1` v2, `wp_pointer_warp_v1`,
  `ext_idle_notifier_v1` (used by `app/alice/idle.py`).

## Config and dispatch syntax (0.57 is Lua)

- Config is **Lua**: `hl.window_rule({ name = …, match = { class = "…" }, … })`, `hl.layer_rule`. No `windowrulev2`.
- Runtime-only changes: `hyprctl eval '<lua on one line>'`. Strip `--` comments first (hyprctl reads them as flags).
  A rule with the same `name` replaces the old one; `hyprctl reload` drops all runtime rules and binds.
- Dispatchers are Lua too:
  - move: `hl.dsp.window.move({ x = 120, y = -50, relative = true, window = "address:0x…" })`
  - fullscreen: `hl.dsp.window.fullscreen({ mode = "fullscreen"|"maximized", action = "set"|"unset"|"toggle", window = "address:0x…" })`
  - cursor: `hl.dsp.cursor.move({ x = 1, y = 2 })` is a warp, **not** real input: never use it in tests.
- Her hide/show hotkey (`[hide] hotkey`) is a bind added at runtime (`hl.bind(...)` via `hyprctl eval`), never written
  to the config files, and skipped if the key is already bound.

## What the IPC reports

- Coordinates: `hyprctl` and layer surfaces use logical px: 1280x720 at scale 1.5. `j/monitors` `reserved` = [0, 26, 0, 0]
  (the Noctalia bar).
- `j/clients` `at` is the window's **target** position (no animation in between), so she arrives at a moved window a
  little before it does.
- `j/clients` `fullscreen`: 0 = none, **1 = maximized**, 2 = fullscreen. Only 2 can hide her.
- Special workspaces have **no `id`**: tell workspaces apart by id or name (`world.ws_key`).
- **No socket2 event (and no Lua event) for a window move or resize**: the host polls `j/clients`.
- `screencast>>STATE,OWNER` and `screencastv2>>STATE,OWNER,NAME` exist. wlr-screencopy clients (wf-recorder, grim)
  toggle them around every captured frame; portal shares send 1 at the start and 0 at the end.
- Swallowing: `misc.enable_swallow` is on for kitty and other terminals, so anything started from a terminal hides
  it. Always start her with `systemd-run --user` (the `./alice` launcher does).
- Runtime rules from tests (`alice-spike-*`, `alice-test-probe`) stay until `hyprctl reload`.

## Noctalia (v5.8)

- The bar is the layer `noctalia-bar-default`; its visible edge is 26 px (the reserved top). When it reserves no space,
  its height is `thickness × scale / monitor scale`.
- **No widget positions**: Noctalia is a native binary and `noctalia msg status` has no geometry. Only the bar's
  rectangle is known.
- Socket `$XDG_RUNTIME_DIR/noctalia-<WAYLAND_DISPLAY>.sock`: send `status`, close the write side, read JSON
  (`barVisible`; ~0.5 ms). `app/alice/noctalia.py` never waits for the answer.
- **No event or hook when the bar hides** (`noctalia msg config-get hooks` lists the hooks; the layer stays mapped), so the
  host polls the status every 250 ms; while the bar slides, the reserved space decides (0.4 s).
- `notification-dnd-status` answers `on` / `off`; `config-get notification.position` answers e.g. `top_right`.
- Noctalia keeps showing notifications while she listens to them as a D-Bus monitor.
- Tests hide and show the bar with `noctalia msg bar-hide` / `bar-show` (`tools/bartest.py` restores it).
