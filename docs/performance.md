# Performance: latest measured numbers

Each number has the date it was measured. Older tables (Phase 0 stack comparison, Phase 1 and 2 runs) are in
`docs/archive/` and are history, not targets.

**Method** (`tools/perftest.py`, ~12 min; `tools/memtest.py` for memory): power-saver profile on AC, overlay on the
Intel iGPU with NVIDIA hidden, avatar 220 px. CPU = % of one core, from her systemd unit's cgroup and Hyprland's
`/proc` stats. iGPU busy = 1 − ΔRC6/Δt.

## Where the cost goes

- **Per frame, not per pixel or triangle** (2026-12-18). Per frame/s: ~0.5% web process, ~0.15% GTK host, ~0.4% Hyprland
  (Hyprland spends ~3–4 ms CPU per committed frame of any layer surface, however small the damage). Renderer,
  pixel-ratio and resolution knobs change nothing. A page with no frames scheduled costs ~0.3% in total.
- About **1.5% of a core per frame/s** for all her processes together (2026-12-20). The lever is how many frames she draws.

## CPU per state (2026-12-20; perftest, Mate Engine's Lazuli model, liveliness 1, power mode full)

| State | Her CPU | fps |
|---|---|---|
| standing | 37% | 27 |
| standing, settings panel open | 41% | 30 |
| sitting | 36% | 28 |
| living by herself (brain on) | 36% | 26 |
| cursor moving beside her | 91% | 71 |
| dragged | 108% | 69 |
| asleep | 5% | 1 |

Battery behaviour (`power_mode = "saver"`, measured on AC, 2026-12-19, another model): idle 18.4% at 11 fps, cursor
moving near her 46.2% at 35 fps.

## Senses, sound, ear (2026-12-20)

- Senses on vs off, standing still: 6.9% vs 6.8% of a core (nothing measurable). Battery/charger read 0.2 ms,
  temperature 0.02 ms (both every 15 s), a window event 0.003 ms. One event through `react.js`: 0.5–1.1 µs.
- Sound player process: 0.0% and 28 MB while silent; 3.9% with a sound every 0.5 s.
- Her ear (`listen.py`): 1.8–2.2% of a core plus `parec`, only while an allowed app plays.
- Hair and clothes (`springs.js`, `springtest.py`, 2026-12-22), ms of CPU per second: at 72 fps 13–33 (three-vrm's own update: 11–56), at
  16 fps 4–24 (2–11: it did fewer steps there). Aldina: 14 at 72 fps (24), 7.5 at 16 fps (6.5).
- Memory log: one read a minute in a thread (~23 ms per large process).
- **Not measured yet:** the perftest table with every sense on and off (owed, see `docs/status.md`).

## Memory (2026-12-20)

- GPU memory per model at 220 px: 320 MB (smallest model here), Lazuli 670 MB, Zome 920 MB.
- Systemd total at 600 px, at rest: Lazuli 1753 MB, Zome 1990 MB. Resizing with the slider or wheel now peaks at
  1652–1783 (Lazuli) and 1884–2030 MB (Zome); before the fix, 3.0–4.2 GB.
- 30-minute idle: GPU buffers 363 MB, +0 MB in the last 10 minutes. Ten model switches: no leak; peak while a model
  loads 2.5 GB.

## Frame policy (current defaults, `[render]` and `[life]` in `app/defaults/settings.toml`)

| What she does | fps |
|---|---|
| dragged | 144 (`fps_drag`) |
| thrown, falling, jumping, riding a window, landing, poke reaction | 72 (`fps_active`) |
| walking, climbing, flying, sitting down | 36 (`fps_walk`) |
| idle gestures, hanging | 24 (`fps_gesture`) |
| standing, first 4 s / longer / asleep | 12 / 2 / 1 (`fps_idle`, `fps_rest`, `fps_sleep`) |
| alive idle (liveliness > 0), mains / battery | 16–48 / 6–18 (`plugged_life_fps*`, `life_fps*`; follows how far her bones move) |
| cursor moving near her | 72 (`cursor_fps`; ×0.5 on battery) |
| Big Screen; screen recorded or shared | 36 (`fps_big`, `fps_screencast`) |

- Rates are ceilings and always 144/n (she draws every n-th refresh). In the power-saver profile WebKit refreshes at 72,
  so 144 → 72 and 48 → 36. Rates of 12 and below run on timers, not the refresh loop.
- Screen recording: with `wf-recorder` running she would drop to ~45 fps with many late frames; capped at 36 she runs
  steadily (2026-12-18).

## Polling (current code, `app/alice/host.py`)

- Windows (`j/clients`, no move/resize events exist): 1 s; 300 ms while she is on a window; 100 ms while the cursor moves;
  50 ms on a floating window; none while hidden or paused. A window or workspace event triggers a read on the next
  main-loop turn. (Polling costs Hyprland ~3% at 10–30 Hz, 2026-12-18.)
- Cursor: 8 Hz while still, 60 Hz while it moves (`cursor_hz`, `cursor_hz_active`). Noctalia bar status: 250 ms.
  Power and battery: every 15 s; the charger at once from the kernel's message.
- WebKit fires `setTimeout` 10–20 ms late (the scheduler asks early); frame pacing p99 at 72 fps is ~25 ms.
