# Text to motion (offline)

Makes motion clips for her from a sentence, with NVIDIA's Kimodo and a small Qwen text encoder (so it fits a 6 GB card).
Only for making clips: Alice never needs it, and it never runs while she does.

```
tools/motiongen/setup.sh                                  # once: ~6 GB of downloads, ~10 GB in this folder, nothing system-wide
tools/motiongen/run test                                  # one 3 s clip: does it work?
tools/motiongen/run start stop turn_left turn_right       # the best 3 takes of each -> assets/animations/generated/*.vrma
python3 tools/motiongen/preview.py start stop turn_left turn_right    # films on her -> assets/animations/generated/preview/
```

| File | What it does |
|---|---|
| `generate.py` | the prompts, the constraints, runs Kimodo, scores the candidates on her body, keeps the best |
| `motion.py` | the maths (numpy): her skeleton <-> Kimodo's, planting her feet, scores |
| `preview.py` | joins each take to her real idle and walk and films it, next to what she does today |
| `setup.sh`, `fetch_weights.sh`, `requirements.txt` | the install, pinned |
| `.venv/`, `src/`, `weights/`, `work/` | git-ignored: never commit them |

How a take is made:
1. Her real poses (idle 3 and her walk, `work/poses/*.npz`, from `tools/blender/run edit CLIP --out X.npz`) become full-body
   constraints on the first and last frames. Kimodo makes what is between them; its foot-skate cleanup stays on.
2. Back on her: rotations bone by bone, travel scaled by leg length. The ends are pinned to her exact poses, and planted feet are
   kept in place on her own proportions (her hips give a little where a leg is too short, so no knee locks). Kimodo has no fingers: they go from the first pose's to the last one's.
3. The takes keep their travel and turn (the runtime uses or removes it).

Scores (`work/report.json`, per take): `slide_cm` = how far planted feet drift in all (0 now), `snap` = the fastest limb from one frame to the
next (degrees; her own walk has 11), `fix_cm` = the largest foot correction. The raw candidates stay in `work/raw/`.

Good to know: prompts start with "A person ..." and hold one or two actions; at most 10 s; under 20 constrained frames. "Left" is her
left, which is the right side of the screen. Licences: `assets/animations/CREDITS.md` and `DEPENDENCIES.md`.

## The takes of 2026-12-22

Three each of start, stop, turn_left and turn_right, in `assets/animations/generated/` (git-ignored). To use them in Alice:
- Where her walk loop (1.43 s) goes on after a start take's last frame: 0.82, 1.35, 0.64 s (takes 1, 2, 3). Where it is on a stop take's
  first frame: 0.90, 1.08, 0.18 s. New takes: `walk_phase` in `work/report.json` (for a start, add 0.1 s).
- They keep their travel and their turn: play them with `inPlace: false` or take the travel out and let physics move her, and don't add
  her body yaw on top of a turn.

## Known problems

- `work/report.json` and `work/recipes.json` hold only the last run, and `preview.py` needs the report: film a kind before making another,
  or make them in one run.
- `--quant bf16` fails in Kimodo's cleanup step ("unsupported ScalarType BFloat16"); q4 (the default) works.
- PyTorch 2.16 has no `torch.jit.script`: `compat.py` stands in for it.
- `setup.sh` was run in pieces on the first PC, not yet in one go on a fresh checkout. `work/poses/idle.npz` and `walk.npz` are not made
  by it: export them with `tools/blender/run edit CLIP --out tools/motiongen/work/poses/idle.npz` (idle: `PET_IDLE/PET_IDLE_3.vrma`, walk:
  `PET_LOCOMOTION/walk_cycle_sexy_02_light.vrma`, both in `assets/animations/mate-engine/`).
