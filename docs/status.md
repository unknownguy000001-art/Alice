# Status (2026-12-22)

The handoff file. At the end of every round: replace what is finished here (each finished round becomes one line in
`docs/changelog.md`) and keep this file under ~80 lines.

## Now

- `main` has Phases 0–3. Phase 4 (Mind) is paused: planned (`docs/phase4-plan.md`), nothing built; next there: round 4.1.
- **Polish phase, branch `polish-feel` (not pushed, not merged), round 1: movement**, in steps; stop after each for the user's look.
  1. Walking: done, approved by the user (2026-12-22).
  1.5 **Hair and clothes with weight: not approved yet.** Built in: long skirts and hair don't whip, Raiden's braid stays behind her, her
     body follows the cursor calmly, eyes first (`docs/animations.md`). Their bug, a skirt stuck to one side after a model switch, is
     fixed. **Waiting for the user's next test: switching models while she idles, walks and is dragged.** Once
     approved: remove the "today" and "before" ways (`setToday`, `updateToday`, `setBefore`, `guarded`) and their use in the benches and
     tests, and put the model check's details above the cards.
  2. Standing: pick 6-8 calm idles that match in style, Mate Engine's idle 3 (`PET_IDLE/PET_IDLE_3.vrma`) among them; **show the list
     before changing `animations.json`**; hold each 20-40 s, the others are rare extras. Planted feet with leg IK (`ik.js`) while idles
     blend, released smoothly.
  3. Eyes: fast small jumps, tiny darts while she looks at something, sometimes a blink on big gaze changes, lids closing faster than
     they open. (Already there: her eyes lead when she is about to walk, `leads` in `motion.js`.)
  Clips first, code second. Don't break dragging, climbing, sitting, hand holding. Don't push or merge.
- The takes and films (`assets/animations/generated/`, git-ignored) exist only on this PC; how they are made: `tools/motiongen/README.md`.

Found in step 1:
- Idle 3 stands ~2 cm deeper than her walk, so she dips when she stops; and coming from another idle her feet slide into the turn's
  first pose (both: step 2, feet).
- About one walk in four uses another walk clip by chance (Casual, Upright, Jog, by their weights): they join the start clip less well.
- Old, not from this step: a pop of ~12 px while she gets up from the floor, ~43 px once after a flight.
- `white-hair-top-hat-girl` has no springs and no hair bones: her hair stays stiff.
- Left over in the hands (`armtest.py`): 5 cm and more into wide dresses for a moment while a walk and a reach begin together.
- Raiden, older than the last fix: seated, the top of her skirt is ~7 px deep in the seat (`springtest.py --moves` fails on it); in the
  curled floating pose (`PET_INTRO_LOOP`) her skirt hangs straight down and leaves her hips bare (short skirts too).
- Green hair's big tail floats up over her back while she is held (from step 1.5; tails have their own weight).
- Not run since step 1, because they are visible or use the mouse: acttest, hosttest, sensetest (live part), blendtest, handtest,
  climbtest, sittest, edgetest, movetest.

## Last test results

- 2026-12-22 (long cloth, calm turn), 7 models: armtest 49/49, springtest 65/65, springtest --hang 18/18, walktest 29/29, sensetest
  --rules 94/94, paneltest --static 7/7; springtest --moves 25/27
  (Raiden's skirt in the seat, twice; see above). The version before this fix, same tests: armtest 26/49.
- 2026-12-22 (model switch), 7 models: switchtest 140/140 (the code before it: 4/8 on Raiden and aldina), with the user's own settings 4/4;
  after the fix springtest 65/65, --hang 18/18, walktest 29/29.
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
- `settings-upgraded` never shows in her log (logged before the re-exec).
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
