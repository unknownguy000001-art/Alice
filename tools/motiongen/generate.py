#!/usr/bin/env python3
"""Make motion clips for her from text, offline, with NVIDIA Kimodo (never while Alice runs: it wants the graphics card).

    tools/motiongen/run test                                 # one 3 s clip, no constraints: does it all work?
    tools/motiongen/run start stop turn_left turn_right      # candidates, scored on her body; the best 3 of each are kept
        [--model models/x.vrm] [--quant q4|bf16] [--keep 3] [--seed 1] [--steps 100]

What it does: her real idle and walk poses (work/poses/*.npz) become full-body constraints at the start and end; Kimodo makes the
motion between them, with its foot-skate cleanup on; motion.py brings it back onto her, pins the ends to her exact poses and plants
her feet on her own proportions. Results: work/takes/*.npz, and work/recipes.json, which `tools/blender/run edit --batch` turns
into assets/animations/generated/*.vrma (the `run` script does both)."""
import argparse, json, os, sys, time
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE)); W = os.path.join(HERE, 'work')
os.environ.update(HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1', CHECKPOINT_DIR=os.path.join(HERE, 'weights'), TOKENIZERS_PARALLELISM='false')
sys.path[:0] = [HERE, os.path.join(HERE, 'src', 'kimodo-qwen-adapter')]
import numpy as np  # noqa: E402
import motion as M  # noqa: E402

YAW = 1.1                                    # how far she turns to walk (radians; yawFor in app/web/js/main.js)
PROMPT = {'test': 'A person stands relaxed, then waves hello with the right hand.',
          'start': 'A person standing still starts walking forward at a relaxed pace.',
          'stop': 'A person walking forward at a relaxed pace slows down and comes to a stop, standing still.',
          'turn_left': 'A person standing in place turns to the left with small steps, then stands still.',
          'turn_right': 'A person standing in place turns to the right with small steps, then stands still.'}


def plan(kind, idle, walk, speed, lower=0.0):
    """The candidates of a kind: [{frames, keys: [(frame indices, clip on her, placed in the world)], note}]. speed: hips heights a second.
    idle: raised so that her feet are on the floor (main); lower: how much, taken off again for the ends she really has."""
    out = []; put = lambda c, z: M.Clip(c.rot, c.hips + np.stack([0 * z, 0 * z, z], -1), 30)  # noqa: E731
    if kind == 'test': return [{'frames': 90, 'keys': [], 'note': 'test'}]
    if kind in ('start', 'stop'):
        for lag in (0.55, 0.7, 0.85):                              # how much ground the change of pace costs her (seconds of walking)
            for ph in range(8):
                n, t0 = 60, ph / 8 * walk.duration; d = speed * ((n - 1) / 30 - lag); i = np.arange(3); j = np.arange(4)
                if kind == 'start':
                    keys = [(i, idle.at(i / 30)), (n - 4 + j, put(walk.at(t0 + j / 30, True), d + speed * (j - 3) / 30))]
                else:
                    keys = [(j, put(walk.at(t0 + j / 30, True), speed * j / 30)), (n - 3 + i, put(idle.at(i / 30), np.full(3, d)))]
                out.append({'frames': n, 'keys': keys, 'low': (lower, 0) if kind == 'start' else (0, lower), 'note': f'lag {lag} phase {ph}/8', 'group': ph, 't0': t0, 'travel': d})
        return out
    s = 1 if kind == 'turn_left' else -1                            # her left = +X = the right side of the screen
    for n in (39, 48, 57):
        for k in range(8):
            i = np.arange(3); out.append({'frames': n, 'keys': [(i, idle.at(i / 30)), (n - 3 + i, idle.at(i / 30).turned(s * YAW))], 'low': (lower, lower), 'note': f'{n} frames, seed {k}', 'group': n})
    return out


def finish(kind, c, contact, job, rig):
    """A raw take on her -> (finished clip, scores)."""
    s = {}; raw = c
    if job['keys']:
        first, last = job['keys'][0][1].at(0), job['keys'][-1][1]; last = last.at(last.duration)
        for k, d in ((first, job['low'][0]), (last, job['low'][1])): k.hips = k.hips - [0, d, 0]
        s['ends_deg'] = float(max(np.mean([M.qangle(c.rot[b][e], k.rot[b][0]) for b in M.BODY if b in k.rot]) for e, k in ((0, first), (-1, last))))
        s['ends_cm'] = float(100 * rig.h * max(np.linalg.norm(c.hips[0] - first.hips[0]), np.linalg.norm(c.hips[-1] - last.hips[0])))
        c = M.pin_ends(c, first, last)
    s['slide_raw_cm'] = 100 * M.slide(raw, rig, contact)[0]
    c, fix = M.plant(c, rig, contact); s['fix_cm'] = 100 * fix
    s['slide_cm'], s['slide_top'] = 100 * M.slide(c, rig, contact)[0], M.slide(c, rig, contact)[1]
    s['rough'], s['snap'], s['snap_raw'] = M.jerk(c, rig), M.snap(c), M.snap(raw)
    h = np.degrees(M.heading(c)); s['heading'] = [round(float(h[0])), round(float(h[-1]))]
    if kind.startswith('turn'): s['steps'] = min(sum(1 for a, b in M.runs(~contact[x]) if b - a >= 3) for x in M.SIDES)
    v = np.gradient(c.hips[:, 2]) * 30; s['back'] = float(max(0, -v.min())) if kind in ('start', 'stop') else 0.0
    return c, s


def cost(kind, s):
    """Lower is better: smooth, close to her poses before any fixing, little to correct in the feet, both feet stepping round in a turn."""
    return s['rough'] / 1500 + max(0, s['snap'] - 11) / 4 + s['fix_cm'] / 6 + s.get('ends_deg', 0) / 8 + s.get('ends_cm', 0) / 6 + s['slide_cm'] / 4 + s['back'] * 4 + (3 if s.get('steps', 1) < 1 else 0)


def main():
    ap = argparse.ArgumentParser(prog='tools/motiongen/run', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('kinds', nargs='+', choices=list(PROMPT)); ap.add_argument('--model', default='models/mate-engine/aldina.vrm')
    ap.add_argument('--quant', default='q4', choices=['q4', 'bf16']); ap.add_argument('--keep', type=int, default=3)
    ap.add_argument('--seed', type=int, default=1); ap.add_argument('--steps', type=int, default=100); ap.add_argument('--batch', type=int, default=12)
    a = ap.parse_args()
    import torch
    import compat  # noqa: F401
    from kimodo.constraints import EndEffectorConstraintSet, FullBodyConstraintSet
    from kimodo.model.load_model import load_model
    from kimodo_qwen_encoder import QwenKimodoEncoder, quantize_kimodo
    t = time.time(); cfg = os.path.join(W, 'adapter'); os.makedirs(cfg, exist_ok=True); src = os.path.join(HERE, 'weights', 'kimodo-qwen3-0.6b-adapter')
    c = json.load(open(os.path.join(src, 'config.json'))); c['base_model_name_or_path'] = os.path.join(HERE, 'weights', 'Qwen3-Embedding-0.6B')      # our local copy
    json.dump(c, open(os.path.join(cfg, 'config.json'), 'w'))
    if not os.path.exists(os.path.join(cfg, 'adapter.safetensors')): os.symlink(os.path.join(src, 'adapter.safetensors'), os.path.join(cfg, 'adapter.safetensors'))
    enc = QwenKimodoEncoder.from_pretrained(cfg, device='cuda', quant=a.quant)
    model = quantize_kimodo(load_model('Kimodo-SOMA-RP-v1.2', device='cuda', text_encoder=enc), a.quant)
    print(f'loaded in {time.time() - t:.0f} s ({a.quant}), {torch.cuda.memory_allocated() / 1e9:.2f} GB on the card', flush=True)
    rig = M.Rig(os.path.join(ROOT, a.model)); s77, s30 = model.output_skeleton, model.skeleton
    make = lambda sk: M.Soma(sk.bone_order_names, sk.joint_parents.tolist(), sk.neutral_joints.cpu().numpy(), rig)  # noqa: E731
    big, small = make(s77), make(s30)
    idle, walk = (M.Clip.load(os.path.join(W, 'poses', f'{n}.npz')) for n in ('idle', 'walk'))
    idle.hips = idle.hips - idle.hips.mean(0) * [1, 0, 1]; walk.hips = walk.hips - walk.hips.mean(0) * [1, 0, 1]
    speed = rig.walk_speed(walk) / rig.h
    ball = rig.feet(idle); lower = float(np.mean([rig.pos[x + 'Toes'][1] - ball[x + 'Toes'][:, 1].mean() for x in M.SIDES]) / rig.h) if rig.toes else 0.0
    idle.hips = idle.hips + [0, lower, 0]                           # (her idle clip stands ~2 cm deep in the floor, her walk doesn't)
    os.makedirs(os.path.join(W, 'raw'), exist_ok=True); os.makedirs(os.path.join(W, 'takes'), exist_ok=True); recipes, report = [], {}
    dev = model.device
    for kind in a.kinds:
        jobs = plan(kind, idle, walk, speed, lower); done = []; t = time.time()
        for n in sorted({j['frames'] for j in jobs}):
            same = [j for j in jobs if j['frames'] == n]
            for at in range(0, len(same), a.batch):
                part = same[at:at + a.batch]; cons = []
                for j in part:
                    q, p, ix = [], [], []
                    for i, k in j['keys']: x, y = small.to(k); q.append(x); p.append(y); ix.append(i)
                    if not ix: continue
                    q, p, ix = np.concatenate(q), np.concatenate(p), torch.tensor(np.concatenate(ix)); pos = small.fk(q, p)
                    f = lambda v: torch.tensor(np.asarray(v), dtype=torch.float32, device=dev)  # noqa: E731
                    args = (s30, ix, f(pos), f(M.q_to_mat(q)), f(p[:, [0, 2]]))
                    cons.append([FullBodyConstraintSet(*args), EndEffectorConstraintSet(*args, joint_names=['LeftHand', 'RightHand', 'LeftFoot', 'RightFoot'])])
                torch.manual_seed(a.seed + n * 100 + at)
                with torch.inference_mode():
                    o = model([PROMPT[kind]] * len(part), n, num_denoising_steps=a.steps, constraint_lst=cons, post_processing=True, return_numpy=True, progress_bar=lambda x: x)
                for i, j in enumerate(part):
                    fc = o['foot_contacts'][i] > 0.5; con = {'left': fc[:, 1], 'right': fc[:, fc.shape[1] // 2 + 1]}           # the balls of her feet
                    raw = big.back(M.mat_to_q(o['global_rot_mats'][i]), o['root_positions'][i])
                    raw.save(os.path.join(W, 'raw', f'{kind}_{len(done)}.npz')); np.savez(os.path.join(W, 'raw', f'{kind}_{len(done)}_contact.npz'), **con)
                    c, s = finish(kind, raw, con, j, rig)
                    done.append((cost(kind, s), c, s, j))
        done.sort(key=lambda x: x[0]); best, seen = [], set()
        for d in done:                                                # the best ones that differ (another foot first, another length)
            if d[3].get('group') not in seen and len(best) < a.keep: best.append(d); seen.add(d[3].get('group'))
        best += [d for d in done if not any(d is b for b in best)][:max(0, a.keep - len(best))]
        print(f'{kind}: {len(jobs)} candidates in {time.time() - t:.0f} s, cost {done[0][0]:.2f} (best) to {done[-1][0]:.2f}, card peak {torch.cuda.max_memory_allocated() / 1e9:.2f} GB', flush=True)
        for i, (k, c, s, j) in enumerate(best, 1):
            name = kind if kind == 'test' else f'{kind}_{i}'; c.save(os.path.join(W, 'takes', name + '.npz'))
            recipes.append({'out': f'assets/animations/generated/{name}.vrma', 'in': f'tools/motiongen/work/takes/{name}.npz', 'args': []})
            report[name] = {'cost': round(k, 2), 'note': j['note'], 'seconds': round(c.duration, 2), 'walk_phase': j.get('t0'), 'travel': j.get('travel'), **{x: (round(y, 2) if isinstance(y, float) else y) for x, y in s.items()}}
            print('  ', name, json.dumps(report[name]))
    json.dump(recipes, open(os.path.join(W, 'recipes.json'), 'w'), indent=1); json.dump(report, open(os.path.join(W, 'report.json'), 'w'), indent=1)


main()
