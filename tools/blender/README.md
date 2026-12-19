# Blender tools for animation clips

Headless (no window): `tools/blender/run <tool> [arguments]`, `-h` for each tool's help.

| Tool | What it does |
|---|---|
| `convert` | FBX or GLB clips (Mixamo, Unreal-style / Quaternius skeletons) → `.vrma` on a VRM rig; `--list`, one `--clip`, or `--all` |
| `edit` | change a clip: trim, find the best loop, make it loop, mirror, speed, turn bones (all along or for a moment), calm bones, take bones from another clip, shift the hips, smooth; `--info` prints what is in it |
| `sheet` | a contact sheet (PNG) of clips on one of your models: front, side, back or three-quarter view, with a wall for climbing clips |
| `check` | does this PC's Blender import every model and write/read `.vrma` correctly? (`--models`) |

```
tools/blender/run check --models
tools/blender/run convert ~/Downloads/some.fbx --out assets/animations/mixamo/some.vrma
tools/blender/run edit in.vrma --trim 0.4:2.1 --loop 0.3 --rotate "head=-10,0,0@0.5:1.2" --out out.vrma
tools/blender/run sheet out.vrma --model models/x.vrm --view side,front --edge 1.0 --out /tmp/sheet.png
```

Needs Blender 4.2 or newer (`sudo pacman -S blender`, tested with 5.3.1) and the **VRM format** add-on by saturday06 (MIT),
which `setup.sh` installs into your Blender user folder:
`blender --online-mode --command extension install --sync --enable vrm`.

Notes:
- Where results go: an edited clip stays in the folder of the pack it came from (`…/edited/`), because it keeps that pack's
  licence. Only clips made from CC0 sources may be under `assets/animations/cc0/`.
- Clips are handled as rotations from a T-pose, so a source whose rest pose isn't a T-pose gets a warning (its arms would be off).
- Importing a model takes ~20 s, so each one is kept as a `.blend` in `~/.cache/alice/blender/` (delete it any time).
- `ALICE_BLENDER_LOG=1` shows Blender's own output.
- The sheets draw the bare pose: hair and skirt don't swing there. `tools/clipsheet.py` draws with Alice's own renderer.
