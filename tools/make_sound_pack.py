#!/usr/bin/env python3
"""Build her private sound packs: ~/.config/alice/sounds/<pack>/sounds.json -> the WAVs next to it.

Each entry of a pack's sounds.json may name a "src": any sound file on your disk (WAV, MP3, OGG ...; your original
folders are only read, never changed). This tool converts it (ffmpeg: 48 kHz, 16 bit, mono WAV) into the pack's folder,
as "<kind>-<name>.wav" (or the entry's "file"). Only missing or older files are made; --force makes all of them again.
Files no entry uses any more are removed. Then pick the pack on the Sound tab (or [sound] pack): it switches at once.

    python3 tools/make_sound_pack.py              every pack
    python3 tools/make_sound_pack.py amitaro      one pack
    python3 tools/make_sound_pack.py --list       action -> file, per pack

sounds.json:
    {"title": "...", "credit": "...",
     "sounds": {"head_pat": [{"src": "/path/to/file.wav", "gain": 0.8, "voice": true, "pitch_vary": 0, "say": "what it says"}]},
     "actions": {"head_pat": {"mode": "voice", "chance": 0.5, "cooldown": 1.5, "volume": 1}}}
Kinds: picked_up, head_pat, poke, landing, landing_hard, chime, alarm, timer, break, muted, unmuted, welcome_back, charger.
An entry is a voice ("voice": true) or an effect. "actions" gives each action's defaults: mode (off, voice, effect, both),
chance (one roll; when it says no, nothing plays), cooldown (seconds), volume. Left out: the mode from the files there are
(alarms: both), chance 1, cooldown 1.5. Your own choices on the Sound tab override them (sound_choices.toml).
pitch_vary: left out = [sound] pitch_vary for effects, 0 for voices. Alarms, timers and breaks: the voice once, then the effect rings.
Private packs stay on your disk: never in the repo (most of these sounds may not be passed on)."""
import json, os, subprocess, sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
from alice.sound import PACKS_DIR, KINDS, MODES, pack_file      # noqa: E402


def build(pack, force=False):
    d = os.path.join(PACKS_DIR, pack)
    with open(os.path.join(d, 'sounds.json')) as f:
        spec = json.load(f)
    keep, made, bad = {'sounds.json'}, 0, 0
    for kind, xs in spec['sounds'].items():
        if kind not in KINDS:
            print(f'{pack}: unknown kind {kind!r} (kinds: {", ".join(KINDS)})'); bad += 1
        for x in xs:
            if 'chance' in x:
                print(f'{pack}: {kind}: "chance" is per action now ("actions"), not per file')
            out = os.path.join(d, pack_file(kind, x))
            keep.add(os.path.basename(out))
            src = x.get('src')
            if not src:
                continue
            src = os.path.expanduser(src)
            if not os.path.isfile(src):
                print(f'{pack}: missing {src}'); bad += 1; continue
            if not force and os.path.isfile(out) and os.path.getmtime(out) >= os.path.getmtime(src):
                continue
            r = subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', src, '-ac', '1', '-ar', '48000', '-sample_fmt', 's16', out],
                               capture_output=True, text=True)
            if r.returncode:
                print(f'{pack}: {os.path.basename(src)}: {r.stderr.strip()}'); bad += 1
            else:
                made += 1
    for kind, a in (spec.get('actions') or {}).items():
        if kind not in KINDS or a.get('mode', 'voice') not in MODES:
            print(f'{pack}: actions.{kind}: unknown kind or mode (modes: {", ".join(MODES)})'); bad += 1
    for n in os.listdir(d):
        if n.endswith('.wav') and n not in keep:
            os.remove(os.path.join(d, n))
    print(f'{pack}: {made} made, {len(keep) - 1} files' + (f', {bad} problems' if bad else ''))
    return not bad


def listing(pack):
    with open(os.path.join(PACKS_DIR, pack, 'sounds.json')) as f:
        spec = json.load(f)
    print(f'\n{pack}: {spec.get("title", "")}')
    acts = spec.get('actions') or {}
    for kind in KINDS:
        a = acts.get(kind, {})
        print(f'  {kind:13} ' + ' '.join(f'{k}={v}' for k, v in a.items()))
        for x in spec['sounds'].get(kind, []):
            what = 'voice' if x.get('voice') else 'effect'
            print(f'      {what:6} {os.path.basename(x.get("src") or x.get("file"))}' + (f'  ({x["say"]})' if x.get('say') else ''))


if __name__ == '__main__':
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    try:
        packs = args or sorted(n for n in os.listdir(PACKS_DIR) if os.path.isfile(os.path.join(PACKS_DIR, n, 'sounds.json')))
    except OSError:
        sys.exit(f'no packs yet: {PACKS_DIR}/<pack>/sounds.json')
    if '--list' in sys.argv:
        for p in packs:
            listing(p)
        sys.exit(0)
    sys.exit(0 if all([build(p, '--force' in sys.argv) for p in packs]) else 1)
