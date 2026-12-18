# Phase 0: overlay feasibility report

Goal: prove a transparent, always-on-top overlay on this machine that is click-through except on her
body and runs at 60+ fps. Compare (a) Electron, (b) GTK4 + layer-shell + WebKit and (c) Godot 4,
then recommend one with evidence.

## Recommendation (accepted 2026-12-18): stack (b), a GTK4 layer-shell host running the three.js / three-vrm page in WebKitGTK

It is the only stack where click-through works **the way Hyprland is designed to support it**. Her
body rect is the layer surface's input region, so there is no polling, no race at her edges, nothing
for Hyprland window rules or swallowing to interfere with, and she sits on a real overlay layer above
every window. It uses three-vrm, the most complete VRM runtime (VRM 0.x and 1.0, MToon, spring bones,
expressions; VRMA animation support is available as `@pixiv/three-vrm-animation`). The VRM rendered
correctly on the first try. Godot's did not.

The cost is the same class as Electron's: ~73% of one core and ~74% iGPU busy while walking at
72 fps, and ~35% / ~53% when idle at 30 fps. Phase 1 has to bring idle down, since she is idle most
of the time: render only when something changes, use low idle frame rates, and sleep when a
fullscreen app is up.

Fallback: the same web page already runs in Electron (stack a) with the `no_focus` workaround below.
If WebKit becomes a problem, only the host changes, not the scene.

## The click-through root cause (Hyprland 0.57.2)

`src/desktop/state/ViewHitTester.cpp` (tag v0.57.2):

- **Normal windows** (xdg or XWayland, floating or pinned) are picked with `box.containsPoint(pos)`,
  i.e. the **window's bounding box**. The client's input region is never consulted, so a
  transparent fullscreen window eats every click. This is why your manual tests failed, the
  GTK control included: it was a normal window.
- **Layer-shell surfaces** are picked with `surface->at(pos, allowsInput=true)`, which tests
  `effectiveInputRegion()`. Input regions work there.
- Windows with the **`no_focus`** property are skipped by the hit test entirely.
- XWayland "worked" in the log but not for you: Hyprland gives the click to the XWayland window by its
  box, then the X server drops it outside the X input shape, so it reaches neither her nor the terminal.

Nothing in your config caused it; it is Hyprland's design.

**Working fixes:**
1. **Layer-shell surface with an input region** (stack b, GTK control). Native and exact.
2. **`no_focus` toggling** for normal windows (stacks a and c): poll the cursor over the Hyprland
   socket (~1 ms round trip), set `no_focus = 1` when the cursor is off her body and `0` when on it:
   `hyprctl dispatch 'hl.dsp.window.set_prop({ prop = "no_focus", value = "1", window = "class:^(alice-spike)$" })'`.
   It works (all checks pass), costs a 16 ms polling delay, and does not steal keyboard focus.

`liblayer-shell-preload.so` (ships with gtk4-layer-shell) can turn some apps' windows into layer
surfaces, but **not Electron** (Chromium bundles its own libwayland) and **not Godot** (crashes with a
Wayland protocol error on `zxdg_exporter_v2`).

## Automated click test

`spike/clicktest.py CANDIDATE` drives a **virtual pointer** (`zwlr_virtual_pointer_v1`, via
`spike/tools/vpointer.py`, stdlib only, no root). Its events take the same path as a real mouse,
so its results matched your manual results exactly. A probe window sits under the overlay.

| Candidate | 1 click passes through | 2 scroll passes through | 3 click on her | 4 drag + throw |
|---|---|---|---|---|
| GTK window + input region (old control) | FAIL | FAIL | PASS | — |
| **GTK layer-shell + input region** | PASS | PASS | PASS | — |
| Electron, Wayland, `setShape` | FAIL | FAIL | PASS | PASS |
| Electron, XWayland, X input shape | FAIL | FAIL | PASS | PASS |
| Electron + layer-shell preload | FAIL (preload ignored) | FAIL | PASS | PASS |
| **Electron + `no_focus` toggle** | PASS | PASS | PASS | PASS |
| **(b) WebKit layer-shell** | PASS | PASS | PASS | PASS |
| **(c) Godot + `no_focus` toggle** | PASS | PASS | PASS | PASS |
| Godot + layer-shell preload | crash | | | |

## Performance (same conditions for all)

Real VRM (`VRM1_Constraint_Twist_Sample`, 36 k triangles, MToon, 57 spring joints), each stack in its
working click mode, iGPU only (NVIDIA hidden, stays suspended), **power-saver profile** (your current
one), 7 s warm-up + 12 s measured. Baseline desktop: Hyprland 2.5% CPU, iGPU 15% busy.

