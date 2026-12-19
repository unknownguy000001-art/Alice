# Phase 2: movement, clips and the body brain (notes and measurements)

## How the animation works now

- **Clips** (`app/web/js/clips.js`): Mixamo FBX (Without Skin) parsed once by three's `FBXLoader`, then
  retargeted onto each model's normalized humanoid bones (port of pixiv's MIT example). Hips x/z drift
  is removed (physics owns her position); `inPlaceY` also removes upward drift (climbing clips);
  `from`/`to` cut a part of a clip (e.g. a landing without the fall before it); `reverse` plays backwards.
- **State → clip map**: `app/defaults/animations.json` (later per character pack). Several variants per
  state, picked at random by weight. A missing file is logged and that state falls back to a
  **code-made pose baked into a clip** (`procedural.js`), so a fresh checkout without the FBX files still works.
- **Animator** (`motion.js`): one `THREE.AnimationMixer`. Loops cross-fade; one-shots (land, poke,
  sit down, stand up, gestures, take-off crouch) play over the loop and fade back. Weights are
  normalized every frame (a fade never blends toward the T-pose). One action per clip: asking for a clip
  that is still fading out re-uses its layer (no restart, no jump).
- **Per-model measurements**, taken from the clips on the loaded model: walk speed (planted-foot speed,
  so no foot sliding), standing/sitting hip height (edge sitting lowers the model by the hips' drop),
  hand reach when hanging (she hangs with her hands on the edge).
- **Canvas**: 1.3 × 1.6 of her height and placed around her posed body (moved only when she nears its
  edge), so raised arms (hanging) and dangling legs (sitting on an edge) are never cut off.

| model | VRM | walk m/s | stand hips m | sit hips m | hang reach m |
|---|---|---|---|---|---|
| VRM1_Constraint_Twist_Sample | 1.0 | 1.11 | 0.90 | 0.54 | 1.93 |
| green-hair-hat-girl | 0.x | 1.01 | 0.85 | 0.51 | 1.68 |
| raiden-formal-dress | 0.x | 1.38 | 1.11 | 0.66 | 2.08 |
| white-hair-top-hat-girl | 0.x | 1.13 | 0.71 | 0.43 | 1.81 |

## Movement (physics.js) and the brain (brain.js)

- Body states: `ground` (walk, sit, sleep; rides windows), `air` (falls, throws, aimed jumps), `held`,
  `hang` (hands on a platform's edge, body in front of the window), `climb` (up a window's side to its
  top, then a pull-up), `fly` (steers to a point, lands on a platform).
- Aimed jumps are ballistic (apex a little above the higher end, below the bar); max rise
  `jump_height` × her height minus the apex margin; she ignores the platform she jumps from.
- The brain: drives energy / boredom / attention; every decision scores rest, stroll, gesture, sit,
  sleep, jump, climb, hang, fly, visit (go to the focused window) for where she is, and picks one by
  score. Activities are generators that yield waits. Being picked up or knocked off cancels them.
  At night (`night_start`–`night_end`) sleep wins: **after 23:00 she mostly sleeps** (poke wakes her).
- Fullscreen (Hyprland 0.57: `fullscreen == 2`; 1 is maximized): the host unmaps her surface; she
  draws nothing (0 frames measured) until it ends.
- Tray → **Do** submenu: walk, look around, sit, sleep, wake, jump, climb, hang, fly, go to my window.

## Cost (same method as Phase 1: power-saver profile, iGPU, RTX suspended, 220 px)

Desktop alone: Hyprland 7.4–7.7%, iGPU 16.5%.

| state | fps | app CPU | Hyprland | iGPU busy |
|---|---|---|---|---|
| standing still (clip stopped on a frame + breathing) | 2.4 | **3.4%** (Phase 1: 4.4–4.9) | 9.5% | 20% |
| sitting, resting | 2.9 | 3.6% | 9.9% | 21% |
| asleep (`fps_sleep` 1) | 1.0 | **2.0–2.2%** | 8.7% | 18% |
| brain on, 5 min average (sit, strolls, gestures) | 8.3 | 11.2% | 13.2% | 27% |

Moves use the Phase 1 frame policy: 72 fps in the air / held / landing, 36 walking, climbing, flying,
sitting down, 24 for gestures and hanging, then 30 → 10 → rest. The only bug found while measuring was a
waiting activity counting as activity (sitting stayed at 30 fps): fixed.

### Life layer (round 2, 2026-12-19)

With `[life] liveliness > 0` the idle keeps playing instead of stopping on a frame, so she draws frames all
the time she is awake. The per-frame cost is fixed (her processes ~1.4% of a core per frame/s, Hyprland
~0.7%: ~3–4 ms per committed frame, Phase 1), so the frame rate is the only lever. The rate follows her
motion: after each frame the page measures how far her bones moved on screen (relative to her body) and
draws just enough frames that nothing jumps more than `smooth_px` per frame, between `life_fps_min` and
`life_fps` (× liveliness).

| setting | state | fps | app CPU | Hyprland | iGPU busy |
|---|---|---|---|---|---|
| liveliness 1, fixed 20 fps (first try) | standing | 20.6 | 28.5% | 20.1% | 42% |
| liveliness 1, smooth_px 1.5, max 24 | standing / sitting | 19 / 18 | 24.5 / 26.8% | 19.4% | 40% |
| **liveliness 1, smooth_px 3, max 20 (default)** | standing / sitting | **11 / 8** | **18.5 / 16.4%** | 14.9 / 13.3% | 30 / 27% |
| liveliness 0 (still, as before) | standing | 2.5 | 5.7% | 9.7% | 20% |
| either | asleep (clip stops, 1 fps) | 1.0 | 2.5% | 9.4% | 20% |

Desktop alone during these runs: Hyprland 6.4–7.7%. Slow idle clips run at 6 fps, lively ones and the
2.5 s blends between idle clips reach the cap. Cursor following adds no frames (it rides on the idle's);
the host polls `cursorpos` 8×/s and sends only changes.

The RTX was seen `active` twice during the "sit" measurement but not in a later run watched for
`/dev/nvidia*` users; she runs with NVIDIA hidden from EGL/GLX/Vulkan, so probably something else on the
desktop. Not confirmed.

## Tests

- `python3 tools/movetest.py [--model models/x.vrm]`: two test windows, every activity through the tray,
  checks + screenshots (`spike/results/movetest/sheet-*.png`). All four models pass.
- `python3 tools/perftest.py`: the table above.
- `python3 tools/clipsheet.py job.json`: contact sheets of clips on models (used to compare download versions).
- Phase 1 tests still pass: `spike/clicktest.py alice` 4/4, `tools/worldtest.py` 6/6.
