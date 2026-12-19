# Animation sources: research (2026-12-19) and download list

## What makes Mate Engine feel alive

Read from its public repo (github.com/shinyflvre/Mate-Engine, Unity). Ideas only: its code is AGPL-3.0
plus a custom licence, and none of it is copied here.

1. **The idle never stops.** About 20 long motion-captured idle clips (`PET_IDLE_*`, `UPDATE_2/*`). A new one
   is picked every ~12 s and blended in over **3 s** (a blend tree driven by an index parameter). There are
   also separate idle sets for sitting (`PET_SIT_01..07`, `WINDOW_LAY_*` lying on a window top) and peeking
   from screen edges (`PET_HIDE_SHOW_LOOP_LEFT/RIGHT`). Alice's idle *stops* the clip after 4 s to save CPU:
   that is the biggest single reason she looks dead next to it.
2. **Mouse tracking** (`AvatarMouseTracking.cs`): head follows the cursor within ±45° yaw / ±30° pitch,
   eyes within ±12°, and the spine ±15° spread over chest (0.8) and upper chest (0.6), each smoothed every
   frame and blended over the clip.
3. **Sway** (`AvatarSwayController.cs`): a damped spring (2.6 Hz, damping 0.35) turns drag/window velocity
   into a lean (up to 25° sideways, 12° forward), with arms and legs lagging behind. Hair and skirt spring
   bones react because the body really moves.
4. **A face layer** separate from the body: idle face, drag face, hover face, happy face.
5. Reactions to the cursor hovering over her (`HoverReaction`), sleep after inactivity, dance to music.

**Can its animation files be reused? Yes, for personal non-commercial use (corrected 2026-12-19).** The first
read of the repo missed `LICENSE.md` at its root (MateEngine Pro License v2.1 for the code, plus an assets
section): the assets, animations included, are © 2025 Shiny, and "Personal, educational, or non-commercial use
is allowed, but attribution to the original author ("Shiny") is required"; no commercial use, no separate
redistribution. So Alice converts them locally (`tools/mate_engine/convert.mjs`, no Unity needed: Unity's muscle
space is computed directly), never commits them, and credits Shiny (`assets/animations/CREDITS.md`, tray menu).
Mate Engine's code stays out (its licence would apply to Alice); its behaviour is re-implemented.

## Formats Alice will read

- **.vrma** (VRM Animation, made for VRM characters): via `@pixiv/three-vrm-animation` (MIT, npm, fetched by
  `setup.sh`, no system package). Preferred.
- **.fbx**: Mixamo (as now). Booth FBX files made for Unity Humanoid / VRoid bones can be mapped too.
- Not usable: Unity `.unitypackage`/`.anim` (most VRChat motions on Booth), so those are left out.

## Download list (3-4 candidates per job)

Download everything into `~/Downloads` as it comes (zips are fine). I'll sort it, render each one on all your
models and pick per job. Mixamo settings as before: **FBX Binary, Without Skin, 30 fps, Keyframe Reduction:
none, In Place unchecked**. I can't log in to Mixamo, so its titles below are from memory: if one is missing,
take the nearest title from the same search.

Licence key: **CC0** = public domain (could even go in the repo). **Free, credit optional** = use and modify
freely, don't redistribute the file itself (stays git-ignored, like the Mixamo files).

### Booth packs (free, ¥0, need a pixiv/Booth login)

