#!/usr/bin/env python3
"""What she makes of a cursor that moves like a real hand: her eyes, head, body, which hand she gives, torn clothes, what it costs.
Unseen, no mouse, no keyboard, no windows.

    python3 tools/cursortest.py [--model models/x.vrm ...] [--scene pass cross ...] [--height 545]     measured (1 min a model)
    python3 tools/cursortest.py --film [--tag before] ...     the same as a film: spike/results/solid/<tag>-<model>.mp4
    python3 tools/cursortest.py --seams [--model ...]             her arm up, out, across: do her clothes tear? pictures; seconds a model
    python3 tools/cursortest.py --cost [--tag before] ...     nothing measured in the page: CPU (% of a core) with the cursor about, and standing

An invisible copy of her (ALICE_GHOST) with a copy of your own settings, your size and your weights for that model (never your files or
your Alice). The scenes: app/web/js/handbench.js. Numbers: spike/results/solid/<tag>-<model>.json."""
import argparse, json, os, re, signal, subprocess, sys, time, tomllib
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, 'tools'), os.path.join(ROOT, 'app')]
import springtest, perftest  # noqa: E402
from alice import settings as cfg  # noqa: E402

OUT, MINE = os.path.join(ROOT, 'spike', 'results', 'solid'), os.path.expanduser('~/.config/alice')
IDLE = 'Natural standing (Booth)'
SEAM = 3.2                                        # one seam in 100 of a garment may be this many times its length
CROSSED, TORN, TURN = 0.15, 0.1, 2.2              # s her reaching hand may be over on her other side; s her clothes may be pulled apart (handbench.js, TORN); rad/s


def yours(model):
    """your weights for this model"""
    try:
        with open(os.path.join(MINE, 'model_choices.toml'), 'rb') as f:
            w = tomllib.load(f).get(model, {})
    except OSError:
        w = {}
    return {k: str(v) for k, v in w.items() if k in ('clothes_weight', 'hair_weight', 'breeze')}


SCENES = [['pass', 'left', 'edge'], ['right', 'cross', 'side', 'fast']]                       # (shared between two copies of her: half the time)


def both(model, a, how):
    """play() in two halves at the same time; one report"""
    if how == 'plain':
        return play(model, a, how, a.scene)
    parts = [[s for s in half if not a.scene or s in a.scene] for half in SCENES]; parts = [p for p in parts if p]
    if len(parts) == 1 and len(parts[0]) > 1:
        parts = [parts[0][::2], parts[0][1::2]]
    with ThreadPoolExecutor(2) as pool:
        got = list(pool.map(lambda p: play(model, a, how, p, str(parts.index(p))), parts))
    bad = [e for _n, e in got if 'res' not in e]
    if how == 'film' and not bad:
        n, films = got[0][0], [os.path.join(OUT, f'{a.tag}-{got[0][0]}-{i}.mp4') for i in range(len(parts))]; out = os.path.join(OUT, f'{a.tag}-{n}.mp4')
        subprocess.run(['ffmpeg', '-v', 'error', '-y', *[x for f in films for x in ('-i', f)], '-filter_complex', f'concat=n={len(films)}:v=1', '-crf', '18', '-pix_fmt', 'yuv420p', out], check=True)
        for f in films:
            os.remove(f)
        print(f'  mpv --loop-file=inf {out}')
    return got[0][0], bad[0] if bad else {'res': {s: o for part in got for s, o in part[1]['res'].items()}, 'skins': got[0][1].get('skins')}


