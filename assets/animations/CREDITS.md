# Animation credits

Animation files are **not committed** (`*.fbx`, `*.vrma` are git-ignored). Each person downloads them into
this folder; this file records where every clip came from and under what terms. Which clip plays for which
of her states: `app/defaults/animations.json`. How they are used and what is still missing: `docs/animations.md`.

Downloaded 2026-12-18 (first Mixamo set) and 2026-12-19 (everything else), by the repo owner, from the
pages below. Archives were unpacked into a temporary folder and only the motion files were kept.

## Packs

| Folder | Source | Author | Terms (from the pack's readme / page) |
|---|---|---|---|
| `vroid/` | [VRMアニメーション7種セット](https://booth.pm/ja/items/5512385) (B1) | pixiv Inc., VRoid Project | free; modifying OK; **no redistribution** in a form the files can be taken out of; commercial use needs the credit "Animation credits to pixiv Inc.'s VRoid Project"; no sexual or significantly violent use |
| `booth/daraten/` | [シンプル座り](https://booth.pm/ja/items/9089908) (B2), [アヒルさん座り待機](https://booth.pm/ja/items/9348298) (B3), [シンプル歩き](https://booth.pm/ja/items/9091581) (B4), [シンプル駆け足](https://booth.pm/ja/items/9095783) (B5), [ジャンプ](https://booth.pm/ja/items/9295129) (B6), [フーとする](https://booth.pm/ja/items/9344044) (B7) | だらてん (AirisuAsbel, daraten.booth.pm) | free; personal and commercial use OK; modifying OK; credit optional; **no redistribution** of the files themselves, changed or not; inside an avatar or asset that is sold or given away only with the credit (motion name, author, shop URL) and never as the motion alone; not against public order, not for politics or religion, not to defame anyone. Terms may change without notice (readme dated 2026-11-03, read again 2026-12-20: the second downloads are byte for byte the same files) |
| `booth/natural_standing_idle.vrma` | [自然な立ち待機モーション VRMA](https://booth.pm/ja/items/8815790) (B8) | 手久野 愛 | free; commercial use OK; no resale |
| `booth/arm_waving.vrma` | [腕をぶんぶんするvrmaモーション](https://booth.pm/ja/items/5819446) (B13) | abegen | free; other terms not stated (treat as: use, don't redistribute) |
| `booth/head_shake.vrma` | [首を振るアニメーション](https://booth.pm/ja/items/6186161) (B14) | あずき物語 | free; other terms not stated (same) |
| `cc0/fm/` | [使いどころに困るモーションセット](https://booth.pm/ja/items/5527394) (B9) | fumi2kick (rerofumi) | **CC0** |
| `cc0/sachi/` | [[CC0] Sachi VRMA 1](https://booth.pm/ja/items/6412084) (B10) | sashii | **CC0** (readme: hand-made and captured with TDPT → BVH → VRMA, "low quality") |
| `cc0/josie/` | [[CC0] retargetingしたVRMアニメーション](https://booth.pm/ja/items/7861818) (B12) | sashii | **CC0** |
| `cc0/ai77/` | [【無料：CC0】VRMA 77個詰合せ](https://booth.pm/ja/items/9262554) (B11) | 長生万屋 | **CC0** per the Booth page; the author says the motions are AI-generated. Sorted here into `idle/ move/ standing/ sitting/ dance/`, file names from the motion descriptions |
| `mixamo/`, `mixamo/gestures/` | [Mixamo](https://www.mixamo.com) (Adobe) | Adobe | free to use in projects, including commercial; the raw files may not be redistributed on their own |

| `cc0/quaternius/ual1/`, `ual2/` | [Universal Animation Library](https://quaternius.com/packs/universalanimationlibrary.html) 1 and 2, Standard (free) editions | Quaternius | **CC0** (License.txt in both zips). 42 + 42 clips, converted from the `_RM` `.glb` files (root motion kept) to `.vrma` with `tools/blender` |
| `cc0/quaternius/edited/` | made from the two above | Quaternius, adapted for Alice | **CC0**. 18 clips; what was changed: `tools/blender/recipes.json` |

| `generated/` | made on this PC with `tools/motiongen` (text to motion) | [Kimodo](https://github.com/nv-tlabs/kimodo) by NVIDIA, model `Kimodo-SOMA-RP-v1.2` ("Licensed by NVIDIA Corporation under the NVIDIA Open Model License"), with the [Qwen adapter](https://github.com/ubaada/kimodo-qwen-adapter) by ubaada | commercial use OK; NVIDIA claims no ownership of outputs. **Not committed**: their first and last frames are poses from Mate Engine clips (© Shiny, below), so Shiny's terms apply to them too |

CC0 clips (everything under `cc0/`) could be committed to this repo; the others must not be. For now everything stays
ignored; the commented line at the end of the clip rules in `.gitignore` switches on tracking for `cc0/` only.

## Mate Engine (converted locally, never committed)

| Folder | Source | Author | Terms |
|---|---|---|---|
| `mate-engine/` | [Mate Engine](https://github.com/shinyflvre/Mate-Engine), folder `Assets/MATE ENGINE - Animations` (Unity humanoid `.anim`) | **Shiny** (Mate Engine) | `LICENSE.md` of the Mate Engine repo, assets section: the assets (including animations) are © 2025 Shiny; **personal, educational or non-commercial use is allowed with attribution to "Shiny"**; no commercial use; no redistributing them separately; no resale |

Animations by **Shiny**, from Mate Engine. Thank you!

How they get here: `./setup.sh` (or `node tools/mate_engine/convert.mjs --src ~/Projects/mate-engine`) reads a
local clone of the Mate Engine repo (outside this repo; only the animation folder is needed, see `setup.sh`) and
writes `.vrma` files into `assets/animations/mate-engine/`. That folder is git-ignored as a whole: the converted
files are Shiny's work and this repo is public, so they must never be committed or shared. Alice uses them on
your machine only, for personal non-commercial use, and credits Shiny here and in the tray menu (About and
credits). Mate Engine's *code* is not used: the converter and all behaviour are written for Alice (the muscle
axes table comes from ShaderMotion, MIT, credited in the converter).

### Mate Engine's avatars (local only)

`tools/mate_engine/avatars.py` (run by `./setup.sh`) copies the three avatars that ship with Mate Engine into
`models/mate-engine/` (git-ignored) after checking each one's VRM licence, and writes `CREDITS.txt` there.
They show up in Tray → Model. All three say "allowed: everyone" and **redistribution prohibited**:

| File | Avatar | Author | Notes |
|---|---|---|---|
| `zome.vrm` | ゾメちゃん | Yorshka | |
| `lazuli.vrm` | ラズリ -Lazuli- | Elychiffon | commercial use not allowed |
| `aldina.vrm` | アルディナ | よるしか船長 | |

## Not usable (kept out or skipped)

| File | Why |
|---|---|
| `booth/daraten/blow_kiss.vrma` | the VRMA loader rejects it ("Invalid path translation"); `blow_kiss_face.vrma` loads |
| `mixamo/gestures/relieved_sigh.fbx` | three.js FBXLoader fails ("Unknown property type") |
| X Bot model in "Gestures Pack Basic.zip" | a character model, not a motion: skipped |
| Unity `.anim` / `.vpdloop` / `.unitypackage` files in the Booth zips | not a format this app reads: skipped (the `.vrma`/`.fbx` copies of the same motions were kept) |

## In use (`app/defaults/animations.json`)

| Her state | Clips (folder/file) |
|---|---|
| idle (cycles every 10–25 s) | booth/natural_standing_idle (main), cc0/sachi/idle05, idle04, 02idle, stand01, cc0/ai77/idle/standing_shyly_hands_clasped…, mixamo/weight_shift |
| walk | booth/daraten/walk_loop |
| gesture (fidgets) | mixamo/look_around, look_over_shoulder, thinking, gestures/happy_hand_gesture; cc0/fm/005_smartphone; cc0/ai77 hand-on-cheek, look-around; cc0/sachi/skirt01, zatu01 (stretch), hima01 (bored); vroid/vrma_06_model_pose |
| emote | vroid/vrma_03_peace_sign, vrma_05_spin; cc0/ai77 clap + small jump, small heart, fist pump, hands near cheeks; cc0/sachi/happy01 |
| greet (wave) | cc0/ai77 big wave, two-hand wave; cc0/sachi/rightwave1; mixamo/waving |
| poke | mixamo/surprised, reacting; cc0/ai77 cover mouth, shy head-scratch |
| poked again and again | mixamo/annoyed_head_shake, shaking_head_no |
| sit on a window edge | mixamo/sitting_idle, sitting_legs_crossed; booth/daraten/sit_idle; cc0/sachi/sit01 |
| seated gestures | mixamo/sitting_laughing, sitting_clap; cc0/sachi/sitwave01 |
| sit on the floor | booth/daraten/duck_sit_idle; cc0/ai77/sitting look-away, smile ×2 |
| asleep on the floor | cc0/ai77/sitting …rest_the (head on knees); mixamo/laying_sleeping (lying down) |
| jump | booth/daraten/jump (sliced: crouch 0.2–0.62 s, air 0.72–0.95 s back and forth, land from 1.0 s) |
| fly / float | cc0/sachi/3airplane01, 3airplane02, 3airplane05; mixamo/flying, floating; Mate Engine Float_v3, Float_2, PET_INTRO_LOOP (all eight in Tray → Do → Fly ▸; their terms: the packs above) |
| climb | mixamo/climbing_up_wall (default), climbing_ladder; optional downloads braced_hang_hop_up, climbing (Tray → Do → Climb ▸) |
| climb down | mixamo/climbing_down_wall (most often); braced_hang (slide, braking); braced_hang_drop (push off) (Tray → Do → Climb down ▸) |
| choices in the Tray → Do menus (played only when picked) | cc0/quaternius: 26 entries from 24 clips, listed by label in `app/defaults/animations.json`; mixamo/female_walk, happy_walk, hanging_idle_knees_up, and hanging_idle / floating while held |
| hang / pull-up | mixamo/hanging_idle (front), braced_hang (at a corner); braced_hang_to_crouch then falling_to_landing from 0.45 s (crouch → stand), freehang_climb (free hang) |
| reactions to what she notices (`app/defaults/reactions.toml`) | mixamo/yawn, arm_stretching; cc0/sachi happy01, the CC0 hand on the cheek, the greet clips, quaternius shake_head_no |
| fall, land, held, sit down/up | mixamo/falling_idle, falling_to_landing, hard_landing, treading_water, stand_to_sit, sit_to_stand, floor_sit_to_stand |

## Mixamo clips

FBX Binary, "Without Skin", 30 fps. File name here ← clip name on Mixamo.

| File | Mixamo clip | Note |
|---|---|---|
| `breathing_idle.fbx` | Breathing Idle | (was the idle before 2026-12-19) |
| `happy_idle.fbx` | Happy Idle | |
| `look_around.fbx` | Look Around | |
| `female_walk.fbx` | Female Walk | (was the walk) a walk choice (Tray → Do → Walk ▸) |
| `walking.fbx` | Walking | not used |
| `happy_walk.fbx` | Happy Walk | a walk choice (Tray → Do → Walk ▸) |
| `bored.fbx` | Bored | not used |
| `weight_shift.fbx` | Weight Shift | |
| `look_over_shoulder.fbx` | Look Over Shoulder | |
| `thinking.fbx` | Thinking | |
| `falling_idle.fbx` | Falling Idle | |
| `falling_to_landing.fbx` | Falling To Landing | from the touch-down frame (0.27 s) |
| `hard_landing.fbx` | Hard Landing | from touch-down (0.57 s) |
| `jump.fbx`, `jumping_up.fbx` | Jump, Jumping Up | not used: the Booth jump is split into parts already |
| `climbing_up_wall.fbx` | Climbing Up Wall | upward drift removed (physics moves her at the clip's own pace); played backwards = "reverse" climb down |
| `climbing_ladder.fbx` | Climbing Ladder | a climb choice (Tray → Do → Climb ▸) |
| `freehang_climb.fbx` | Freehang Climb | onto a top from a free hang (the bar, or `pull_up = "free"`); root motion kept |
| `braced_hang.fbx` | Braced Hang | from 0.56 s: braced at a window corner; slowed down: the slide down a wall |
| `braced_hang_to_crouch.fbx` | Braced Hang To Crouch | pull-up onto a top; root motion kept, placed by contacts (`ledge.js`) |
| `braced_hang_drop.fbx` | Braced Hang Drop | push off from a corner, then a physics fall |
| `braced_hang_shimmy.fbx` | Braced Hang Shimmy | loaded (`shimmy`), not used yet (shimmying along an edge needs physics work) |
| `braced_hang_hop_left.fbx`, `braced_hang_hop_right.fbx` | Braced Hang Hop Left / Right | not used |
| `climbing_down_wall.fbx` | Climbing Down Wall | 2.0 s loop, downward drift removed (physics moves her at the clip's own pace) |
| `braced_hang_hop_up.fbx`, `climbing.fbx` | Braced Hang Hop Up, Climbing | **optional, not downloaded yet**: search these names on Mixamo; `tools/import_clips.py` copies them in from ~/Downloads |
| `hanging_idle.fbx` | Hanging Idle | two hands, body straight |
| `hanging_idle_knees_up.fbx` | Hanging Idle | the other one: knees pulled up (Tray → Do → Hang from an edge ▸) |
| `flying.fbx` | Flying | a fly candidate (Tray → Do → Fly ▸), off by default |
| `floating.fbx` | Floating | |
| `treading_water.fbx` | Treading Water | held (picked up) |
| `sitting_idle.fbx` | Sitting Idle | chair sitting, hands on lap |
| `sitting_legs_crossed.fbx` | Sitting | legs crossed |
| `sitting_idle_floor.fbx` | Sitting Idle | the floor one (not used now: legs straight out looked odd) |
| `sitting_laughing.fbx`, `sitting_clap.fbx` | Sitting Laughing, Sitting Clap | |
| `stand_to_sit.fbx`, `sit_to_stand.fbx` | Stand To Sit, Sit To Stand | |
| `floor_sit_to_stand.fbx` | Standing Up | from floor sitting |
| `laying_sleeping.fbx` | Laying Sleeping | ("Sleeping Idle" wasn't found) |
| `surprised.fbx`, `reacting.fbx` | Surprised, Reacting | |
| `shaking_head_no.fbx`, `annoyed_head_shake.fbx` | Shaking Head No, Annoyed Head Shake | |
| `waving.fbx` | Waving | |
| `having_a_meeting_female.fbx` | Having A Meeting, Female | not used (seated at a table) |
| `yawn.fbx` | Yawn | added 2026-12-20; reactions only (weight 0): low battery, late at night |
| `arm_stretching.fbx` | Arm Stretching | added 2026-12-20; reactions only: the break offer after a long time in one app |
| `sad_idle.fbx` | Sad Idle | added 2026-12-20; for later (3.5: when you mute her); has a small leg lift to judge then |
| `gestures/*.fbx` | Gestures Pack Basic (15 clips: acknowledging, angry gesture, annoyed head shake, being cocky, dismissing gesture, happy hand gesture, hard head nod, head nod yes, lengthy head nod, look away gesture, relieved sigh, sarcastic head nod, shaking head no, thoughtful head shake, weight shift) | only happy_hand_gesture used now; the nods/shakes are for the talking phase |

Incomplete downloads on 2026-12-18 ("Look Around" first try, "Sitting Idle", "Sitting Idle (2)": 0-byte or
`.part`) were replaced by complete copies.
