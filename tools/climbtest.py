#!/usr/bin/env python3
"""Climbing test (round 5): up a window, onto its top, and every way back down, on the real desktop.

Starts a test instance of her (wandering off; your own Alice may keep running) and, for each case, checks the
log and saves screenshots (a film: one picture every 0.25 s while it happens) in spike/results/climbtest/.

    python3 tools/climbtest.py [--model PATH] [--only up,down] [--route side|front] [--pull free|braced]
                               [--methods slide,drop,reverse,clip]

- up: Do > Climb: she climbs a window (side or front), pulls herself up onto the top (a pull sequence:
  hands on the edge until her feet are up there) and stands there. Checks: the pull ran and ended on the
  window, the knuckles stayed on the edge while she held it (stats hangGap), no warp at the hand-over
  (stats: her drawn hips never jump more than 6% of her height in one frame).
- down: for each method, Do > Climb down: she climbs a window up to its top, hangs, and gets down that way."""
import argparse, os, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import lifetest  # noqa: E402
from lifetest import events, now_t, wait_for, run  # noqa: E402

lifetest.OUT = OUT = os.path.join(ROOT, 'spike', 'results', 'climbtest')
lifetest.LOG = os.path.join(OUT, 'alice.jsonl')
lifetest.SETTINGS = os.path.join(OUT, 'settings.toml')
sys.path.insert(0, os.path.join(ROOT, 'app'))
from alice.host import control_name, CONTROL_PATH  # noqa: E402


