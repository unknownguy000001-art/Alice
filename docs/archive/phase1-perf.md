# Phase 1: performance findings

All numbers: this laptop, Hyprland 0.57.2, **power-saver profile** (on AC), overlay on the Intel iGPU
with NVIDIA hidden (the RTX 3050 stayed `suspended` in every run), avatar 220 px tall
(`VRM1_Constraint_Twist_Sample`, 36 k triangles, 57 spring joints). CPU is % of one core, measured from
the app's cgroup and Hyprland's `/proc` stats. iGPU busy = 1 − ΔRC6/Δt.
Measured with a per-process sweep script (same method as `spike/bench.py`); 12–60 s windows after warm-up.

## 1. Why the HUD showed 41–46 fps instead of 72

**Screen recording.** With `wf-recorder` running, the Phase 0 WebKit spike drops from 72.0 fps
(7 late frames in 12 s) to **45.1 fps with 356 late frames** (p50 22 ms, p99 42 ms), which matches the
41–46 fps / 28–37 late per second you saw. WebKit's rAF itself slows to 45–48 Hz: Hyprland's frame
callbacks arrive late because it is copying every frame for the recorder (Hyprland CPU 26% → 42%,
iGPU 76% → 81%). The power-saver halving did not come back (rAF was 72 Hz without the recorder).

**Fix:** Hyprland emits `screencast>>1,…` / `screencast>>0,…` on socket2. `wf-recorder`
(wlr-screencopy) sends them around every captured frame; portal shares send 1 at the start and 0 at
the end. The host treats "last event was 1, or a 1 in the last 1.5 s" as recording and the page caps
itself at `render.fps_screencast` (36 = 144/4, even pacing). Walking at 72 while recording:
**steady 36 fps, 0 late frames, p99 ~30 ms**. `grim` screenshots also trigger it briefly.

## 2. Where the per-frame cost goes

The cost is per **frame**, not per pixel or per triangle:

| test (72 fps, standing) | app (web + GTK) | Hyprland | iGPU busy |
|---|---|---|---|
| spike, VRM | 62% (50 + 12) | 31% | 78% |
| spike, `GSK_RENDERER=ngl` / `gl` | 62% | 32% | 78% |
| spike, WebKit `UseSkiaForComposition` off | 62% | 31% | 79% |
| spike, pixel ratio 1 | 61% | 32% | 75% |
| **plain GTK layer surface drawing a circle, no WebKit** | 12% | **32%** | 70% |
| same, blur turned off for 10 s (runtime only, restored) | 12% | 25% | 56% |

- GTK already sends Hyprland only her small damaged rectangle (`WAYLAND_DEBUG`: `damage_buffer`
  ~449×528 buffer px per frame, fractional scale + viewporter, Vulkan renderer). Full-screen damage
  is not the problem.
- Hyprland spends ~3–4 ms CPU per committed frame no matter how small, and your blur adds some
  of that. Renderer, compositor path and resolution knobs change nothing.
- So the lever is **how many frames she draws**: per frame/s ≈ 0.5–1% (web process, more at low
  rates where caches and clocks are cold) + 0.15% (GTK host) + 0.4% (Hyprland).
- A page with no frames scheduled costs ~0.3% total (measured with Pause from the tray menu).

## 3. Frame policy (app/web/js/scheduler.js)

| state | how | rate (settings) |
|---|---|---|
| dragged, thrown, falling, riding a window, landing/poke reaction | rAF, capped to an integer divisor of the rAF rate | `fps_active` 72 |
| walking | rAF | `fps_walk` 36 |
| blink, expression fade, hair settling (`settle` s after moving) | timer | 30 |
| standing, first `rest_after` s | timer, no rAF loop | `fps_idle` 10 |
| standing longer | timer, plus a 30 fps burst for each blink | `fps_rest` 2 |
| hidden / paused | nothing scheduled | 0 |
| screen being recorded | caps all of the above | `fps_screencast` 36 |

The rAF cap renders every N-th rAF (N = round(rAF Hz / cap)), so 36 on a 72 Hz rAF is exactly every
other frame. The Phase 0 accumulator dropped frames whenever the cap equalled the rAF rate.

## 4. Results

Desktop baseline (nothing running): Hyprland 5.0–6.4%, iGPU 17%.

| state | fps | app CPU | Hyprland | iGPU busy |
|---|---|---|---|---|
| **standing still (rest)** | 2.6–3.0 | **4.4–4.9%** | +0.9–1.3 over baseline | 20% |
| standing, idle phase (12 fps, before tuning to 10) | 12 | 18.4% | 9.5% | 31% |
| walking at 36 | 34 | 45.6% | 18.6% | 61% |
| walking at 72 | 67 | 68.6% | 31.1% | 79% |
| default settings, wandering, 60 s average | 11–14 | 12–16% | 9–13% | 28–33% |
| walking at 72 while `wf-recorder` runs (capped to 36) | 36 | 56% | 45% | 71% |

Phase 0 idle for comparison: 35% CPU / 53% iGPU at 30 fps.

Steady-state thread split at 12 fps idle: WebKit main thread (JS + three.js) 5.8%, its GC helper 2.5%,
GTK host 3.9%; JS per frame ~3–5 ms at power-saver clocks.

## 5. Other findings

- WebKit fires `setTimeout` 10–20 ms late, apparently rounded to its own ticks; the scheduler asks
  early by a running average.
- `hyprctl -j clients` (`j/clients` on the socket) reports a window's **target** position at once,
  not its animated position, so during Hyprland's move animation she arrives a little before the
  window does. Dragging a window with the mouse is not animated.
- Hyprland 0.57 has no socket2 event for a window being moved or resized (no such Lua event either).
  Polling `j/clients` costs Hyprland ~3% at 10–30 Hz, so the host polls every 1 s normally, 0.5 s
  while she stands on a tiled window and 0.1 s only while she stands on a floating one, plus a
  re-query 30 ms after any window/workspace event.
