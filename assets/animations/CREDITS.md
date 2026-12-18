# Animation credits

Animation files are **not committed** (`*.fbx`, `*.vrma` are git-ignored). Each person downloads them
into this folder; this file records where every clip came from and under what terms.

| File | Source | Clip name at the source | License / terms | Downloaded |
|---|---|---|---|---|
| `mixamo/*.fbx` | [Mixamo](https://www.mixamo.com) (Adobe) | see the table below | Mixamo terms: free to use in projects, including commercial; the raw files may not be redistributed on their own | 2026-12-18 |

## Mixamo clips in use

All downloaded as FBX Binary, "Without Skin", 30 fps. File name here ← clip name on Mixamo. Where Mixamo
has several clips with the same name, the note says which one it is.

| File | Mixamo clip | Used for | Note |
|---|---|---|---|
| `breathing_idle.fbx` | Breathing Idle | idle (standing) | 9.9 s, seamless loop |
| `happy_idle.fbx` | Happy Idle | idle variant | |
| `look_around.fbx` | Look Around | idle variant | 13.3 s |
| `female_walk.fbx` | Female Walk | walk | in place |
| `falling_idle.fbx` | Falling Idle | fall | |
| `falling_to_landing.fbx` | Falling To Landing | land (normal) | used from the touch-down frame (0.27 s) |
| `hard_landing.fbx` | Hard Landing | land (hard) | used from touch-down (0.57 s); forward root motion removed |
| `hanging_idle.fbx` | Hanging Idle | hang | two hands, body straight, 4.7 s |
| `hanging_idle_knees_up.fbx` | Hanging Idle | hang variant | the other "Hanging Idle": knees pulled up |
| `sitting_idle.fbx` | Sitting Idle | sit on a window edge | chair sitting (hips ~62 cm), hands on lap |
| `sitting_legs_crossed.fbx` | Sitting | sit variant | chair sitting, legs crossed |
| `sitting_idle_floor.fbx` | Sitting Idle | sit on the ground | the floor-sitting "Sitting Idle" (hips ~14 cm) |
| `stand_to_sit.fbx` | Stand To Sit | stand → sit on an edge | |
| `sit_to_stand.fbx` | Sit To Stand | sit on an edge → stand | |
| `floor_sit_to_stand.fbx` | Standing Up | sit on the ground → stand | starts from the floor-sitting pose |
| `floating.fbx` | Floating | float / fly | |
| `treading_water.fbx` | Treading Water | held (picked up: legs kick, arms paddle) | |
| `reacting.fbx` | Reacting | poke reaction (variant) | |
| `surprised.fbx` | Surprised | poke reaction | |

Mapping from her states to these files: `app/defaults/animations.json`.

## Wanted next (not downloaded yet)

She works without these (code-made poses); with them the moves look better. Same download settings.

| File | Mixamo clip | For |
|---|---|---|
| `climbing_up_wall.fbx` | Climbing Up Wall | climbing window sides (already listed in `animations.json`; plays as soon as the file exists) |
| | Jump, Sleeping Idle, Braced Hang To Crouch | jump take-off, lying-down sleep, pull-up from a hang (need code changes to use) |

Downloaded 2026-12-18 but **incomplete** (0-byte files or `.part` leftovers): the Mixamo downloads of
"Look Around" (first try), "Sitting Idle" and "Sitting Idle (2)". Complete copies of "Look Around" and of
two "Sitting Idle" clips came later, so nothing in use is missing.
