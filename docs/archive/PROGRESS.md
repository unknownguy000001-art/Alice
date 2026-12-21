# Progress

## Status

**Phase 0 (feasibility spike): done and accepted.** Stack (b): GTK4 + gtk4-layer-shell host (Python/PyGObject)
running a three.js + @pixiv/three-vrm page in WebKitGTK 6. Evidence: `docs/phase0-report.md`.

**Phase 1 (Body): done, tested by the user (2026-12-18), merged into `main`.** Details: `docs/phase1-perf.md`.

**Phase 2 (Movement): done, tested by the user (2026-12-20), merged into `main`.** Rounds 1–3 came in with `phase-2-movement`, rounds 4–6 (Mate
Engine parity, motion quality, the settings panel) with `phase-2b-mate-parity`. What was done last: "Where we are" in "User test round 6".

**Phase 3 (Awareness): merged into `main` 2026-12-21 (the user's decision).** Rounds 3.0-3.3 tested by the user; 3.4-3.8, Round A and Round B built,
Round A tested. **Still owed from Phase 3** (not run for 3.4-B): `paneltest.py`, `staytest.py`, `perftest.py` (the cost table with every sense on and off),
and the Noctalia mic-light question (does Noctalia show its microphone light while her ear listens to a music app's stream? see round 3.6).
Last step before the merge, the sound fix (2026-12-21): see "Sound fix" in "Road ahead".
**Next: Phase 4 (Mind), branch `phase-4-mind`: the plan is in "Phase 4, mind: the plan" at the end of this file; it waits for the user's answers.**
Rounds 3.4-3.7 are built in one run without stopping (the user's decision, 2026-12-20): see "Rule for rounds 3.4-3.7" in "Road ahead". The plan, round by round: "Road ahead" at the end of
this file. What was done: "Phase 3, round 3.0", "... 3.1", "... 3.2" and "... 3.3".

**Phase 2 in short.** The rounds are below ("User test round 4", "... 5", "... 6"); see also `docs/mate-engine-parity.md` (every Mate Engine feature: what it does, Alice's status,
when). Notes and measurements: `docs/phase2-notes.md`.
- Clips from Booth `.vrma` packs (VRoid Project, だらてん, CC0 sets) and Mixamo FBX for every state: idle (7
  variants, cycled), walk, jump (crouch/air/land), fall, land, held, fly (arms out) + float, climb, hang (facing
  the window) + pull-up, sit on edges and on the floor, floor sleep (curled up or lying down), poke (+ annoyed
  after repeated pokes), fidgets, emotes, greeting wave, seated gestures. Picks and licences:
  `assets/animations/CREDITS.md`. Tested on all four models (VRM 1.0 sample + three VRM 0.x).
- Life layer (`[life]` settings, `liveliness` 0–2): the idle never freezes (keeps playing at 6–20 fps,
  following how fast she moves; changes clip every 10–25 s with a 2.5 s blend); eyes, head and upper body follow the cursor (the host reads
  it from Hyprland `cursorpos`, 8 Hz); glances around and at you when the cursor is still; sway spring
  (2.6 Hz, damping 0.35: she leans against acceleration, arms lag, hair/skirt follow); face layer (a smile
  standing, relaxed sitting, effort climbing, ...); fidgets/emotes/seated gestures scaled by liveliness;
  a wave when you come back after 2 min, or after a nap. `liveliness = 0` is the old still mode.
- Jump between windows, climb window sides, hang from edges (pull up or drop), fly, sit on window edges with
  legs over the front, sleep (eyes closed, head drooping, "z z Z"), body brain (energy/boredom/attention).
- Hides while a fullscreen *video or game* runs (0 frames); a fullscreen browser that plays nothing does not
  hide her. Rules and app lists in settings `[hide]`; hotkey SUPER+ALT+A (runtime Hyprland bind) hides/shows.
- New settings are added to an existing user settings file automatically (values kept, backup kept).
- Tray → Do submenu to make her do any activity now.
- Idle cost: alive idle (liveliness 1) ~17–18% of a core + ~7% in Hyprland (6–20 fps, following her motion);
  still mode (liveliness 0) 3.4–5.7%; asleep 2–2.5%. Details: `docs/phase2-notes.md`.
- Fixed on the way: VRM 0.x models faced away once the body turned (Phase 1 bug); Phase 1 counted
  *maximized* windows as fullscreen; **the app froze after ~80 s** (round 2: the hotkey's SIGUSR1 handler
  stole the signal WebKit's JS garbage collector uses; now a D-Bus interface, see Known issues 13).

---

## Start here (new session)

1. Read `CLAUDE.md`, then this file: "Status" above, the newest "Phase 3, round 3.x" section (what was done last), and "Road ahead" at the end (the Phase 3 plan, its rules, and the
   rule for rounds 3.4-3.7). `docs/phase1-perf.md` and `docs/phase0-report.md` only if needed.
2. `./setup.sh` (npm deps for `app/web`, sample VRM; prints any missing pacman packages).
3. Check the machine still works before changing anything (some move the real cursor: warn the user first; in rounds 3.4-3.7 only the fast, mouse-free ones, see the rule for them):
   ```
   python3 spike/clicktest.py alice     # 4x PASS
   python3 tools/worldtest.py           # platforms, riding, falling, throws
   python3 tools/hosttest.py            # tray, windows, special workspace, settings watcher, main loop never stalls, her page crashes
   python3 tools/memtest.py --resize    # memory while her size changes (no mouse)
   python3 tools/sensetest.py           # what she notices, her reactions, and that nothing private is written down (no mouse)
   python3 tools/paneltest.py           # the settings panel with a real mouse and keyboard (--shots: pictures of every tab)
   python3 tools/movetest.py            # Phase 2: every activity, screenshots in spike/results/movetest/
   python3 tools/lifetest.py --films    # life layer: idle cycling, cursor look-at, sway, face, emotes, sleep
   python3 tools/cliptest.py            # the clip menus: every Quaternius choice plays (round 6)
   python3 tools/staytest.py            # asleep 4 min + sitting 4 min, still responding (the freeze test)
   python3 tools/perftest.py            # CPU/GPU per state (~12 min)
   ```
4. Run her: `./alice` (`./alice stop`, `./alice restart`, `./alice check` = does everything work, `./alice log`).

## How the app is put together

| Path | What |
|---|---|
| `alice` | launcher: `systemd-run --user --unit=alice … app/run.py` (env passed through); never run her as a terminal child |
| `app/run.py` | re-execs with `LD_PRELOAD=libgtk4-layer-shell.so` and (if `render.gpu = "igpu"`) NVIDIA hidden from EGL/GLX/Vulkan |
| `app/alice/host.py` | layer surface (OVERLAY, all edges, exclusive -1, namespace `alice`; keyboard NONE, ON_DEMAND only while the settings panel is open), WebView, page bridge, input region (her box + the panel), world refresh + poll policy, screencast detection, settings watcher, tray actions, JSON log |
| `app/alice/hypr.py` | Hyprland sockets: `request('j/clients')`, event stream on the GLib loop (reconnects) |
| `app/alice/world.py` | platforms from clients + monitor (stacking order: tiled < floating < fullscreen, then focus history) |
| `app/alice/noctalia.py` | questions to Noctalia's socket, never waiting for the answer |
| `app/alice/memory.py` | how much memory she uses (PSS, GPU buffers, systemd's total and peak); used by her log (a `memory` line a minute), `./alice check` and `memtest.py` |
| `app/alice/senses.py` | **what she notices** (Phase 3): every sense reports here; `now()`, the last 200 events, private apps; in memory only. `Private` and `Secrets` keep titles out of the log |
| `app/alice/media.py` | the media players (MPRIS, all asynchronous, kept up to date by their signals: reading them never waits) and notifications (a D-Bus connection of its own that becomes a monitor; only app and urgency) |
| `app/alice/sound.py`, `app/defaults/sounds.json` | her own sound: the host side (may she now, which file, pitch, volume) and the player, run as its own process (mixes, feeds `paplay`: the stream "Alice" in the mixer); which file for what |
| `app/alice/listen.py` | her ear (round 3.6): its own process on one music app's stream (`parec --monitor-stream`); loudness, bass, beat and tempo, speech or music; says beat / calm / none twice a second |
| `app/alice/timers.py` | alarms, timers, focus sessions (round 3.7): what is set, the wall clock, ringing and dismissing, missed ones, `alarms.toml` |
| `tools/synth.py` | made-up sounds for testing her ear: a beat, calm chords, a speech-like voice, a soft beat (nothing real) |
| `tools/import_sounds.py` | copies her sounds in from the downloaded packs (only confirmed licences) into `assets/sounds/` (git-ignored) + `CREDITS.md` |
| `tools/fakeplayer.py` | a media player for the tests: says on D-Bus that it plays a song (no sound, no window) |
| `app/alice/laptop.py` | charger, battery, CPU temperature from `/sys`; the kernel's message when the charger goes in or out (`$ALICE_SYS`: a pretended laptop for tests) |
| `app/defaults/reactions.toml`, `app/alice/reactions.py` | **her reactions** to what she notices, plain text; yours in `~/.config/alice/reactions.toml` over it (checked, read again when saved) |
| `app/web/js/react.js` | what she shows of it: a face, a look, a clip, a line through `act.js`; the strength (Focus, Cozy, Playful) and the limits that keep it from being annoying |
| `app/check.py` | `./alice check` |
| `app/alice/settings.py` | defaults + user TOML merge with type checks; `set_values` (checked, all or nothing, comments kept); paths (`~/.config/alice`, `~/.local/state/alice`) |
| `app/alice/panel.py` | **what is on the settings panel**: tabs, groups, the control for each option, ranges, presets. An option of `settings.toml` that is not described here still shows up by itself |
| `app/web/js/panel.js`, `app/web/panel.css` | the panel in her page: place beside her, controls, live preview, undo, search, model cards; own drawing and colours (`[panel]` theme, hue, saturation) |
| `app/alice/models.py` | `python3 -m alice.models`: title, author, licence, triangles and picture of every model, read in another process; pictures in `~/.cache/alice/thumbs/` |
| `app/alice/tray.py` | SNI + dbusmenu on Gio D-Bus; icon drawn with cairo |
| `app/web/js/main.js` | renderer, canvas placement (follows her posed body), input (drag/throw/poke/hover), host messages, frame loop + frame policy, seat drop, sleep bubble, input box, stats |
| `app/web/js/scheduler.js` | rAF (capped to a divisor of the rAF rate) / timer / none |
| `app/web/js/physics.js` | `Body`: ground/air/held/hang/climb/fly, platforms, riding (eased visual lag), aimed jumps (`planJump`), landing, bounces, walls, bar ceiling |
| `app/web/js/clips.js` | Mixamo FBX and `.vrma` → VRM retarget (parse once, retarget per model; ranges, in-place) |
| `app/web/js/motion.js` | `Animator`: one AnimationMixer, loops + one-shots, normalized cross-fades, idle variant cycling, rest (clip stops on a frame, liveliness 0 / asleep), additive look-at/sway/breathing/swing/sleepy head, eyes (lookAt), blink, face layer + moods, body yaw, per-model measurements (incl. floor gap of lying clips) |
| `app/web/js/procedural.js` | code-made poses baked into clips (fallbacks; climb, crouch, jump) |
| `app/web/js/brain.js` | `Brain`: drives, activity choice, activities as generators (stroll, gesture, sit, sleep, jump, climb, hang, fly, visit) |
| `app/defaults/animations.json` | which clip file(s) play for each state |
| `app/web/js/ledge.js`, `ik.js`, `legs.js` | hands on edges and pull-ups; two-bone IK and finger poses; seated legs |
| `app/web/js/upper.js`, `handhold.js`, `blush.js` | upper-body overlay (arms, hands, spine over any clip); holding hands; pink cheeks |
| `app/web/js/avatar.js` | VRM load (0.x and 1.0) inside a `root` group (the app turns `root`, never `vrm.scene`), height, dispose |
| `app/web/build-html.mjs` | writes `index.html` and `sheet.html` (import map + CSP hash; no inline CSS/JS) |
| `app/web/js/act.js` | the one command interface: `do(action, options)`, `go_to(surface)`, `set_mood(name)`; list: `docs/actions.md` |
| `app/web/js/drape.js` | hair and skirt lie on the edge she is on: one extra spring-bone collider, shaped like a ledge |
| `docs/future-ideas.md` | ideas for Phases 3-7; Phase 3 is being built from it |
| `tools/worldtest.py` | automated world test (see above) |
| `tools/bartest.py`, `tools/blendtest.py`, `tools/acttest.py` | the bar shown/hidden (fingers measured in real pixels); interruptions, dead blending against cross-fades; the command interface |
| `tools/movetest.py`, `tools/perftest.py`, `tools/clipsheet.py` | Phase 2 tests (see `docs/phase2-notes.md`) |
| `tools/lifetest.py`, `tools/staytest.py` | life layer test; long-stay (freeze) test |
| `tools/sensetest.py` | the senses: rules (`--rules`, 2 s, without her), reactions, and live with a pretended battery; searches every file she writes for private texts |
| `tools/memtest.py` | memory: idle and model switching, or `--resize` (wheel and Size slider); does not use the mouse |
| `tools/paneltest.py` | the settings panel; its keys come from `VirtualKeyboard` in `spike/tools/vpointer.py` and are only sent after checking who has the keyboard |

Messages: page → host `ready`, `rect` (input box, logical px), `evt` {webgl, model, mousedown, dragstart, dragend,
release, land {platform}, fall, bounce, poke, command, mousemove if `debug.log_mouse`}, `stats` (once a second while
frames are drawn: fps, modes, rafHz, p50/p99, late, timerLate, jsMsP50), `error`. Host → page (`aliceReceive`):
`world` {w, h, top, platforms[{id, x1, x2, y, wx1, wx2, wy2, floating, active, cls}], fullscreen}, `settings`,
`command` {pause|resume|hidden|shown|reset|panel-close|do (what)}, `screencast` {active}, `cursor` {x, y} (monitor-local, only
when it moved). The settings panel: page → host `panel` {open}, `panelrect` (its input box), `set` {section, key, value, show},
`set-many` {changes}, `panel-do` {name, what}, `portrait` {path, data}; host → page `panel` {panel, state, root, tab},
`panel-state`, `models`, `suggest`, `note` {text, keys} (a refused value). What she notices: host → page `sense` {event (no title), quiet}, `reactions` {list} (checked, at start and when your file is saved), and `aware` {now, events, on}
(with titles; only while the live list is on the screen: `panel-do` aware on/off). Control: D-Bus `dev.alice.<unit>` `/dev/alice/Control` `dev.alice.Control.Toggle()` / `Do(s)` / `Status()` (JSON). Page → host evt also: clips
{loaded, missing, metrics}, brain {start|done|abort}, jump, takeoff, arrived.
Log: `~/.local/state/alice/alice.jsonl` (previous run kept as `.1`), or `$ALICE_LOG`. Test overrides:
`ALICE_SETTINGS`, `ALICE_SECONDS`, `ALICE_UNIT` (launcher).

## Known issues / notes

1. **She sleeps at night** (`night_start` 23 → `night_end` 7, settings `[behavior]`): after 23:00 she mostly
   naps; a poke wakes her, then she soon dozes off again. Set both to 0 to turn night off.
2. Settings files created in Phase 1 have `walk_speed = 55`: that is now px/s for a clip-driven walk, so she
   walks slowly (playback clamped to 0.6x). Set `walk_speed = 0` (the clip's own speed for her size).
3. Clips are downloaded by each person (not redistributable): see `assets/animations/CREDITS.md`.
4. The hang drop is an eased position change plus a cross-fade (no clip; Mixamo braced_hang_drop is there, unused).
5. Riding an *animated* window move: `j/clients` reports the target position at once, so she arrives a bit
   before the window. The world test's "ride latency" reads ~0.55 s (Phase 1: 0.35) because the new landing
   clip keeps her moving when the test takes its start time; the ride itself eases in ~0.25 s as before.
6. Platforms are approximate where Hyprland's stacking is unknown (floating windows ordered by focus history).
7. Her input box is a rectangle around her posed bones (+ padding), not her exact silhouette.
8. Only one monitor (the focused one at start) is handled.
9. Cursor following polls Hyprland (`cursorpos`, 8 Hz) because the page only sees the pointer over her body.
   (Her hair lies on the floor and on window tops since round 6: `drape.js`.)
10. WebKit frame pacing p99 at 72 fps is ~25 ms; timers fire ~10–20 ms late (compensated).
11. Autostart is off until the user ticks it (Tray → Start with the desktop, or Settings → System).
12. The RTX was seen awake twice during one perf run; not reproduced, probably not her (see phase2 notes).
13. **Never catch SIGUSR1 (or SIGUSR2) in the host**: WebKit's JavaScriptCore suspends threads with it for
    garbage collection; a GLib handler for it froze the app at the first GC (~80 s). Debug hangs with
    `ALICE_PTRACE=1` (lets gdb attach; ptrace_scope is 1) and `gdb -p PID -batch -ex "thread apply all bt"`.
14. **Privacy, for every new piece of code (Phase 3):** a window title, a song title or a notification text never goes into her log, a file, a
    notification of hers, or a message the page logs. Wrap it in `senses.Private` (it prints as "(private)"), keep it in memory only, and add every such
    text to `log.secrets` so that error lines and tracebacks are cleaned too. A private app's name counts as well (`senses.public()`). `sensetest.py` searches
    every file she writes for a marker title; a new sense extends that marker test.

## User test round 1 (2026-12-19) and what followed

Feedback: sleep head spun (fixed: additive rotations compounded while the clip was stopped); animations not
alive enough (Mate Engine feels better); fullscreen hid nothing / must not hide for an always-fullscreen
browser (fixed, see `[hide]`); old settings file lacked new keys (fixed: auto-upgrade).
## User test round 2 (2026-12-19) and what followed

User confirmed: sleep head spin fixed, SUPER+ALT+A works. Done the same night (commits 06ff7d6, a95038b,
28b5833 on `phase-2-movement`, pushed; merged into `main` since):

**1. Freeze fix.** She froze (no clicks, drag, tray; `systemctl stop` needed SIGKILL) after sleeping or lying a
while. Cause: the round-2 hotkey used a GLib SIGUSR1 handler; WebKit's JavaScriptCore uses SIGUSR1 to suspend
threads for garbage collection, so the first GC (~80–90 s in) deadlocked the main thread (gdb: main thread in
`JSC::Heap::acquireAccessSlow`, collector thread blocked). Fix: hotkey and `./alice toggle` call D-Bus
`dev.alice.<unit>` `/dev/alice/Control` (`Toggle`, `Do(s)`); no signal handlers besides INT/TERM.
Test: `tools/staytest.py` (asleep N min + sitting N min, host and page probed every 5 s, then poke, drag,
tray, hide/show, stop). Passed with 4 and 3 minutes.

**2. Downloads.** From `~/Downloads` (untouched; unpacked in a temp folder) into `assets/animations/`
(192 files, git-ignored): `mixamo/`, `mixamo/gestures/`, `vroid/`, `booth/`, `booth/daraten/`,
`cc0/{fm,sachi,josie,ai77}`. Unusable: `booth/daraten/blow_kiss.vrma` (VRMA loader: "Invalid path
translation"), `mixamo/gestures/relieved_sigh.fbx` (FBXLoader: "Unknown property type"); X Bot and Unity-only
files skipped. Sources and terms per pack: `assets/animations/CREDITS.md`.

**3. `.vrma` loading** (`@pixiv/three-vrm-animation` 3.6.1 in `clips.js`), then every candidate rendered on
the models (`tools/clipsheet.py`) and picked per job (`app/defaults/animations.json`):

| Job | Picked |
|---|---|
| idle (cycles) | booth natural_standing_idle (main, weight 3), sachi idle05, idle04, 02idle, stand01, ai77 shy hands-behind-back, mixamo weight_shift |
| walk | daraten walk_loop |
| gesture (fidgets) | mixamo look_around, look_over_shoulder, thinking, gestures/happy_hand_gesture; fm 005_smartphone; ai77 hand-on-cheek, look-around; sachi skirt01, zatu01 (stretch), hima01 (bored); vroid model pose |
| emote | vroid peace sign, spin; ai77 clap + hop, heart, fist pump, hands near cheeks; sachi happy01 |
| greet | ai77 big wave, two-hand wave; sachi rightwave1; mixamo waving |
| poke / poke_annoyed (3 pokes in 6 s) | mixamo surprised, reacting, ai77 cover mouth, shy head-scratch / mixamo annoyed_head_shake, shaking_head_no |
| sit (edge) / sit_gesture | mixamo sitting_idle, sitting_legs_crossed, daraten sit_idle, sachi sit01 / mixamo sitting_laughing, sitting_clap, sachi sitwave01 |
| sit_floor | daraten duck_sit_idle, ai77 floor sits (look away, smile ×2) |
| sleep_sit / sleep_lie (floor) | ai77 head on knees / mixamo laying_sleeping (turned side-on, lowered by a measured floor gap) |
| jump: crouch / air / land | daraten jump.vrma 0.2–0.62 s / 0.72–0.95 s ping-pong / from 1.0 s (+ mixamo falling_to_landing) |
| fly / float | sachi 3airplane01, 02 (arms out, when fast and sideways) / mixamo floating |
| climb | mixamo climbing_up_wall (in place) |
| hang / pull_up | mixamo braced_hang (from 0.56 s), hanging_idle, facing the window / braced_hang_to_crouch |
| fall, land_hard, held, sit down/up | mixamo (unchanged from round 1) |

Rejected after rendering: freehang_climb, climbing_ladder, vroid greeting, fm hello and gatan, mixamo
sitting_idle_floor, sachi idle03, Mixamo Flying, Jump, Jumping Up, Walking, Happy Walk, Bored.

**4. Life layer** (`[life]`: `liveliness` 0–2, `life_fps` 20, `life_fps_min` 6, `smooth_px` 3,
`look_at_cursor`, `cursor_hz` 8, `glances`; `[behavior] sleep_pose` any|lie|curl): idle cycling, cursor
look-at (head 45° max, eyes the rest), glances, sway spring, face layer, fidgets/emotes/seated gestures,
greetings, annoyed pokes. Tray → Do gained "Wave" and "Do something cute". The user's
`~/.config/alice/settings.toml` got the new keys by the auto-upgrade.

**Automated results that night (all PASS):** `lifetest.py` on the sample, white and Raiden models (clips
load, idle keeps playing and cycles, look-at left/right/up measured from the head bone, sway, face, wave,
emote, floor sleep, poke wakes); `movetest.py` full run on green (all steps incl. fullscreen/video/hotkey);
`movetest.py --only climb,hang` on white (pull-up filmed); `staytest.py`; `spike/clicktest.py alice`;
`tools/worldtest.py`; `perftest.py` (numbers in `docs/phase2-notes.md`).

**Left for the user to test (round 3):**
1. Asleep / lying 10+ min, then click, drag, tray: she must respond (the freeze).
2. Cursor around her: eyes and head follow, within natural limits; she glances around when it is still.
3. A minute of idle: never frozen, idle clips change smoothly; does 6–20 fps look smooth enough?
4. Drag + release, walk start/stop: lean and settle (sway).
5. Poke once; three times quickly (annoyed); poke while sitting on a window edge (seated gesture).
6. Tray → Do: Wave, Do something cute, Sleep (curled or lying; `sleep_pose` forces one), Hang (pull-up or
   drop, facing the window), Fly, Jump.
7. liveliness 0 / 1 / 2: is 1 worth ~17–18% of a core + ~7% Hyprland? (0 = 3.4–5.7%.)
8. Then decide: merge `phase-2-movement` into `main`.

Known limits: her hair can dip below the floor while lying (no floor collider for spring bones); the
`settings-upgraded` event is logged by run.py's first load before the re-exec, so it never shows in the log.

## User test round 3 (2026-12-19) and what followed

Feedback: sleep works; cursor following stutters sometimes; movement better but not as smooth as Mate
Engine, hard fall lags; BUG poke → nod then wave or a landing; fly not good, sleep could be better, wave
works; **BIG: she never uses windows, and falls off when put on one** (maximized/tiled windows start right
under the bar, so `min_headroom` never let them count). Priority: alive above everything, smoothness beats CPU;
automatic mode (full on mains, cheaper on battery); more frames while the cursor moves near her.
**Correction:** Mate Engine's animations may be used for personal, non-commercial use with credit to Shiny
(its LICENSE.md, read and confirmed); its code must not be copied.

Done (branch `phase-2-movement`, pushed; merged into `main` since):
1. **Poke / hard fall** (a020f3a): a poke no longer hops (the hop's landing played `land`); head pokes get a
   head-pat reaction; only thrown landings bounce; land_hard starts at the impact; the canvas follows her
   every frame in fast moves (no picture/position desync).
2. **Mate Engine clips** (3c8cf81): `tools/mate_engine/convert.mjs` (our own code; muscle → bone maths from
   ShaderMotion's MIT tables) converts the Unity humanoid `.anim` clips of a local clone
   (`~/Projects/mate-engine`, sparse checkout of the animation folder) to `.vrma` in
   `assets/animations/mate-engine/` (**git-ignored, never committed**). 119 clips; `--check` T-pose test
   (1.84° worst). `setup.sh` rebuilds them when the clone exists. Credit to Shiny in CREDITS.md and in the
   tray's "About and credits".
3. **Windows redesign** (c7899ba): every visible window top is a platform; the room above it (to the screen
   top: `bar_overlap = true`, she may overlap the bar) decides what she does there: stand, sit with legs
   over the front, lie on it, or hang from it. Let go of her near a top edge and she catches it; climbing to
   a top with no room leaves her hanging (then pull up / sit / lie / let go). New activities: **lean** on a
   window or screen side (body tilt), **peek** from behind an edge (the part behind it is clipped, input
   too), **dangle** (sit on the screen bottom, legs off the screen), **lie** on a window top, **dance**,
   **hover** reaction (cursor resting on her). Tray → Do has them all. `tools/edgetest.py` tests them.
4. **Clip map** (`app/defaults/animations.json`): Mate Engine variants are `prefer`red (others dropped
   when they load) and `optional` (a checkout without them still works); `place: floor|seat` puts each
   sit/lie clip on the ground or seat for the model. Idle: 25 ME idles; sit, floor sit, lie, sleep_lie,
   held (PET_DRAGGING), headpat (PET_LAUGHING), float (PET_INTRO_LOOP), fly_land (PET_INTRO_END), peeks
   (PET_HIDE_SHOW_LOOP_*), lean, dance (PET_DANCING*), extra poke/emote/gesture variants.
5. **Look-at** wins over idles that look around by themselves (the clip's head motion gives way by half).
6. **Power and smoothness** (`[life]`): `power_mode = "auto"` (full on mains/USB-C power, cheaper on
   battery; or "full" / "saver"). Full: idle 15–45 fps (`plugged_life_fps`, `plugged_life_fps_min`,
   `plugged_smooth_px` 1.5). Battery: liveliness × 0.7, cursor frames × 0.5. While the cursor moves (or is
   near her) the host reads it at `cursor_hz_active` (60) instead of 8 Hz and she renders at `cursor_fps`
   (60; measured 73 fps full, 36 on battery). The host re-checks power every 15 s.
7. **Fly**: while floating her springs get gravity and drag, so a long dress hangs instead of flipping up.

Automated (all PASS, Raiden model, on battery unless noted): `lifetest.py` full (+ new `follow` step;
`--power full` 73 fps), `edgetest.py` full, `movetest.py` full, `worldtest.py` (throw-up check now the
screen top).

**Left for the user to test (round 4):**
1. Maximized windows: Tray → Do → Lean / Peek / Sit on the screen bottom / Lie on a window; drag her up and
   let go with her hands near a window's top edge (she catches it, hangs, then climbs up or lets go).
2. Plugged in vs battery: cursor following smoothness; idle smoothness.
3. Poke the body and the head; hard fall (drag high, let go).
4. Fly (Tray → Do → Fly): fast flight, then the float and landing.
5. With and without `assets/animations/mate-engine/` (rename the folder): she still works.

Known limits: lying/sleeping clips can put her hair or dress through the edge (no floor collider); peeking
only from the floor (screen sides, window sides with a window behind them); window sides for leaning come
from window rectangles (gaps between tiled windows count as an edge each).

## User test round 4 (2026-12-19) and what followed

Feedback (screenshots in the user's folder): hands above the edge while hanging; bouncing while hanging and
stuck hanging top right over the bar; climbing partly off screen; awkward flying; dragged she looked bent over.
New goal: Mate Engine parity (study it completely, write the parity doc, build every "now" item), Mate Engine's
avatars as local-only model choices, frame-rate targets dividing 144, CPU numbers.
Licence rules: Mate Engine's code may be read to understand features and timings, never copied or translated;
its assets stay on the user's PC (converted by setup.sh, git-ignored, credited to Shiny).

Done (branch `phase-2b-mate-parity`, pushed; merged into `main` since):
1. **Hanging** (bb2d06c): the hand bones are measured every frame and she is placed so her knuckles sit on
   the edge (0 px gap on all four models, `edgetest.py --all-models`); a calm hang (small slow sway, legs
   dangling); every hang ends after 3–6 s: pull up (stand or sit), climb down a side, or drop.
2. **Climbing**: the bone reaching furthest toward the wall is kept at the edge (no more off screen); a climb
   always ends (onto the top, hang then pull up, climb back down, or let go); screen sides lead up to the bar.
   A watchdog restarts an ending for any hang/climb/flight left without a task. `tools/stucktest.py` runs 16
   activities from 7 kinds of place and fails if she gets stuck (112/112 pass).
3. **Whole desktop**: monitors, clients, workspaces, layers every refresh; the bar's exact rectangle from its
   layer (`noctalia-bar-default`, its visible edge at 26 px) is a ledge she can hang from; tiled neighbours
   with a small gap count as one surface; she rides moved/resized windows and falls if the edge leaves.
   **Noctalia exposes no widget positions** (v5.8 is a native binary; `noctalia msg status` has no geometry).
4. **Dragging** like Mate Engine: the grabbed bone stays exactly under the cursor every frame (no spring on
   her position); only a critically damped body swing from the cursor's speed; Mate Engine's drag clip with
   0.25 s blends; hair/skirt follow; full frame rate; throws use a least-squares fit of the last 80 ms.
   (Mate Engine's PET_DRAGGING really is bent ~64° forward: that's its pose, converted faithfully.)
5. **Flying**: 8 fly clips to compare in Tray → Do → Fly ▸ (licences in `docs/animation-sources.md`); a
   Bézier path with take-off and arrival from above, trapezoid speed, a lean along the path, one clip per
   phase (no pose flipping), retargeting if the destination window closes.
6. **Mate Engine parity, built** (see the doc for timings): clip speeds and idle switch 10 s / 1 s blend;
   head/spine/eye look blends; Tray → Model (all `models/**.vrm`, by title) + Mate Engine's three avatars
   copied locally by `tools/mate_engine/avatars.py`; `random_model`; window sitting and edge hiding while
   dragging; head pat by rubbing; shy reaction on her middle; hand holding (arm IK); scroll-to-resize;
   intro clip; speech bubbles (own lines, English/Japanese, `app/defaults/messages.json`) with a moving
   mouth; chibi mode; sparkles; right-click menu on her (the tray menu as a popover); sleep-after-idle timer;
   **dance to music** (`[dance]`: `pactl subscribe` + MPRIS, no audio read); **Big Screen** and the **screen
   saver** (Wayland ext-idle-notify, `app/alice/idle.py`); husbando style (`[avatar] style`); "Take a picture
   of her" (transparent PNG in ~/Pictures/Alice); a first-run hint bubble (`state.json` next to the settings).
   **Settings window** (a GTK window; replaced in round 6 by the panel in her overlay): one page per section, built from
   the settings file and its comments, writes through `set_value`, applies at once. Lights and day/night
   (`[look]`). Tray → Start with the desktop (an XDG autostart entry that uwsm starts; off until ticked).
7. **Frame rates**: targets are now 144/72/48/36/24/18/16/12 and are ceilings: the scheduler draws every
   n-th display refresh, so real rates are always refresh/n (WebKit runs rAF at 72 Hz in the power-saver
   profile, so there 144 → 72 and 48 → 36).

**CPU (2026-12-19, `tools/perftest.py`, white-hair-top-hat-girl, power-saver profile, AC):** % of one core;
Hyprland is shown above its baseline without her (8.8% on mains, 7.4% in the battery run). Battery behaviour
measured as `power_mode = "saver"` (what she does on battery) while plugged in. The user's own Alice instance
was running during the test (it is in the baseline).

| State | Alice | Hyprland (+) | frames/s |
|---|---|---|---|
| idle, mains (idle up to 48 fps) | 32.9% | +4.2 | 29 |
| idle, battery | 18.4% | +1.8 | 11 |
| cursor moving near her, mains (`cursor_fps` 72) | 71.1% | +14.0 | 71 |
| cursor moving near her, battery (×0.5) | 46.2% | +14.5 | 35 |
| dragging (`fps_drag` 144 → 72 in power-saver) | 93.0% | +13.4 | 70 |
| asleep (mains / battery) | 2.7% / 2.2% | ~0 | 1 |

The cursor near her is the expensive case (every frame at 72): `cursor_fps = 36` would roughly halve it.
Re-measured idle after every round-4 feature was in: 33.4% mains / 19.0% battery mode (no change).

Fixed in the final test pass: throws had stopped working (the drag-snap change cleared the cursor samples
before the release speed was computed, so every throw was a drop; `worldtest.py` caught it); she no longer
picks a window to climb whose top has no room for her (e.g. a tiled window just under the bar: she climbed
up, found no room and climbed back down), and Tray → Do → Climb picks a window when there is one. The
world, movement and stay tests start with the intro off (it moves her for a few seconds).

Automated (all PASS, on the real desktop): `stucktest.py` 112/112 (full matrix) and 35/35 (after the parity
work), `edgetest.py` hands on all four models (0 px), `lifetest.py` full; feature smoke tests (intro, bubbles
in English and Japanese, hand holding, chibi, right-click menu and Do ▸ Wave from it, scroll resize, window
sit and edge hide while dragging, dance to music with a silent test stream, Big Screen, screen saver, picture,
settings window switch → file → live).

**Left for the user to test (round 5)** — restart her first (`./alice restart`): your settings file gets the
new sections ([look], [interact], [dance], [bigscreen]) automatically.
1. Intro at start; Tray → Do → Hang / Climb: hands on the edge, calm, and it always ends by itself.
2. Drag: the spot you hold stays under the cursor; throw. Hips onto a window top (hold ~0.5 s): she sits and
   stays when let go. A hand to a screen side: she hides and peeks, clings when let go, then climbs down.
3. Rub the cursor over her head (no click); rest it on her middle; bring it onto one of her hands; scroll.
4. Right-click her: Chibi mode, Big screen, Take a picture, Model ▸ (Mate Engine's Zome / Lazuli / Aldina).
5. Tray → Do → Fly ▸: compare the 8 fly clips (the choice is saved).
6. Play music (Spotify, a browser…): she dances and switches dances; pause: she stops. Bubbles while dancing,
   dragged or sitting.
7. Tray → Settings…: change something (e.g. Interactions → message language "ja") and see it apply.
8. Optional: `[bigscreen] screensaver = true`, `screensaver_minutes = 1`, leave the PC alone.

**Still rough / known limits (round 4):**
- The cursor moving near her costs ~71% of a core on mains (72 fps); lower `cursor_fps` if that matters.
- In the power-saver profile WebKit runs at 72 Hz, so `fps_drag = 144` renders 72.
- Dance to music reads no loudness: an allowed app with an open, unpaused, unmuted stream counts (browsers
  report pause through MPRIS, so a paused video doesn't).
- Chibi: hair colliders don't grow with the head, so hair can clip into it on some models.
- About 1 s of her default pose before the intro clip starts.
- The settings window is tiled like any window (a float rule would need your Hyprland config).
- Hand holding needs the cursor right on her hand (~0.1 m, about 15 px at the default size).
- Big Screen: framing is fixed (head to thighs); dragging is off there (a press is a poke).
- Noctalia exposes no widget positions; only the bar's rectangle is known.
- Later: foot IK, blendshape sliders, "sit in the air while held".

## User test round 5 (2026-12-19): big round, Part A (fixes) then Part B (motion quality)

The user's results for round 4: head rub, right-click menu, fly clips, dance, settings window work; hand holding
only works when she plays no clip and does too little; climbing down (reversed climb) looks wrong; sitting legs
open and close; with the bar shown she hangs where the bar is hidden; the settings window gets tiled.
Order of work: A1–A8 completely, then B1–B6. **Update this list after every item.**

- [x] **A1/A2 climbing** (ledge.js, new): pull-ups, climbing down and every hand-over are contact-anchored
  sequences. Side climb → braced at the corner → `pull_up` (Braced Hang To Crouch, root motion kept) →
  `crouch_up` (Falling To Landing from 0.45 s) → stand; front hang → braced pull-up on a window, free-hang climb
  where nothing is under the edge (`[avatar] pull_up`). A pull clip, once faded in, is placed by one fixed
  offset (its first knuckles on the edge; `v.gPath` records how the clip's knuckles move), its own ledge height
  is eased onto ours on the way up, from `tLand` her soles are put on the top; the feet stay put until the clips
  that carried her up have faded out. Climbing down: `slide` (Braced Hang slowed, braking), `drop` (push off from
  a corner / let go in front), `reverse` (old), `clip` (Mixamo "Climbing Down Wall", in use since round 6:
  `tools/import_clips.py`); the hands stay on the edge while the climbing clip fades in, then her drawn spot
  becomes her physics spot. Climb speed = the clip's own pace (`climb_speed = 0`), routes up a window side
  (side-on) or its front (back to you). Contact weights, the climb pin and her body turn now move on critically
  damped springs (an exponential start flicked her hips). Tray → Do → Climb ▸ (clip, route, onto-the-top
  style) and Climb down ▸ (way down), also in the settings window. Test: `python3 tools/climbtest.py`
  (`--route side|front`, `--pull free|braced`, `--methods slide,drop,reverse,clip`): checks each way and the
  worst one-frame "pop" of her hips (stats `hipJump`; `[debug] jumps = true` logs each one). 15/15 pass.
  No climb-down clip exists in Mate Engine, VRoid packs, free Booth VRMA or the CC0 sets (docs/animation-sources.md).
- [x] **A3 sitting legs** (legs.js, new): the legs opening and closing came from the sit clips themselves
  (Mate Engine's PET_SIT_* swing them). Seated on an edge her legs are now posed in the normalized rig, so
  for every model: knees together, feet a little apart, thighs forward, shins hanging, toes relaxed; small
  alternating kicks from the knee with pauses; every 9–21 s the ankles cross for 5–12 s. Aimed in her upright
  frame (not the clip's tilted pelvis); a clip that turns her far sideways keeps pelvis and legs within ±20°
  of facing you and the spine/chest carry the rest of the turn. Blends in/out on a spring with the sit layers
  (also while dragged over a window in the sit snap); `[avatar] sit_legs = false` gives the clips' legs back.
  Test: `python3 tools/sittest.py [--all-models] [--raw]` (films in spike/results/sittest/<model>/): all 7
  models sit and stay seated; checked by eye.
- [x] **A4 bar shown/hidden, live** (code done; test partly failing, see known issues): the host reads
  Noctalia's own state with every world refresh (its socket `$XDG_RUNTIME_DIR/noctalia-wayland-1.sock`: send
  `status`, close the write side, read JSON `barVisible`; ~0.5 ms). No compositor event fires when the bar
  hides (its layer stays mapped), so this plus the monitor's reserved space decide: shown → `world.bar` with its
  visible edge (reserved top, or Noctalia's `thickness × scale / monitor scale` when it reserves no space: 26 px
  here), hidden → no bar, top 0. Polls at 250 ms while she is attached near the top. Window tops within
  0.1 × her height under a shown bar are `underBar`: any hang there goes to the bar's edge instead. When the
  edge she hangs from goes away or becomes underBar, she re-grips the nearest edge within reach (hands move on
  a spring, `regrip` event, surprised face). The host diffs successive worlds into `desktop` events (bar
  shown/hidden/moved, workspace, monitors); near the top she reacts with a bubble (new lines `bar_hidden` /
  `bar_shown` in messages.json, en + ja). Test: `python3 tools/bartest.py` (hides and re-shows your bar with
  `noctalia msg`, restores it).
- [x] A5 hand holding (round 6, section 4)
- [x] A6 rerun movetest gesture (done in round 6)
- [x] A7 parity doc: Husbando line fixed (was "missing" and "done" at once)
- [x] A8 settings window float rule: skipped, round 6 section 10 makes it unnecessary
- [ ] B1 motion-quality checker → docs/motion-audit.md
- [ ] B2 spring-bone colliders for surfaces
- [ ] B3 foot IK
- [ ] B4 peeking from window sides
- [ ] B5 held sit, intro default pose, face-shape sliders
- [ ] B6 dragging / cursor-near CPU

**Known issues (round 5, open):**
- **Fixed in round 6 (section 3).** **Hands ~20 px under the bar edge while hanging from it** (bartest "hands on the bar edge": gap 19 px; a
  window top in mid-screen is 0 px). The body contact puts the knuckles on the edge (0–3 px), then
  `ledge.handsIK()` pulls them ~18 px down. Last measurement: the left hand's IK target x was 0.52 m from its
  wrist (target 5.078 vs wrist 4.559 world m), out of reach, so the arm stretches toward it and the hand ends
  low. Likely cause: the per-hand grip offsets (`ledge.grip`, set when she grabs) are stale or computed in the
  wrong frame for this hang (back to you, yaw π). Not fixed yet (stopped on the user's request).
- **Bar hide sometimes seen late:** in 2 of 4 bartest runs the bar-hide reached her world ~7 s after
  `noctalia msg bar-hide` (the test waits 4 s, so its three "hidden" checks fail); in the other runs 0.4 s.
  The re-grip itself works both ways every time. Cause not found yet.
- **Fixed in round 6.** **Side pull-up:** one 16 px hip spike inside the `pull_up` clip at full weight (climbtest limit 14 px; runs
  give 9–16 px). It may be the clip's own speed at 36 fps or the start of the ledge-height ease-in.

## User test round 6 (2026-12-20): clips first, code second

The rule now: for any motion problem, find a real clip first, adapt it in Blender second, and use runtime code only to place
her (hands on the edge, feet on the surface, look-at). A clip that has to be downloaded goes on a list for the user
(`docs/animation-sources.md`, "Still missing"). Order of work: the user's nine sections; **stop at the checkpoint after 2.**

- [x] **1 Blender tools** (`tools/blender/`, README there): `run convert|edit|sheet|check`, headless Blender 5.3.1 + VRM
  add-on. All 7 models import; a clip written and read back is off by at most 0.04°.
- [x] **2 New clips**: 84 Quaternius clips converted to `cc0/quaternius/`, 18 edited ones made by
  `tools/blender/recipes.json`, Mixamo "Climbing Down Wall" in use. `tools/import_clips.py` does all of it. The `Do` menus
  Walk, Sit on an edge, Hang, Lean, fidget, cute, Dance, Stand idle, React to a poke, Sit on the floor and Held now list
  clips like Fly ▸ (settings `[clips]`, also a Clips page in the settings window). A picked clip stays until you choose
  "automatic mix"; Quaternius clips play only when picked. Test: `python3 tools/cliptest.py` (clicks every choice, checks
  that it plays, makes a picture sheet; `--match ''` = all clips; "held" moves the real cursor).
  Fixed on the way: flying to a window from the ground never took off ("Hang" from the floor, "Go to my window").
  Known issue (older, reproduced on a2d5424): climbing down a window *side* with the climb clip backwards
  (`climb_down = "reverse"`) draws her ~27 px off for one frame when her hands let go of the edge (climbtest
  `--only down --route side --methods reverse`: 43–51 px, every time). The other three ways are clean (≤ 10 px).
- [x] **CHECKPOINT after section 2: the user answered "keep all"** (2026-12-20).

### Where we are (2026-12-20, the end of Phase 2)

Sections 1-10 are done, tested by the user and merged into `main`. Checkpoint 2: dragging onto edges, hanging, riding a floating window, lying on a
window: all fine. Section 10, the settings panel (2026-12-20): everything works.

- [x] **10 The settings panel** (right-click her or Tray → Settings…). 12 tabs: Quick, Models, Looks, Life, Behaviour, Moves, Touch, Music,
  Frame rates, Screen, Physics, System. Liveliness, the frame-rate presets and power mode are at the top of Quick, with the rate she runs at now.
  - Every option of `settings.toml` is on one tab (paneltest checks it); one that nobody described in `panel.py` still shows up.
  - Sliders change her while you hold them; the file is written when you let go. Reset per option, per tab, everything; each with undo.
  - Input area and keyboard: her box plus the panel's rectangle, and ON_DEMAND, only while it is open. Both are given back on Esc, the close
    button, hiding her, and when her page crashes (her own click area too: it used to stay behind, invisible).
  - While it is open she starts nothing by herself (`brain.stayPut`). No backdrop blur anywhere.
  - Models: a file without a picture gets a portrait, taken when she faces you with her eyes open. No delete button (files are never hers to delete).
  - **A8, the Hyprland window rule, is not needed:** nothing of hers is a window any more, so nothing can be tiled. Skipped.

- **Checkpoint 1 (the user, 2026-12-20):** hanging right everywhere except from the shown bar; taking her hand, holding it
  standing, sitting and from the Tray work; normal work is fine, **keep `hand_notice_px` at 60**; pull-up smoother.
- [x] **Bar hang + 6 bar detection.** Two causes. (a) Her knuckles were put *above* the bar's lower edge, so her fists lay inside the
  bar; a bar is now gripped from below (`ledge.js` `updateUp`): only the fingertips reach over its edge (2-4 real px,
  measured on screenshots). (b) Noctalia's status was only read when Hyprland's data changed, so a hidden bar was noticed up to 10 s
  late, and one late answer gave a 40 px bar. Noctalia 5.8 has no event or hook for its bar (`noctalia msg config-get hooks` lists the
  hooks), so `host.py` reads its status socket in-process every 250 ms (`bar_tick`); while the bar slides the reserved
  space decides (`BAR_SETTLE`), and a missed answer keeps the last one. She knows within 0.4 s.
- [x] **5 Smoothness.** Dead blending (`motion.js` `_cut`, `_deadStep`; `play`/`once` with `dead: seconds`): grabs, pokes, head pats and every
  fall. The old clip stops at once and the pose runs on and slows down by itself. Hair and skirt: `drape.js` (three-vrm has
  plane colliders, but a plane would also hold up the cloth that should hang in front of the edge, so it is a top that ends
  at a front face). For a hang it is the window's face in front of her.
- [x] **7 One action interface.** It nearly was: menus and D-Bus met in `host.do`. Now they and her own choices go through `act.js`, with
  options, and wrong orders are refused with a reason. `docs/actions.md`.
- [x] **8.** A6: see the test results below. **A8 is skipped:** section 10 puts the settings into her own overlay, which Hyprland never
  tiles, so no window rule is needed.
- [x] **9.** `docs/future-ideas.md`.
- Found and fixed on the way: the seated wave (`sitwave01`) lifted her ~110 px off the edge (recorded standing; now
  `place: "seat"`); her speech bubble covered her hands at the top of the screen (now beside her).

- [x] **After checkpoint 2: "she only animates" (no tray icon, no windows, no grabbing).** Not from this session's changes: a window on the
  **special workspace** was enough. Hyprland 0.57 gives special workspaces no `id`, and `world.py` read `c['workspace']['id']`
  (there since Phase 1; first seen in `alice.out` in the night of 2026-12-19/20). While she ran, every reading of the desktop failed; when
  she *started* like that, the exception ended `Alice.__init__` before the tray, the polls and the settings watcher. It went unnoticed because exceptions
  went only to `alice.out`, not to her log. Now: workspaces are told apart by id or name (`ws_key`); every part of the start runs on its own;
  uncaught exceptions are `error` lines in her log (once per place); `./alice check` says what works (D-Bus `Status`).
  The Noctalia poll was not the cause (it never even started), but it did wait up to 50 ms per read: now it never waits (`noctalia.py`).
  Two other things held up her main loop 0.2-0.4 s: the tray icon (built byte by byte each time the bar asked) and
  `pactl` (waited for); now at most ~12 ms. Test: `python3 tools/hosttest.py`. **After a restart, `./alice check`, not the log, says that she is fine.**

**Test results for section 10 (2026-12-20, the full suite, one test after another):** clicktest 4/4; hosttest 18/18; paneltest 60/60; acttest 20/20;
handtest 13/13; worldtest 8/8; bartest 17/17; lifetest 13/13; movetest 18/18; blendtest 7/7; edgetest 63/63 (all models); climbtest side 15/15 and
front 15/15; sittest 6/6; cliptest all 103 clips of the menus; stucktest 114/114; staytest 14/14 (asleep 4 min, sitting 4 min); `./alice check` clean
on the user's own Alice. Failures on the way, all in the tests themselves: clicktest clicked during her entrance (it moves her); cliptest
ordered a lean while she was still on a window top; paneltest looked for a portrait that was already there.

**CPU (perftest, Lazuli, power-saver profile, AC, liveliness 1; % of one core, fps):** standing 37 % (27 fps), the same with the panel open 41 % (30 fps):
the same cost per frame; sitting 36 % (28); asleep 5 % (1); living by herself 36 % (26); cursor moving beside her 91 % (71); dragged 108 % (69). Her
frame rate with the cursor moving is the same with the panel open or closed (71-73 fps).

**What the user tested (section 10), all fine:**
1. Right-click her → Settings…; also Tray → Settings…. Is it beside her, readable, nice to look at? Looks → This menu: theme and colour.
2. Type in "Find a setting", press Esc, then type in a normal window: the keys must go there at once.
3. Drag the Size slider: she grows while you drag. Reset it with the small arrow, then Undo.
4. Quick: liveliness, and Saver / Balanced / Smooth / Maximum, while watching "fps now".
5. Models: pick another one; one without a picture gets a portrait when she faces you.
6. Open it with her at the far left, far right and hanging from the bar; drag it by its header; click a window beside it.

**Earlier test results (checkpoint 2, Lazuli unless noted, 2026-12-20):** after the fix: hosttest 17/17 (1/17 on the code before it) and 18/18 on the
sample; bartest 17/17; worldtest all passed (sample). Before it: climbtest side 15/15 and front 15/15 (all ways down, no pop over 14 px); sittest
6/6, Zome 6/6; bartest 17/17 (also on the VRM 1.0 sample); handtest 13/13; movetest gesture 2/2 (A6); lifetest 13/13; edgetest 9/9;
acttest 20/20; blendtest 7/7 (Lazuli and the sample). Cloth through the edge with the ledge off / on: Lazuli 75 / 0 px, Aldina 87 / 0,
Raiden 141 / 0, Zome 85 / 13, green hair 55 / 14, sample 9 / 1, white hair 0 / 0 (Zome and green hair: 1-3 tails on bones that are
themselves under the edge).

**Known rough spots:**
- The RTX was awake during the whole CPU run, already in the 20 s before she was started: something else kept it on, not looked into.
- The models' half-downloaded files are greyed out on the Models tab, but a path typed into `settings.toml` by hand is not checked.
- Dead blending does not lower the measured pop (2-7 px, the cross-fades had 0-9): its gain is that the interrupted clip really
  stops. Before, a gesture kept playing while she was dragged.
- CPU: 33-46 % of a core standing or sitting (perftest, liveliness 1, 21-32 fps), the same before and after this session
  (about 1.5 % per fps). Higher than the 17-18 % noted in round 2: the idles that play now move more, and the frame rate follows them.
- Still waited for on the main loop: Hyprland's socket (at most 1 s per question) and, only while music plays or a window is fullscreen, the media
  players on D-Bus (at most 0.3 s each).
- Hanging: the ledge for hair and skirt is the window's face in front of her, so it can hardly be seen. Lying on a window top
  with it was not looked at.

Earlier in round 6 (checkpoint 1):

- **The user's answers:** keep all clips; the Quaternius stand idles, walks and poke reactions also play by themselves, rarely
  (`extra: true` and small weights in `animations.json`); the special ones are rare extras (snack, phone, spell, picking
  something up, calling out) or only in the menus (tinkering, swimming, paddling); "climb clip backwards (old)" is removed.
- No new Mixamo clips were in `~/Downloads` (2026-12-20); the list below still stands.
- [x] **3 Hands while hanging.** Crossed hands and the gap under the bar were two bugs in `ledge.js`. (a) The grip spots were stored
  in world x when she grabbed, facing you; then she turned her back and each hand aimed at the other one's spot. They are now
  in her own frame (`updateGrip`, `gripX`), at least shoulder-wide. (She hangs with her *back* to you, so her left hand
  is on the left of the screen; the VRM 0.x flip was not involved.) (b) The hand turned with the forearm after the IK and slid off
  the target; now it keeps its turn, and `reachUp` raises her when an arm is too short. Shoulders lifted, elbows back and down.
  All 7 models: 0 px, uncrossed, on the bar and on a window top: `python3 tools/edgetest.py --all-models [--hang "<clip label>"]`.
- [x] Pull-up pop (section 5's climbtest item): the switch to the clip's own motion now eases in (25 -> 6 px, limit 14).
- [x] **4 Hand holding.** `upper.js` = the upper-body overlay (arms, hands, fingers, spine over any clip; `reach`, `drop`, `lean`; off
  while she climbs, hangs, flies, falls or is held). `handhold.js` = the behaviour (notice, reach, hold, led walk, swing, let go with
  a wave or a pout, offer from Tray > Do). `blush.js` = pink cheeks on any model. While she holds on she stands in a `calm` idle
  (some of Mate Engine's idles twirl). Setting `[interact] hand_notice_px`. Test: `python3 tools/handtest.py` (moves the pointer).

**Mixamo download list (for the user).** mixamo.com, free Adobe account. Settings: FBX Binary (.fbx), Without Skin, 30 fps,
Keyframe Reduction none, In Place off. Leave the files in `~/Downloads`, then `python3 tools/import_clips.py`. None of these
were in `~/Downloads` on 2026-12-20. Names come from public lists of Mixamo's library, not checked on the site itself.

| For | Clip name (description) | What it fixes |
|---|---|---|
| hanging | **Drop To Freehang** (Standing Drop To Freehang) | lowering herself from a window top into a hang; most useful |
| hanging | **Freehang Drop** (Freehang Drop To Standing) | letting go from a hang in front of a window; most useful |
| hanging | **Left Shimmy**, **Right Shimmy** (free hanging) | moving sideways along the bar |
| climbing | **Climbing Down** (Climbing Down To Standing) | stepping off the wall at the bottom |
| climbing | **Idle To Braced Hang** (Jump To A Braced Hang From Standing Idle) | jumping up to grab an edge |
| climbing | **Braced Hang Hop Up** (... To Another Braced Hang) | a second climbing style; the only one that works as soon as it is imported |
| edge sitting | **Sitting** (Sitting Looking Side To Side) | a livelier seated idle; rename the file to `Sitting Side To Side.fbx` (she already has another clip called "Sitting") |
| edge sitting | **Sitting Rubbing Arm**, **Sitting Thumbs Up** | seated gestures |
| being held | **Being Carried** (Being Picked Up And Carried By Someone) | maybe; it is made for two people |

The others are copied in by the importer but still need wiring up (a state in `animations.json`, where her hands go). Not found
free anywhere: swinging legs while sitting on an edge, being picked up and dangling. Details: `docs/animation-sources.md`.

### Section 10 of the round 6 prompt (the user's own words; done, see "Where we are")

> Section 10 (new): a settings menu like Mate Engine's. The current settings window works, but it isn't as good as Mate Engine's. Study Mate Engine's settings menu in ~/Projects/mate-engine (its scene/prefabs and scripts): every section and option, the kind of control for each (slider, toggle, dropdown, color, buttons), how changes preview live, reset to defaults, how it opens and closes, and its layout and look. Then rebuild Alice's settings to match it, or beat it:
> - Same structure and feel: grouped tabs, clear labels, sliders showing their values, live preview, reset buttons, and polished styling (not plain GTK).
> - Make it a panel inside Alice's own overlay (HTML/CSS in her page), opening next to her like Mate Engine's menu, so Hyprland never tiles it. If you think a styled GTK window is better, tell me why first.
> - Layer-shell details: While the panel is open, the input region must include the panel's rectangle (or clicks pass through it); shrink it back when it closes. Switch the layer-shell keyboard mode to ON_DEMAND while it's open (typing in fields, Esc closes it) and back to NONE when it closes. Never use EXCLUSIVE: it would lock the keyboard away from my other apps. Keep the panel inside the screen: flip it to her other side, or clamp it, when she's near an edge or hanging at the top. Make it draggable if that's easy. No heavy CSS backdrop-filter blur: it must stay smooth on the Intel iGPU.
> - Every option in settings.toml must be reachable, and new options go into the matching tab. settings.toml stays the source of truth.
> - Write your own code and styling: don't copy Mate Engine's code, images, icons or fonts.
> - Open it from Tray → Settings… and from her right-click menu.
> If this makes A8 (the Hyprland window rule) unnecessary, say so and skip it.

> ## When you're done
> Run climbtest, sittest and bartest, test on my real desktop, update PROGRESS.md, then tell me what changed, what's still rough, and a short list of what to test. Don't merge until I've tested it.

## Phase 3, round 3.0: the memory check (2026-12-20; measured only, nothing fixed yet)

Question: the last session peaked at 3.5 GB (systemd's "memory peak"), the one before at 2.2 GB. Is it switching models? **No: it is resizing her.**

- Test: `python3 tools/memtest.py` (own unit, settings and log; switches through the tray's menu items over D-Bus; does not move the mouse).
  systemd's figure includes GPU buffers (on the Intel GPU they are RAM); RSS and PSS do not.
- **Idle, 4 min:** PSS 940 -> 700 MB in the first 30 s, then flat (699-708). GPU 321 -> 353 MB.
- **Switching, 10 times between two models:** no leak. The white-haired model has PSS 800 and GPU 491 MB after switches 6, 8 and 10: the same each time. Compared with
  a fresh start it keeps about 95 MB PSS and 140 MB GPU, once. Counted in an instrumented copy: 5 of 5 old avatars, their animators, clips and
  bitmaps are freed, and three.js has the same number of textures and geometries for the same model. Peak while switching 2.2 GB; Lazuli
  alone also peaks at 2.2 GB when she loads, and needs about 670 MB of GPU memory.
- **Resizing her** (an instrumented copy; the slider's own preview function, and wheel notches made inside the page): the Size slider dragged 80-600 px for
  5 s peaks at 4.1-4.2 GB in total (Lazuli, GPU memory 670 -> 3100-3200 MB); the mouse wheel over her (down, up large, back) at 3.0, 3.4 and 3.8 GB (Zome). Three
  runs each; back to normal seconds after it stops. Cause: `layout()` calls `renderer.setSize` on every step (about 65 a second), each one makes new
  antialiased buffers, and the old ones are not given back fast enough. In the 3.5 GB session she wore Zome and was resized at least three times within 13 s
  (twice with the wheel). The log has no memory figures, so that this was the moment is very likely, not proven.
- What the models need by themselves (GPU memory, size 220): white hair 320 MB, Lazuli 670, Zome 920.
- The fix (built in round 3.1, below): while the size changes, scale the canvas with CSS and make the new buffers once, when it stops.

## Phase 3, round 3.1: memory and crashes (2026-12-20; done, tested by the user)

**Resizing her no longer piles up GPU memory.** Peak in total (systemd) while her size changes; the limit is what she needs at 600 px + 150 MB:

| | before (3.0) | Lazuli now | Zome now |
|---|---|---|---|
| needs at 600 px, at rest | | 1753 MB | 1990 MB |
| Size slider, 5 s up and down | 4.1-4.2 GB (Lazuli) | 1652 | 1884 |
| wheel, fast | 3.0-3.8 GB (Zome) | 1681 | 1912 |
| wheel, a notch every 0.4 s | not measured | 1783 | 2030 |

- `layout()` only works out the new sizes; `fitCanvas()` in the frame puts them on the canvas together with the next picture (CSS at once, the drawing buffer 200 ms
  after the last change). Her physics, hang height and click box use the new size at once.
- **At most one new buffer every 3 s while she is being resized** (`BUFFER_GAP`): WebKit gives an old one back only 2-4 s later, so turning the wheel notch by notch, slower than 200 ms,
  still piled them up (+850 MB; with 2 s +166, with 3 s +30 and +40). What you can see of it: resize her again within 3 s and she is a little soft until then.
- She stays on what holds her: the canvas grows about her feet, her seat or the edge she hangs from; at the end of a window or beside a wall `Body.resized()` moves her with her size, or she would be
  past the end and fall. Measured on the page (`stats.hold`, from where the canvas really is): standing 0.1 % of her height, hands 0 px off the edge.
- Found on the way: switching Big Screen or her size while she is paused left an old or empty picture (now one picture is drawn); a new model's hair flew sideways on its first frames, because it felt the
  way from where models are built to her place (now reset on her first frame).

**Memory in her log:** a `memory` line a minute {pss, gpu, total, peak, height, model (file name)}, read in a thread. `./alice check` shows the current figures.
Idle (4 min, flat) and 10 model switches (the same figures after switches 6, 8 and 10): no leak, as in 3.0; the peak while switching was 2.5 GB (3.0: 2.2), which is loading, not resizing.

**Her page crashes:** back in about 2 s at the same place (standing, hanging), same model, paused / hidden / Big Screen as before, without the entrance clip. The third crash within 5 minutes: she stays off, one notification
(fixed text, English or Japanese), `./alice check` says so, and the tray gets "Bring her back (she crashed)". If she was in the air, climbing or leaning she comes back at that spot and drops or stands.

**Tests (on the final code):** edgetest hands + resize 18/18; hosttest 30/30 (main loop at most 12 ms late, 0 stalls); `memtest.py --resize` 5/5 on Zome. Lazuli's resize run (5/5)
and the idle and model-switching run were made just before the last small fixes (pause, hair), which don't touch the buffers.
New: `memtest.py --resize`, `edgetest.py --only resize`, the crash part of hosttest; none of them uses the mouse. `paneltest.py` 61/61 after the user's test (its crash check expects her back now).
After the user's test: a crash she is back from is no error in `./alice check` any more but its own line ("crashes: 1, recovered"); hosttest 31/31.

## Phase 3, round 3.2: the senses, part 1 (2026-12-20; done, tested by the user)

**What she notices** (`app/alice/senses.py`): the app you are in and for how long, apps opening and closing, the workspace; whether you are there (5 minutes without a key or the mouse: away; a
playing video counts as being there); charger and battery (low from 20 %, very low from 10 %); the processor's temperature (hot: 90 °C in two readings in a row); morning, day, evening, night.
- An app counts when it has kept the focus for 0.3 s, so alt-tabbing through windows is one event, not five. Another page or window of the same app is still the same app.
- A sense that is switched off is not looked at and forgets at once what it knew. (Her body still needs to know where the windows are, and the charger for `power_mode`.)
- The charger is noticed at once now, from the kernel's message; before, it took up to 15 s. Her frame rates follow as fast.

**Awareness tab:** the live list, a switch per sense, "Reacts to it", quiet hours, private apps, private pages. Her bedtime and her quiet hours are the same two settings (`behavior.night_start`, `night_end`), shown on
both tabs (`panel.TWICE`); the switches are `behavior.sleep` ("she sleeps then") and `awareness.quiet_hours` ("she is quiet then").

**Reactions** (`app/web/js/react.js`): charger in: happy face and the clip "Happy (Sachi)"; battery low: the new mood `tired` (head droops, eyes half closed), "Hand on her cheek", one line (English or Japanese). The user's
Yawn clip from the download list would fit better, when it is there.
- At most one in 10 s, the charger at most every 30 s, the battery every 5 minutes. Never while she is dragged, holds your hand, sleeps, or the panel is open: the charger waits up to 10 s for that, the battery up to
  10 minutes. The clip only when she stands around; sitting, dancing or climbing she keeps on and only her face and the line change. Very low gets past quiet hours and wakes her.
- New in `act.js`, for every later reaction and the AI: `say` (a line or a text; a text is never logged), `look` (at you, the cursor, a side, a place), `set_mood tired`.

**Nothing private is written down.** A window title is a `senses.Private`: it prints as "(private)" wherever it ends up, the log included. Error lines and printed tracebacks are searched for every title seen lately (the last
1000). Her page does not get titles any more, except for the live list while it is on the screen. A private app's name does not get into the log either (fullscreen hiding, music, the settings lists).
- **Private pages** (`awareness.private_titles`) are an addition to the plan: your bank is a page in the browser, and the browser's window class says nothing. A title with one of these words makes it "a private app".
- The marker test covers windows and a forced error; a song and a notification join it in 3.4, when she starts to listen to them.

**Costs:** nothing measurable. CPU of her own process standing still, senses on and off in turn, 4 x 30 s each: 6.9 % of one core on, 6.8 % off (single slices of the same setting differ by up to 1.7);
all of her 33.6 and 33.7 %. A reading every 15 s: battery and charger 0.2 ms (the plan said 0.04), temperature 0.02 ms; a window event 0.003 ms.

**The 30-minute idle run** (the code of 3.1, height 220): levelled off. GPU buffers 347 MB after 30 s, 363 after 4.5 minutes, 363 after 30; the last 10 minutes added 0 MB (limit: 5). In total (systemd) 1111 -> 1112 MB
in those 10 minutes. The growth seen in 3.0 was the start only: nothing to look for before 3.3.

**Tests:** `sensetest.py` 58/58 (new; no mouse, and it leaves the focus alone), acttest 20/20, hosttest 31/31 (at most 9 ms late, 0 stalls). `paneltest.py` 61/61 with the real mouse (143 options, the panel costs her
no frames). The upgrade was tried on a copy of the user's settings file: 12 new options, every old value kept.

## Phase 3, round 3.3: reactions, and how often she reacts (2026-12-20; built and pushed; the user's evening test is still open)

**Her reactions are a plain text file:** `app/defaults/reactions.toml`, one `[name]` each: `on` (the event), `value`, `at_least`, `mood`, `clip` ("action: label"), `look`, `line`, `cooldown`, `keep`, `urgent`.
The file itself explains every field. Your own `~/.config/alice/reactions.toml` goes over it: a name from there changes only the fields you give, `off = true` switches one off, a new name adds one.
Settings > Awareness > "Her reactions file" makes it (examples only, all commented out) and opens it. She reads both again when you save; a mistake is a line in her log and in the panel,
and only that reaction is skipped. A clip whose file is not there (a fresh checkout without the Mixamo downloads): the reaction stays, without its clip.

**How often** (`awareness.strength`, on the Quick and Awareness tabs): **Focus** at most one reaction in 10 minutes, without speech bubbles; **Cozy** (default) one in 2 minutes; **Playful** one in 30 seconds.
Urgent ones (an almost empty battery) get past it. Starting values, to be tuned with the user's evening test. The live list shows the strength and her last reaction ("last: welcome back, 3 min ago").

| Reaction | When | What she does |
|---|---|---|
| `charger_in` | the charger goes in | happy, "Happy (Sachi)" |
| `battery_low` / `battery_very_low` | 20 % / 10 % | tired, **Yawn (Mixamo)**, a line; very low is urgent |
| `window_opened` | a window opens | looks at it for 2.5 s, a little surprised; no clip, no line |
| `long_in_one_app` | 50 minutes in one app without a break away (`awareness.long_minutes`) | **Arm Stretching (Mixamo)**, offers a break |
| `welcome_back` | you are back after 5 minutes or more | happy, waves, "Welcome back!" |
| `hot` | the processor stays at 90 °C or more | tired face, hand on her cheek, a line |
| `late` | 22:00 | tired, **Yawn**, "It's getting late..." |
| `dizzy` | 8 workspaces within a minute | surprised, shakes her head (Quaternius), a line |

- **Folded in:** the wave when you come back used to come when the mouse touched her after 2 minutes without contact; now it is `welcome_back`, from the away sense (the old one is gone, so there is one wave, not two).
- New in her senses: `long` (counted from your last break away, again every 50 minutes) and `switching`; `opened` carries the window's address, so that she can look at it.
- New lines (English and Japanese): break_offer, welcome_back, hot, late, dizzy. Yawn and Arm Stretching are gesture clips with weight 0: never picked at random, only by a reaction. Sad Idle is imported for 3.5.
- The user's second MotionDa downloads (WalkLoop, JogLoop, Jump, BlowKiss) are byte for byte the ones in use since 2026-12-19; the licence in them (readme of 2026-11-03) is in `assets/animations/CREDITS.md`.
- `private_titles` has "banque" and "navigation privée" now; a user list that was never changed moves to the new default by itself (`settings.CHANGED`).

**Costs:** no new readings (the 15 s tick also checks the time in one app: a subtraction). One event in `react.js` against the real list: 0.5 µs when nothing reacts, 1.1 µs with a reaction (Node).

**Tests:** `sensetest.py` 85/85 (new in it: the reactions file and yours over it, every strength against the real list, a window she looks at, the wave when you are back, your file read again when saved,
the cost of an event), acttest 20/20, hosttest 31/31 (at most 11 ms late, 0 stalls). The panel's rules hold (checked without her: 145 options, each on its tab). `paneltest.py` (real mouse) moved to 3.8, by the user's decision.
## Phase 3, round 3.4: music titles and notifications (2026-12-20; built, not tested by the user yet)

**Media players without waiting** (`app/alice/media.py`, `Players`): the MPRIS players are found and read asynchronously once, then kept up to date by their own
signals (PropertiesChanged, NameOwnerChanged). `playing_media()` (fullscreen hiding) and `mpris_status()` (dancing) now read that dict; the two places in `host.py` that
waited up to 0.3 s per player (`call_sync`) are gone. A player sends several changes for one thing (a new song: metadata, then status; seeking: paused, playing): what
counts is how it is 1.2 s later. A song's title, artist, album and page address are `Private` and go into the log's secrets; the "which song" key is a hash, never the title.
- New sense `media` (`awareness.media`): `media` events (playing / paused / stopped, with the app) and `song` (another song or video while it plays; with the address of
  the player's window when it has one on the screen). What plays when she starts is no news; a player that appears and plays at once has started to play.
  `now()['media']` = the player you hear (or the last one), its state, since when, and its title (Private: shown only on the live list).

**Notifications** (`media.Notifications`, sense `awareness.notifications`): a D-Bus connection of her own that becomes a monitor (`BecomeMonitor`, only `Notify` calls).
It is never the connection of the tray, the D-Bus control or the players. Of each call only the app's name (or its `desktop-entry` hint) and the urgency are taken,
in GDBus's thread, and the message is dropped there: summary and body are never read, and the call is never answered (a monitor that sends anything is thrown off).
Noctalia keeps showing them. Her own notifications are no news to her.
- **Do Not Disturb:** with each notification she asks Noctalia (`notification-dnd-status`, never waited for); while it is on she ignores it (`notification-ignored` in her log).
  No polling. She also asks where Noctalia shows them (`config-get notification.position`, here `top_right`) and looks there.
- **A burst is one:** notifications less than 4 s apart are one event whose `count` goes up; she reacts to the first.

**Reactions** (reactions.toml, now 12): `new_song` (a smile, a glance at the player's window if it is on the screen; at most every 4 minutes), `notification` (a short look toward
Noctalia's corner, a little surprised; at most every 90 s), `notification_urgent` (critical ones: surprised, looks there, a line; every 2 minutes). New fields there: `at_least`
`urgency` and `count`; `look = "notification"`. New lines `notification_urgent` (English, Japanese). `act.js` `look` takes a screen corner (`top_right`, `bottom_left`, ...).
- Not built: a nod. There is no nod clip (clips first): the reaction to a new song is a smile and a look. A nod comes with the upper-body gestures (Phase 4) or a clip.

**Panel:** Awareness tab, "She notices": "Music and videos" and "Notifications" switches; the live list has "Music" (app, state, the title) and "Notifications" (how many in the last hour,
the last one) lines. 147 options (2 new), each on one tab (`paneltest.py --static`, new: only part 1, without her, no mouse).

**Tests (no mouse, no keys):** `sensetest.py` 108/108 (new: the media and notification rules, `media.py`'s settling and its monitor filter, every new reaction; live: a fake player
plays songs titled with the marker, a notification, five at once, an urgent one, Do Not Disturb on (and set back as it was); the marker is in none of her files); hosttest 31/31;
acttest 20/20; `paneltest.py --static` 5/5. The live part shows a few notifications for 2 s (they are closed again by the test).

## Phase 3, round 3.5: her own sound (2026-12-20; built, not tested by the user yet)

**A stream under her name** (`app/alice/sound.py`): a small player process of its own (`python3 -m alice.sound NAME`), which mixes what plays and feeds `paplay`;
in the mixer she is "Alice", "Her sounds" (test instances: "Alice (test)"). The host only writes one short line to it (never waits). The player writes 10 ms pieces 30 ms ahead
of what is heard, with paplay's 20 ms buffer: about 30-50 ms from the request to the sound (configured, not measured with a microphone); two sounds at once are mixed (soft limit, no clipping).
While nothing plays it writes nothing and sleeps. Measured: idle 0.0 % of a core and 28 MB; a sound every 0.5 s for 10 s 3.9 %.
- **Differs from the plan: `paplay`, not `pw-cat`.** pw-cat reads its input inside its audio thread, so when her sounds pause that read waits there; paplay waits outside it and the
  server plays silence. (A precaution: a glitch in other audio from pw-cat was not measured.) paplay comes with `libpulse`, like `pactl`: no new package.
- **The open question, answered:** an open stream keeps the sound chip awake (measured: the card's PCM stays `RUNNING` while it is open, with pw-cat and with paplay, even without data).
  So `[sound] keep_open = "mains"` (default): open while on mains power (in the mixer, where you can mute her), on battery it closes 30 s after her last sound; also "always" and "short".
  A closed stream is not in the mixer: hence the mute switch, Tray > **Mute her** and the panel (`sound.muted`).
- **Sounds** (Kenney "Interface Sounds", CC0, `License.txt` read): picked up (two rising "maximize"), head pat (three soft "glass"), poke (two "pluck"), landing (two "drop"; a hard landing
  a low "bong"), chime (two "confirmation"), and for 3.7 alarm, timer, break. Chosen by name and measured pitch (rising, falling, how high), **not by ear**: the user judges them.
  `app/defaults/sounds.json` says which file for what, with a gain per file. Each sound a little higher or lower (`pitch_vary` 6 %).
- **`pop1.ogg` is not used:** the file has no licence in it, and its page (OpenGameArt "Pop sounds" by cogitollc) refuses automated reading. In sounds.json it is a pack with
  `confirmed: false` (a third poke sound); set it to true when the licence is confirmed, then `python3 tools/import_sounds.py`.
- **When:** picked up, head pat (also a poke on her head), poke, landing (impact over 450 px/s; over 1100 the hard one), and a `sound` field in reactions.toml (`chime`: charger in,
  welcome back, unmuted). Never in Focus (also during a focus session) or quiet hours; alarms, timers and the break call are `[timers]` (`sound`, `volume`) and ring in both.
- **Tests make no noise:** an instance with its own settings file (`ALICE_SETTINGS`, every test) plays everything at volume 0; the stream is the same. `ALICE_SOUND=1`: heard.

**Muted, she notices** (`host.own_stream`, from the `pactl subscribe` she already had; it now runs while `dance.to_music` or `sound.on`): her stream's mute and volume in the mixer.
- Muted (in the mixer, or with her switch): sad, **covers her mouth** ("Hands over her mouth"), tries to speak (a line: "Mmph?! ...I can't hear myself!"), and 2.5 s later **pouts with
  Sad Idle** (Mixamo, new label "Sad, pouting (Mixamo)", weight 0: only by reaction). New reaction field `then` (a second clip, `then_after` seconds later, if she is still free).
- Unmuted: happy, "Happy (Sachi)", a line, a chime. Both are `urgent` (past the strength's limit, quiet hours and her sleep), so that unmuting soon after muting is not swallowed
  by Cozy's 2 minutes. (The plan names only muting as getting past the limit; unmuting is its other half.)
- Turned far down (to 35 % or less, by 25 points or more) or far up (to 100 % or more, by 25 or more): a smaller reaction (a sad glance up / surprised), with a line. A dragged
  slider is one change: what counts is where it stops (1.5 s).
- WirePlumber remembers a mute per name: when her stream opens muted (you muted her yesterday), she notices that at once.

**Settings and panel:** new `[sound]` (on, muted, volume, picked_up, head_pat, poke, landing, chime, pitch_vary, keep_open) and `[timers]` (sound, volume; 3.7 adds more). A new **Sound** tab;
"Muted" also on the Quick tab; Tray > "Mute her". 159 options, each on one tab. New lines (English, Japanese): muted, unmuted, volume_down, volume_up. reactions.toml: 16 reactions.

**Tests (no mouse, no keys, silent):** `sensetest.py` 127/127 (new: her stream in the mixer under her name, muted there → mouth, line, then the pout; unmuted; turned far down and up, once each;
her switch closes the stream and silences her; Focus silences her sounds but a timer rings; on battery the stream closes after her last sound (test: 4 s)); hosttest 31/31; acttest 20/20;
`paneltest.py --static` 5/5.
- WirePlumber now remembers one more stream name, "Alice (test)", from the tests (left unmuted at 100 %).

## Phase 3, round 3.6: music in two tiers (2026-12-20; built, not tested by the user yet)

**Her ear** (`app/alice/listen.py`, `[dance] listen = true`, "She listens" on the Music tab): while an allowed app plays, the host starts a small process on **that app's own stream**
(`parec --monitor-stream=<its sink input>`): never the whole output (a call), never the microphone, nothing of other apps. In the mixer it is a recording, "Alice (listening)".
It reads 21 ms pieces (24 kHz mono, about 47 a second), measures each and drops it: loudness, bass, how sharply the sound rises (onsets). It keeps only those numbers, for the
last 8 s. Twice a second it says what it hears:
- **beat**: the onsets repeat at one tempo (autocorrelation, 60-180 a minute) *and* are sharp, like drum hits: she **dances** (today's dancing).
- **calm**: music without a clear beat (sustained sound, hardly any pauses): she **sways** from side to side and nods a little (an overlay on her idle, leaning or sitting clip,
  `motion.js` "groove"; to the tempo when there is one, else a 3 s sway). Only at rest: not while walking, in a clip of its own, or asleep. Clips first: no sway clip was needed, it is
  a small procedural overlay like her breathing.
- **none**: quiet, or a **voice** (a podcast, a video of someone talking): many short pauses, loudness going up and down with the syllables. Not even the sway.
- She switches only when the new tier has held 4 s (the first one, out of silence: 2 s, after 3 s of listening), so from play to dancing is about 5 s.
- **Re-attach:** the app opens another stream (a new tab, the next video): her ear moves to it and starts where it was (no pause in her dancing). It stops when the app pauses or stops.
- **The switch off:** she dances whenever an allowed app plays, as before. If her ear fails three times in a minute she goes back to that for the session (logged).
- Measured: listen.py about 2 % of one core while music plays (1.8-2.2 %, plus `parec`), nothing otherwise. Calibrated on made-up sounds only (`tools/synth.py`): **real songs
  and podcasts are the user's test** (the thresholds are in `listen.py`: BEAT_MIN, CALM_MAX_GAPS, SPEECH_MIN, HOLD_S).
- **Music tab text, changed honestly:** "She knows when one of these apps plays. With 'She listens' on she also hears how loud it is and its beat, from that app's own sound only
  (never other apps, never the microphone), while it plays. Nothing is recorded or kept." The settings comment says the same. The Awareness tab's live list has a new line,
  **"She hears"**: a beat / calm music / a voice / nothing to dance to, and the tempo.
- **Not checked (needs the user's eyes):** whether Noctalia shows its *microphone* light or pop-up while she listens (it watches recordings, and her ear is one, though of an
  app's output). Nothing was changed in Noctalia. If it does, Noctalia's `shell.privacy.mic_filter_regex` could hide her (e.g. `Alice`); that is the user's decision.

**Tests (silent, no mouse, no keys):** `sensetest.py --rules`: her ear on made-up sounds (a beat, a slow beat, a soft beat: beat; calm chords: calm; a voice, a quiet voice,
silence: nothing, not one moment of music for the voice; 4-7 s to start; beat to calm one switch; a new stream goes on). `sensetest.py --music` (new: only this part live):
a fake app "alicetest-music" plays silence (the test's app list holds only it, never your own music); her ear is on its stream only (one recording in the mixer); silent: no
dancing; then made-up music fed to her ear (`ALICE_EAR_FILE`, tests only) while the app opens a new stream each time: a beat → she dances, calm → she sways, a voice → neither;
"She listens" off → she dances as before; the app stops → her ear stops. Full `sensetest.py` 141/141, hosttest 31/31, acttest 20/20, `paneltest.py --static` 5/5 (160 options).
- WirePlumber now also remembers "Alice (test, listening)" and the fake "alicetest-music" from the tests.

## Phase 3, round 3.7: alarms, timers, Focus mode (2026-12-20; built, not tested by the user yet)

**What you can set** (`app/alice/timers.py`): a **timer** (minutes or seconds), an **alarm** (a clock time: the next time the clock shows it, today or tomorrow; one-off), a
**focus session** (`[timers] focus_minutes` / `break_minutes` / `focus_rounds`, 25/5 x4). From:
- **Tray > Timers** (also the right-click menu, the same menu): Timer 1 / 5 / 10 / 15 / 25 / 60 minutes, Focus session (or Stop the focus session), Set an alarm… (opens the
  panel's Timers tab: a time needs typing), Cancel all. While something rings, **Stop the alarm** is the first item of the menu.
- **The panel: a new Timers tab** (between Sound and Frame rates): what is set with a live countdown and Cancel; a minutes field + "Start a timer", a time field + "Set the alarm",
  "Start / Stop the focus session", "Stop the alarm" while one rings; then the focus and ringing settings.
- **D-Bus** `Do`: `timer 10`, `timer seconds=30`, `alarm 7:30`, `focus`, `focus work=50 pause=10 rounds=2`, `dismiss`, `cancel t3` / `cancel focus` / `cancel all`
  (docs/actions.md, new section). `Status` has `timers`.

**Ringing:** her sound player rings (alarm, timer: "confirmation" sounds every 1.6 s; the break: every 2 s; back to work: twice) at `[timers] volume`, **also in Focus, in quiet
hours and when she is muted** (`[timers] sound = false`: she only calls you). She calls you: an alarm or timer, she waves, says a line and looks at you, then every 9 s she
calls out ("Calls out (Quaternius)") with a line, while she is free. If she is hidden (a fullscreen video), a notification "Your alarm" / "Your timer" as well.
- **One click on her stops it** (instead of a poke), but not in the first 1.5 s: a click already on its way is still a poke. Also Tray > Stop the alarm, the panel, `Do "dismiss"`.
- Nobody comes: it stops after `[timers] ring_seconds` (60).

**Focus session:** while you work she reacts as in **Focus** (`host.focusing`: the strength's limits, no sounds of her own), goes over to the window you are using (`visit`)
and **sits there quietly** until the break: no wandering, gestures, dancing or swaying, no falling asleep by herself (brain.js `focus`). At the **break** it rings, she gets up,
**stretches** ("Stretches her arms (Mixamo)") and calls you ("Break time! Stretch with me~"); Focus is off, she is free. **Back to work**: a short call, Focus again, over to your
window. After the last round: "All done!" and she is herself again. A timer or alarm during a session rings all the same.

**They survive a restart:** `alarms.toml` next to the settings file (`~/.config/alice/alarms.toml`; tests: their own folder). Only kinds and times (no labels), rewritten whole on each change.
A focus session that was running when she restarted goes on.

**Missed ones:** time is the wall clock, looked at when the next one is due and at least every 30 s (GLib's timers stand still while the laptop sleeps), and at once when logind
says the laptop woke up (`PrepareForSleep`, system bus). One that came due more than 90 s before it could ring (the laptop slept, or she was not running) is **told, not rung**:
a line ("An alarm went off while I was away... sorry!") as soon as her page is there, and a notification with its time ("Your alarm at 07:30 went off while I was away.").
A focus session the laptop slept through is over (told the same way).

**Settings and panel:** `[timers]` gained `ring_seconds`, `timer_minutes`, `focus_minutes`, `break_minutes`, `focus_rounds` (with `sound`, `volume` from 3.5; these two moved from
the Sound tab to the new Timers tab). 165 options. New lines (English, Japanese): alarm_ring, timer_done, focus_start, focus_break, focus_back, focus_done, alarm_missed.
- **Differs from the plan:** "Set an alarm" in the tray opens the panel (a tray menu can't take a typed time). Alarms are one-off (no repeating days, no snooze, no labels): not
  asked for, easy to add later. Missed ones also get a notification (she may be hidden), and a ringing alarm too when she is hidden.

**Tests (silent, no mouse, no keys):** `sensetest.py --rules`: clock times (7:30, 19:05; 24:00 or 7:5 refused), the next one (today / tomorrow), set + mistakes told, the file
brings them back with nothing but kinds and times, a broken file. `sensetest.py --timers` (new; also part of the full run): a 3 s timer rings and she calls you; a click on her
(`test:click`: the page's own click path, no mouse) in the first 1.5 s is a poke, the next stops it; nobody comes: stops after ring_seconds; the tray over D-Bus
(`dbusmenu.GetLayout` + `Event`): Timers > Timer: 1 minute; an alarm in 2 h, a wrong time refused; "the laptop slept 5 minutes" (`test:slept`): the timer is told (line +
notification, closed again by the test), not rung, the alarm stays; a restart: the alarm is still there, one that came due meanwhile is told when her page is there; cancel all;
a focus session of 6 s / 3 s x2: Focus (a poke sound refused), she goes to your window, a timer rings anyway, the break rings with a stretch and a line, round 2, the end.
Full `sensetest.py` 162/162 (rules, live, ear, timers; main loop at most 11 ms late; the marker title in none of her files), hosttest 31/31, acttest 20/20,
`paneltest.py --static` 5/5 (165 options).

## Switching her model

Tray → Model (or right-click her → Model) lists every `.vrm` under `models/`. Or set `model` in `[avatar]` of `~/.config/alice/settings.toml` (path relative to the repo root, absolute, or `~/…`)
and save: she reloads live. A missing file is logged (`./alice log`) and she keeps the current model.

## Hyprland 0.57.2 facts (verified on this machine; don't re-derive)

- **Click-through:** `src/desktop/state/ViewHitTester.cpp` hit-tests **normal windows (xdg or XWayland,
  floating or pinned) by bounding box only**, so their input regions are ignored. **Layer-shell surfaces are
  hit-tested against `effectiveInputRegion()`.** So: she must be a **layer surface** and set her input
  region to her body (`Gdk.Surface.set_input_region(cairo.Region(...))`, updated whenever she moves).
- Windows with the `no_focus` prop are skipped by the hit test. Toggling it from a cursor poll is the
  fallback for normal windows (`hl.dsp.window.set_prop({ prop = "no_focus", value = "1", window = "class:^(alice-spike)$" })`).
- `liblayer-shell-preload.so` doesn't work for Electron (bundled libwayland) or Godot (crashes).
- Layer surface in use: layer OVERLAY, anchored to all four edges, exclusive zone -1, keyboard mode NONE,
  namespace `alice` (spike: `alice-spike`). It never takes keyboard focus. Exclusive zone -1 covers the bar
  area; her physics treats y < 26 as the bar (ceiling, and no platforms she can't fit under).
- Config is **Lua** (`hl.window_rule`, `hl.layer_rule`; no `windowrulev2`). Runtime-only changes:
  `hyprctl eval '<lua on one line>'` (strip `--` comments first; hyprctl reads them as flags). A same-`name`
  rule replaces the old one. `hyprctl reload` drops runtime rules. Dispatchers are Lua too, e.g.
  `hyprctl dispatch 'hl.dsp.cursor.move({ x = 1, y = 2 })'` (a warp, which is **not** real input; don't use it for tests).
- Globals offered: `zwlr_layer_shell_v1` v5, `zwlr_virtual_pointer_manager_v1` v2, `wp_pointer_warp_v1`.
- **Swallowing:** `misc.enable_swallow` is on for kitty and other terminals. Anything launched from the
  terminal hides it. Always launch her with `systemd-run --user` (Phase 1: a systemd user service).
- The user's config has blur, 0.85 inactive opacity, wobble and shadows; they affect normal windows only.
  A layer surface needs no rules. If a layer rule is ever needed, use `hl.layer_rule({ match = { namespace = "^alice" }, … })`.
- Coordinates: logical 1280x720 at scale 1.5. `hyprctl` and layer surfaces use logical px. `j/monitors`
  `reserved` = [0, 26, 0, 0] (the Noctalia bar).
- **No socket2 event for window move/resize** (and no Lua event). `screencast>>STATE,OWNER` + `screencastv2>>STATE,OWNER,NAME`
  exist; wlr-screencopy clients (wf-recorder, grim) toggle them around every captured frame.
- `j/clients` `at` is the **target** position (no animation in-between).
- Window move dispatcher: `hl.dsp.window.move({ x = 120, y = -50, relative = true, window = "address:0x…" })`.
- Fullscreen dispatcher: `hl.dsp.window.fullscreen({ mode = "fullscreen"|"maximized", action = "set"|"unset"|"toggle", window = "address:0x…" })`.
- `j/clients` `fullscreen`: 0 = none, **1 = maximized**, 2 = fullscreen (only 2 hides her).
- Hyprland spends ~3–4 ms CPU per committed frame of any layer surface, however small the damage.

## Stack (b) implementation notes (in use in app/alice/host.py)

- gtk4-layer-shell must load **before** libwayland-client: the Python host re-execs itself with
  `LD_PRELOAD=/usr/lib/libgtk4-layer-shell.so` (`app/run.py`).
- WebView: transparent background (`set_background_color(RGBA 0,0,0,0)`), WebGL on, hardware acceleration
  ALWAYS, file access from file URLs on. Page ↔ host messages via
  `UserContentManager.register_script_message_handler('alice')` (page: `window.webkit.messageHandlers.alice.postMessage(json)`);
  host → page with `evaluate_javascript('aliceReceive({...})')`.
- **WebKit frame pacing:** WebKit targets the rate "nearest 60" (144 Hz → 72) and **halves it in the
  power-saver profile** (→ 36). The user is usually in power-saver. Fix in use: disable the WebKit feature
  `PreferPageRenderingUpdatesNear60FPS` (`Settings.get_all_features()` → `set_feature_enabled(f, False)`),
  which gives 144 (72 in power-saver), and cap in the page. Env vars and hiding the system bus did not help
  (the web process is sandboxed).
- WebKit reports `devicePixelRatio` 2 at the 1.5 output scale (renders 2x: sharp but more pixels). Lowering the
  three.js pixel ratio barely changes cost: the cost is per frame (WebKit + GTK + Hyprland), see `docs/phase1-perf.md`.
- Body-sized surface moved with layer-shell margins (`SPIKE_SURFACE=body`) works but saved little and costs
  Hyprland more. Full-screen surface + input region is the default.
- **GPU:** run on the Intel iGPU with NVIDIA hidden so the RTX 3050 stays suspended for AI:
  `__EGL_VENDOR_LIBRARY_FILENAMES=/usr/share/glvnd/egl_vendor.d/50_mesa.json`, `__GLX_VENDOR_LIBRARY_NAME=mesa`,
  `VK_DRIVER_FILES=/usr/share/vulkan/icd.d/intel_icd.json`.
- **Frame-rate target 72, not 60:** 60 on the 144 Hz panel alternates 14/21 ms frames (judder); 72 = 144/2
  paces evenly. 144 is an option only; the iGPU can't hold it.
- Pose the hips as **rest + offset**, never absolute (`motion.js`). Spring bones react because the model's world
  position follows her screen position.
- The camera looks at her from the front: forward/back bends (knees, leg swings) are invisible unless she is
  turned. Poses that must read (held, falling) use frontal-plane rotations and a small body yaw.
- `app/web/index.html` (like `spike/web/index.html`) is generated by `build-html.mjs` (import map + CSP hash). Inline `<style>` and
  inline scripts are blocked by the CSP: put CSS in files. That inline-style block once caused a blank page.


## Git / environment notes

- Repo-local git identity is `unknownguy000001-art` with the GitHub noreply email (global identity is the
  other account; never use it here). Branch per phase; merge to `main` after the user tests.
- `.gitignore`: `/memory/`, `/models/`, `/voices/` are anchored to the repo root; the example pack never
  commits model/voice files; `spike/results/` (also used by the Phase 1 tests), `spike/godot/{_vendor,addons,.godot}/` are ignored.
- Runtime Hyprland rules from tests (`alice-spike-*`, `alice-test-probe`) live in memory until `hyprctl reload`.
- `models/samples/` (git-ignored): `VRM1_Constraint_Twist_Sample.vrm` by pixiv Inc., VRM Public License 1.0.
- `models/` also has the user's three VRM 0.x models (2026-12-18); licenses in the local `models/MODELS.md`
  (git-ignored: model names/licenses are the user's, not the repo's). Two don't allow redistribution.

## Road ahead

**Round 3.8 (2026-12-21, built, not tested):** sound packs + picker, per-sound `pitch_vary`/`chance`/`voice` in a pack's sounds.json, kinds `muted`
(pout, played on volume down: while muted she can't be heard) and `unmuted`; voices on alarms/timers/breaks play once before the chime rings; the
music nod. Map per pack: `python3 tools/make_sound_pack.py --list`. Known: no About tab yet (the Amitaro credit is on the Sound tab and in
`assets/sounds/CREDITS.md`). Next: tests of 3.4-3.8 after the user's reset, then Phase 4.

**Round A (2026-12-21, built, not tested; fast mode: only py_compile, no tests run):** sound fixes + per-action backend.
- Each action (sound kind) has a choice: `mode` (off / voice / effect / both), `volume`, `chance` (one roll; a miss plays
  **nothing**, no chime fallback), `cooldown` (default 1.5 s), `voices`, `effects`. Defaults: the pack (its sounds.json
  `"actions"` block + its files, voice or not); the user's choices override per pack in **`~/.config/alice/sound_choices.toml`**
  (`[<pack>.<action>]`, next to settings.toml; not in settings.toml because settings.py rejects unknown keys and keeps one
  line per known key). `Sound.choose(kind, **fields)`, `Sound.reset(kind|None)` ("reset to pack"), `Sound.actions()` (pack / mine / now).
- A voice never plays over a voice still playing (skipped; an alarm's voice stops the old one instead); alarms: the voice once,
  the effect rings **after** it (`"after"` in the ring command).
- New kinds `welcome_back` (おかえり / やっほー; default pack: the chime) and `charger` (off in the private packs; default pack:
  one soft Kenney glass at 0.25). Reactions `welcome_back` and `charger_in` use them.
- Private packs rebuilt (both): no 決定ボタン / メッセージ表示音 clicks anywhere; picked_up a rare surprised voice (25 %); landing off;
  landing_hard voice only; alarm/timer/break voice + Kenney `confirmation_004` at 0.35 (the softest attack of the files there,
  **not a real gentle chime: the user should download one**, see the round's report).
- Library: `sound.library()` scans `~/Music/alice-sounds/` (or `ALICE_SOUND_LIBRARY`; .wav .mp3 .ogg .flac .opus), labels from an
  Amitaro `voice_list_*.txt` if there. Files not in the player's format are converted once, one ffmpeg at a time (nice 10,
  Gio async, never blocking), into `~/.config/alice/sounds/_cache/<sha1 of path+size+mtime>.wav`.
- Preview: `Do "preview_sound PATH"` (D-Bus, docs/actions.md) / `Sound.preview()`: stops the last preview, plays at [sound] volume,
  also in Focus and quiet hours, not when muted. Status `sound` now shows pack, mine, converting.
- Known: hand edits of sound_choices.toml load on the next pack change or restart. The Kenney `landing` thuds in the default pack stay.
  Not done: the UI (Round B), any test.

**Round B (2026-12-21, built, not tested; fast mode: only py_compile / node --check):** the per-action sound picker.
- Hard hits on the screen's walls and ceiling (> 1100 px/s; physics event `hit`) play `landing_hard`, with its cooldown.
- The old `[sound]` switches (picked_up, head_pat, poke, landing, chime) are retired (`settings.RETIRED`): on load a false one
  becomes `mode = "off"` in sound_choices.toml for every pack (landing: + landing_hard; chime: + charger), then its line is
  removed from settings.toml (logged as `settings-upgraded ... retired`, no warning). why_not() no longer reads them.
- Sound tab: groups Touch & motion / Reactions / Timers & alarms (`panel.SOUND_ACTIONS`, widget `sound_actions`, in NOT_ROWS);
  each row: mode pill, ▶ Test (`Sound.test`: one roll, its chance, no cooldown, also in Focus/quiet hours, not muted), Edit.
  Drawer (one open): volume / chance / cooldown, voices + effects as chips (▶, ×), + Pick sounds, Reset to pack. Saved at once.
- Picker: `~/Music/alice-sounds/` read once per panel opening (`sound-library`); search (file, folder, Amitaro label); filters
  Voices / Effects (a folder with voice/lines/セリフ in its name, or an Amitaro label = voice) / This pack (the pack's sounds.json
  `src` files + yours) / All; at most 120 shown. Ticking a voice into an action that was Off/Effect switches it to Voice/Both.
- Host messages: panel-do `sound-actions`, `sound-set` ({kind, fields} or {reset}), `sound-test`, `sound-preview`, `sound-library`;
  back: `sound-actions`, `sound-library`, `sound-said` (a toast).
- The private packs' `src` paths now point at `~/Music/alice-sounds/` (moved from ~/Projects).
- Known: a library file is converted (ffmpeg) the first time it is chosen or previewed: its first Test may say "no file ready yet".
  `sensetest.py` still expects `sound:chime` in some reactions (not run, not checked). paneltest not run.

**Sound fix (2026-12-21, before the merge):** "after Round B most sounds don't play".
- Cause: not the files. `tools/soundcheck.py` (new; no mouse, no sound) resolves, converts and decodes every file of every pack and action, plus
  each private pack's library sources (Japanese mp3 names): 140/140 OK. The silent ones were the packs' **chance rolls** (picked_up 25 %,
  head_pat/poke 50 %) and cooldowns: in the log 43 of 56 pick-ups were silent that way, and the Sound tab's Test rolled the chance too.
- Fixed: Test always plays (no chance roll). The private packs' chances raised (in `~/.config/alice/sounds/<pack>/sounds.json`, old file kept as
  `sounds.json.before-chance`): picked_up 0.7 (cooldown 2), head_pat 0.9, poke 0.8, landing_hard 0.9 (cooldown 2), muted and unmuted 1. Lower them on
  Settings > Sound > Edit. `Sound.prepare()`: every file a pack or sound_choices.toml names (all packs' choices) is checked/converted in the
  background at start and on every pack or choice change (8 header checks per idle moment, one ffmpeg at a time), not on first use.
- Tests: sensetest 162/162 (expectations moved from the chime to the new kinds), hosttest 31/31, acttest 20/20, privacy marker 0 hits.

**Phase 2 is merged (2026-12-20).** Left over from it:
- **`assets/animations/` stays fully git-ignored for now, CC0 clips included** (the user's decision, 2026-12-20). A fresh checkout needs the downloads:
  `DEPENDENCIES.md`, `assets/animations/CREDITS.md`.
- Not tried yet: `./setup.sh`, `./alice check` and hosttest on a fresh clone (best on the other SSD).
- Can wait: the Mixamo clips on the download list (drop to a hang, shimmy), foot IK.

### Phase 3, awareness: the plan (approved by the user 2026-12-20, with changes that are worked in here)

One round at a time. Size: S about half an hour, M about an hour of Claude's time, tests included (estimates); only 3.8 is longer, because of the full test suite.
Every round also: new options on the settings panel, its own automated test, this file updated (and, up to 3.3, costs measured).

**Rule for rounds 3.4-3.7: built in one go** (the user's decision, 2026-12-20, second version; it replaces the earlier "testing rule for rounds 3.4-3.7" with its two test batches)
- Rounds 3.4, 3.5, 3.6 and 3.7 are built one after the other in one run, **without stopping between rounds and without the user testing in between**.
- After **each** round: this file updated (what is done, what is next), commit, push to `phase-3`. If the session ends or is compacted, the next one goes on from this file alone:
  find the first round below that is not marked "built", and build it.
- While building, only fast checks that never touch the mouse or keyboard: `sensetest.py`, `acttest.py`, the privacy marker test (3.4: a song title and a notification text
  with a marker; then search every file she writes: 0 hits), `hosttest.py` where the host changed, and small checks of what changed.
  **Never** `paneltest.py` or anything else that moves the mouse or types. **No** full suite, **no** cost benchmarks (perftest, the CPU runs) until 3.8.
- Stop early only for a real blocker (a missing file, a decision only the user can make).
- When 3.7 is done, do **not** start 3.8: give the user (A) a full report round by round (what was built, what differs from the plan and why, what is rough or unfinished, what to
  download or install, what changed in her settings and the panel) and (B) a test menu (every test that can run now: what it checks, how long, mouse and keyboard or not,
  recommended or not, plus what only the user can check by hand). Then wait: the user picks the tests.
- In **3.8**: `paneltest.py`, the full suite, the cost measurements (perftest, every sense on and off), and the user's big test pass.

**Rules for all rounds**
- **One path.** Every sense feeds `app/alice/senses.py`: events `{what, value, since, weight}` and a `now()` snapshot, the last 200 events, in memory only. Her brain
  reads it now, the AI in Phase 4 reads the same. Reactions go through `act.js` (`do`, `go_to`, `set_mood`; new there: `look` at a place, `say` a line).
- **Privacy.** Window titles, song titles and notification texts are never written to a log or file. They are a private type that the log refuses to write, and a
  test opens a window, plays a song and sends a notification with a marker text, then searches every file she writes for it: 0 hits. (Checked 2026-12-20: today's logs hold none.)
  The same filter covers `error` lines and printed tracebacks (an exception's text can contain a title); the marker test forces such an error as well. What she tells you in a
  notification of her own (after a crash, for example) never contains a title either.
  Apps on `private_apps` (password managers, banking) are only "a private app": no name, no title.
- **Not annoying.** One shared limit for reactions *to senses*, with a cooldown per kind as well. It never touches her life layer (idles, fidgets, glances, breathing) or
  anything you do to her (drag, pat, poke, hold hands). Alarms, timers, the break call, a very low battery and muting her get past it. She does not react while you drag her, while the panel is
  open, or in quiet hours.
- **Fold in, don't duplicate.** What she does already moves into the same system: the wave when you come back, dancing to music, and her night (sleeps 23-7) next to quiet hours:
  one pair of hours with two switches, "she sleeps then" and "she is quiet then", not two clocks.
- **Never waiting.** Nothing may hold up the main loop (the `stalls` count in `./alice check` stays 0): events or short reads, slow things in a thread or their own process.
- Clips first. What exists already: shy sway, nods, groove, stretch, pointing, angry gesture, phone, look around.

**3.1 Memory and crashes (S)** (built 2026-12-20: "Phase 3, round 3.1")
- Resize fix: while the wheel or the slider changes her size, the canvas is scaled with CSS; `renderer.setSize` once, 200 ms after the last change. The stretch is anchored
  at the point that holds her (feet or seat; her hands when she hangs): she must not float, sink or slide off. Her physics and click box use the new size at once.
  Passes when the peak of `memtest.py --resize` (new) stays within 150 MB of what her largest size needs anyway (today: up to 2.4 GB more).
- Memory once a minute in her log: PSS, GPU buffers, systemd's total and peak, size, model. `./alice check` shows the current figures. Read in a thread (23 ms per large process).
- Her page comes back by itself after a crash: same place, same model; after 3 crashes in 5 minutes she stays off and says so in a notification (fixed text, no titles).
- *User tests:* wheel and Size slider, small to large: smooth? sharp again at once when it stops? `./alice check`.

**3.2 The senses, part 1 (M)** (built 2026-12-20: "Phase 3, round 3.2")
- `senses.py` with the cheap ones: Hyprland events (app, how long, opened, closed, workspace), idle time (ext-idle-notify, `idle.py`), battery and charger, CPU temperature, time of day.
- Awareness tab: a switch per sense, private apps, quiet hours (her night's hours, see "Fold in"), and a live list "what she notices now" (on the screen only).
- Two reactions to prove the chain: charger in (happy), battery low (tired, one line).
- The 30-minute idle run goes on in the background while this round is built (no mouse; a second Alice on the screen) and is reported at its checkpoint. GPU buffers grew
  321 -> 353 MB in 4 minutes. If the last 10 minutes add less than 5 MB it has levelled off; if not, finding the cause comes before 3.3.
- *User tests:* the live list while switching apps; unplug and plug in; switch a sense off; add a private app.

**3.3 Reactions and how strongly she interrupts (M)** (built 2026-12-20: "Phase 3, round 3.3")
- `app/defaults/reactions.toml`, plain text: event, condition, action, line, cooldown. Your own file can override it.
- Interaction strength on the Quick tab: **Focus** (at most 1 reaction in 10 minutes, body only, no bubbles, no sounds), **Cozy** (1 in 2 minutes; default), **Playful** (1 in 30 seconds).
  Starting values: tuned in this round's test.
- Reactions: an app opens (looks at it), a long time in one app (stretches, offers a break), coming back (today's wave, moved here), a hot laptop, late at night, many workspace switches.
- *User tests:* an evening of normal work on Cozy, then Playful, then Focus. Too much, too little? Which reaction is annoying?

**3.4 Music titles and notifications (M)** (built 2026-12-20: "Phase 3, round 3.4")
- MPRIS without waiting (today it may hold up the main loop 0.3 s per player): play, pause, song changed. A new song: a short nod or a look.
- Do Not Disturb: while Noctalia's is on, she ignores notifications. Readable (checked): `notification-dnd-status` on the socket `noctalia.py` already talks to answers `on` or `off`.
  Noctalia announces no change, so she asks when a notification arrives; no polling.
- Notifications: she listens along on D-Bus (tried: allowed, Noctalia keeps showing them), on a private connection of its own: `BecomeMonitor` turns a connection into a monitor
  that can do nothing else, so never the one the tray, D-Bus control or MPRIS use. She looks toward it. Only the app and the urgency are kept; the text is dropped at once until
  Phase 4 needs it, and then only if you switch that on. A burst counts as one.
- *User tests:* `notify-send`, a few real ones, five at once; changing songs.

**3.5 Her own sound (M)** (built 2026-12-20: "Phase 3, round 3.5")
- A stream named "Alice" in the mixer, from a small separate player (`pw-cat`; tried: shows as "Alice", can be muted alone). Not GStreamer inside her process: that deadlocked in the trial.
  Latency 20-40 ms, so that a sound does not lag behind her move.
- Sound effects: picked up, head pat, landing, poke, a chime; slight pitch changes; volume, and a switch per kind. Focus and quiet hours: silent (alarms, timers and the break call are not: 3.7).
- Muted -> she notices (covers her mouth, tries to speak, pouts); unmuted -> happy. Volume far down or up: a smaller reaction.
- Open question for the round: a stream that stays open may keep the sound chip awake on battery. Measured then; if so, it closes after a while on battery.
  A closed stream is gone from the mixer, so there is a mute switch in the tray and on the panel as well.
- *User tests:* mute and unmute her in the mixer; each sound; the volume. Needs the sound packs below.

**3.6 Music in two tiers (M)** (built 2026-12-20: "Phase 3, round 3.6")
- Approved by the user, with these rules. She analyses only the allowed music app's **own stream**: never the whole output (voice calls), never the microphone, and only while it plays. When the app
  opens another stream (a new browser tab) she attaches to that one cleanly. Nothing is recorded or stored. Own switch, and the Music tab says honestly what she hears.
- Loudness and bass, about 47 times a second: quiet or calm -> sways or nods, also while sitting; a clear beat -> the full dance. Slow switching, so she doesn't flip. This takes over today's
  "dance to music" (with the switch off she dances as today, whenever an allowed app plays).
- A podcast or a voice is not music: even the gentle sway starts only after a music-like signal (a steady rhythm, or a spectrum like music's). Tested with speech, calm music and a strong beat.
- *User tests:* a calm song, a song with a strong beat, a podcast (no dancing), pause.

**3.7 Alarms, timers, Focus mode (M)** (built 2026-12-20: "Phase 3, round 3.7")
- Tray, right-click, panel and D-Bus: a timer, an alarm, a focus session (25/5, adjustable). She sits quietly on your window, strength is Focus meanwhile; at the break she stretches and calls you.
- Alarms, timers and the break call always make a sound, also in Focus and in quiet hours, unless that is switched off.
- One click on her dismisses a ringing alarm or break call (instead of a poke), but not in the first 1-2 s, so that a click already on its way doesn't.
- Alarms survive a restart (`~/.config/alice/alarms.toml`); one missed while the laptop slept is told when it wakes.
- *User tests:* a 1-minute timer, an alarm, a 2/1-minute focus session, a restart with an alarm set.

**3.8 Wrap-up (M, plus the full test suite)**
- `paneltest.py` (moved here from 3.3; the Quick tab has a new row, the Awareness tab a new button), the full suite, the perftest table with every sense on and off, the cost
  measurements skipped in 3.4-3.7, `setup.sh` and `DEPENDENCIES.md`, docs. Then the user's big test pass of everything, and the user decides about the merge.
- Optional, low priority: `[render] max_texture` (off by default) shrinks large textures when a model loads (Zome holds 920 MB). Pictures before and after, so the loss can be judged.

**What each sense costs** (% of one core; "measured" = on this machine, 2026-12-20)

| Sense | How | Cost |
|---|---|---|
| windows, apps, workspaces | Hyprland's socket, already read | about 0 extra |
| idle time, time of day | a Wayland event (ext-idle-notify, `idle.py`); a clock | about 0 |
| battery, charger | a file, every 15 s | 0.2 ms per read, measured: about 0 |
| CPU temperature | a file, every 15 s | 0.02 ms per read, measured: about 0. The RTX is never asked: that would wake it |
| music: song, play, pause | D-Bus events | about 0 |
| notifications | D-Bus events | about 0 |
| her stream | `pw-cat`, while open | 0.3 % and 8 MB, measured |
| mute, volume | `pactl subscribe`, already running | about 0 extra |
| loudness and beat | 0.07 ms per block, 47 blocks/s | 0.3 % for the sums, measured; with the capture 1-2 % (estimate), only while music plays |
| memory log | once a minute, in a thread | about 0.05 % (from 23 ms per large process, measured) |

Together under 1 % without music. What she does when she reacts costs what any gesture costs (frames), so Playful costs more than Focus.

**New dependencies:** no new system packages. Already installed and now needed: `pipewire` (`pw-cat`), `python-numpy` (3.6), `ffmpeg` (only to import sounds).

**For the user to download**
- Sounds for 3.5 (CC0): **downloaded by the user, 2026-12-20**, in `~/Downloads`: `kenney_interface-sounds.zip` (Kenney "Interface Sounds") and `pop1.ogg` (OpenGameArt "Pop sounds").
  Not touched yet (the user said: not before 3.5). Read the licence inside before using them; unpack in a temp folder; sound files stay git-ignored, like the clips, and get a
  credits file. If they lack a soft thud or a bell, a short list for the user follows in 3.5.
- Mixamo **Yawn**, **Arm Stretching**, **Sad Idle**: downloaded and imported 2026-12-20 (3.3). Yawn and Arm Stretching are in use; **Sad Idle is for 3.5** (when she is muted; it has a
  small leg lift to judge on the models first).

**Not in Phase 3:** screenshots, reading notification texts, the AI, her voice. The blocklist is ready for them.

### Phase 4, mind: the plan (written 2026-12-21, branch `phase-4-mind`; nothing built yet, waits for the user's answers below)

**Fixed already (from Phase 3 notes):** two outputs, two channels. **Body:** the model picks from `docs/actions.md` as tools, made from `ACTIONS` in `act.js`
so list and code can't drift apart; calls go through `host.do`, a refusal goes back to it as text. **Upper body:** `gesture_upper(name)` on `upper.js`, never
interrupts walking, sitting or typing beside you, dropped when her arms are busy. The brain keeps running without the model; the model only adds wishes with
a time limit. A slow or missing answer is never visible in her body. Never waiting: every model call runs off her main loop (`stalls` stays 0).

**Rules for every round:** one round per session, stop for the user's test. Each round: its own mouse-free test (a fake provider, no network, no cost),
the privacy marker test extended to what she *sends*, this file updated, commit, push. Real cloud calls only in the user's tests or with the user's OK
(they cost money). No new system package without asking.

**4.1 Text chat with a cloud model (M)**
- `app/alice/mind.py`: one provider interface (send messages, get `{say, mood}` as structured output, stream the text), two backends: Anthropic and
  OpenAI-compatible (the user picks one, Q1). Runs in a thread; time limit; an error becomes a short line from her, never a stall.
- Chat bubble: a hotkey (default SUPER+ALT+C, checked against your binds first) and Tray > Talk to her open a small text box next to her; her answer
  in the speech bubble she already has (`talk.js`); `mood` -> her face (expressions.json mapping, a default for now).
- `[mind]` settings + a Mind tab: provider, model, on/off, "local only" (4.6), daily cap (Q5), what she may send (Q4), a live "last request" view
  (what was sent, on the screen only).
- Context: a short system prompt (who she is: a default `characters/alice/personality.md`, Q6) + a small snapshot from `senses.now()`, filtered by Q4.
- Privacy: chat text is a private type in her log (like titles); the test sends a marker in the chat and as a window title: not in any file, and the
  title not in the request unless you allowed titles.
- *User test:* a few messages; a wrong key; no network; the cap.

**4.2 Actions from docs/actions.md (M)**
- Tools generated from `ACTIONS` (act.js) at start: name, what it does, arguments; strict schemas. A call goes through `host.do`; a refusal or error
  goes back to the model as the tool's result. Body actions only (walk to, sit, jump, wave, sleep, look at a window, set a timer...): computer
  control is Phase 6 with its permission tiers.
- At most a few calls per answer, each a wish with a time limit; you (drag, poke) and the Focus/quiet rules always win.
- *User test:* "go sit on my terminal", "set a 5 minute timer", "take a nap", something she can't do.

**4.3 Upper-body gestures (M; clips first)**
- Short upper-body clips masked to spine, arms and head: nod, small wave, point at a window, shrug, hand to chin. **Clips first:** find them in the
  packs we have (VRoid, Booth, Mixamo already downloaded); what is missing goes on an exact download list for the user before any code.
- `gesture_upper(name)` on `upper.js` as a tool; blended over walking/sitting, dropped when her arms are busy (hanging, climbing, held).
- *User test:* each gesture while she stands, walks, sits on an edge.

**4.4 Memory in SQLite (M)**
- One file per character, outside the repo: `~/.local/share/alice/memory/<character>.sqlite` (git-ignored anyway). Facts you tell her ("remember
  that..."), plus a rolling summary per conversation, made by the model when a conversation ends. Read back into the prompt: the facts and the
  last few summaries, within a size limit.
- Nothing private goes in by itself: no titles, song titles or notification texts; only what you said or she answered.
- Mind tab: the list of facts, delete one, forget everything. Tools `remember` / `forget`.
- *User test:* tell her a fact, restart, ask about it; delete it.

**4.5 Talking first (M)**
- She may start a conversation on a sense event (back after a while, a long time in one app, late at night, music) or a timer, through the same
  limits as her reactions (`react.js`: strength, cooldowns, quiet hours; Focus = never). Talkativeness slider (0 = never starts). A model call only
  after the limits said yes; the daily cap counts these too.
- *User test:* an evening on Cozy with talkativeness at the default; too much, too little?

**4.6 A small local model (M)**
- Ollama or llama.cpp (ask before installing), a 3-4B model, 4-bit, on the RTX 3050 (her body renders on the iGPU, so CUDA is free). Measure VRAM
  and first-token time; "local only" mode; the local model as the fallback when the cloud is down or the cap is reached. Structured output and
  tools checked on the small model (it may need a simpler tool list).
- *User test:* local only for an evening: good enough?

**4.7 Wrap-up:** full suite, perftest with the mind on and off (idle cost must not change while nobody talks), `setup.sh` / `DEPENDENCIES.md`
(the SDK package, the local runtime), docs, the user's big test, merge decision.

**Questions only the user can answer (before 4.1)** (my recommendation after each)
1. **Cloud provider and model?** Recommended: Anthropic API, Claude Opus 5.5 (`claude-opus-5-5`) at low effort for chat. Cheaper, if you prefer:
   Claude Sonnet 5.5 or Claude Haiku 5.5 (list prices Nov 2026, per million tokens in/out: Opus 5.5 $4/$20, Sonnet 5.5 $2/$10, Haiku 5.5 $0.10/$0.50).
   An OpenAI-compatible provider works too (the backend is provider-agnostic); your call.
2. **Sign-in / key, and where it is stored?** Recommended for this machine: `ant auth login` (a browser sign-in to the Claude Console, separate from
   claude.ai; usage is billed to the Console organization; no key file; the SDK picks it up). Note: Claude Code on this machine keeps its own `/login`;
   if that one ends, Claude Code can switch to this sign-in without asking and bill the Console organization, so run `/login` when Claude Code warns.
   Second choice: an API key in `~/.config/alice/secrets.env` (chmod 600, as CLAUDE.md says). Either way: never in the repo, logs or settings.toml;
   the Mind tab only shows "signed in / key set / none".
3. **Which language does she chat in first?** Recommended: English text now; Japanese with her voice in Phase 5.
4. **Privacy: what may she send to the cloud?** Recommended defaults: what you type; app *class* (not for private apps); time in app, idle time, time of
   day, battery, her mood and what she is doing. **Off unless you switch them on:** window titles, song titles, notification texts. **Never** in Phase 4:
   screenshots (Phase 7), anything from a private app, clipboard. Her log never holds chat text.
5. **A spending limit?** Recommended: a daily cap on cloud requests (e.g. 200 a day; then the local model or a short "I'm tired of talking" line),
   shown on the Mind tab with today's count.
6. **Who is she?** Recommended: I draft a short default `characters/alice/personality.md` (friendly, playful, brief replies, knows she lives on your
   desktop); you edit it. Or you write it yourself.

