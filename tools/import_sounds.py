#!/usr/bin/env python3
"""Copies her sounds in from the downloaded packs (app/defaults/sounds.json says which files):

    python3 tools/import_sounds.py [FOLDER]         FOLDER: where the downloads are (default ~/Downloads)

Each pack is unpacked into a new, empty temporary folder, only the files that sounds.json names are converted
(ffmpeg: 48 kHz, 16 bit, mono WAV) into assets/sounds/<pack>/, and assets/sounds/CREDITS.md is written. A pack whose
licence is not confirmed in sounds.json is skipped. The downloads themselves are not changed. Nothing here is
committed: assets/sounds/ is git-ignored (only CREDITS.md is kept)."""
import json, os, shutil, subprocess, sys, tempfile, zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'assets', 'sounds')


def main():
    src = os.path.expanduser(sys.argv[1] if len(sys.argv) > 1 else '~/Downloads')
    with open(os.path.join(ROOT, 'app', 'defaults', 'sounds.json')) as f:
        spec = json.load(f)
    want = {}
    for kind, files in spec['sounds'].items():
        for x in files:
            want.setdefault(x['pack'], set()).add(x['file'])
    done, skipped = [], []
    for name, pack in spec['packs'].items():
        if not pack.get('confirmed'):
            skipped.append(f"{name}: {pack['licence']}")
            continue
        dest = os.path.join(OUT, name)
        with tempfile.TemporaryDirectory(prefix='alice-sounds-') as tmp:
            if pack.get('zip'):
                z = os.path.join(src, pack['zip'])
                if not os.path.isfile(z):
                    skipped.append(f'{name}: {z} is not there'); continue
                with zipfile.ZipFile(z) as zf:
                    for member in zf.namelist():                      # only the files we want, never a path outside tmp
                        base = os.path.basename(member)
                        if base in want.get(name, ()) and os.path.dirname(member).rstrip('/').endswith(pack.get('folder', '')):
                            with zf.open(member) as a, open(os.path.join(tmp, base), 'wb') as b:
                                shutil.copyfileobj(a, b)
            else:
                f = os.path.join(src, pack['file'])
                if not os.path.isfile(f):
                    skipped.append(f'{name}: {f} is not there'); continue
                shutil.copy(f, os.path.join(tmp, pack['file']))
            os.makedirs(dest, exist_ok=True)
            for base in sorted(want.get(name, ())):
                inp = os.path.join(tmp, base)
                if not os.path.isfile(inp):
                    skipped.append(f'{name}: {base} is not in the pack'); continue
                out = os.path.join(dest, os.path.splitext(base)[0] + '.wav')
                r = subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', inp, '-ac', '1', '-ar', '48000', '-sample_fmt', 's16', out], capture_output=True, text=True)
                if r.returncode:
                    skipped.append(f'{name}: {base}: {r.stderr.strip()[:200]}'); continue
                done.append(f'{name}/{os.path.basename(out)}')
    write_credits(spec)
    print(f'{len(done)} sounds in {os.path.relpath(OUT, ROOT)}/')
    for s in skipped:
        print('  skipped:', s)
    return 0 if done else 1


PRIVATE = '''## Private packs (on your disk only, never in the repo)

Made by `tools/make_sound_pack.py` in `~/.config/alice/sounds/<pack>/`, picked on the Sound tab. Sources: `docs/sound-sources.md`.

- Voice: Amitaro's Voice Material Studio (https://amitaro.net/) (pack "amitaro"; credit required, files may not be passed on)
- Sound Effect Lab (https://soundeffect-lab.info/): no credit needed; files may not be passed on, so private packs only
'''


def write_credits(spec):
    os.makedirs(OUT, exist_ok=True)
    lines = ['# Her sounds: where they come from', '',
             'Copied in by `tools/import_sounds.py` from the packs below (downloaded by the user); never committed. Which file plays',
             'for what: `app/defaults/sounds.json`.', '']
    for name, p in spec['packs'].items():
        used = sorted({x['file'] for files in spec['sounds'].values() for x in files if x['pack'] == name})
        lines += [f"## {p['title']}", '', f"- By {p['author']}, {p['url']}", f"- Licence: {p['licence']}",
                  f"- {'Used' if p.get('confirmed') else 'Not used until its licence is confirmed'}: {', '.join(used)}", '']
    with open(os.path.join(OUT, 'CREDITS.md'), 'w') as f:
        f.write('\n'.join(lines) + '\n' + PRIVATE)


if __name__ == '__main__':
    sys.exit(main())
