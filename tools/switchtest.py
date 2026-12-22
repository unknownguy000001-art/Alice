#!/usr/bin/env python3
"""Model switch test: unseen, no mouse, no keyboard, no windows.

    python3 tools/switchtest.py [--model models/x.vrm ...] [--quick] [--mine]      every model in models/ unless you name some

An invisible copy of her (ALICE_GHOST) starts with each model, and her skirt and long hair are measured once she stands still
(app/web/js/hangs.js). Then another copy is switched to that model while she is idle, turned, walking and dragged (--quick: walking only),
and measured the same way; the first copy gets another size, turns into a chibi and back, is hidden and shown, and its page crashes.
--mine: with a copy of your own settings instead of the defaults.
Checked: she hangs like a freshly started one each time, what is measured from her mesh is the same, and ./alice check agrees."""
import argparse, json, os, re, signal, sys, time
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, 'tools'), os.path.join(ROOT, 'app')]
from lifetest import run  # noqa: E402
from springtest import her  # noqa: E402
from alice import modelcheck, settings as cfg  # noqa: E402
from check import check as health  # noqa: E402

OUT = os.path.join(ROOT, 'spike', 'results', 'switchtest')
IDLE = 'Natural standing (Booth)'
DEG, MID = 30, 8                      # degrees between a strand and the freshly started one: the worst one (she never stands quite the same), half of them
BASE = {}                             # --mine: your own settings.toml, copied
name = lambda m: re.sub(r'\W+', '-', os.path.basename(m)[:-4])


def rows(log, since=0):
    with open(log) as f:
        f.seek(since)
        for line in f:
            try:
                yield json.loads(line)
            except ValueError:
                pass


def wait(log, since, kind, secs=30):
    end = time.time() + secs
    while time.time() < end:
        for e in rows(log, since):
            if e.get('kind') == kind:
                return e
        time.sleep(0.05)
    return {}


def look(do, log, d, tag, check=False):
    """stands still, then: how it all hangs, a picture (front, side, back), and what ./alice check says (after 8 looks, one a second)"""
    n = os.path.getsize(log); do('test:hold 90'); do('test:place 640 5000'); time.sleep(2.5); said = None
    if check:
        end = time.time() + 25
        while time.time() < end and sum(e.get('type') == 'stats' and bool(e.get('cloth')) and e.get('state') == 'ground' for e in rows(log, n)) < 11:
            time.sleep(0.3)
        said = next((r for r in health(unit_of(d))[0] if r[1] == 'hair and clothes'), None)
    n, have = os.path.getsize(log), set(os.listdir(d)); do(f'test:springs hangs {tag}'); e = {**wait(log, n, 'hangs', 15), 'check': said}
    end, new = time.time() + 4, []
    while time.time() < end and not (new := [f for f in os.listdir(d) if f.endswith('.png') and f not in have]):
        time.sleep(0.1)
    if new:
        os.replace(os.path.join(d, new[0]), os.path.join(OUT, tag + '.png'))
    return e


HOW = {'idle': [], 'turned': [('test:walk 400', 0.45)], 'walking': [('test:walk 700', 2.6)], 'dragged': [('test:drag 170 6', 1.2)]}


OTHER = {'size': 'after the size slider', 'chibi': 'as a chibi', 'unchibi': 'back from chibi', 'hidden': 'hidden and shown again', 'crash': 'after her page crashed'}


def unit_of(d):
    # (springtest.py `her` names it after the folder)
    return f'alice-sp-{os.getpid()}-' + re.sub(r'\W+', '', os.path.basename(d))[-14:]


def dbus(d, method):
    run(['gdbus', 'call', '--session', '--dest', 'dev.alice.' + re.sub(r'[^A-Za-z0-9_]', '_', unit_of(d)), '--object-path', '/dev/alice/Control', '--method', f'dev.alice.Control.{method}'], timeout=5)


def kill_page(d):
    """the page of this test's own copy, found through its unit"""
    cg = run(['systemctl', '--user', 'show', '-P', 'ControlGroup', unit_of(d)]).stdout.strip()
    for p in open(f'/sys/fs/cgroup{cg}/cgroup.procs').read().split() if cg else []:
        if os.path.basename(open(f'/proc/{p}/cmdline').read().split('\0')[0]) == 'WebKitWebProcess':
            os.kill(int(p), signal.SIGKILL)


