#!/usr/bin/env python3
"""Sitting test (round 5): she sits on a window's top edge, legs over the front, for a while; a film of her
legs (spike/results/sittest/). Checks she sits and stays seated; judge the legs by eye in the contact sheet:
knees together, feet a little apart, small alternating kicks, now and then the ankles crossed.

    python3 tools/sittest.py [--model PATH | --all-models] [--seconds 24]"""
import argparse, glob, os, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import lifetest  # noqa: E402
import climbtest  # noqa: E402
from lifetest import events, now_t, wait_for  # noqa: E402

OUT = os.path.join(ROOT, 'spike', 'results', 'sittest')


class Sit(climbtest.Climb):
    def sit(self, tag):
        self.control('test:place 640 296')
        time.sleep(2.5)
        t0 = now_t()
        self.control('sit')
        st = wait_for(lambda: [s for s in self.stats(t0) if s.get('loop') in ('sit', 'sit_m') and s.get('state') == 'ground'], 20)
        self.check(f'{tag}: sits on the window edge', bool(st), str(self.state().get('loop')))
        time.sleep(2.5)
        self.film(f'sit-{tag}', self.a.seconds, 0.4, region='480,150 320x300')
        if self.a.drape:
            self.drape(tag)
        s = self.state()
        # every seated gesture clip: she stays on the edge (a clip recorded standing lifted her into the air)
        seat, wrong = (s.get('hips') or [0, 0])[1], []
        for label in ('laughing', 'clap', 'sitwave'):
            n = len(events())
            self.control(f'test:shot sit_gesture {label}')
            e = wait_for(lambda: [x for x in events()[n:] if x.get('type') == 'stats' and x.get('shot') == 'sit_gesture' and label in (x.get('lastShot') or '')][1:2], 6)
            if not e or abs(e[0]['hips'][1] - seat) > 25:
                wrong.append((label, e and e[0]['hips'][1] - seat))
        self.check(f'{tag}: seated gestures stay on the edge', not wrong, str(wrong or 'laughing, clapping, waving'))
        s = self.state()
        self.check(f'{tag}: still seated', s.get('loop') in ('sit', 'sit_m', 'sit_gesture') or s.get('shot') == 'sit_gesture', str(s.get('loop')))

    def drape(self, tag):
        """hair and skirt on the edge (drape.js), switched off and on: the worst spring tail under the top (px)"""
        got = {}
        for on in (0, 1):
            t0 = now_t()
            self.control(f'test:drape {on}')
            wait_for(lambda: len(self.stats(t0)) >= 4, 8)
            got[on] = [s['drape'] for s in self.stats(t0)[2:] if s.get('drape')]
            lifetest.run(['grim', '-g', '520,110 240x260', os.path.join(climbtest.OUT, f'drape-{tag}-{on}.png')])
        off, now = (max(got[k], default=None) for k in (0, 1))
        # (a few tails hang on bones that are themselves under the edge: those can't come up)
        self.check(f'{tag}: hair and skirt lie on the edge (at most 15 px and 5 tails through it)', now is not None and now[0] <= 15 and now[1] <= 5,
                   f'[px, tails] {now}, without the ledge {off}')

    def main(self):
        print('== Alice sitting test', flush=True)
        self.wunit = None
        try:
            self.window()
            self.start()
            if self.a.raw:
                txt = open(lifetest.SETTINGS).read().replace('sit_legs = true', 'sit_legs = false')
                open(lifetest.SETTINGS, 'w').write(txt); time.sleep(1.2)
            self.sit(os.path.splitext(os.path.basename(self.a.model or 'default'))[0])
        finally:
            self.stop()
            if self.wunit:
                lifetest.run(['systemctl', '--user', 'stop', self.wunit])
        return all(self.results)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--model')
    ap.add_argument('--all-models', action='store_true')
    ap.add_argument('--seconds', type=float, default=24)
    ap.add_argument('--no-drape', dest='drape', action='store_false', help='skip the hair-and-skirt check')
    ap.add_argument('--raw', action='store_true', help="the sit clips' own legs (sit_legs = false)")
    a = ap.parse_args()
    a.films, a.sleep_pose, a.power, a.route, a.pull, a.only, a.methods = True, None, None, '', '', '', ''
    models = sorted(glob.glob(os.path.join(ROOT, 'models', '**', '*.vrm'), recursive=True)) if a.all_models else [a.model]
    ok = True
    for m in models:
        a.model = os.path.relpath(m, ROOT) if m else None
        out = os.path.join(OUT, os.path.splitext(os.path.basename(a.model or 'default'))[0])   # one folder per model
        lifetest.OUT = climbtest.OUT = out
        lifetest.LOG = os.path.join(out, 'alice.jsonl')
        lifetest.SETTINGS = os.path.join(out, 'settings.toml')
        os.makedirs(out, exist_ok=True)
        ok = Sit(a).main() and ok
    print(f"== {'PASS' if ok else 'FAIL'}  films in {OUT}")
    sys.exit(0 if ok else 1)
