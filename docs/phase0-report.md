# Phase 0: overlay feasibility (in progress)

Goal: prove a transparent, always-on-top, click-through-except-her-body overlay at 60+ fps on
this machine, compare stacks (a) Electron, (b) GTK4 + layer-shell + WebKit, (c) Godot 4, and
recommend one with evidence.

**Status:** stack (a) measured. (b) and (c) wait on `gtk4-layer-shell webkitgtk-6.0 godot`.
Click-through needs a manual test (`spike/manual-test.sh`).

## How it was measured

`spike/bench.py` launches a candidate through `systemd-run --user` and measures a 12 s
steady-state window after a 6 s warm-up:

- **app CPU**: the unit's cgroup `cpu.stat`, as % of one core (all Electron processes).
- **Hyprland CPU**: the compositor's own CPU, as % of one core (baseline: 2.5%).
- **iGPU busy**: `1 − ΔRC6 residency / Δt` from i915 sysfs. This is time the iGPU was awake,
  not EU utilisation, so treat it as approximate (baseline with the idle desktop: ~15%).
- **dGPU**: PCI runtime-PM state (`suspended` = 0 W).
- **frame pacing**: the page logs every drawn frame's interval; `late` = intervals > 1.5× target.

Display: eDP-1 1920×1080 @ 144 Hz, scale 1.5 (1280×720 logical).

## Stack (a): Electron 44 (Chromium 152)

| Variant | fps | p99 ms | late | app CPU | Hyprland CPU | iGPU busy | dGPU |
|---|---|---|---|---|---|---|---|
| torus, fullscreen canvas, 60 | 60.2 | 21.0 | 0 | 59% | 14.7% | 77.5% | **woken** |
| torus, body-sized canvas, 60 | 60.2 | 21.0 | 0 | 55% | 13.0% | 54.4% | woken |
| same + igpu-only env, 60 | 60.1 | 21.0 | 0 | 55% | 13.1% | 53.7% | suspended |
| same, 72 | 72.2 | 20.8 | 0 | 62% | 15.3% | 58.7% | suspended |
| same, uncapped (144) | 112 | 14.0 | 477 | 84% | 20.3% | 73.4% | suspended |
| **VRM**, Wayland, 60 | 60.1 | 21.3 | 0 | 65% | 13.5% | 57.5% | suspended |
| **VRM**, Wayland, 72 | 72.2 | 20.8 | 0 | 73% | 15.0% | 63.5% | suspended |
| **VRM**, XWayland, 60 | 60.2 | 27.8 | 3 | 77% | 18.1% | 63.2% | suspended |
| **VRM**, XWayland, 72 | 72.2 | 21.2 | 5 | 83% | 18.7% | 64.0% | suspended |
| any, dGPU (PRIME offload) | — | — | — | crash | | | |

VRM = `VRM1_Constraint_Twist_Sample` (36 k triangles, MToon, 57 spring-bone joints, loads in
~360 ms), procedural idle/walk, blink. JS work per frame is ~1.9 ms; nearly all the cost is
Chromium's multi-process compositing pipeline.

### Findings

1. **Transparency works** (Wayland and XWayland). The overlay needs a window rule that turns off
   blur, opacity, shadow, border, rounding and wobble, or the whole desktop behind it gets blurred
   and dimmed (your config has blur, 0.85 inactive opacity and wobble).
2. **Click-through on native Wayland looks unsupported.** With `setShape`, cursor polling and
   `setIgnoreMouseEvents(true)`, the overlay received pointer events everywhere. Electron's
   input-shape code is X11-only. **Under XWayland the X input shape appears to work.**
   This needs a manual check: synthetic cursor warps proved unreliable (a GTK control with a
   real input region received none at all).
3. **Sharpness:** native Wayland Electron renders at devicePixelRatio 1 (1280×720), and Hyprland
   upscales it 1.5×, so edges are soft. XWayland with your `force_zero_scaling = true` renders at native
   1920×1080 and is sharp, but costs ~12 points more CPU.
4. **dGPU:** Chromium's GPU probing wakes the RTX 3050 even when rendering on Intel. Hiding NVIDIA
   from the EGL/GLX/Vulkan loaders (`__EGL_VENDOR_LIBRARY_FILENAMES=…50_mesa.json`,
   `__GLX_VENDOR_LIBRARY_NAME=mesa`, `VK_DRIVER_FILES=…intel_icd.json`) keeps it suspended.
   Rendering on the dGPU via PRIME crashes the GPU process under Wayland (cross-GPU EGLImage import fails).
5. **Frame pacing:** 60 fps on a 144 Hz panel alternates 14 / 21 ms frames (2.4 vsyncs per frame),
   a visible micro-judder. **72 fps (144/2) paces evenly.** Recommend 72 as the default target and
   144 as the option; on the iGPU, uncapped 144 can't be held with Electron.
6. **Body-sized canvas:** a body-sized canvas moved with a CSS transform instead of a fullscreen canvas
   cut iGPU load from 77% to 54%, because only her rectangle is damaged each frame.
7. **Always on top:** a floating, pinned window sits above tiled windows. Other floating windows and
   fullscreen apps can still cover it. Only layer-shell (stack b) gives a true overlay layer.

### Hyprland 0.57 notes (verified on this machine)

- The config is **Lua** (`hl.window_rule({ match = {…}, float = true, … })`); there is no `windowrulev2`.
- Runtime rules with no config edit: `hyprctl eval '<lua on one line>'`. A leading `--` Lua comment
  is parsed by hyprctl as a flag, so strip comments first. Re-running `hl.window_rule` with the same
  `name` replaces the rule. A config reload drops runtime rules.
- Cursor warp: `hyprctl dispatch 'hl.dsp.cursor.move({ x = X, y = Y })'`.
- **Window swallowing** is on for terminals: anything launched from kitty swallows (hides) it.
  Launch her through `systemd-run --user` or Hyprland's exec, never as a terminal child.
- Electron's Wayland app_id comes from `package.json` `desktopName`; `app.setName` and `--class`
  don't change it.

## Stack (b): GTK4 + gtk4-layer-shell + WebKitGTK 6

Pending install. A GTK4 control already shows that `Gdk.Surface.set_input_region` works on this
Hyprland: the window received no events outside its region.

## Stack (c): Godot 4.8 + godot-vrm

Pending install. Addon cloned (MIT).

## Recommendation

Not yet. It waits on (b), (c) and the manual click test.
