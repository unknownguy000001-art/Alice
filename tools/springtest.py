#!/usr/bin/env python3
"""Hair and clothes test: unseen, no mouse, no keyboard, no windows.

    python3 tools/springtest.py [--model models/x.vrm ...] [--jobs 2] [--trace]      every model in models/ unless you name some
    python3 tools/springtest.py --hang [--model models/x.vrm ...]     how far her long strands hang from straight down once she is still
                                                                    (standing, after a walk, a turn, a jump), which have no weight; pictures
    python3 tools/springtest.py --float [--model models/x.vrm ...]  curled up in the air: does her skirt cover her hips? pictures (1 min)
    python3 tools/springtest.py --moves [--model models/x.vrm ...]  her real moves instead (walk, sit, lie, hang, climb, fly, dragged, dropped):
                                                                    pictures, whether hair and skirt stay on the edge,
                                                                    and that the limit on long cloth is off there; ~1.5 min a model

An invisible copy of her (ALICE_GHOST) wears each model and makes one made-up movement (stand, turn, walk, stop, jump, land:
app/web/js/springbench.js) at 16, 36, 72 and 144 frames per second, with her springs. Checked: the same motion at every frame rate, calm soon after a stop, still when she is still, her rest shape
kept, nothing deep in her legs and trunk, what it costs; and (whipbench.js) that a long skirt and long hair don't whip
up when she turns quickly or lands, while a short skirt still swings. All lengths in px at her size there."""
import argparse, contextlib, json, os, re, sys
from concurrent.futures import ThreadPoolExecutor
import subprocess, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, 'tools'), os.path.join(ROOT, 'app')]
from lifetest import IGPU, run  # noqa: E402
from alice import modelcheck, settings as cfg  # noqa: E402

OUT = os.path.join(ROOT, 'spike', 'results', 'springtest')
DEEP, COST = 3, 35                                   # a tail in her legs or trunk, px (measured 2026-12-22: at most 2.3); ms of a core per second at 72 fps (13.4, on a busy laptop 33)
BARE = 110                                           # cm2 of her hips to be seen from any side while she floats curled up (measured 0 to 98; when her skirt only hung: 100 to 254)
SHORTS = {'VRM1_Constraint_Twist_Sample'}            # no skirt: shorts, and a shirt with a few joints
SEAT = {'green-hair-hat-girl': 10}                   # px in what she sits on: 3, and her big tail, which always was that deep


# (name, commands with the seconds after each, seconds between two pictures)
MOVES = [('walk', [('test:place 500 {h}', 1.2), ('strip', 0), ('test:walk 230', 4.2)], 0.2), ('fall', [('test:place 700 500', 0), ('strip', 2.6)], 0.12),
         ('drag', [('strip', 0), ('test:drag 170 5', 6.5)], 0.32), ('fly', [('test:hover 900 400', 0), ('strip', 4.2)], 0.2),
         ('sitfloor', [('sitfloor seconds=20', 'sit_floor'), ('strip', 2.2)], 0.1), ('dangle', [('dangle seconds=20', 'sit'), ('strip', 4.2)], 0.2),
         ('hang', [('hang to=bar', 'hang'), ('strip', 2.2)], 0.1), ('climb', [('test:place 640 {h}', 1.2), ('climb route=screen', 'climb'), ('strip', 4.2)], 0.2)]


