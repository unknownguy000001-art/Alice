#!/usr/bin/env python3
"""Do her hands and forearms go into her body and clothes when the cursor is about? Unseen, no mouse, no keyboard, no windows.

    python3 tools/armtest.py [--model models/x.vrm ...] [--before] [--phases look all ...] [--jobs 2]      every model unless you name some; about 4 minutes (more than 2 copies of her at once strain the laptop)

An invisible copy of her (ALICE_GHOST) wears each model; a made-up cursor (app/web/js/armbench.js) circles her at three distances, comes to
her hand and leads it across her, races about, rubs her head and picks her up. In every frame her forearms, hands and fingers are measured
against her mesh as it is drawn. All depths in cm on a 1.5 m model. --before: without the fixes, to compare. Pictures of the worst moment
of each phase, and the numbers: spike/results/arms-after (arms-before)."""
import argparse, json, os, re, sys, time
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, 'tools'), os.path.join(ROOT, 'app')]
import springtest  # noqa: E402
from alice import settings as cfg  # noqa: E402

IDLE = 'Natural standing (Booth)'                  # (always the same one, so that runs can be compared)
SPIN, HEM, HEM_LAND, HAIR, HAIR_LAND, FRONT = 2.2, 15, 30, 25, 35, 8      # her body turning after your hand, rad/s; how high her hem (its mean) and her long hair fly, cm: with the cursor about, and picked up and let down
#                                                                    (a braid bent over her hip as she bows ends ~18 cm higher and still hangs); how far a strand from behind her comes in front, cm
OFTEN, MUCH, FAST = 4.5, 0.04, 10                    # 95% of the frames no deeper than this (cm); 5 cm and more in at most this share; m/s, against her hips


def one(model, how, phases):
    out, n = os.path.join(ROOT, 'spike', 'results', f'arms-{how}'), re.sub(r'\W+', '-', os.path.basename(model)[:-4])
    d = os.path.join(out, n[-14:]); os.makedirs(d, exist_ok=True)
    for f in os.listdir(d):
        if f.endswith('.png'):
            os.remove(os.path.join(d, f))
    with springtest.her(model, d, look_at_cursor='true', idle=IDLE, hand_holding='true') as (do, find, _log):
        e = find('clips', 60)
        if 'error' not in e:
            time.sleep(1.5); do('test:hold 90'); do(f"test:springs {how.split('-')[0]}"); do(f'test:arms {how} ' + ' '.join(phases)); e = find('arms', 90); find('picture-saved', 5)
    for f in os.listdir(d):
        if f.endswith('.png'):
            os.replace(os.path.join(d, f), os.path.join(out, n + '.png'))
    with open(os.path.join(out, n + '.json'), 'w') as f:
        json.dump(e, f)
    return n, e


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--model', nargs='*'); ap.add_argument('--before', action='store_true'); ap.add_argument('--phases', nargs='*', default=[]); ap.add_argument('--jobs', type=int, default=2)
    a = ap.parse_args(); a.jobs = min(a.jobs, 2); ok, how = [], 'before' if a.before else 'after'

    def check(name, good, detail=''):
        ok.append(good); print(f"  {'PASS' if good else 'FAIL'}  {name}" + (f'   ({detail})' if detail else ''), flush=True)
    with ThreadPoolExecutor(a.jobs) as pool:
        for n, e in pool.map(lambda m: one(m, how, a.phases), a.model or [p for p, _t, _a in cfg.models()]):
            r = e.get('res'); order = r.pop('order', None) if r else None
            if not r:
                check(f'{n}: measured', False, str(e.get('msg') or e.get('error'))[:300]); continue
            print(f'== {n}')
            for p, x in r.items():
                print(f"    {p:6} deepest {x['deep']:5}  95% {x['p95']:5}  5 cm and more {x['much']:5.1%}  hands up to {x['speed']:4.1f} m/s  | body turns {x['spin']:4.1f} rad/s, hem up {x['hem']:5.1f}, long hair up {x['hair']:5.1f}, in front {x['front'] if x['front'] > -99 else '-':>5}  | {x['what']}")
            judged = {p: x for p, x in r.items() if 'taking' not in r or p not in ('hands', 'all', 'lead')}       # (those three as one: 'taking')
            bad = [f"{p} {x['p95']}" for p, x in judged.items() if x['p95'] > OFTEN]; check(f'{n}: hands and forearms stay out of her (95% of the time under {OFTEN} cm)', not bad, ', '.join(bad))
            bad = [f"{p} {x['much']:.1%}" for p, x in judged.items() if x['much'] > MUCH]; check(f'{n}: 5 cm and more only for a moment (at most {MUCH:.0%} of a phase)', not bad, ', '.join(bad))
            for _again in range(2):                                                # (a stutter in those moments: all in one frame, no order to see)
                if order and order['gap'] > 0.08:
                    order = (one(next(m for m in a.model or [p for p, _t, _a in cfg.models()] if re.sub(r'\W+', '-', os.path.basename(m)[:-4]) == n), how + '-again', ['stay'])[1].get('res') or {}).get('order') or order
            if order:
                o = [order['eyes'], order['head'], order['body']]; check(f'{n}: your hand goes off to one side: first her eyes, then her head, then her body', None not in o and o[0] < o[1] < o[2], f"after {o[0]}, {o[1]}, {o[2]} s; {order['then']}")
            bad = [f"{p} {x['front']} ({x.get('frontAt')})" for p, x in r.items() if x['front'] > FRONT]; check(f'{n}: long hair stays behind her', not bad, ', '.join(bad))
            bad = [f"{p} {x['spin']}" for p, x in r.items() if x['spin'] > SPIN]; check(f'{n}: her body never snaps round after the cursor', not bad, ', '.join(bad))
            bad = [f"{p}: hem {x['hem']}, hair {x['hair']}" for p, x in r.items() if x['hem'] > (HEM_LAND if p == 'drag' else HEM) or x['hair'] > (HAIR_LAND if p == 'drag' else HAIR)]; check(f'{n}: skirt and long hair stay down', not bad, ', '.join(bad))
            bad = [f"{p} {x['speed']} ({x.get('fast')})" for p, x in r.items() if p != 'drag' and x['speed'] > FAST]; check(f'{n}: her hands never jump', not bad, ', '.join(bad))
    print(f"== {'PASS' if all(ok) else 'FAIL'} ({sum(ok)}/{len(ok)})   pictures: {os.path.join(ROOT, 'spike', 'results', 'arms-' + how)}")
    sys.exit(not all(ok))


if __name__ == '__main__':
    main()
