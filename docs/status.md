# Status (2026-12-22)

The handoff file. At the end of every round: replace what is finished here (each finished round becomes one line in
`docs/changelog.md`) and keep this file under ~80 lines.

## Now

- `main` has Phases 0–3.
- **Phase 4 (Mind), branch `mind-4.1`** (not merged, not pushed): the first complete Alice, simple versions (`docs/mind.md`): she talks in her
  character, reacts at once, has a life of her own, a memory, a mood, speaks first, and changes her personality by command.
  **Next: the user tries it** (`tools/mindalice restart`) and chooses the voice, A, B or C (blind test of three models); then set `MODEL` in `providers.py`.
  Owed before the merge: acttest, hosttest, sensetest, paneltest with the mouse. Not looked at on the real desktop: the Memory page, the new
  rows on the Behaviour tab. Known: jumps to windows near the top of the screen miss, because her hair hits the edge (`physics.js`,
  headroom); `brain.js` avoids them. Getting up to wave from a half-finished sit she floats some pixels for ~3 s. Her mood shows only a little in her face on some models.
- **Polish phase, branch `polish-feel`** (not merged). Stop after each step for the user's look. Clips first, code second. Don't break
  dragging, climbing, sitting, hand holding.
  - Done and approved (2026-12-22): walking (step 1); hair and clothes with weight (step 1.5, `docs/animations.md`).
  - **Next: "Solid body"**: her arms, hands, hair and clothes never visibly pass through her or each other, in all animations.
    1. Quick fixes: she follows the cursor more (eyes at once, head clearly, body after ~0.4 s; a "Follows your mouse" slider in Touch);
       the hand on the cursor's side of her body; she reaches only when you come slowly and stay; torn clothes (first find out why).
    2. Body shapes from her skin for every model; arms pushed out of her every frame; skirt strands linked into a ring; hair rests on her;
       hands and legs right when she sits; the cursor can catch a hem or sleeve; quality levels.
    3. Every clip on every model checked offline, small corrections per model, hopeless clips off.
  - Then the rest of step B (reactions: touch levels, throwing, Amitaro's voice), then step C (clip library instead of the Moves tab).
  - Not in that order yet: 6-8 calm idles in one style, held 20-40 s (**show the list before changing `animations.json`**; Mate Engine's
    `PET_IDLE_3.vrma` among them), planted feet while idles blend; the model check's details above the cards.
- The takes and films (`assets/animations/generated/`, git-ignored) exist only on this PC; how they are made: `tools/motiongen/README.md`.

Known from the polish phase:
- Idle 3 stands ~2 cm deeper than her walk, so she dips when she stops; from another idle her feet slide into the turn's first pose.
- About one walk in four uses another walk clip by chance (Casual, Upright, Jog): they join the start clip less well.
- Old: a pop of ~12 px while she gets up from the floor, ~43 px once after a flight.
- Hands (`armtest.py`): 5 cm and more into wide dresses for a moment while a walk and a reach begin together.
- Aldina floating curled up: her skirt is cut open at the back, a strip stays bare. `white-hair-top-hat-girl` has no springs: all stiff.
- Raiden seated: the top of her skirt is ~7 px deep in the seat (`springtest.py --moves` fails on it).
- Green hair's big tail floats up over her back while she is held.
- Not run since step 1 (visible, or they use the mouse): acttest, hosttest, sensetest (live part), blendtest, handtest, climbtest,
  sittest, edgetest, movetest.

## Last test results

- 2026-12-22 (round 4.1f): mindtest --live 171/171 with the example personality, paneltest --static 7/7; acttest, hosttest, sensetest not run.
- 2026-12-22 (end of step 1.5), 7 models: springtest 65/65, --hang 18/18, --float 5/5 (new), --moves 25/27 (Raiden's seat, see above),
  switchtest --quick 28/28, walktest 29/29. Before the float fix: armtest 49/49, full switchtest 140/140, sensetest --rules 94/94, paneltest --static 7/7.
- 2026-12-21 (after the sound fix): sensetest 162/162, hosttest 31/31, acttest 20/20, soundcheck 140/140, privacy marker 0 hits.
- 2026-12-20 (end of Phase 2), all passed: clicktest, paneltest, handtest, worldtest, bartest, lifetest, movetest, blendtest, edgetest,
  climbtest, sittest, cliptest (103 clips), stucktest, staytest.

## Owed from Phase 3

- Not run since round 3.4: `paneltest.py` (real mouse and keys), `staytest.py`, `perftest.py` with every sense on and off.
- The user's hand tests of rounds 3.4–3.8 and Round B (Round A is tested). Includes real songs and podcasts for her ear:
  its thresholds (`BEAT_MIN`, `CALM_MAX_GAPS`, `SPEECH_MIN`, `HOLD_S` in `listen.py`) were tuned on made-up sounds only.
- **Noctalia mic light:** does Noctalia show its microphone light or pop-up while her ear listens to a music app's
  stream? If so, its `shell.privacy.mic_filter_regex` (e.g. `Alice`) could hide her: the user's decision, nothing changed yet.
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
- `settings-upgraded` never shows in her log (logged before the re-exec). Hand edits of `sound_choices.toml` load on the next pack
  change or restart. A library file's first preview may say "no file ready yet" while ffmpeg converts it.

## Mate Engine parity: what is still missing

- Face-layer clips (`FACE_*`): the converter drops blendshape tracks; her faces are driven by code (partial).
- Foot IK (no visible problem so far); blendshape sliders per model (blush, smile, closed eyes).
- "Sit in the air while held" (bubble sit); peeking from window sides (today only from the floor and screen sides).
- More than one monitor; several instances at once and UI languages (Phase 7); voice packs (Phase 5).
- Lower CPU while dragged or with the cursor near her.
- Skipped on purpose: food, DLC accessories, Unity mods and dance bundles, Discord/Steam features, bloom, ambient occlusion.