def film(model, half):
    """her real moves, unseen; pictures in OUT/moves/<model>-<half>/<move>.png; what she lies on, and how much of the limit on long cloth is on (springs.js, WHIP)"""
    n = re.sub(r'\W+', '-', os.path.basename(model)[:-4])
    d = os.path.join(OUT, 'moves', f'{n}-{half}')
    os.makedirs(d, exist_ok=True)
    for f in os.listdir(d):
        os.remove(os.path.join(d, f))
    drape, errors = {}, []
    with her(model, d, jumps='true') as (do, find, log):
        if 'error' in find('clips', 45):
            return {}, ['she did not load']
        time.sleep(1); do('test:set life.breeze 0')
        h = json.loads(next(x for x in open(log) if '"webgl"' in x))['css'][1] - 1
        for name, steps, every in MOVES[4 * half:4 * half + 4]:
            do('test:hold ' + ('0' if name in ('sitfloor', 'dangle', 'hang', 'climb') else '60')); seen = os.path.getsize(log); have = set(os.listdir(d))
            for cmd, secs in steps:
                do(f'test:strip {every} 20' if cmd == 'strip' else cmd.format(h=h))
                if isinstance(secs, str):                  # until she does it
                    end = time.time() + 25
                    while time.time() < end and f'"loop": "{secs}"' not in open(log).read()[seen:]:
                        time.sleep(0.2)
                else:
                    time.sleep(secs)
            end = time.time() + 5
            while time.time() < end and not (new := [f for f in os.listdir(d) if f.endswith('.png') and f not in have]):
                time.sleep(0.2)
            if new:
                os.rename(os.path.join(d, new[0]), os.path.join(d, name + '.png'))
            with open(log) as f:
                f.seek(seen); rows = [json.loads(x) for x in f if x.startswith('{') and x.endswith('}\n')]
            errors += [e.get('msg') for e in rows if e.get('type') == 'error']
            on = [e['drape'] for e in rows if e.get('type') == 'stats' and e.get('drape')]
            drape[name] = max(on) if on else None
            whip = [e['whip'] for e in rows if e.get('type') == 'stats' and e.get('whip') is not None and (name != 'climb' or e['state'] == 'climb')]
            drape[name + ' whip'] = whip[-1] if whip else None
    return drape, errors


@contextlib.contextmanager
def her(model, d, idle='', base='', **more):
    # base: a copy of somebody's real settings instead of the defaults; only what a test must not do is switched off in it
    log, st, unit = os.path.join(d, 'alice.jsonl'), os.path.join(d, 'settings.toml'), f'alice-sp-{os.getpid()}-{re.sub(chr(92) + "W+", "", os.path.basename(d))[-14:]}'
    if os.path.exists(log):
        os.remove(log)
    txt = open(base or cfg.DEFAULTS).read()
    calm = {'wander': 'false', 'hotkey': '""', 'model': f'"{model}"', 'random_messages': 'false', 'volume': '0'}
    for k, v in {**calm, **more}.items() if base else {'wander': 'false', 'hotkey': '""', 'intro': 'false', 'model': f'"{model}"', 'random_messages': 'false', 'hand_holding': 'false', 'night_start': '0', 'night_end': '0', 'height': '158',
                 'sleep_after_idle': '0', 'look_at_cursor': 'false', 'glances': 'false', 'walk': '"Walk (Mate Engine)"', **more}.items():
        txt = re.sub(rf'(?m)^{k} = [^#\n]*', f'{k} = {v} ', txt)
    txt = re.sub(r'(?m)^idle = ""', f'idle = "{idle}"', txt)          # (which idle she stands in; else one by chance)
    with open(st, 'w') as f:
        f.write(txt)
    run(['systemd-run', '--user', '--collect', '--quiet', f'--unit={unit}', *IGPU, f'--setenv=ALICE_LOG={log}', f'--setenv=ALICE_SETTINGS={st}', f'--setenv=ALICE_UNIT={unit}',
         '--setenv=ALICE_GHOST=1', f'--setenv=ALICE_PICTURES={d}', 'python3', os.path.join(ROOT, 'app', 'run.py')])

    def find(kind, secs):
        end = time.time() + secs
        while time.time() < end:
            for line in open(log) if os.path.exists(log) else []:
                try:
                    e = json.loads(line)
                except ValueError:
                    continue
                if e.get('kind') == kind or (kind != 'clips' and e.get('type') == 'error'):
                    return e
            time.sleep(0.2)
        return {'error': f'no {kind} event in {secs} s'}

    def do(what):
        run(['gdbus', 'call', '--session', '--dest', 'dev.alice.' + re.sub(r'[^A-Za-z0-9_]', '_', unit), '--object-path', '/dev/alice/Control', '--method', 'dev.alice.Control.Do', what], timeout=5)
    try:
        yield do, find, log
    finally:
        run(['systemctl', '--user', 'stop', unit], timeout=10)