def play(model, a, how, scenes, part=''):
    n = re.sub(r'\W+', '-', os.path.basename(model)[:-4]); d = os.path.join(OUT, f'{a.tag}-{n[:9]}-{how[:5]}{part}'); os.makedirs(d, exist_ok=True)
    for f in os.listdir(d):
        os.remove(os.path.join(d, f))
    mine = os.path.join(MINE, 'settings.toml')
    more = dict(intro='false', height=str(a.height), start_x='0.5', night_start='0', night_end='0', to_music='false', react='false', idle=IDLE, sleep_after_idle='0', **{**yours(model), **dict(x.split('=', 1) for x in a.set)})
    with springtest.her(model, d, base=mine if os.path.exists(mine) else cfg.DEFAULTS, **more) as (do, find, log):
        e = find('clips', 60)
        if 'error' in e:
            return n, e
        do('test:hold 400'); time.sleep(1.5)
        if how == 'seams':
            do('test:seams ' + ' '.join(scenes)); e = find('seams', 60); find('picture-saved', 8)
            for f in os.listdir(d):
                if f.endswith('.png'):
                    os.replace(os.path.join(d, f), os.path.join(OUT, f'{a.tag}-{n}-seams.png'))
            return n, e
        if how == 'plain':
            unit = next(u for u in subprocess.run(['systemctl', '--user', 'list-units', '--plain', '--no-legend', f'alice-sp-{os.getpid()}-*'], capture_output=True, text=True).stdout.split() if u.startswith('alice-sp-'))
            time.sleep(6); r = {'standing': perftest.measure(unit, 12)}
            do('test:hands plain ' + ' '.join(scenes)); time.sleep(3); t0 = time.time(); r['cursor'] = perftest.measure(unit, a.seconds); r['seconds'] = round(time.time() - t0)
            rows = [json.loads(x) for x in open(log) if '"type": "stats"' in x][-a.seconds:]; r['fps'] = round(sum(x['fps'] for x in rows) / len(rows), 1); r['js_ms'] = round(sum(x['jsMsP50'] for x in rows) / len(rows), 2)
            return n, {'res': r}
        do(f'test:hands {how} ' + ' '.join(scenes)); e = find('hands', 200); time.sleep(2)
        if how == 'film':
            film(d, os.path.join(OUT, f'{a.tag}-{n}-{part}.mp4'))
        return n, e


