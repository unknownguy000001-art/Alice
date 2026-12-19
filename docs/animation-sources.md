# Animation sources: research (2026-12-19) and download list

## What makes Mate Engine feel alive

Read from its public repo (github.com/shinyflvre/Mate-Engine, Unity). Ideas only: its code is under the
MateEngine Pro License v2.1 (`LICENSE.md`; corrected 2026-12-19, the first read wrongly said AGPL-3.0), and none
of it is copied here. The full feature-by-feature comparison is `docs/mate-engine-parity.md`.

1. **The idle never stops.** About 20 long motion-captured idle clips (`PET_IDLE_*`, `UPDATE_2/*`). A new one
   is picked every **10 s** and blended in over **1 s** (a blend tree driven by an index parameter; corrected
   from the Animator Controller: the first read said ~12 s / 3 s). There are
   also separate idle sets for sitting (`PET_SIT_01..07`, `WINDOW_LAY_*` lying on a window top) and peeking
   from screen edges (`PET_HIDE_SHOW_LOOP_LEFT/RIGHT`). Alice's idle *stops* the clip after 4 s to save CPU:
   that is the biggest single reason she looks dead next to it.
2. **Mouse tracking** (`AvatarMouseTracking.cs`): head follows the cursor within ±45° yaw / ±30° pitch,
   eyes within ±12°, and the spine ±15° spread over chest (0.8) and upper chest (0.6), each smoothed every
   frame and blended over the clip.
3. **Sway** (`AvatarSwayController.cs`): a damped spring turns drag/window velocity into a lean, with arms
   and legs lagging behind. Corrected: 2.6 Hz / damping 0.35 / 25° are only the script's defaults; the
   avatars in `Mate Engine Main.unity` use **0.75 Hz, damping 0.5, 1° per px/frame, up to 45°** sideways
   and 20° forward (one other object uses 1 Hz / 0.35). Hair and skirt spring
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

## Fly clips (Tray → Do → Fly ▸, round 4)

Eight candidates to compare live; the tray choice is saved as `avatar.fly_clip`. The default (no choice)
picks among the weighted ones: Sachi 01 (weight 2) and Sachi 02.

| Label in the tray | File | Source | Licence | Notes |
|---|---|---|---|---|
| Airplane, arms out (Sachi 01, CC0) | `cc0/sachi/3airplane01.vrma` | [[CC0] Sachi VRMA 1](https://booth.pm/ja/items/6412084), sashii | **CC0** | upright, arms out: the default |
| Airplane, gliding (Sachi 02, CC0) | `cc0/sachi/3airplane02.vrma` (from 1.5 s) | same pack | **CC0** | calmer glide |
| Airplane 05 (Sachi, CC0) | `cc0/sachi/3airplane05.vrma` | same pack | **CC0** | off by default (weight 0) |
| Superhero (Mixamo: Flying) | `mixamo/flying.fbx` | [Mixamo](https://www.mixamo.com) "Flying" | Mixamo terms: free in projects incl. commercial, no redistributing the raw file | horizontal Superman pose; off by default |
| Floating (Mixamo) | `mixamo/floating.fbx` | Mixamo "Floating" | Mixamo terms (same) | slow, upright; also the hover fallback |
| Float v3 (Mate Engine) | `mate-engine/U_MOTIONS/Float_v3.vrma` | Mate Engine, Shiny | © Shiny: personal non-commercial use with credit, local only | only if the Mate Engine clone is present |
| Float 2 (Mate Engine) | `mate-engine/U_MOTIONS/Float_2.vrma` | Mate Engine, Shiny | same | same |
| Intro float (Mate Engine) | `mate-engine/PET_INTRO/PET_INTRO_LOOP.vrma` | Mate Engine, Shiny | same | also the hover loop (`float`) when present |

None of these files are committed: CC0 ones could be, but `assets/animations/` stays ignored as a whole. Each
is listed with its source in `assets/animations/CREDITS.md`.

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
| Climb down (round 5 search) | Mate Engine: no climbing or hanging clips at all (its 162 `.anim` files checked). VRoid Hub / VRoid motion packs: none (the official VRMA packs are poses, greetings, dances). Booth: no free VRMA/FBX climb-down found (searches "クライミング", "壁 登る", "climb"; only paid VRChat `.anim` gimmicks). Free CC0 VRMA sets (ai77, sachi, fm): none. Mixamo: the library has climbing clips beyond the ones here; search **Climbing Down Wall** (not verified: needs a Mixamo login). Until one is downloaded she climbs down by sliding (Braced Hang slowed, braking with her hands), letting go (Braced Hang Drop, or a plain fall from a front hang) or the climb clip backwards — all three in Tray → Do → Climb down ▸. Licences: Mixamo = free to use in projects, not to redistribute as files (git-ignored, downloaded by you). |
| Hang + pull up | Mixamo **Braced Hang**, **Braced Hang To Crouch** (pull-up), **Hanging Idle** variants (have 2) |
| Fly / float | a clip per phase (take-off, cruise, landing) plus a lean along the flight path; see "Fly clips" above for the eight candidates and their licences |
| Held / dragged | procedural sway (spring lag, legs dangling) on a base: have treading_water, falling_idle · Mixamo **Hanging Idle** as a base |
| Poke / startled reaction | B9 startled (gatan) · B14 head shake · Mixamo **Shaking Head No** · (have: surprised, reacting) |
| Wave / greet | B1 greeting · B13 arm waving · B9 hello · Mixamo **Waving** |
| Happy / cute emotes | B1 peace sign, spin · B7 blow kiss · (have: happy_idle) |

Searched and not usable: free Booth sleep/float/hover motions (VRChat `.unitypackage`/`.anim` only), Mate
Engine's clips (wrongly thought unlicensed at first: they are usable locally, see above), Bandai Namco motion dataset (non-commercial, BVH, research-oriented).

## Life layer (to build after the downloads, independent of clips)

- Idle keeps playing at a reduced frame rate instead of freezing, and changes clip every 10-20 s with a
  2-3 s blend. A `liveliness` setting trades CPU for life (estimate: 5-8% CPU idle at 20-24 fps, against
  3.4% now; to be measured).
- Cursor following: head, eyes and spine as above (the host sends the cursor position from Hyprland
  `j/cursorpos`, a few times a second, interpolated in the page).
- Fidgets: small random weight shifts, glances, blinks with eye darts, every few seconds.
- Sway spring on drag, throw, riding a window and walking starts/stops; hair/skirt spring bones follow it.
- Face layer: expressions per state (dragged, poked, sleepy, happy) that blend with the body.
