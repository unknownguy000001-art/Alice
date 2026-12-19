#!/usr/bin/env python3
"""Copy Mixamo clips you downloaded into assets/animations/mixamo/ under the names animations.json uses.

Mixamo clips can't be redistributed, so they are not in the repo (git-ignored): download them yourself
(mixamo.com, sign in, pick the clip, Download: FBX Binary, Without Skin, 30 fps) and run

    python3 tools/import_clips.py [FOLDER]        # FOLDER: where the downloads are (default ~/Downloads)

It only looks for the clip names below (a "(1)"-style suffix from a second download is fine) and never
overwrites a clip that is already there unless you pass --force. Optional clips show up in Tray > Do > Climb ▸
and Climb down ▸ once they are here (restart her)."""
import argparse, os, re, shutil, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEST = os.path.join(ROOT, 'assets', 'animations', 'mixamo')

# Mixamo clip name -> file name here. The first group is used by default; the rest are optional.
CLIPS = {
    # climbing (round 5): optional, for Tray > Do > Climb ▸ / Climb down ▸
    'Climbing Down Wall': 'climbing_down_wall.fbx',
    'Braced Hang Hop Up': 'braced_hang_hop_up.fbx',
    'Climbing': 'climbing.fbx',
    # already used (in case you set up a fresh checkout)
    'Climbing Up Wall': 'climbing_up_wall.fbx', 'Climbing Ladder': 'climbing_ladder.fbx',
    'Freehang Climb': 'freehang_climb.fbx', 'Braced Hang': 'braced_hang.fbx',
    'Braced Hang To Crouch': 'braced_hang_to_crouch.fbx', 'Braced Hang Drop': 'braced_hang_drop.fbx',
    'Braced Hang Shimmy': 'braced_hang_shimmy.fbx', 'Braced Hang Hop Left': 'braced_hang_hop_left.fbx',
    'Braced Hang Hop Right': 'braced_hang_hop_right.fbx', 'Hanging Idle': 'hanging_idle.fbx',
    'Falling Idle': 'falling_idle.fbx', 'Falling To Landing': 'falling_to_landing.fbx', 'Hard Landing': 'hard_landing.fbx',
}


def norm(name):
    return re.sub(r'\s*\(\d+\)$', '', os.path.splitext(name)[0]).strip().lower()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('folder', nargs='?', default=os.path.expanduser('~/Downloads'))
    ap.add_argument('--force', action='store_true', help='replace clips that are already there')
    a = ap.parse_args()
    want = {k.lower(): v for k, v in CLIPS.items()}
    found = 0
    for f in sorted(os.listdir(a.folder)):
        if not f.lower().endswith('.fbx'):
            continue
        target = want.get(norm(f))
        if not target:
            continue
        dst = os.path.join(DEST, target)
        if os.path.exists(dst) and not a.force:
            print(f'  have  {target}  (skipped {f})')
            continue
        shutil.copyfile(os.path.join(a.folder, f), dst)
        print(f'  copied {f} -> assets/animations/mixamo/{target}')
        found += 1
    missing = [k for k, v in CLIPS.items() if not os.path.exists(os.path.join(DEST, v))]
    if missing:
        print('not here yet (optional unless used by animations.json):', ', '.join(missing))
    print(f'{found} copied. Restart her (./alice restart) to load them.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
