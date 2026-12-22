# Status (2026-12-22)

The handoff file. At the end of every round: replace what is finished here (each finished round becomes one line in
`docs/changelog.md`) and keep this file under ~80 lines.

## Now

- `main` has Phases 0–3. Phase 4 (Mind) is paused: planned (`docs/phase4-plan.md`), nothing built; next there: round 4.1.
- **Polish phase, branch `polish-feel` (not pushed, not merged), round 1: movement.** Part A is done; Part B is not started.
  **Next: the user picks one take each of start, stop, turn left, turn right. Ask first; do not start Part B without it.**

## Round 1 handoff: the motion tool and the takes

- **Tool:** `tools/motiongen` (Kimodo, q4, ~2 GB of the RTX 3050; installed on this PC only). `./alice stop` first. `run start` (or
  `stop`, `turn_left`, `turn_right`) makes 24 candidates and keeps the best 3, ~1 min per kind; then `preview.py start` films them.
  It overwrites the takes of that kind. Rest: its README.
- **Takes:** `assets/animations/generated/{start,stop,turn_left,turn_right}_{1,2,3}.vrma` (`test.vrma`: the first try). **Films:** `preview/*.mp4`
  in there, a row per take plus "today" (imitated, not recorded). All git-ignored: only on this PC. Scores: `work/report.json`.
- **They start from** Mate Engine's idle 3 (`PET_IDLE/PET_IDLE_3.vrma`, first frames) and her walk (`walk_cycle_sexy_02_light.vrma`,
  0.73 m/s on Aldina). So idle 3 belongs on the Part B idle list. Turns are 63° (1.1 rad, `yawFor`); left = her left = screen right.
- **Claude's suggestion, not the user's choice:** start 3, stop 1, turn left 3, turn right 3 (quick ones; calmer: turn takes 1).
- **For wiring them up** (where the walk loop joins each take, travel, turn): `tools/motiongen/README.md`, "The takes of 2026-12-22".

Measured on Aldina: planted feet slide 0.0 cm, limbs turn at most 12° a frame (her walk: 11°), ends match her poses. Checked by
Claude on still frames only: nobody has judged them in motion or on the other models yet.

Problems found:
- Idle 3 stands ~2 cm deeper than her walk, so she dips when she stops (Part B, feet).
- Some takes hesitate before the first step: start 1 0.7 s, start 2 0.9 s, turn right 2 0.9 s. Trim them if she feels slow.
- The tool's own problems (no fingers, bf16 fails, `setup.sh` not yet run in one go): its README.

Part B, after the choice: the walk eased in and out with the clips, clip speed matched to her real speed, turning before she walks off;
6-8 calm idles held 20-40 s (show the list before changing `animations.json`); planted feet with leg IK (`ik.js`); quick eye jumps, lids
closing faster than they open; one mouse-free test for foot sliding and walk speed. Don't break dragging, climbing, sitting, hand holding.

## Last test results

- Fast suite, 2026-12-21 (after the sound fix): sensetest 162/162, hosttest 31/31, acttest 20/20, soundcheck 140/140,
  privacy marker 0 hits.
- Full suite, last run 2026-12-20 (end of Phase 2), all passed: clicktest 4/4, hosttest 18/18, paneltest 60/60,
  acttest 20/20, handtest 13/13, worldtest 8/8, bartest 17/17, lifetest 13/13, movetest 18/18, blendtest 7/7, edgetest
  63/63, climbtest 15/15 (side and front), sittest 6/6, cliptest all 103 clips, stucktest 114/114, staytest 14/14.

## Owed from Phase 3

- Tests not run since round 3.4: `paneltest.py` (real mouse and keys), `staytest.py`, and `perftest.py` with every
  sense on and off.
- The user's hand tests of rounds 3.4–3.8 and Round B (Round A is tested). Includes real songs and podcasts for her ear:
  its thresholds (`BEAT_MIN`, `CALM_MAX_GAPS`, `SPEECH_MIN`, `HOLD_S` in `listen.py`) were tuned on made-up sounds only.
- **Noctalia mic light:** does Noctalia show its microphone light or pop-up while her ear listens to a music app's
  stream? If it does, Noctalia's `shell.privacy.mic_filter_regex` (e.g. `Alice`) could hide her. The user's decision;
  nothing was changed in Noctalia.
- Not tried yet: `./setup.sh`, `./alice check` and hosttest on a fresh clone (best on the other SSD).

## Open items

- `pop1.ogg` stays unused until its licence is confirmed (`assets/sounds/CREDITS.md`).
- The private sound packs have no truly gentle chime (Kenney `confirmation_004` stands in): the user may download one.
- No About tab on the panel yet (the Amitaro credit is on the Sound tab and in `assets/sounds/CREDITS.md`).
- Clips to download: `docs/animations.md`, "Still missing".
- Reaction strengths (Focus / Cozy / Playful) are starting values, to be tuned.

## Known bugs and rough spots

- The main loop can still wait on Hyprland's socket (up to 1 s per question).
- The cursor moving near her costs ~91% of a core at 71 fps (`docs/performance.md`); lower `cursor_fps` if that matters.
- The RTX was awake during a whole CPU run (2026-12-20), already before she started: something else; not looked into.
- A model path typed into settings.toml by hand is not checked (the Models tab only greys out half-downloaded files).
- Riding an animated window move she arrives a little early (`j/clients` reports the target position).
- Her input box is a rectangle around her posed bones, not her silhouette. Only one monitor (the focused one at start).
- Lying on a window top: whether hair and dress go through the edge was not checked. Chibi: hair can clip into the head.
- About 1 s of her default pose before the intro clip starts. Big Screen: fixed framing, no dragging there.
- `settings-upgraded` is logged before the re-exec, so it never shows in her log.
- Hand edits of `sound_choices.toml` load on the next pack change or restart. A library file's first preview may say
  "no file ready yet" while ffmpeg converts it.

## Mate Engine parity: what is still missing

- Face-layer clips (`FACE_*`): the converter drops blendshape tracks; her faces are driven by code (partial).
- Foot IK (no visible problem so far); blendshape sliders per model (blush, smile, closed eyes).
- "Sit in the air while held" (Mate Engine's bubble sit); peeking from window sides (today only from the floor and
  screen sides).
- More than one monitor; several instances at once and UI languages (Phase 7); voice packs (Phase 5).
- Lower CPU while dragged or with the cursor near her.
- Skipped on purpose: the food system, DLC accessories, Unity mods and dance bundles, Discord/Steam features, bloom and
  ambient occlusion (iGPU cost).