def film(d, out):
    """the page's sheets (12 x 10 pictures of 300 x 340, 15 a second) as a film; the scenes one after another, each with its own first picture"""
    import gi
    gi.require_version('GdkPixbuf', '2.0')
    from gi.repository import GdkPixbuf
    k, frames = 0, os.path.join(d, 'frames'); os.makedirs(frames, exist_ok=True)
    for f in sorted(x for x in os.listdir(d) if x.endswith('.png')):
        sheet = GdkPixbuf.Pixbuf.new_from_file(os.path.join(d, f))
        for i in range(120):
            cell = sheet.new_subpixbuf((i % 12) * 300, (i // 12) * 340, 300, 340); px = cell.get_pixels()
            if len(set(px[y * cell.get_rowstride() + x * cell.get_n_channels()] for y in range(2, 20) for x in range(2, 120, 2))) < 2:          # (an empty place: no writing in it)
                break
            cell.savev(os.path.join(frames, f'{k:05}.png'), 'png', ['compression'], ['1']); k += 1
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-framerate', '15', '-i', os.path.join(frames, '%05d.png'), '-c:v', 'libx264', '-crf', '18', '-pix_fmt', 'yuv420p', out], check=True)
    for f in os.listdir(frames):
        os.remove(os.path.join(frames, f))
    os.rmdir(frames)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--model', nargs='*', default=['models/mate-engine/lazuli.vrm']); ap.add_argument('--scene', nargs='*', default=[]); ap.add_argument('--height', type=int, default=545)
    ap.add_argument('--seams', nargs='*', help='only: her arm put in six poses, are her clothes torn? (seconds; words: seambench.js)')
    ap.add_argument('--tag', default='now'); ap.add_argument('--film', action='store_true'); ap.add_argument('--cost', action='store_true'); ap.add_argument('--seconds', type=int, default=45)
    ap.add_argument('--set', nargs='*', default=[], metavar='KEY=VALUE', help='another setting for this run: clothes_weight=0')
    a = ap.parse_args(); ok = []

    def cut_off(*_):                                                                 # (stopped or timed out: her copies must not stay behind and block the next test)
        subprocess.run(['systemctl', '--user', 'stop', f'alice-sp-{os.getpid()}-*']); print('  stopped before the end: nothing measured', flush=True); os._exit(124)
    signal.signal(signal.SIGTERM, cut_off)

    def check(name, good, detail=''):
        ok.append(good); print(f"  {'PASS' if good else 'FAIL'}  {name}" + (f'   ({detail})' if detail else ''), flush=True)
    if a.seams is not None:
        with ThreadPoolExecutor(2) as pool:
            for n, e in pool.map(lambda m: play(m, a, 'seams', a.seams, re.sub(r'\W', '', m)[-12:]), a.model):
                r = e.get('res'); print(f'== {n}' + ('' if r else str(e)[:300]))
                for t, poses in (r or {}).items():
                    print(f'    {t:8}', '  '.join(f"{p} {x['p99']}x (worst {x['worst']}, {x['at'][-16:]})" for p, x in poses.items()))
                if r and 'now' in r:
                    bad = [f"{p} {x['p99']}x {x['at']}" for p, x in r['now'].items() if x['p99'] > max(SEAM, 1.6 * min(y['p99'] for y in r['now'].values()))]; check(f'{n}: no garment tears with an arm up, out or across', not bad, ', '.join(bad))
        a.model = []
    for m in a.model:
        n, e = both(m, a, 'plain' if a.cost else 'film' if a.film else 'measure'); r = e.get('res'); print(f"== {n}  {e.get('skins') or ''}")
        if not r:
            check(f'{n}: measured', False, str(e)[:400]); continue
        with open(os.path.join(OUT, f"{a.tag}-{n}{'-cost' if a.cost else ''}.json"), 'w') as f:
            json.dump(r, f)
        if a.cost:
            print(json.dumps(r)); continue
        if a.film:
            continue
        for s, o in r.items():
            ev = ' '.join(f'{t}:{w}' for t, w in o['events']); print(f"    {s:6} over {o['crossed']:4.1f} s (own {o['own']:5.2f})  deep {o['deep']:4.1f} cm, 5 cm+ {o['much']:4.1f} s  torn {o['torn']:4.1f} s, seams 99% {o['p99']:4.1f}x worst {o['worst']:4.1f}x {o['wornAt']}  hem {o['hem']:4.1f} hair {o['hair']:4.1f}  hands {o['speed']:4.1f} m/s  turns {o['turn']:4.1f} rad/s\n           {ev}")
        count = lambda s, w: sum(x.split(' ')[-1] == w for _t, x in r[s]['events']) if s in r else 0
        for s, w in (('pass', 'reach'), ('fast', 'reach')):
            if s in r:
                check(f'{n}: {s}: no reach', not count(s, w), f'{count(s, w)} reaches')
        for s in ('left', 'right'):
            if s in r:
                got = [x for _t, x in r[s]['events'] if x.endswith('hold')]; check(f'{n}: it comes to her {s} hand and stays: she takes it once', len(got) == 1 and count(s, 'reach') == 1, f"{count(s, 'reach')} reaches, {got}")         # (hands clasped in the middle: either; that none crosses over is checked below)
        if 'edge' in r:
            check(f'{n}: wavering near her hand: at most one reach', count('edge', 'reach') <= 1, f"{count('edge', 'reach')} reaches")
        for what, k, most in (('her hand never stays over on her other side', 'crossed', CROSSED), ('her clothes are not torn', 'torn', TORN), ('her body never snaps round', 'turn', TURN), ('her hands never jump', 'speed', 10)):
            bad = [f'{s} {o[k]:.2f}' for s, o in r.items() if o[k] > most]; check(f'{n}: {what}', not bad, ', '.join(bad))
        if 'side' in r:
            rows = r['side']['rows']; first = {}
            for i, w in ((0, 'eyes'), (1, 'head'), (2, 'body')):
                z = rows[0][5 + i]; hit = next((x[0] for x in rows if 0 < x[0] < 3.8 and x[5 + i] - z > 0.12), None); first[w] = hit
            check(f'{n}: it stays beside her: eyes, head, then her body', None not in first.values() and first['eyes'] <= first['head'] < first['body'], str(first) + f", at most {max(x[6] for x in rows):.2f} / {max(x[7] for x in rows):.2f} rad")
    if ok:
        print(f"== {'PASS' if all(ok) else 'FAIL'} ({sum(ok)}/{len(ok)})")
    sys.exit(not all(ok))


if __name__ == '__main__':
    main()
