#!/usr/bin/env python3
"""Copy Mate Engine's avatars from a local clone into models/mate-engine/ (git-ignored), for personal use.

Each .vrm's own licence fields (its VRM meta) are read first: it is copied only if it allows anyone to use it
as an avatar (allowedUserName / avatarPermission "Everyone"). None of them may be redistributed, so they never
leave this PC: models/ is git-ignored. A CREDITS.txt next to them names each author and licence.

    python3 tools/mate_engine/avatars.py [--src ~/Projects/mate-engine]

Avatars in the Mate Engine repo (commit 2c5ea6b): Zome (its default avatar, by Yorshka), Lazuli (by
Elychiffon, a Booth model) and Aldina (by よるしか船長). Ayrina is a Unity bundle (.me), not a VRM: skipped."""
import argparse, json, os, shutil, struct, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEST = os.path.join(ROOT, 'models', 'mate-engine')
FILES = [('Assets/MATE ENGINE - Avatar/Zome.vrm', 'zome.vrm'),
         ('Assets/MATE ENGINE - Avatar/DLCs/Lazuli_VRM.vrm', 'lazuli.vrm'),
         ('Assets/MATE ENGINE - Avatar/DLCs/aldina.vrm', 'aldina.vrm')]


def vrm_meta(path):
    with open(path, 'rb') as f:
        head = f.read(20)
        if head[:4] != b'glTF':
            raise ValueError('not a binary glTF')
        clen = struct.unpack('<I', head[12:16])[0]
        j = json.loads(f.read(clen))
    ext = j.get('extensions', {})
    if 'VRMC_vrm' in ext:                       # VRM 1.0
        m = ext['VRMC_vrm'].get('meta', {})
        return {'title': m.get('name'), 'author': ', '.join(m.get('authors') or []), 'users': m.get('avatarPermission'),
                'redistribution': m.get('allowRedistribution'), 'commercial': m.get('commercialUsage'),
                'licence': m.get('licenseUrl'), 'version': '1.0'}
    m = ext.get('VRM', {}).get('meta', {})       # VRM 0.x
    return {'title': m.get('title'), 'author': m.get('author'), 'users': m.get('allowedUserName'),
            'redistribution': m.get('licenseName'), 'commercial': m.get('commercialUssageName'),
            'licence': m.get('licenseName'), 'reference': m.get('reference'), 'version': '0.x'}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--src', default=os.environ.get('MATE_ENGINE_DIR') or os.path.expanduser('~/Projects/mate-engine'))
    a = ap.parse_args()
    os.makedirs(DEST, exist_ok=True)
    lines = ['Mate Engine avatars, copied from a local clone of https://github.com/shinyflvre/Mate-Engine',
             'for personal, non-commercial use on this PC only. Do not share or commit these files.',
             'Mate Engine by Shiny; each model belongs to its author:', '']
    done = 0
    for src, name in FILES:
        p = os.path.join(a.src, src)
        if not os.path.isfile(p):
            print(f'  {name}: not in the clone ({src})')
            continue
        try:
            m = vrm_meta(p)
        except (OSError, ValueError) as e:
            print(f'  {name}: unreadable ({e})')
            continue
        if (m.get('users') or '').lower() not in ('everyone',):
            print(f"  {name}: skipped, its licence allows only {m.get('users')!r} to use it")
            continue
        out = os.path.join(DEST, name)
        if not os.path.isfile(out) or os.path.getsize(out) != os.path.getsize(p):
            shutil.copyfile(p, out)
        done += 1
        lines.append(f"- {name}: \"{m.get('title')}\" by {m.get('author')} (VRM {m['version']}); use: {m.get('users')}; "
                     f"redistribution: {m.get('redistribution')}; commercial: {m.get('commercial')}"
                     + (f"; {m['reference']}" if m.get('reference') else ''))
    with open(os.path.join(DEST, 'CREDITS.txt'), 'w') as f:
        f.write('\n'.join(lines) + '\n')
    print(f'  {done} Mate Engine avatar(s) in models/mate-engine/ (git-ignored; credits in CREDITS.txt)')
    return 0


if __name__ == '__main__':
    sys.exit(main())