| Stack | Load | fps | p99 ms | late frames | app CPU | Hyprland CPU | iGPU busy |
|---|---|---|---|---|---|---|---|
| (a) Electron | walking, cap 72 | 72.2 | 14.1 | 0 | 72.6% | 16.1% | 62.9% |
| (a) Electron | idle, cap 30 | 30.1 | 34.9 | 0 | 37.9% | 9.4% | 41.9% |
| (a) Electron | uncapped | 112 | 14 | 475 | 96.9% | 21.7% | 78.0% |
| (b) WebKit | walking, cap 72 | 72.0 | 26 | 6 | 73.0% | 15.1% | 74.3% |
| (b) WebKit | idle, cap 30 | 30.1 | 44 | 0 | 34.8% | 8.2% | 53.1% |
| (b) WebKit | uncapped | 72.0 | 25 | 4 | 73.1% | 15.4% | 71.9% |
| (c) Godot (Vulkan mobile) | walking, cap 72 | 72.1 | 15.4 | 0 | 32.3%* | 15.2% | 68.9% |
| (c) Godot | idle, cap 30 | 30.0 | 33.6 | 0 | 15.7%* | 8.5% | 48.8% |
| (c) Godot | uncapped | 72.0 | 15.8 | 0 | (78.6% with spike polling) | 15.3% | 68.7% |

\* Without cursor polling. The spike's Godot polling spawns a `hyprctl` process 60×/s (+~45% CPU);
a real build would use the socket like Electron does (~1%).

CPU is % of one core. iGPU busy = `1 − ΔRC6/Δt` (time the GPU was awake), approximate.

### What each stack is like

| | (a) Electron | (b) WebKit layer-shell | (c) Godot 4.8 + godot-vrm |
|---|---|---|---|
| Click-through | workaround (`no_focus` poll) | **native input region** | workaround (`no_focus` poll) |
| Stacking | floating pinned window: other floating windows can cover her | **overlay layer: above everything** | floating pinned window |
| Needs Hyprland window rules | yes (float, pin, no blur/opacity/wobble…) | **no** | yes |
| VRM rendering | correct (three-vrm) | correct (three-vrm) | **see-through skin/hair/legs** with per-pixel transparency; pose axes differ |
| Sharpness at scale 1.5 | soft (renders at 1×, upscaled) | **sharp** (renders at 2×) | soft (1×) |
| Frame pacing at 72 | excellent | good (p99 ~25 ms, a few late frames) | excellent |
| CPU | high | high | **lowest** |
| Startup reliability | fine | fine | **crashed 2 of 8 starts** (segfault in runtime VRM load) |
| dGPU | wakes the RTX unless NVIDIA is hidden; PRIME crashes | fine | fine |
| Power-saver | ignores it | halves animation to 36 fps unless the `PreferPageRenderingUpdatesNear60FPS` feature is turned off (done) | ignores it |
| UI for chat bubbles, settings | HTML | HTML | Godot UI |

Godot is the cheapest on CPU and paces perfectly. With work on its rendering (alpha output of
MToon in a transparent window), the bone axes, the startup crash and the polling, it could become
the efficiency option later. Today it is the least ready.

## Other findings (all stacks)

- **72 fps, not 60**: 60 fps on the 144 Hz panel alternates 14/21 ms frames (micro-judder). 72 = 144/2
  paces evenly. Uncapped 144 can't be held on the iGPU.
- **iGPU cost is mostly compositing a fullscreen transparent surface**, not the 3D work: a blank WebKit
  page costs nearly as much as the VRM, and lowering the canvas resolution barely changes it. Idle
  frame rate is the lever.
- **dGPU**: never render the overlay on NVIDIA. Hide it from EGL/GLX/Vulkan in her launcher
  (`__EGL_VENDOR_LIBRARY_FILENAMES=…/50_mesa.json`, `__GLX_VENDOR_LIBRARY_NAME=mesa`,
  `VK_DRIVER_FILES=…/intel_icd.json`) so the RTX 3050 stays suspended for AI work.
- **Window swallowing**: anything launched from kitty swallows it. Launch her via `systemd-run --user`
  (or a systemd user service), never as a terminal child.
- **Your desktop settings vs. a normal-window overlay**: blur, 0.85 inactive opacity, wobble and shadows
  must be disabled per window. A layer surface avoids all of it.

## Hyprland 0.57 notes (verified)

- Config is **Lua**: `hl.window_rule({ name = …, match = { class = "…" }, float = true, … })`; there is no `windowrulev2`.
- Runtime changes without touching config: `hyprctl eval '<lua on one line>'`. A leading `--` comment
  is parsed by hyprctl as a flag. Re-running a rule with the same `name` replaces it. `hyprctl reload`
  drops runtime rules.
- Dispatchers are Lua: `hyprctl dispatch 'hl.dsp.window.set_prop({ prop, value, window })'`,
  `hl.dsp.cursor.move({ x, y })` (a warp, not real input).
- `zwlr_layer_shell_v1` v5 and `zwlr_virtual_pointer_manager_v1` v2 are offered.
- Electron's Wayland app_id comes from `package.json` `desktopName` (not `--class`).

## Reproduce

```
./setup.sh                                   # deps, addon, sample model
python3 spike/clicktest.py webkit            # automated click-through check (moves your cursor)
spike/run-final.sh                           # the performance table above (~5 min)
spike/manual-test.sh webkit                  # hands-on
```
