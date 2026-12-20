#!/usr/bin/env python3
"""Put animation clips you downloaded where Alice looks for them.

    python3 tools/import_clips.py [FOLDER] [--force] [--only mixamo|quaternius]     # FOLDER: default ~/Downloads

- Mixamo .fbx (mixamo.com, sign in; FBX Binary, Without Skin, 30 fps, no keyframe reduction, In Place off) are copied
  to assets/animations/mixamo/ under the names animations.json uses. They can't be redistributed: never commit them.
- Quaternius' Universal Animation Library 1 and 2 (the Standard .zip files, CC0, quaternius.com) are converted to .vrma
  in assets/animations/cc0/quaternius/ual1|ual2/ with Blender (tools/blender/run convert; needs Blender and its VRM
  add-on, see tools/blender/README.md), then the edited ones (tools/blender/recipes.json) are made in .../edited/.

It only looks for the names below (a "(1)"-style suffix from a second download is fine) and never overwrites a clip that
is already there unless you pass --force. Restart her (./alice restart) to load new clips."""
import argparse, json, os, re, shutil, subprocess, sys, tempfile, zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ANIM = os.path.join(ROOT, 'assets', 'animations')

# Mixamo clip name -> file name here. The first group is optional (menu choices); the rest are used by default.
MIXAMO = {
    'Climbing Down Wall': 'climbing_down_wall.fbx',
    'Braced Hang Hop Up': 'braced_hang_hop_up.fbx',
    'Climbing': 'climbing.fbx',
    # wanted (docs/animation-sources.md, "Still missing"); copied in, but nothing plays them yet
    'Drop To Freehang': 'drop_to_freehang.fbx', 'Freehang Drop': 'freehang_drop.fbx', 'Climbing Down': 'climbing_down.fbx',
    'Idle To Braced Hang': 'idle_to_braced_hang.fbx', 'Left Shimmy': 'left_shimmy.fbx', 'Right Shimmy': 'right_shimmy.fbx',
    'Sitting Side To Side': 'sitting_side_to_side.fbx', 'Sitting Rubbing Arm': 'sitting_rubbing_arm.fbx', 'Sitting Thumbs Up': 'sitting_thumbs_up.fbx',
    'Being Carried': 'being_carried.fbx',
    # her reactions (Phase 3): a yawn (late, low battery), a stretch (the break offer), and later sad while muted (3.5)
    'Yawn': 'yawn.fbx', 'Arm Stretching': 'arm_stretching.fbx', 'Sad Idle': 'sad_idle.fbx',
    # already used (in case you set up a fresh checkout)
    'Climbing Up Wall': 'climbing_up_wall.fbx', 'Climbing Ladder': 'climbing_ladder.fbx',
    'Freehang Climb': 'freehang_climb.fbx', 'Braced Hang': 'braced_hang.fbx',
    'Braced Hang To Crouch': 'braced_hang_to_crouch.fbx', 'Braced Hang Drop': 'braced_hang_drop.fbx',
    'Braced Hang Shimmy': 'braced_hang_shimmy.fbx', 'Braced Hang Hop Left': 'braced_hang_hop_left.fbx',
    'Braced Hang Hop Right': 'braced_hang_hop_right.fbx', 'Hanging Idle': 'hanging_idle.fbx',
    'Falling Idle': 'falling_idle.fbx', 'Falling To Landing': 'falling_to_landing.fbx', 'Hard Landing': 'hard_landing.fbx',
}

# Quaternius zip -> (folder, the .glb in it that keeps the clips' own movement)
QUATERNIUS = {
    'Universal Animation Library[Standard]': ('ual1', 'UAL1_Standard_RM.glb'),
    'Universal Animation Library 2[Standard]': ('ual2', 'UAL2_Standard_RM.glb'),
}


def norm(name):
    return re.sub(r'\s*\(\d+\)$', '', os.path.splitext(name)[0]).strip().lower()


