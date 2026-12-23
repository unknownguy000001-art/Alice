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
| `libpulse` (`pactl`, `paplay`, `parec`; with `pipewire-pulse`) | dance to music: which apps play audio (`pactl subscribe`, `list sink-inputs`); her own sounds: `paplay` plays her stream, `pactl` sees it muted; her ear: `parec --monitor-stream` reads the music app's own stream (Phase 3) | 2, 3 |
| `python-numpy` | her sound player mixes with it; her ear measures loudness and beat with it (Phase 3) | 3 |
| `ffmpeg` | converts sound files: importing packs (`tools/import_sounds.py`, `tools/make_sound_pack.py`) and, at run time, library and pack files not yet in her player's format (`app/alice/sound.py`) | 3 |

All of the above are installed on the dev machine. Phase 3 made `python-numpy` and `ffmpeg` needed. The screen saver
uses the compositor's `ext_idle_notifier_v1` (Hyprland has it) over its own Wayland connection: no package.

## Optional (Phase 0 comparison spikes and tests)

| Package | Why |
|---|---|
| `electron` (44) | stack (a) spike |
| `godot` (4.8) | stack (c) spike |
| `grim` | screenshots when checking poses (`tools/movetest.py`) |
| `wf-recorder` | recording live tests (`tools/showtest.py`), reproducing the screen-recording frame-rate drop |
| `blender` (4.2+, tested with 5.3.1) | importing and editing animation clips (`tools/blender/`, `tools/import_clips.py`); not needed to run Alice. `setup.sh` adds the **VRM format** add-on (saturday06, MIT) to your Blender user folder |

## Project-local (fetched by `setup.sh`, git-ignored)

| What | Where | License |
|---|---|---|
| `three@0.187.0`, `@pixiv/three-vrm@3.6.1`, `@pixiv/three-vrm-animation@3.6.1` (.vrma clips) | `app/web/node_modules` (and `spike/web/node_modules`) | MIT |
| godot-vrm addon (V-Sekai, master) | `spike/godot/_vendor/godot-vrm` | MIT |
| Sample avatar `VRM1_Constraint_Twist_Sample.vrm` (pixiv Inc.) | `models/samples/` | VRM Public License 1.0: everyone may use, redistribution and modification allowed, no credit required |

## Downloaded by you (not redistributable, git-ignored)

**Animation clips**: `.vrma` files from free Booth packs (VRoid Project, だらてん, CC0 sets) and Mixamo FBX
files, in `assets/animations/`. Most of these may be used but not redistributed, so each person downloads
them: the pack links and folder names are in `assets/animations/CREDITS.md`. Mixamo (free Adobe account):
pick any character, search the clip name, **Download → Format: FBX Binary, Skin: Without Skin, 30 fps,
Keyframe Reduction: none, In Place: off**, and rename the file as in the CREDITS table. `./setup.sh` lists what is missing.
Without them she still works: a state with no clip falls back to another state's clip or a code-made pose.
Which file plays for which state: `app/defaults/animations.json`.

**Quaternius Universal Animation Library 1 and 2** (CC0): the Standard zips from quaternius.com in `~/Downloads`, then
`python3 tools/import_clips.py` (needs Blender; about 5 minutes, once).

**Avatars**: your own `.vrm` files in `models/` (see `models/MODELS.md` locally for their licenses).

## Optional: the text-to-motion tool (`tools/motiongen`, not needed to run Alice)

`tools/motiongen/setup.sh` puts everything into `tools/motiongen/` (git-ignored; ~6 GB to download, ~10 GB on disk). It needs `uv`,
`git`, `gcc` and an NVIDIA card with its driver; Blender and `ffmpeg` for the clips and films. `setup.sh` does not install it.