| # | Item | Link | What's in it | Licence |
|---|---|---|---|---|
| B1 | VRMアニメーション7種セット (.vrma), VRoid Project (official) | https://booth.pm/ja/items/5512385 | full-body show, greeting, peace sign, shoot, spin, model pose, squat | free; modify OK; no redistribution; credit for commercial use |
| B2 | 【無料】シンプル座りモーション, だらてん | https://booth.pm/ja/items/9089908 | sitting idle (.vrma + .fbx) | free, credit optional, no redistribution |
| B3 | 【無料】アヒルさん座りの待機モーション, だらてん | https://booth.pm/ja/items/9348298 | duck-sit (floor) idle, 8 s loop | same |
| B4 | 【無料】シンプル歩きモーション, だらてん | https://booth.pm/ja/items/9091581 | walk loop | same |
| B5 | 【無料】シンプル駆け足モーション, だらてん | https://booth.pm/ja/items/9095783 | jog loop | same |
| B6 | 【無料】ジャンプモーション, だらてん | https://booth.pm/ja/items/9295129 | jump, plus split start / air loop / land | same |
| B7 | 【無料】フーとするモーション, だらてん | https://booth.pm/ja/items/9344044 | blow a kiss (+ face version) | same |
| B8 | 【無料】自然な立ち待機モーション VRMA, 手久野 愛 | https://booth.pm/ja/items/8815790 | natural standing idle with small waves / looks | free, commercial OK, no resale |
| B9 | 使いどころに困るモーションセット, fumi2kick | https://booth.pm/ja/items/5527394 | 8: pose, kneel, step stool, hello, phone, drinking, cheering, startled | **CC0** |
| B10 | [CC0] Sachi VRMA 1, sashii | https://booth.pm/ja/items/6412084 | hand-made + mocap VRMA set (56 MB; contents not listed) | **CC0** |
| B11 | 【無料：CC0】VRMA 77個詰合せ, 長生万屋 | https://booth.pm/ja/items/9262554 | 77 VRMA (AI-generated per the author; quality unknown) | **CC0** |
| B12 | [CC0] retargetingしたVRMアニメーション, sashii | https://booth.pm/ja/items/7861818 | Walk, SlowRun, Run | **CC0** |
| B13 | 腕をぶんぶんするvrmaモーション, abegen | https://booth.pm/ja/items/5819446 | arm waving | free (other terms not stated) |
| B14 | 首を振るアニメーション, あずき物語 | https://booth.pm/ja/items/6186161 | head shake | free (other terms not stated) |

### Per job

| Job | Candidates |
|---|---|
| Standing idle (loops that never freeze) | B8 natural idle · B10/B11 (whatever idles they hold) · Mixamo **Bored**, **Weight Shift** · (have: breathing_idle, happy_idle) |
| Idle fidgets / gestures | B1 show full body + model pose · B9 hello, phone, drinking · Mixamo **Look Over Shoulder**, **Thinking** · (have: look_around) |
| Walk | B4 simple walk · B12 Walk / SlowRun · Mixamo **Walking**, **Happy Walk** · (have: female_walk) |
| Sit on a window edge (legs over the front) | B2 simple sit · Mixamo **Sitting Laughing**, **Sitting Clap** (fidgets while seated) · (have: sitting_idle, sitting_legs_crossed) |
| Sit on the floor | B3 duck-sit · (have: sitting_idle_floor) · B10/B11 if they have one |
| Sleep / lie down | Mixamo **Sleeping Idle**, search "laying" / "lying" for a lying-down idle · procedural (sit-sleep with head droop, as now) |
| Jump | B6 (start / air / land) · Mixamo **Jump**, **Jumping Up** |
| Fall + land | B6 air loop + land · (have: falling_idle, falling_to_landing, hard_landing) |
| Climb a window side | Mixamo **Climbing Up Wall**, **Freehang Climb**, **Climbing Ladder** |
| Hang + pull up | Mixamo **Braced Hang**, **Braced Hang To Crouch** (pull-up), **Hanging Idle** variants (have 2) |
| Fly / float | **procedural on a base pose** (lean into the direction, legs trailing, skirt and hair driven by the sway spring) · bases to try: Mixamo **Flying** (this is the "lying" pose you saw: it's a Superman-style flight pose, fine for fast flight), have floating, treading_water |
| Held / dragged | procedural sway (spring lag, legs dangling) on a base: have treading_water, falling_idle · Mixamo **Hanging Idle** as a base |
| Poke / startled reaction | B9 startled (gatan) · B14 head shake · Mixamo **Shaking Head No** · (have: surprised, reacting) |
| Wave / greet | B1 greeting · B13 arm waving · B9 hello · Mixamo **Waving** |
| Happy / cute emotes | B1 peace sign, spin · B7 blow kiss · (have: happy_idle) |

Searched and not usable: free Booth sleep/float/hover motions (VRChat `.unitypackage`/`.anim` only), Mate
Engine's clips (no licence), Bandai Namco motion dataset (non-commercial, BVH, research-oriented).

## Life layer (to build after the downloads, independent of clips)

- Idle keeps playing at a reduced frame rate instead of freezing, and changes clip every 10-20 s with a
  2-3 s blend. A `liveliness` setting trades CPU for life (estimate: 5-8% CPU idle at 20-24 fps, against
  3.4% now; to be measured).
- Cursor following: head, eyes and spine as above (the host sends the cursor position from Hyprland
  `j/cursorpos`, a few times a second, interpolated in the page).
- Fidgets: small random weight shifts, glances, blinks with eye darts, every few seconds.
- Sway spring on drag, throw, riding a window and walking starts/stops; hair/skirt spring bones follow it.
- Face layer: expressions per state (dragged, poked, sleepy, happy) that blend with the body.
