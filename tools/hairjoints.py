#!/usr/bin/env python3
"""Find the hair of a model whose joints have names that say nothing, by where they are, and save them for her (no window, no mouse).

    python3 tools/hairjoints.py models/x.vrm [--write]

A chain of spring bones counts as hair when it hangs on the head bone, starts within the head (rest pose) and is at least 2 joints long,
and neither its names nor its group's say what it is. --write saves the first joint of each chain to app/defaults/springs/<file name>.json;
what hangs on a listed joint is the same kind. springs.js and the model check (modelcheck.py) read that file."""
import argparse, json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'app'))
from alice import modelcheck, settings as cfg  # noqa: E402


def matrix(n):
    if 'matrix' in n:
        m = n['matrix']; return [[m[c * 4 + r] for c in range(4)] for r in range(4)]
    (x, y, z, w), s, t = n.get('rotation', [0, 0, 0, 1]), n.get('scale', [1, 1, 1]), n.get('translation', [0, 0, 0])
    r = [[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)], [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]
    return [[r[i][0] * s[0], r[i][1] * s[1], r[i][2] * s[2], t[i]] for i in range(3)] + [[0, 0, 0, 1]]


def find(j):
    """[(first joint, joints in it, where it starts, against the head bone, metres)]"""
    nodes = j['nodes']; parent = {c: i for i, n in enumerate(nodes) for c in n.get('children', [])}
    ext = j['extensions']
    human = {v['node']: k for k, v in ext['VRMC_vrm']['humanoid']['humanBones'].items()} if 'VRMC_vrm' in ext else {b['node']: b['bone'] for b in ext['VRM']['humanoid']['humanBones']}
    group = modelcheck.spring_groups(j); world = {}

    def at(i):
        if i not in world:
            m = matrix(nodes[i])
            if i in parent:
                p = at(parent[i]); m = [[sum(p[r][k] * m[k][c] for k in range(4)) for c in range(4)] for r in range(4)]
            world[i] = m
        return world[i]

    def hangs_on(i):
        while i in parent:
            i = parent[i]
            if i in human:
                return i
    def size(i):
        return 1 + sum(size(c) for c in nodes[i].get('children', []) if c in group)
    out = []
    for i in sorted(group):
        if parent.get(i) in group or modelcheck.kind_of(nodes[i].get('name')) or modelcheck.kind_of(group[i]):
            continue
        h = hangs_on(i)
        if h is None or human[h] != 'head':
            continue
        d = [at(i)[k][3] - at(h)[k][3] for k in range(3)]
        if size(i) >= 2 and -0.12 < d[1] < 0.35 and abs(d[0]) < 0.2 and abs(d[2]) < 0.25:
            out.append((nodes[i].get('name'), size(i), [round(x, 3) for x in d]))
    return out


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('model'); ap.add_argument('--write', action='store_true'); a = ap.parse_args()
    found = find(cfg.vrm_json(os.path.join(ROOT, a.model))[0])
    for name, n, d in found:
        print(f'  {name}: {n} joints, starts {d} m from the head bone')
    path = modelcheck.names_path(a.model)
    if a.write and found:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'w') as f:
            json.dump({'_comment': f'Joints of {os.path.basename(a.model)} whose names do not say what they are; found by their place on the head (tools/hairjoints.py). What hangs on a listed joint is the same.',
                       'joints': {'hair': [x[0] for x in found]}}, f, ensure_ascii=False, indent=2); f.write('\n')
        print(path)
    elif not found:
        print('nothing to find: every chain on her head has a name that says what it is, or she has none')