| What | Size | License |
|---|---|---|
| [Kimodo](https://github.com/nv-tlabs/kimodo) (code, with its C++ foot-skate cleanup; fetches Eigen, MPL-2.0) | ~0.1 GB | Apache-2.0 |
| [`nvidia/Kimodo-SOMA-RP-v1.2`](https://huggingface.co/nvidia/Kimodo-SOMA-RP-v1.2) (the motion model) | 1.13 GB | NVIDIA Open Model License: commercial use OK, NVIDIA claims no ownership of outputs |
| [kimodo-qwen-adapter](https://github.com/ubaada/kimodo-qwen-adapter) (code) and [`ubaada/kimodo-qwen3-0.6b-adapter`](https://huggingface.co/ubaada/kimodo-qwen3-0.6b-adapter) (weights) | 0.07 GB | Apache-2.0 |
| [`Qwen/Qwen3-Embedding-0.6B`](https://huggingface.co/Qwen/Qwen3-Embedding-0.6B) (text encoder; replaces the gated 16 GB Llama 3 one) | 1.21 GB | Apache-2.0 |
| Python 3.12, PyTorch with CUDA and ~100 packages (`tools/motiongen/requirements.txt`) | 3.4 GB | each its own (PyTorch: BSD-3-Clause; the CUDA libraries: NVIDIA's EULA) |

## Optional: her voice (`tools/voice`; without it: subtitles only)

`tools/voice/setup.sh` puts everything into `tools/voice/` (git-ignored; about 2 GB to download, `setup.sh judge` 6 GB more). It needs `uv`, `git` and an NVIDIA card with
its driver. How it works: `docs/voice.md`.

| What | Size | License |
|---|---|---|
| [Irodori-TTS](https://github.com/Aratako/Irodori-TTS) (code, pinned) | small | MIT |
| [`Irodori-TTS-v5-Small-MF`](https://huggingface.co/Aratako/Irodori-TTS-v5-Small-MF) (speaks faster, optional: `setup.sh judge`) | 4.8 GB | MIT |
| [`Irodori-TTS-v5-Small-Quantized`](https://huggingface.co/Aratako/Irodori-TTS-v5-Small-Quantized), int8 (designs her voices and speaks) | 1.4 GB | MIT |
| [`Semantic-DACVAE-Japanese-32dim-Fast-Decoder`](https://huggingface.co/Aratako/Semantic-DACVAE-Japanese-32dim-Fast-Decoder) (codec) | 0.15 GB | MIT |
| [pyopenjtalk-plus](https://github.com/tsukumijima/pyopenjtalk-plus) (the kana, for her lips) | small | MIT |
| Python 3.12, PyTorch 2.16 with CUDA 13 (`tools/voice/requirements.txt`; the same build as `tools/motiongen`) | 3 GB on disk | each its own |
| [`whisper-small`](https://huggingface.co/openai/whisper-small) (only to compare voices: `setup.sh judge`) | 1 GB | Apache-2.0 |

## Not needed

- `ydotool`/`wlrctl`: automated input uses `spike/tools/vpointer.py` (Wayland virtual pointer, stdlib only, no root).
- A tray library: the StatusNotifierItem + dbusmenu are implemented on Gio D-Bus in `app/alice/tray.py`.

## Optional: Mate Engine animations (personal, non-commercial use)

A local clone of [Mate Engine](https://github.com/shinyflvre/Mate-Engine) (only `Assets/MATE ENGINE - Animations` and
`LICENSE.md`, ~800 MB; default place `~/Projects/mate-engine`, or set `MATE_ENGINE_DIR`). `./setup.sh` converts its
clips to `.vrma` in `assets/animations/mate-engine/` (git-ignored) with `tools/mate_engine/convert.mjs` (Node, no
Unity). The clips are © Shiny: personal non-commercial use with attribution, no redistribution. Without them
Alice uses the other clips.

## Downloads for her sounds (Phase 3)

`kenney_interface-sounds.zip` (Kenney, "Interface Sounds", CC0: https://kenney.nl/assets/interface-sounds) in `~/Downloads`, then
`python3 tools/import_sounds.py` (setup.sh does it). Without it she makes no sounds and everything else works.

## Fonts in the repo

`app/web/fonts/`: her handwriting, Caveat (English) and Yomogi (Japanese, a subset), both under the SIL Open Font License 1.1; each licence lies beside its file.
