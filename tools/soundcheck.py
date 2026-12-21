#!/usr/bin/env python3
"""Sound check: every pack, every action, every file it names (the pack's, and yours from sound_choices.toml).

    python3 tools/soundcheck.py [--pack ID] [--timeout 300]

For each file: does it exist, is it ready for her player (a 48 kHz 16-bit WAV, or converted into
~/.config/alice/sounds/_cache/ by ffmpeg, the same way she does it: Sound.prepare()), and does it decode (the
player's own loader, non-empty, not silent). Also each private pack's sources in your library (sounds.json
"src", what the Sound tab's picker offers as "This pack"): converted and decoded the same way. Prints a table: pack / action / mode / file / OK or why not.
Exit code 1 if any file fails. No mouse, no keyboard, no sound (nothing is played); it may fill the cache."""
import argparse, os, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, 'app')]
from alice import settings as cfg, sound  # noqa: E402
from gi.repository import GLib  # noqa: E402


class FakeHost:
    def __init__(self, pack):
        s, _errors = cfg.load()
        s['sound'] = {**s['sound'], 'pack': pack}
        self.settings, self.errors, self.on_ac = s, [], True

    def log(self, typ, **kw):
        if typ == 'error':
            self.errors.append(kw.get('msg', ''))

    def strength(self):
        return 'cozy'

    def on_stream(self, pid):
        pass


def decode(wav):
    import numpy as np, wave
    with wave.open(wav) as w:
        if w.getframerate() != sound.RATE or w.getsampwidth() != 2:
            return f'{w.getframerate()} Hz, {8 * w.getsampwidth()} bit (player wants {sound.RATE} Hz, 16 bit)'
    x = sound.load(wav, {})
    if not len(x):
        return 'empty'
    if float(np.abs(x).max()) < 1e-4:
        return 'silent'
    return None


def check_pack(pack, timeout):
    h = FakeHost(pack)
    s = sound.Sound(h, ROOT, 'soundcheck')
    if s.pack != pack:
        return [(pack, '-', '-', '-', f'pack did not load: {"; ".join(h.errors) or "?"}')], 0
    srcs = [x for x in s.pack_sources()] if pack != 'default' else []
    for p in srcs:                                    # the pack's sources in your library (the picker's "This pack"): converted too
        s.ready(p)
    t0 = time.monotonic()
    ctx = GLib.MainContext.default()
    while s.busy() and time.monotonic() - t0 < timeout:
        ctx.iteration(True)
    rows, n = [], 0
    for kind in sound.KINDS:
        a = s.action(kind)
        files = [(p, 'voice') for p in a['voices']] + [(p, 'effect') for p in a['effects']]
        if kind == sound.KINDS[-1]:
            files += [(p, 'source') for p in srcs]
        if a['mode'] != 'off' and not any(w == a['mode'] or a['mode'] == 'both' for _p, w in files):
            rows.append((pack, kind, a['mode'], '-', f'mode {a["mode"]} but no {a["mode"]} file'))
        if not files:
            if a['mode'] == 'off':
                rows.append((pack, kind, 'off', '-', 'OK (off, no files)'))
            continue
        for p, what in files:
            n += 1
            src = os.path.expanduser(p)
            short = sound.tilde(src).replace(os.path.join('~', '.config', 'alice', 'sounds', pack) + '/', '')
            if not os.path.isfile(src):
                why = 'missing'
            elif src in s.failed:
                why = 'conversion failed: ' + next((e for e in h.errors if os.path.basename(src) in e), 'ffmpeg failed')
            else:
                wav = s.ready(src)
                if not wav:
                    why = 'not converted (timed out)' if s.busy() else 'not ready'
                else:
                    try:
                        why = decode(wav)
                    except Exception as e:      # noqa: BLE001 (any decode error is a finding)
                        why = f'does not decode: {e}'
            used = a['mode'] in (what, 'both')
            mode = 'library' if what == 'source' else f'{a["mode"]}{"" if used else " (" + what + " unused)"}'
            rows.append((pack, '(source)' if what == 'source' else kind, mode, short, why or 'OK'))
    return rows, n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--pack', help='only this pack')
    ap.add_argument('--timeout', type=float, default=300, help='seconds to wait for conversions per pack')
    a = ap.parse_args()
    packs = [p for p, _t in sound.packs() if not a.pack or p == a.pack]
    rows, total, t0 = [], 0, time.monotonic()
    for p in packs:
        r, n = check_pack(p, a.timeout)
        rows += r; total += n
    w = [max(len(str(r[i])) for r in rows + [('pack', 'action', 'mode', 'file', 'result')]) for i in range(4)]
    w[3] = min(w[3], 70)
    line = lambda r: '  '.join(str(x)[:w[i]].ljust(w[i]) if i < 4 else str(x) for i, x in enumerate(r))  # noqa: E731
    print(line(('pack', 'action', 'mode', 'file', 'result')))
    print('-' * (sum(w) + 20))
    for r in rows:
        print(line(r))
    bad = [r for r in rows if not r[4].startswith('OK')]
    print(f'\n{len(packs)} packs, {total} files, {len(bad)} problems ({time.monotonic() - t0:.1f} s)')
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()