def one(model, trace=False):
    d = os.path.join(OUT, re.sub(r'\W+', '-', os.path.basename(model)))
    os.makedirs(d, exist_ok=True)
    with her(model, d) as (do, find, _log):
        e = find('clips', 45)
        if 'error' not in e:
            time.sleep(1); do('test:springs bench' + (' trace' if trace else ''))
            e = find('springs', 60)
        return model, e


def hang(model):
    """app/web/js/hangbench.js: its event; the picture in spike/results/hang/"""
    out, n = os.path.join(ROOT, 'spike', 'results', 'hang'), re.sub(r'\W+', '-', os.path.basename(model)[:-4])
    d = os.path.join(out, n[-14:]); os.makedirs(d, exist_ok=True)
    with her(model, d) as (do, find, _log):
        e = find('clips', 45)
        if 'error' not in e:
            time.sleep(1); do('test:springs hang'); e = find('hang', 60); find('picture-saved', 5)
    for f in os.listdir(d):
        if f.endswith('.png'):
            os.replace(os.path.join(d, f), os.path.join(out, n + '.png'))
    return model, e


def float_(model):
    """she floats, curled up; the four views in spike/results/float/, and how much of her hips is bare (hangbench.js, cover): standing, and there"""
    out, n = os.path.join(ROOT, 'spike', 'results', 'float'), re.sub(r'\W+', '-', os.path.basename(model)[:-4])
    d = os.path.join(out, n[-14:]); os.makedirs(d, exist_ok=True)
    for f in os.listdir(d):
        if f.endswith('.png'):
            os.remove(os.path.join(d, f))
    with her(model, d) as (do, find, log):
        e = find('clips', 45)
        if 'error' in e:
            return model, [e]
        time.sleep(1); do('test:hold 60'); do('test:set life.breeze 0'); do('test:springs cover'); time.sleep(1.5); do('test:hover 900 400'); time.sleep(5); do('test:springs cover'); time.sleep(1.5)
        rows = [json.loads(x) for x in open(log) if x.startswith('{') and x.endswith('}\n')]
    for f in sorted((f for f in os.listdir(d) if f.endswith('.png')), key=lambda f: os.path.getmtime(os.path.join(d, f)))[-1:]:
        os.replace(os.path.join(d, f), os.path.join(out, n + '.png'))
    return model, [e for e in rows if e.get('kind') == 'cover' or e.get('type') == 'error']


