# Dependencies

Everything the project needs on a fresh CachyOS/Arch install. `./setup.sh` checks these and
fetches the project-local pieces; it never installs system packages itself, it prints the
`pacman` command for you to run.

## System packages (pacman): needed to run Alice

| Package | Why | Phase |
|---|---|---|
| `hyprland` (0.57.x) | compositor; Lua config, IPC sockets (platforms, screencast events) | all |
| `python`, `python-gobject`, `python-cairo` | the host (GTK, D-Bus tray, input region) | 1 |
| `gtk4` | host toolkit | 1 |
| `gtk4-layer-shell` | the overlay is a layer surface: real input regions (click-through) | 1 |
| `webkitgtk-6.0` | runs the three.js / three-vrm page | 1 |
| `nodejs`, `npm` | fetch three.js / three-vrm, generate `index.html` | 1 |
| `mesa`, `vulkan-intel` | iGPU rendering (default) | all |
| `nvidia-utils`, `nvidia-prime` | dGPU for AI work | 4+ |

All of the above are installed on the dev machine. Phases 1 and 2 added no system packages.

## Optional (Phase 0 comparison spikes and tests)

| Package | Why |
|---|---|
| `electron` (44) | stack (a) spike |
| `godot` (4.8) | stack (c) spike |
| `grim` | screenshots when checking poses (`tools/movetest.py`) |
| `wf-recorder` | reproducing the screen-recording frame-rate drop |

## Project-local (fetched by `setup.sh`, git-ignored)

| What | Where | License |
|---|---|---|
| `three@0.187.0`, `@pixiv/three-vrm@3.6.1` | `app/web/node_modules` (and `spike/web/node_modules`) | MIT |
| godot-vrm addon (V-Sekai, master) | `spike/godot/_vendor/godot-vrm` | MIT |
| Sample avatar `VRM1_Constraint_Twist_Sample.vrm` (pixiv Inc.) | `models/samples/` | VRM Public License 1.0: everyone may use, redistribution and modification allowed, no credit required |

## Downloaded by you (not redistributable, git-ignored)

**Animation clips** (Phase 2): Mixamo FBX files in `assets/animations/mixamo/`. Mixamo's terms allow using
them in projects but not redistributing the raw files, so each person downloads them (free Adobe account,
mixamo.com): pick any character, search the clip name, **Download → Format: FBX Binary, Skin: Without Skin,
30 fps, Keyframe Reduction: none**, and rename the file as in the table in `assets/animations/CREDITS.md`.
`./setup.sh` lists the ones that are missing. Without them she still works, with code-made poses
(stiffer). Which file plays for which state: `app/defaults/animations.json`.

**Avatars**: your own `.vrm` files in `models/` (see `models/MODELS.md` locally for their licenses).

## Not needed

- `ydotool`/`wlrctl`: automated input uses `spike/tools/vpointer.py` (Wayland virtual pointer, stdlib only, no root).
- A tray library: the StatusNotifierItem + dbusmenu are implemented on Gio D-Bus in `app/alice/tray.py`.
