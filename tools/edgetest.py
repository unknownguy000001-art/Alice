#!/usr/bin/env python3
"""Window-edge test (round 3): what she does with maximized / tiled windows and their edges.

Runs on your real desktop as it is (your windows are the scene; a maximized or tiled window right under the
bar is the case that matters), plus one small floating test window with little room above it.
Moves the real pointer (drag + drop). Screenshots in spike/results/edgetest/.

    python3 tools/edgetest.py [--model PATH] [--only lean,peek,dangle,catch,lowtop]

- lean: Do > Lean: she stands at a window side or the screen side, tilted onto it
- peek: Do > Peek: she goes behind an edge (the part behind it hidden) and leans out
- dangle: Do > Sit on the screen bottom: sitting on the bottom edge, legs below the screen
- catch: dragged up with a top edge at her chest and let go: she catches it and hangs (not a fall)
- lowtop: a floating window 100 px under the screen top (room to lie, not to stand or sit): caught, then she
  pulls up and lies on it (or lets go)"""
import argparse, json, os, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import lifetest  # noqa: E402
from lifetest import events, now_t, wait_for, run  # noqa: E402

lifetest.OUT = OUT = os.path.join(ROOT, 'spike', 'results', 'edgetest')
lifetest.LOG = os.path.join(OUT, 'alice.jsonl')
lifetest.SETTINGS = os.path.join(OUT, 'settings.toml')


class Edge(lifetest.Life):
    def wait_pose(self, t0, poses, timeout):
        return wait_for(lambda: [s for s in self.stats(t0) if s.get('pose') in poses], timeout)

    def lean(self):
        t0 = now_t()
        self.do('lean')
        st = self.wait_pose(t0, ('lean',), 25)
        time.sleep(2)
        self.snap('lean')
        self.check('lean: she leans on an edge', bool(st), f"loop {st[-1].get('loop')}" if st else str(self.state().get('task')))
        self.do('stroll'); time.sleep(4)

    def peek(self):
        t0 = now_t()
        self.do('peek')
        st = self.wait_pose(t0, ('peek',), 40)
        time.sleep(2)
        self.snap('peek')
        s = self.state()
        self.check('peek: she hides behind an edge and leans out', bool(st), f"loop {s.get('loop')} box {s.get('box')}")
        done = wait_for(lambda: [e for e in events('brain', since=t0) if e.get('done') == 'peek'], 40)
        self.check('peek: she comes back out', bool(done))

    def dangle(self):
        t0 = now_t()
        self.do('dangle')
        st = self.wait_pose(t0, ('sit',), 25)
        time.sleep(2.5)
        self.snap('dangle')
        self.check('sits on the screen bottom edge (legs off the screen)', bool(st), f"loop {self.state().get('loop')}")
        self.do('stroll'); time.sleep(5)

    def drag_up_to(self, y_cursor):
        bx = self.state().get('box') or [0, 0, 0, 0]
        x, y = bx[0] + bx[2] / 2, bx[1] + bx[3] * 0.45
        self.pointer(x, y)
        time.sleep(0.3)
        self.vp.button('left', True)
        for i in range(1, 25):
            self.vp.move(x, y + (y_cursor - y) * i / 24)
            time.sleep(0.02)
        time.sleep(0.5)
        self.vp.button('left', False)

    def catch(self):
        self.pointer(5, 5); time.sleep(1)
        t0 = now_t()
        self.drag_up_to(45)
        time.sleep(1.2)
        self.snap('caught')
        caught = events('caught', since=t0)
        st = self.state()
        self.check('let go near a top edge: she catches it and hangs', bool(caught) and st.get('state') == 'hang',
                   f"caught {len(caught)}, state {st.get('state')}")
        self.pointer(5, 5)
        wait_for(lambda: self.state().get('state') == 'ground', 20)
        time.sleep(3)

    def lowtop(self):
        cls = 'alice.test.low'          # a GTK application id: needs dots
        rule = (f'hl.window_rule({{ name = "alice-test-low", match = {{ class = "^({cls.replace('.', '\\\\.')})$" }}, '
                'float = true, move = { 420, 100 }, size = { 440, 260 }, no_initial_focus = true })')
        run(['hyprctl', 'eval', rule])
        unit = f'alice-edge-win-{os.getpid()}'
        run(['systemd-run', '--user', '--collect', '--quiet', f'--unit={unit}', 'python3',
             os.path.join(ROOT, 'spike', 'tools', 'probe.py'), '300', cls])
        try:
            if not wait_for(lambda: any(c.get('class') == cls for c in json.loads(run(['hyprctl', '-j', 'clients']).stdout or '[]')), 6):
                raise RuntimeError('test window never opened')
            time.sleep(1.5)
            # walk her under it first (the middle of the screen)
            bx = self.state().get('box') or [0, 0, 0, 0]
            x, y = bx[0] + bx[2] / 2, bx[1] + bx[3] * 0.45
            self.pointer(x, y); time.sleep(0.3)
            self.vp.button('left', True)
            for i in range(1, 25):
                self.vp.move(x + (640 - x) * i / 24, y + (175 - y) * i / 24)
                time.sleep(0.02)
            time.sleep(0.5)
            t0 = now_t()
            self.vp.button('left', False)
            time.sleep(1.2)
            self.snap('lowtop-caught')
            caught = events('caught', since=t0)
            self.check('low window top: she catches it', bool(caught), f"state {self.state().get('state')}")
            self.pointer(5, 5)
            got = wait_for(lambda: [s for s in self.stats(t0) if s.get('pose') == 'lie' or s.get('state') == 'air'], 20)
            time.sleep(2.5)
            self.snap('lowtop-after')
            how = 'lies on it' if got and got[-1].get('pose') == 'lie' else 'let go' if got else 'still hanging'
            self.check('then she pulls up and lies on it (room to lie only), or lets go', bool(got), how)
        finally:
            run(['systemctl', '--user', 'stop', unit])

    def main(self):
        print('== Alice edge test', flush=True)
        try:
            self.start()
            steps = self.a.only.split(',') if self.a.only else ['lean', 'peek', 'dangle', 'catch', 'lowtop']
            for step in steps:
                getattr(self, step)()
            errs = events(typ='error')
            self.check('no errors', not errs, '; '.join(str(e.get('msg', e))[:160] for e in errs[:3]))
        finally:
            self.pointer(5, 5)
            self.stop()
        return all(self.results)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--model')
    ap.add_argument('--only')
    a = ap.parse_args()
    a.films, a.sleep_pose = True, None
    ok = Edge(a).main()
    print('RESULT', 'PASS' if ok else 'FAIL')
    sys.exit(0 if ok else 1)
