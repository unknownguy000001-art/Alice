#!/usr/bin/env python3
"""Join the takes to her real idle and walk, and film them on her: assets/animations/generated/preview/<kind>.mp4.

    python3 tools/motiongen/preview.py start stop turn_left turn_right [--model models/x.vrm]

A row per take, plus "today": what Alice does now without the clip. Needs work/takes (tools/motiongen/run), Blender and ffmpeg."""
import argparse, json, os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE)); W = os.path.join(HERE, 'work')
sys.path.insert(0, HERE)
import numpy as np  # noqa: E402
import motion as M  # noqa: E402

YAW = 1.1


def go(c, z0, v):                             # a clip in place, carried forward at v from z0 (hips heights)
    return M.Clip(c.rot, c.hips + np.stack([0 * c.hips[:, 0], 0 * c.hips[:, 0], z0 + v * np.arange(c.n) / 30], -1), 30)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('kinds', nargs='+'); ap.add_argument('--model', default='models/mate-engine/aldina.vrm'); a = ap.parse_args()
    rig = M.Rig(os.path.join(ROOT, a.model)); idle, walk = (M.Clip.load(os.path.join(W, 'poses', n + '.npz')) for n in ('idle', 'walk'))
    for c in (idle, walk): c.hips = c.hips - c.hips.mean(0) * [1, 0, 1]
    v = rig.walk_speed(walk) / rig.h; rep = json.load(open(os.path.join(W, 'report.json')))
    os.makedirs(os.path.join(W, 'preview'), exist_ok=True); out = os.path.join(ROOT, 'assets', 'animations', 'generated', 'preview'); recipes, jobs = [], []
    f = lambda t: np.arange(int(round(t * 30))) / 30  # noqa: E731
    for kind in a.kinds:
        rows = []
        for i in (1, 2, 3, 0):                                       # 0: today
            if i:
                take, r = M.Clip.load(os.path.join(W, 'takes', f'{kind}_{i}.npz')), rep[f'{kind}_{i}']; T = take.duration
            else: T = rep[f'{kind}_1']['seconds']
            if kind == 'start':
                a0 = idle.at(f(1.0) - 1.0 + 1 / 30 * 0, True)
                seq = [a0, take, go(walk.at(r['walk_phase'] + 4 / 30 + f(1.6), True), r['travel'] + v / 30, v)] if i else \
                    [idle.at(f(1.3), True), go(walk.at(f(T + 1.3), True), 0, v)]
            elif kind == 'stop':
                seq = [go(walk.at(r['walk_phase'] - 1.4 + f(1.4), True), -1.4 * v, v), take, idle.at(3 / 30 + f(1.2), True).turned(0, (0, 0, r['travel']))] if i else \
                    [go(walk.at(f(1.4 + T * 0.6), True), -1.4 * v, v), idle.at(f(0.4 * T + 1.5), True).turned(0, (0, 0, T * 0.6 * v))]
            else:
                y = (YAW if kind == 'turn_left' else -YAW)
                if i: seq = [idle.at(f(1.0) - 1.0, True), take, idle.at(3 / 30 + f(1.0), True).turned(y)]
                else:                                                  # the spring of motion.js: kY = 7 * 1.6, critically damped
                    t = f(T + 2.0); c = idle.at(t, True); u = np.maximum(0, t - 1.0) * 11.2; h = M.qyaw(y * (1 - np.exp(-u) * (1 + u)))
                    c.rot['hips'] = M.qmul(h, c.rot['hips']); c.hips = M.qrot(h, c.hips); seq = [c]
            c = M.join(seq, 0 if i else 0.3); name = f'{kind}_{i or "today"}'; p = os.path.join(W, 'preview', name); c.save(p + '.npz')
            recipes.append({'in': os.path.relpath(p + '.npz', ROOT), 'out': os.path.relpath(p + '.vrma', ROOT)})
            t0 = {'start': 1.0, 'stop': 1.4}.get(kind, 1.0); walks = kind in ('start', 'stop')
            rows.append({'label': f'{kind.replace("_", " ")}: take {i}' if i else 'today (no clip)', 'url': recipes[-1]['out'], 'yaw': YAW if walks else 0, 'x': {'start': -1.5, 'stop': -0.3}.get(kind, 0),
                         'marks': [[0, 'her idle' if kind != 'stop' else 'her walk']] + ([[t0, 'the new clip', True], [t0 + T, {'start': 'her walk'}.get(kind, 'her idle')]] if i else []), 'end': c.duration})
        walks = kind in ('start', 'stop'); secs = max(r.pop('end') for r in rows) + 0.2
        jobs.append((kind, {'models': [{'label': 'her', 'url': a.model}], 'clips': rows, 'cell': [960, 300] if walks else [480, 300], 'video': {'fps': 30, 'seconds': round(secs, 2)}, 'out': kind, 'timeout': 55}))
    json.dump(recipes, open(os.path.join(W, 'preview.json'), 'w'))
    subprocess.run([os.path.join(ROOT, 'tools', 'blender', 'run'), 'edit', '--batch', os.path.join(W, 'preview.json')], check=True, stdout=subprocess.DEVNULL)
    ps = []
    for kind, j in jobs:
        p = os.path.join(W, 'preview', kind + '.json'); json.dump(j, open(p, 'w'))
        ps.append(subprocess.Popen([sys.executable, os.path.join(ROOT, 'tools', 'clipsheet.py'), p, out]))
        if len(ps) == 2: [x.wait() for x in ps]; ps = []              # (two at a time: the iGPU also draws the desktop)
    [x.wait() for x in ps]


main()
