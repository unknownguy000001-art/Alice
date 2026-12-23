#!/usr/bin/env python3
"""Command interface test (act.js, docs/actions.md): orders with options over D-Bus, as a menu or an AI gives them.

    python3 tools/acttest.py [--model PATH]

- docs/actions.md, ACTIONS in act.js, the do_* routines in brain.js and the Do menus in tray.py agree
- orders with options reach her; wrong ones are refused with a reason
- go_to: a window, the bar, the floor, a side; set_mood; her own choices take the same path (by: 'her')"""
import argparse, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import lifetest  # noqa: E402
import climbtest  # noqa: E402
from lifetest import events, now_t, wait_for, run  # noqa: E402
from bartest import bar_visible  # noqa: E402

OUT = os.path.join(ROOT, 'spike', 'results', 'acttest')
lifetest.OUT = climbtest.OUT = OUT
lifetest.LOG = os.path.join(OUT, 'alice.jsonl')
lifetest.SETTINGS = os.path.join(OUT, 'settings.toml')


def read(*p):
    with open(os.path.join(ROOT, *p)) as f:
        return f.read()


class ActTest(climbtest.Climb):
    def lists(self):
        code = read('app', 'web', 'js', 'act.js')
        block = code[code.index('export const ACTIONS'):code.index('};', code.index('export const ACTIONS'))]
        acts = {n: set(re.findall(r"'(\w+)'", o)) for n, o in re.findall(r'(\w+): \[([^\]]*)\]', block)}
        table = read('docs', 'actions.md').split('## Actions')[1].split('## Moods')[0]
        doc = {}
        for row in re.findall(r'^\| `(\w+)` \|[^|]*\|([^|]*)\|$', table, re.M):
            doc[row[0]] = set(re.findall(r'`(\w+)`', re.sub(r'\(also[^)]*\)', '', row[1])))
        diff = {n: (acts.get(n), doc.get(n)) for n in acts.keys() | doc.keys() if acts.get(n) != doc.get(n)}
        self.check('docs/actions.md lists the same actions and options as act.js', not diff, f'{len(acts)} actions' if not diff else str(diff))
        brain = set(re.findall(r'\*do_(\w+)\(', read('app', 'web', 'js', 'brain.js')))
        brain |= set(re.findall(r'\bbr\.do_(\w+) = ', read('app', 'web', 'js', 'parts', 'control.js')))        # (a part brings its own)
        at_once = {'wake', 'say', 'look'}                  # (nothing for her body to do)
        self.check('every action has its routine', acts.keys() - at_once <= brain, str(acts.keys() - at_once - brain))
        from alice import tray
        menu = {w for _i, _l, w in tray.DO} | {m[2] for m in tray.CLIP_MENUS if m[2]}
        self.check('every Do menu entry is one of them', menu <= acts.keys(), str(menu - acts.keys()))

    def order(self, text, pred, timeout=25):
        """give an order; the first event or stats line after it for which pred is true (its time, else None)"""
        n = len(events())
        self.control(text)
        return wait_for(lambda: next((e for e in events()[n:] if pred(e)), None), timeout)

    def brain(self, text, what, options=None):
        e = self.order(text, lambda e: e.get('kind') == 'brain' and e.get('start') == what, 12)
        self.check(f'"{text}": she starts it, by you', bool(e) and e.get('by') == 'you' and (e.get('options') or {}) == (options or {}), str(e and {k: e.get(k) for k in ('start', 'by', 'options')}))

    def main(self):
        print('== Alice command interface test', flush=True)
        self.wunit, was = None, bar_visible()
        try:
            self.lists()
            if was is False:
                run(['noctalia', 'msg', 'bar-show'])          # (she is sent to it; put back at the end)
            self.window()
            self.start()
            self.home()
            for text, why in (('juggle', 'unknown action'), ('climb route=roof', 'route must be'), ('sit speed=3', 'unknown option'), ('go_to', 'needs a surface'), ('set_mood hungry', 'mood must be')):
                e = self.order(text, lambda e: e.get('kind') == 'act-refused', 4)
                self.check(f'"{text}" is refused', bool(e) and why in e['error'], str(e and e['error']))
            e = self.order('set_mood happy seconds=2', lambda e: e.get('kind') == 'mood', 4)
            self.check('set_mood', bool(e) and e.get('name') == 'happy' and e.get('seconds') == 2, str(e))
            self.brain('stand seconds=1', 'stand', {'seconds': 1})
            e = self.order('stand seconds=1', lambda e: e.get('kind') == 'brain' and e.get('done') == 'stand', 6)
            self.check('... and is done after the second', bool(e), str(e))
            self.brain('stroll dir=left', 'stroll', {'dir': 'left'})
            e = self.order('go_to climb', lambda e: e.get('type') == 'stats' and e.get('state') == 'ground' and e.get('platform') not in ('floor', None), 60)
            self.check('go_to a window by its class: she stands on it', bool(e), str(e and e['platform']))
            e = self.order('go_to bar', lambda e: e.get('type') == 'stats' and e.get('state') == 'hang' and e.get('platform') == 'bar', 30)
            self.check('go_to bar: she hangs from it', bool(e), str(e and (e['platform'], e.get('hangGap'))) if e else f"state {self.state().get('state')} (is the bar shown?)")
            e = self.order('go_to floor', lambda e: e.get('type') == 'stats' and e.get('state') == 'ground' and e.get('platform') == 'floor', 40)
            self.check('go_to floor', bool(e))
            e = self.order('go_to right', lambda e: e.get('kind') == 'brain' and e.get('done') == 'go_to', 40)
            self.check('go_to right: at the right side', bool(e) and (self.state().get('hips') or [0])[0] > 1100, str(self.state().get('hips')))
            # her own choices: wandering on; she takes her time between two things (js/wants.js, pause) and has a reason for each
            txt = open(lifetest.SETTINGS).read().replace('wander = false', 'wander = true')
            t0 = now_t()
            open(lifetest.SETTINGS, 'w').write(txt)
            own = wait_for(lambda: [e for e in events('brain', since=t0) if e.get('start') and e.get('by') == 'her'], 75)
            self.check('her own choice comes the same way, with its reason', bool(own) and bool(own[0].get('why')), str(own and (own[0].get('start'), own[0].get('why'))))
            errs = events(typ='error') + [e for e in events('brain') if e.get('error')]
            self.check('no errors', not errs, '; '.join(str(e.get('msg') or e.get('error'))[:200] for e in errs[:3]))
        finally:
            self.stop()
            if self.wunit:
                run(['systemctl', '--user', 'stop', self.wunit])
            if was is False:
                run(['noctalia', 'msg', 'bar-hide'])
        ok = all(self.results)
        print(f"== {'PASS' if ok else 'FAIL'} ({sum(self.results)}/{len(self.results)})")
        return 0 if ok else 1


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--model')
    a = ap.parse_args()
    a.films, a.sleep_pose, a.power, a.route, a.pull, a.only, a.methods = True, None, None, '', '', '', ''
    sys.exit(ActTest(a).main())