def hang_all(models, check, jobs=2):
    rows, none = [], []
    with ThreadPoolExecutor(jobs) as pool:
        for model, e in pool.map(hang, models):
            n = os.path.basename(model)[:-4]
            if 'rows' not in e:
                check(f'{n}: measured', False, str(e.get('msg') or e.get('error'))[:300]); continue
            mine = [{**r, 'model': n, 'now': max(a for a, _ in r['still'].values())} for r in e['rows'] if r['kind'] in ('hair', 'other')]
            rows += mine; none += [(n, a, on) for a, on in e['none']]
            if not e['joints']:
                print(f'  {n}: the model has no joints that swing (its hair is stiff)'); continue
            long = [r for r in mine if r['cm'] >= 25]; short = [r for r in mine if r['cm'] < 18 and r['tuned']]
            check(f'{n}: all hair has weight', not [r for r in mine if not r['tuned']], ', '.join(r['name'] for r in mine if not r['tuned']))
            check(f'{n}: long strands hang (40 cm and more: within 20 degrees; from 25 cm on: no further out than they were made)', all(r['now'] <= (20 if r['cm'] >= 40 else max(26, r['made'][0] + 6)) for r in long), ', '.join(f"{r['name']} {r['now']}" for r in long if r['now'] > 20))
            check(f'{n}: bangs and styled hair keep their shape (12 degrees)', all(abs(r['now'] - r['made'][0]) <= 12 for r in short), ', '.join(f"{r['name']} {r['made'][0]} -> {r['now']}" for r in short if abs(r['now'] - r['made'][0]) > 12))
    print('  worst first (cm on a 1.5 m model; degrees from straight down, root to tip):')
    for r in sorted((r for r in rows if r['cm'] >= 25 or not r['tuned']), key=lambda r: -r['now'])[:40]:
        print(f"    {r['model'][:24]:24} {r['name'][:30]:30} {r['cm']:6} cm  made {r['made'][0]:3}  now {r['now']:3}  highest while she moves {r['top']:3}{'' if r['tuned'] else '   NO WEIGHT'}")
    for n in dict.fromkeys(n for n, _, _ in none):
        by = {}
        for m, a, on in none:
            if m == n:
                by.setdefault(on, []).append(a)
        print(f'  no weight, {n}: ' + '; '.join(f'on her {on}: {len(v)} ({", ".join(v[:3])}{", ..." if len(v) > 3 else ""})' for on, v in by.items()))
    print(f"  pictures: {os.path.join(ROOT, 'spike', 'results', 'hang')}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--model', nargs='*'); ap.add_argument('--jobs', type=int, default=2); ap.add_argument('--trace', action='store_true')
    ap.add_argument('--moves', action='store_true'); ap.add_argument('--hang', action='store_true'); ap.add_argument('--float', action='store_true')
    a = ap.parse_args(); a.jobs = min(a.jobs, 2)                      # (more copies of her at once strain the laptop)
    ok = []

    def check(name, good, detail=''):
        ok.append(good); print(f"  {'PASS' if good else 'FAIL'}  {name}" + (f'   ({detail})' if detail else ''), flush=True)
    if a.float:
        with ThreadPoolExecutor(a.jobs) as pool:
            for model, e in pool.map(float_, a.model or [p for p, _t, _a in cfg.models()]):
                n = os.path.basename(model)[:-4]
                if len(e) != 2 or any('bare' not in x for x in e) or e[1]['loop'] != 'float':
                    check(f'{n}: measured', False, str(e)[:300]); continue
                if not e[1]['skirt'] or n in SHORTS:
                    print(f"  {n}: no skirt that moves; bare or shorts {e[0]['bare']} -> {e[1]['bare']} cm2"); continue
                check(f'{n}: her skirt covers her hips when she floats curled up', max(e[1]['bare']) <= BARE, f"bare, front, left, back, right: standing {e[0]['bare']}, floating {e[1]['bare']} cm2; springs {e[0]['cost']} -> {e[1]['cost']} ms per second")
        print(f"  pictures: {os.path.join(ROOT, 'spike', 'results', 'float')}\n== {'PASS' if all(ok) else 'FAIL'} ({sum(ok)}/{len(ok)})"); sys.exit(not all(ok))
    if a.hang:
        hang_all(a.model or [p for p, _t, _a in cfg.models()], check, a.jobs)
        print(f"== {'PASS' if all(ok) else 'FAIL'} ({sum(ok)}/{len(ok)})"); sys.exit(not all(ok))
    if a.moves:
        with ThreadPoolExecutor(a.jobs) as pool:
            for model in a.model or [p for p, _t, _a in cfg.models()]:
                (r0, e0), (r1, e1) = pool.map(lambda half: film(model, half), (0, 1)); new, bad, who = {**r0, **r1}, e0 + e1, os.path.basename(model)[:-4]
                print(f'== {who}', flush=True)
                for name in ('sitfloor', 'dangle'):
                    n = (new.get(name) or [None])[0]
                    check(f'{name}: hair and skirt stay on it', n is not None and n <= SEAT.get(who, 3), 'nothing to lie on' if n is None else f'deepest in what she is on: {n} px')
                on = {m: new.get(m + ' whip') for m, _s, _e in MOVES}
                if any(x is not None for x in on.values()):
                    check('the limit on long cloth is off when she sits, hangs, climbs or flies', all(on[m] == 0 for m in ('fly', 'sitfloor', 'dangle', 'hang', 'climb')), str(on))
                check('no errors', not bad, str(bad[:2]))
        print(f'  pictures: {OUT}/moves')
        print(f"== {'PASS' if all(ok) else 'FAIL'} ({sum(ok)}/{len(ok)})"); sys.exit(not all(ok))
    models = a.model or [p for p, _t, _a in cfg.models()]
    with ThreadPoolExecutor(a.jobs) as pool:
        for model, e in pool.map(lambda m: one(m, a.trace), models):
            print(f'== {model}')
            if e.get('type') == 'error' or 'kinds' not in e:
                check('measured', False, str(e.get('msg') or e.get('error'))[:300]); continue
            print('   ', e['count'] or 'no springs', '| capsules, px:', e['body'], '| pairs and largest:', e['pairs'])
            with_name = modelcheck.springs(cfg.vrm_json(os.path.join(ROOT, model))[0], modelcheck.own_names(model))[0]
            check('the model check counts the same', with_name == e['count'], '' if with_name == e['count'] else f'{with_name}')
            for k, n in e['kinds'].items():
                print(f"    {k:9} swing {n['swing']:5} px | from 144 fps, mean/most: 72 {n['72']} 36 {n['36']} 16 {n['16']} | "
                      f"calm after stop {n['stop']}, landing {n['land']} | still {n['still']} | shape {n['shape']} | breeze {e['breeze'][k]}")
            for k in e['kinds']:
                if a.trace and k in e['tip']:
                    print(f'    {k}', e['tip'][k])
            print(f"    cost, ms per second: {e['cost']}; deepest in her {e['deep']} px")
            if not e['kinds']:
                continue
            tuned = {k: r for k, r in e['kinds'].items() if k != 'other'}
            if not tuned:
                continue
            check('the same at 16, 36, 72 and 144 fps', all(n['16'][0] <= 0.5 and n['36'][0] <= 0.4 and n['72'][0] <= 0.2 for n in tuned.values()), 'mean difference in px, worst kind at 16 fps: ' + str(max(n['16'][0] for n in tuned.values())))
            check('calm soon', all(n['stop'][0] <= 1.7 and n['land'][0] <= 2 and n['stop'][1] <= 3 for n in tuned.values()), 'at most ' + str(max(n['stop'][0] for n in tuned.values())) + ' s after a stop')
            check('no wobble while she is still', all(n['still'] <= 0.3 for n in tuned.values()), str(max(n['still'] for n in tuned.values())) + ' px')
            rest = {k: v for k, v in e['restless'].items() if k != 'other'}
            check('comes to rest when she leans and tilts her head, too', all(v <= 1 for v in rest.values()), ', '.join(f'{k} {v} px' for k, v in rest.items()))
            check('nothing deep in her', e['deep'][0] <= DEEP, f"{e['deep'][0]} px")
            for move, w in ((m, e['whip'][m]) for m in ('turn', 'land')):
                long, up = e['whip']['long'], {k: w[k] for k in ('skirt', 'hair') if k in w}
                print(f'    {move}: ' + ', '.join(f"{k} ({long[k]} cm) up {x['up']} cm, calm after {x['calm']} s" for k, x in up.items()) + (f", hair in front {w['front']} cm" if 'front' in w else ''))
                check(f'{move}: skirt and long hair do not whip up', all(x['up'] <= (10 if k == 'skirt' else 12) and x['calm'] <= 1 for k, x in up.items()), ', '.join(f"{k} {x['up']} cm" for k, x in up.items()))
                if 'front' in w:
                    check(f'{move}: long hair stays behind her', w['front'] <= 10, f"{w['front']} cm")
            if 20 <= e['whip']['long']['skirt'] <= 36:
                check('a short skirt still swings', e['whip']['turn']['skirt']['top'] >= 8, f"{e['whip']['turn']['skirt']['top']} cm")
            check('cheap', e['cost']['72'] <= COST, f"{e['cost']['72']} ms per second at 72 fps")
    print(f"== {'PASS' if all(ok) else 'FAIL'} ({sum(ok)}/{len(ok)})")
    sys.exit(not all(ok))


if __name__ == '__main__':
    main()
