#!/usr/bin/env python3
"""Interruption test: how smoothly she goes from one motion into another when something interrupts her.

    python3 tools/blendtest.py [--model PATH] [--trials 4] [--only grab-walk,poke-clip,...]

Each case is done with dead blending (motion.js) and with the plain cross-fades it replaces, in turns, and the page
reports the worst pop of her pose in the half second after it (px, for her head, hands, feet, ...: one frame's step
that the frames before and after don't share; the same measure as hipJump).

- grab-walk  grabbed and lifted in the middle of a walk          - poke-clip  poked while a gesture plays
- grab-clip  grabbed and lifted while a gesture plays            - fall-climb she loses her hold while climbing"""
import argparse, os, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import lifetest  # noqa: E402
import climbtest  # noqa: E402
from lifetest import events, now_t, wait_for, run  # noqa: E402

OUT = os.path.join(ROOT, 'spike', 'results', 'blendtest')
lifetest.OUT = climbtest.OUT = OUT
lifetest.LOG = os.path.join(OUT, 'alice.jsonl')
lifetest.SETTINGS = os.path.join(OUT, 'settings.toml')
CASES = ['grab-walk', 'grab-clip', 'poke-clip', 'fall-climb']
LIMIT = 14                        # px, the hip limit of climbtest


class Blend(climbtest.Climb):
    def ready(self):
        """standing on the floor left of the test window, doing nothing"""
        self.pointer(5, 5)
        t0 = now_t()
        self.control('test:place 380 715')
        self.control('test:hold 60')
        wait_for(lambda: [s for s in self.stats(t0) if s.get('state') == 'ground' and s.get('loop') == 'idle' and not s.get('shot')], 12)

    def spot(self, f):
        """a point on her body, f of the way down, from her latest box"""
        r = events(typ='rect')[-1]
        return r['x'] + r['width'] / 2, r['y'] + r['height'] * f

    def grab(self):
        x, y = self.spot(0.35)
        self.vp.move(x, y); self.vp.button('left', True)
        for i in range(1, 9):
            time.sleep(0.016); self.vp.move(x + 2 * i, y - 12 * i)

    def once(self, case):
        self.ready()
        t0 = now_t()
        if case in ('grab-walk', 'fall-climb'):
            self.control('test:hold 0')
            self.control('stroll' if case == 'grab-walk' else 'climb')
            want = 'walk' if case == 'grab-walk' else 'climb'
            if not wait_for(lambda: [s for s in self.stats(t0) if s.get('loop', '').startswith(want) and (want == 'walk' or s.get('state') == 'climb')], 25):
                return None
        else:
            self.control('test:hold 0')
            self.control('gesture')
            if not wait_for(lambda: [s for s in self.stats(t0) if s.get('shot') == 'gesture'], 12):
                return None
        t1 = now_t()
        if case == 'fall-climb':
            self.control('test:fall')
        elif case == 'poke-clip':
            self.vp.click(*self.spot(0.5))
        else:
            self.grab()
        ev = wait_for(lambda: events('interrupted', since=t1), 4)
        if case.startswith('grab'):
            self.vp.button('left', False)
        return ev[0] if ev else None

    def main(self):
        print('== Alice interruption test', flush=True)
        self.wunit = None
        table = {}
        try:
            self.window()
            self.start()
            for case in (self.a.only.split(',') if self.a.only else CASES):
                got = {0: [], 1: []}
                for _ in range(self.a.trials):
                    for dead in (0, 1):
                        self.control(f'test:dead {dead}')
                        e = self.once(case)
                        if e and e.get('dead') == bool(dead):
                            got[dead].append(e)
                table[case] = got
                new, old = ([e['px'] for e in got[k]] for k in (1, 0))
                worst = max(got[1], key=lambda e: e['px'], default={})
                self.check(f'{case}: no pop', len(new) == self.a.trials and max(new) < LIMIT,
                           f"dead blending {new} px, cross-fade {old} px; worst {worst.get('from')} -> {worst.get('to')} at the {worst.get('bone')}, {worst.get('at')} s in")
            errs = events(typ='error')
            self.check('no errors', not errs, '; '.join(str(e.get('msg', e))[:160] for e in errs[:3]))
        finally:
            self.stop()
            if self.wunit:
                run(['systemctl', '--user', 'stop', self.wunit])
        ok = all(self.results)
        print(f"== {'PASS' if ok else 'FAIL'} ({sum(self.results)}/{len(self.results)})")
        return 0 if ok else 1


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--model')
    ap.add_argument('--trials', type=int, default=4)
    ap.add_argument('--only', default='')
    a = ap.parse_args()
    a.films, a.sleep_pose, a.power, a.route, a.pull, a.methods = True, None, None, 'side', '', ''
    sys.exit(Blend(a).main())
