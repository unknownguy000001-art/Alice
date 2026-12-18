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

All of the above are installed on the dev machine. Phase 1 added no system packages.

## Optional (Phase 0 comparison spikes and tests)

| Package | Why |
|---|---|
| `electron` (44) | stack (a) spike |
| `godot` (4.8) | stack (c) spike |
| `grim` | screenshots when checking poses |
| `wf-recorder` | reproducing the screen-recording frame-rate drop |

## Project-local (fetched by `setup.sh`, git-ignored)

| What | Where | License |
|---|---|---|
| `three@0.187.0`, `@pixiv/three-vrm@3.6.1` | `app/web/node_modules` (and `spike/web/node_modules`) | MIT |
| godot-vrm addon (V-Sekai, master) | `spike/godot/_vendor/godot-vrm` | MIT |
| Sample avatar `VRM1_Constraint_Twist_Sample.vrm` (pixiv Inc.) | `models/samples/` | VRM Public License 1.0: everyone may use, redistribution and modification allowed, no credit required |

## Not needed

- `ydotool`/`wlrctl`: automated input uses `spike/tools/vpointer.py` (Wayland virtual pointer, stdlib only, no root).
- A tray library: the StatusNotifierItem + dbusmenu are implemented on Gio D-Bus in `app/alice/tray.py`.