def mixamo(folder, force):
    want, dest, found = {k.lower(): v for k, v in MIXAMO.items()}, os.path.join(ANIM, 'mixamo'), 0
    os.makedirs(dest, exist_ok=True)
    for f in sorted(os.listdir(folder)):
        target = want.get(norm(f)) if f.lower().endswith('.fbx') else None
        if not target or os.path.getsize(os.path.join(folder, f)) == 0:      # (an empty file: a broken download)
            continue
        dst = os.path.join(dest, target)
        if os.path.exists(dst) and not force:
            continue
        shutil.copyfile(os.path.join(folder, f), dst)
        print(f'  copied {f} -> assets/animations/mixamo/{target}')
        found += 1
    missing = [k for k, v in MIXAMO.items() if not os.path.exists(os.path.join(dest, v))]
    print(f'Mixamo: {found} new' + (f'; not here (optional unless used by animations.json): {", ".join(missing)}' if missing else ''))


def quaternius(folder, force):
    want = {k.lower(): v for k, v in QUATERNIUS.items()}
    jobs = []
    for f in sorted(os.listdir(folder)):
        hit = want.get(norm(f)) if f.lower().endswith('.zip') else None
        if not hit:
            continue
        sub, glb = hit
        out = os.path.join(ANIM, 'cc0', 'quaternius', sub)
        if os.path.isdir(out) and any(x.endswith('.vrma') for x in os.listdir(out)) and not force:
            print(f'Quaternius {sub}: already here (--force converts it again)')
            continue
        jobs.append((os.path.join(folder, f), sub, glb, out))
    if not jobs:
        return edited(force)
    if not shutil.which('blender'):
        print('Quaternius: the .zip files are there, but converting them needs Blender (sudo pacman -S blender)')
        return 1
    with tempfile.TemporaryDirectory(prefix='alice-import-') as tmp:
        running = []
        for path, sub, glb, out in jobs:
            src = os.path.join(tmp, sub + '.glb')
            with zipfile.ZipFile(path) as z:
                name = next((n for n in z.namelist() if n.endswith('/' + glb)), None)
                if not name:
                    print(f'Quaternius {sub}: no {glb} in {os.path.basename(path)}')
                    continue
                with z.open(name) as r, open(src, 'wb') as w:
                    shutil.copyfileobj(r, w)
            # (A_TPose is the rig's reference pose, not a motion)
            running.append((sub, subprocess.Popen([os.path.join(ROOT, 'tools', 'blender', 'run'), 'convert', src, '--all',
                                                   '--skip', 'A_TPose', '--out-dir', out])))
        bad = [sub for sub, p in running if p.wait() != 0]
    if bad:
        print('Quaternius: converting failed for', ', '.join(bad))
    return 1 if bad else edited(True)


def edited(force):
    """The clips made from others (tools/blender/recipes.json): trimmed, joined, feet closer together, ..."""
    recipes = os.path.join(ROOT, 'tools', 'blender', 'recipes.json')
    todo = [r for r in json.load(open(recipes)) if os.path.isfile(os.path.join(ROOT, r['in'])) and (force or not os.path.isfile(os.path.join(ROOT, r['out'])))]
    if not todo or not shutil.which('blender'):
        return 0
    names = ','.join(os.path.splitext(os.path.basename(r['out']))[0] for r in todo)
    return subprocess.call([os.path.join(ROOT, 'tools', 'blender', 'run'), 'edit', '--batch', recipes, '--only', names])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('folder', nargs='?', default=os.path.expanduser('~/Downloads'))
    ap.add_argument('--force', action='store_true', help='replace clips that are already there')
    ap.add_argument('--only', choices=['mixamo', 'quaternius'])
    a = ap.parse_args()
    code = 0
    if a.only != 'quaternius':
        mixamo(a.folder, a.force)
    if a.only != 'mixamo':
        code = quaternius(a.folder, a.force)
    print('Restart her (./alice restart) to load new clips.')
    return code


if __name__ == '__main__':
    sys.exit(main())