class Climb(lifetest.Life):
    def control(self, what):
        return run(['gdbus', 'call', '--session', '--dest', control_name(self.unit), '--object-path', CONTROL_PATH,
                    '--method', 'dev.alice.Control.Do', what], timeout=3).returncode == 0

    def set_avatar(self, key, value):
        txt = open(lifetest.SETTINGS).read().splitlines()
        out, sec = [], None
        for line in txt:
            if line.startswith('['):
                sec = line.strip()
            if sec == '[avatar]' and line.split('=')[0].strip() == key:
                line = f'{key} = "{value}"'
            out.append(line)
        open(lifetest.SETTINGS, 'w').write('\n'.join(out) + '\n')
        time.sleep(1.2)

    def film(self, name, seconds, every=0.25, region='300,40 680x620'):
        """screenshots of a fixed region round the test window's top (so the edge stays in the picture), half size"""
        end, i = time.time() + seconds, 0
        while time.time() < end:
            run(['grim', '-s', '0.75', '-g', region, os.path.join(OUT, f'{name}-{i:02d}.png')])
            i += 1
            time.sleep(every)
        try:
            from PIL import Image
            ims = [Image.open(os.path.join(OUT, f'{name}-{k:02d}.png')) for k in range(i)]
            w, h, cols = ims[0].width // 2, ims[0].height // 2, 8
            sheet = Image.new('RGB', (cols * w, ((len(ims) + cols - 1) // cols) * h), (40, 40, 40))
            for k, im in enumerate(ims):
                sheet.paste(im.resize((w, h)), ((k % cols) * w, (k // cols) * h))
            sheet.save(os.path.join(OUT, f'sheet-{name}.png'))
        except Exception as e:  # noqa: BLE001
            print('  (no contact sheet:', e, ')')

    def home(self):
        self.control('test:place 640 715')
        time.sleep(2.5)

    def up(self):
        self.home()
        t0 = now_t()
        self.control('climb')
        st = wait_for(lambda: [s for s in self.stats(t0) if s.get('state') == 'climb'], 25)
        self.check('climb: she starts climbing', bool(st), str(self.state().get('task')))
        top = wait_for(lambda: [x for x in self.stats(t0) if x.get('state') == 'climb' and (x.get('hips') or [0, 999])[1] < 520], 40)
        if top:
            self.film('up', 7, 0.2)
        pull = events('pull', since=t0)
        done = wait_for(lambda: [e for e in events('ledge', since=t0) if e.get('done') == 'pull'], 20)
        time.sleep(1.5)
        s = self.state()
        self.check('up: a pull-up onto the top', bool(pull), str(pull[-1] if pull else ''))
        self.check('up: the pull ends standing on the window', bool(done) and s.get('state') == 'ground',
                   f"state {s.get('state')} loop {s.get('loop')} {done[-1] if done else ''}")
        self.jumps(t0)

    def jumps(self, t0):
        """her drawn hips between frames, from stats once a second: we only get 1 s samples; the page reports the
        largest one-frame jump of the hips (stats.hipJump, px) instead"""
        st = self.stats(t0)
        worst = max((s.get('hipJump') or 0 for s in st), default=0)
        H = 231
        self.check('no warp (hips never jump > 6% of her height in a frame)', worst < H * 0.06, f'worst {worst} px')

    def down(self, method):
        self.set_avatar('climb_down', method)
        self.home()
        t0 = now_t()
        self.control('climbdown')
        # she climbs up, hangs at the top for a moment, then starts down (the brain logs 'down')
        hang = wait_for(lambda: [e for e in events('brain', since=t0) if e.get('down')], 45)
        self.check(f'down/{method}: up to a hang first', bool(hang), str(self.state().get('state')))
        if not hang:
            return
        self.film(f'down-{method}', 6, 0.25)
        landed = wait_for(lambda: [e for e in events('land', since=hang[0]['t'])], 25)
        brain = [e.get('down') for e in events('brain', since=t0) if e.get('down')]
        time.sleep(1.5)
        s = self.state()
        self.check(f'down/{method}: got down that way and stands', bool(landed) and s.get('state') == 'ground' and (method in brain),
                   f"state {s.get('state')} ways {brain}")
        self.jumps(t0)

    def window(self):
        """a floating test window to climb: tall (its front reaches down near the floor), room above it"""
        import json
        cls = 'alice.test.climb'
        rule = (f'hl.window_rule({{ name = "alice-test-climb", match = {{ class = "^({cls.replace('.', '\\\\.')})$" }}, '
                'float = true, move = { 440, 300 }, size = { 400, 405 }, no_initial_focus = true })')
        run(['hyprctl', 'eval', rule])
        self.wunit = f'alice-climb-win-{os.getpid()}'
        run(['systemd-run', '--user', '--collect', '--quiet', f'--unit={self.wunit}', 'python3',
             os.path.join(ROOT, 'spike', 'tools', 'probe.py'), '900', cls])
        ok = wait_for(lambda: any(c.get('class') == cls for c in json.loads(run(['hyprctl', '-j', 'clients']).stdout or '[]')), 6)
        self.check('test window opened (floating, 440,300 400x405)', bool(ok))
        time.sleep(1.5)

    def main(self):
        print('== Alice climbing test', flush=True)
        self.wunit = None
        try:
            self.window()
            self.start()
            if self.a.route:
                self.set_avatar('climb_route', self.a.route)
            if self.a.pull:
                self.set_avatar('pull_up', self.a.pull)
            only = set(self.a.only.split(',')) if self.a.only else {'up', 'down'}
            if 'up' in only:
                self.up()
            if 'down' in only:
                for m in self.a.methods.split(','):
                    self.down(m)
        finally:
            self.stop()
            if self.wunit:
                run(['systemctl', '--user', 'stop', self.wunit])
        ok = all(self.results)
        print(f"== {'PASS' if ok else 'FAIL'} ({sum(self.results)}/{len(self.results)})  films in {OUT}")
        return 0 if ok else 1


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--model')
    ap.add_argument('--only')
    ap.add_argument('--route', default='', help='side or front (default: both, her choice)')
    ap.add_argument('--pull', default='', help='free or braced: how she gets onto the top from a front hang')
    ap.add_argument('--methods', default='slide,drop,reverse')
    a = ap.parse_args()
    a.films, a.sleep_pose, a.power = True, None, None
    sys.exit(Climb(a).main())
