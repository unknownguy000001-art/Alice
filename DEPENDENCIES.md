# Dependencies

Everything the project needs on a fresh CachyOS/Arch install. `./setup.sh` checks these and
fetches the project-local pieces; it never installs system packages itself, it prints the
`pacman` command for you to run.

## System packages (pacman)

| Package | Why | Phase |
|---|---|---|
| `hyprland` (0.57.x) | compositor; Lua config, `hyprctl eval`, IPC sockets | all |
| `electron` (44) | stack (a) candidate runtime | 0 |
| `nodejs`, `npm` | three.js / three-vrm, build scripts | 0 |
| `python`, `python-gobject`, `gtk4` | GTK4 controls and stack (b) host | 0 |
| `gtk4-layer-shell` | stack (b): real layer-shell overlay with input regions | 0 |
| `webkitgtk-6.0` | stack (b): WebKit webview inside GTK4 | 0 |
| `godot` (4.8) | stack (c) candidate engine | 0 |
| `grim` | screenshots for testing (later: Level 3 vision) | 0 |
| `mesa`, `vulkan-intel` | iGPU rendering (default) | all |
| `nvidia-utils`, `nvidia-prime` | dGPU for AI work | 4+ |

Already present on the dev machine: hyprland, electron, nodejs/npm, python-gobject, gtk4,
grim, mesa, vulkan-intel, nvidia, nvidia-prime.

## Project-local (fetched by `setup.sh`, git-ignored)

| What | Where | License |
|---|---|---|
| `three@0.187.0`, `@pixiv/three-vrm@3.6.1` | `spike/web/node_modules` | MIT |
| godot-vrm addon (V-Sekai, master) | `spike/godot/_vendor/godot-vrm` | MIT |
| Sample avatar `VRM1_Constraint_Twist_Sample.vrm` (pixiv Inc.) | `models/samples/` | VRM Public License 1.0: everyone may use, redistribution and modification allowed, no credit required |

## Not needed (yet)

- `ydotool`: would allow automated click tests, but needs root/uinput access. Phase 0 uses a manual test instead.