def fresh(model, other=()):
    d = os.path.join(OUT, 'run-fresh-' + name(model)); os.makedirs(d, exist_ok=True)
    with her(model, d, idle=IDLE, **BASE) as (do, find, log):
        find('clips', 45); do('test:set life.breeze 0'); time.sleep(0.5)
        res = {'fresh': look(do, log, d, name(model) + '-fresh', True)}
        for key in other:                                  # the other ways she changes or is loaded again
            n = os.path.getsize(log);
            if key == 'size':
                for h in (420, 90, 158):
                    do(f'test:set avatar.height {h}'); time.sleep(0.6)
            elif key in ('chibi', 'unchibi'):
                do(f"test:set avatar.chibi {'true' if key == 'chibi' else 'false'}"); time.sleep(0.6)
            elif key == 'hidden':
                dbus(d, 'Toggle'); time.sleep(3); dbus(d, 'Toggle'); time.sleep(0.5)
            elif key == 'crash':
                kill_page(d); wait(log, n, 'clips'); time.sleep(1)
            res[key] = look(do, log, d, f'{name(model)}-{key}')
        return res


def switched(model, others, hows):
    """from another model to this one, in every situation: {how: what hangs}"""
    d, res = os.path.join(OUT, 'run-switch-' + name(model)), {}; os.makedirs(d, exist_ok=True)
    with her(others[0], d, idle=IDLE, **BASE) as (do, find, log):
        find('clips', 45); do('test:set life.breeze 0')
        for i, how in enumerate(hows):
            if i:
                n = os.path.getsize(log); do(f'test:set avatar.model "{others[i % len(others)]}"'); wait(log, n, 'clips'); time.sleep(0.5)
            do('test:hold 60'); do('test:place 300 5000'); time.sleep(1.2)
            for cmd, secs in HOW[how]:
                do(cmd); time.sleep(secs)
            n = os.path.getsize(log); do(f'test:set avatar.model "{model}"'); m = wait(log, n, 'model'); w = wait(log, n, 'worn'); wait(log, n, 'clips'); time.sleep(1.5 if how != 'dragged' else 5)
            res[how] = {**look(do, log, d, f'{name(model)}-{how}', how == 'walking'), 'worn': w, 'at': m.get('measuredAt')}
        res['errors'] = [e.get('msg') for e in rows(log) if e.get('type') == 'error']
    return res


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--model', nargs='*'); ap.add_argument('--quick', action='store_true'); ap.add_argument('--how', nargs='*'); ap.add_argument('--mine', action='store_true')
    a = ap.parse_args(); os.makedirs(OUT, exist_ok=True); BASE['base'] = cfg.user_path() if a.mine else ''; every = [p for p, _t, _a in cfg.models()]; models = a.model or every; ok = []

    def check(what, good, detail=''):
        ok.append(good); print(f"  {'PASS' if good else 'FAIL'}  {what}" + (f'   ({detail})' if detail else ''), flush=True)
    with ThreadPoolExecutor(2) as pool:                        # (never more than 2 copies of her)
        hows = a.how or (['walking'] if a.quick else list(HOW)); other = [] if a.quick or a.how else list(OTHER)
        F = list(pool.map(lambda m: fresh(m, other), models))
        S = list(pool.map(lambda m: switched(m, [x for x in every if x != m][every.index(m) % (len(every) - 1):] + [x for x in every if x != m], hows), models))
    json.dump({name(m): {**f, **s} for m, f, s in zip(models, F, S)}, open(os.path.join(OUT, 'result.json'), 'w'))
    for m, f, s in zip(models, F, S):
        s = {**f, **s}; f = f['fresh']; print(f'== {name(m)}: {len(f.get("rows", []))} strands')
        for how in hows + other:
            g = s[how]; pair = list(zip(f.get('rows', []), g.get('rows', [])))
            off = sorted(abs(x['deg'] - y['deg']) for x, y in pair) or [0]; deg, mid = off[-1], off[len(off) // 2]
            check(f'{OTHER.get(how) or "switched while " + how}: hangs like freshly started', 'rows' in g and len(pair) == len(f['rows']) and deg <= DEG and mid <= (20 if how == 'chibi' else MID),               # (a head twice the size: hair falls differently on her shoulders)
                   f"at most {deg:.0f} degrees off, half of them {mid:.0f}" + (f"; on her after {g['worn'].get('ms')} ms, {g['worn'].get('settle')} of them for settling" if g.get('worn') else '') + (f"; measured at {g['at']}" if g.get('at') else ''))
            check(f'{OTHER.get(how) or "switched while " + how}: measured the same from her mesh', f.get('measured') == g.get('measured'), '' if f.get('measured') == g.get('measured') else f"{f.get('measured')} / {g.get('measured')}"[:420])
        odd = [h for h in ['fresh', *hows, *other] if (h in ('fresh', 'walking')) and not ((f if h == 'fresh' else s[h]).get('check') or [False])[0]]
        check('./alice check finds her hair and clothes in order', not odd, ', '.join(f"{h}: {((f if h == 'fresh' else s[h]).get('check') or ['', '', 'no answer'])[2]}" for h in (odd or ['fresh'])))
        check('no errors', not s['errors'], str(s['errors'][:2]))
    print(f"== {'PASS' if all(ok) else 'FAIL'} ({sum(ok)}/{len(ok)})   pictures: {OUT}"); sys.exit(not all(ok))


if __name__ == '__main__':
    main()
