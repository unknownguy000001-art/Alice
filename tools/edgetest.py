#!/usr/bin/env python3
"""Window-edge test (round 3): what she does with maximized / tiled windows and their edges.

Runs on your real desktop as it is (your windows are the scene; a maximized or tiled window right under the
bar is the case that matters), plus one small floating test window with little room above it.
Moves the real pointer (drag + drop). Screenshots in spike/results/edgetest/.

    python3 tools/edgetest.py [--model PATH | --all-models] [--only lean,peek,dangle,catch,lowtop,hands,resize]

- lean: Do > Lean: she stands at a window side or the screen side, tilted onto it
- peek: Do > Peek: she goes behind an edge (the part behind it hidden) and leans out
- dangle: Do > Sit on the screen bottom: sitting on the bottom edge, legs below the screen
- catch: dragged up with a top edge at her chest and let go: she catches it and hangs (not a fall)
- lowtop: a floating window 100 px under the screen top (room to lie, not to stand or sit): caught, then she
  pulls up and lies on it (or lets go)
- resize: the mouse wheel and the Size slider (made inside her page: your mouse is not used) while she stands on a window top, at
  its very end, sits on its edge, hangs from it and from the bar: she stays on the point that holds her, on the same platform
- hands: hanging from the bar's edge and from a window's top edge (no cursor needed): the gap between each
  hand (the drawn knuckles) and the edge must stay within 3 px, her hands must not be crossed; and the hang must end by itself
  (pull up, climb down or drop) within 12 s. --all-models runs this for every .vrm in models/ and prints a
  table (one Alice start per model, three models at a time side by side, each with its own window, log and
  output folder: spike/results/edgetest/<model>/)."""
import argparse, json, os, re, subprocess, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import lifetest  # noqa: E402
from lifetest import events, now_t, wait_for, run  # noqa: E402

lifetest.OUT = OUT = os.environ.get('EDGETEST_OUT') or os.path.join(ROOT, 'spike', 'results', 'edgetest')
LANE = int(os.environ.get('EDGETEST_X') or 640)          # the middle of the part of the screen this run uses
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

    def testcmd(self, cmd):
        """The page's test hooks, through the control interface's Do method."""
        run(['gdbus', 'call', '--session', '--dest', 'dev.alice.' + self.unit.replace('-', '_'), '--object-path',
             '/dev/alice/Control', '--method', 'dev.alice.Control.Do', 'test:' + cmd])

    def hang_gap(self, where, x, y):
        """Drop her at (x, y) so she catches the edge at her chest; returns (max |gap| px, ended in s)."""
        t0 = now_t()
        self.testcmd(f'catch {x} {y}')
        got = wait_for(lambda: [s for s in self.stats(t0) if s.get('state') == 'hang' and s.get('hangGap') is not None], 6)
        if not got:
            self.check(f'hands: she hangs from {where}', False, f"state {self.state().get('state')}")
            return None, None
        time.sleep(1.5)
        self.snap(f'hands-{where}')
        gaps = [abs(s['hangGap']) for s in self.stats(t0) if s.get('hangGap') is not None]
        t_hang = got[0]['t']
        end = wait_for(lambda: [s for s in self.stats(t_hang) if s.get('state') != 'hang'], 14)
        gaps = [abs(s['hangGap']) for s in self.stats(t0) if s.get('hangGap') is not None and s.get('state') == 'hang']
        g = max(gaps) if gaps else None
        took = round(end[0]['t'] - t_hang, 1) if end else None
        own = min((s['hangOwn'] for s in self.stats(t0) if s.get('hangOwn') is not None), default=None)
        self.check(f'hands on {where}: each within 3 px of the edge', g is not None and g <= 3, f'max gap {g} px')
        self.check(f'hands on {where}: uncrossed, each on its own side', own is not None and own > 3, f'{own} px to her own side')
        self.check(f'hang from {where} ends by itself', took is not None and took <= 12, f'after {took} s')
        time.sleep(2)
        return g, took

    def hands(self):
        st = self.state()
        self.gaps = {}
        top = (events('world') or [{}])[-1].get('top', 26)
        # the bar's lower edge: drop her with her chest at it, in the middle of the screen
        self.gaps['bar'] = self.hang_gap('the bar', LANE, top + st.get('box', [0, 0, 0, 220])[3] * 0.45)
        # a window's top edge: a floating test window in the middle with room above it
        cls = f'alice.test.hands{LANE}'
        rule = (f'hl.window_rule({{ name = "alice-test-hands{LANE}", match = {{ class = "^({cls.replace('.', '\\\\.')})$" }}, '
                f'float = true, move = {{ {LANE - 200}, 330 }}, size = {{ 400, 300 }}, no_initial_focus = true }})')
        run(['hyprctl', 'eval', rule])
        unit = f'alice-edge-hands-{os.getpid()}'
        run(['systemd-run', '--user', '--collect', '--quiet', f'--unit={unit}', 'python3',
             os.path.join(ROOT, 'spike', 'tools', 'probe.py'), '120', cls])
        try:
            if wait_for(lambda: any(c.get('class') == cls for c in json.loads(run(['hyprctl', '-j', 'clients']).stdout or '[]')), 6):
                time.sleep(1.0)
                self.gaps['window'] = self.hang_gap('a window top', LANE, 330 + st.get('box', [0, 0, 0, 220])[3] * 0.45)
            else:
                self.check('hands: test window opened', False)
        finally:
            run(['systemctl', '--user', 'stop', unit])

    def resize(self):
        """The spread of where she is held (stats 'hold', % of her height) must not grow while her size changes."""
        cls, y = 'alice.test.size', 500
        run(['hyprctl', 'eval', 'hl.window_rule({ name = "alice-test-size", match = { class = "^(alice\\\\.test\\\\.size)$" }, '
             f'float = true, move = {{ 440, {y} }}, size = {{ 400, 180 }}, no_initial_focus = true }})'])
        unit = f'alice-edge-size-{os.getpid()}'
        run(['systemd-run', '--user', '--collect', '--quiet', f'--unit={unit}', 'python3', os.path.join(ROOT, 'spike', 'tools', 'probe.py'), '300', cls])
        mine = lambda: [c for c in json.loads(run(['hyprctl', '-j', 'clients']).stdout or '[]') if c.get('class') == cls]
        last = lambda: (self.stats(0) or [{}])[-1]
        try:
            c = wait_for(mine, 8)
            if not c:
                raise RuntimeError('test window never opened')
            win = c[0]['address']
            wait_for(lambda: win in self.status_windows(), 5)
            top = (events('world') or [{}])[-1].get('top', 26)
            self.testcmd('set interact.hand_holding false')              # (your mouse may be next to her)
            self.testcmd('set clips.idle "Relaxed (Quaternius)"')        # one calm clip: what moves is the resize, not she

            def spread(rows):
                h = [s['hold'] for s in rows if s.get('hold')]
                return [max(x[1] for x in h) - min(x[0] for x in h), max(x[3] for x in h) - min(x[2] for x in h)] if h else None

            def case(what, get_there, there, state, plat):
                self.testcmd('set avatar.height 220')
                get_there()
                if not wait_for(lambda: last().get('state') == state and last().get('platform') == plat and there(last()), 25):
                    self.check(f'resize: she {what}', False, f"{last().get('state')} {last().get('platform')} {last().get('pose')}"); return
                t0 = now_t()
                still = wait_for(lambda: (lambda r: r if len(r) >= 4 else None)([s for s in self.stats(t0) if s.get('hold')]), 12)
                base = spread(still or [])
                for how, cmd in (('wheel', 'wheel 70 -8 15 -7'), ('slider', 'slide 90 420 5 220')):
                    t1, n = now_t(), len(events('sized'))
                    self.testcmd(cmd)
                    time.sleep(1.3); self.snap(f'resize-{how}-{what.split()[0]}-{plat[:3]}')
                    wait_for(lambda: len(events('sized')) > n, 20)
                    rows = wait_for(lambda: (lambda r: r if r and r[-1]['t'] > events('sized')[-1]['t'] else None)(self.stats(t1)), 5) or []
                    sp, sizes = spread(rows), [s['height'] for s in rows]
                    stayed = all(s['state'] == state and s['platform'] == plat for s in rows)
                    ok = base and sp and stayed and sp[0] <= base[0] + 2 and sp[1] <= base[1] + 2 and max(sizes) > 280
                    gap = [abs(s['hangGap']) for s in rows if s.get('hangGap') is not None]
                    self.check(f'resize, {how}: she {what} and stays there', ok and (state != 'hang' or (gap and max(gap) <= 3)),
                               f"{min(sizes)}-{max(sizes)} px; moved {sp and [round(x, 1) for x in sp]} % of her height, without it {base and [round(x, 1) for x in base]}"
                               + (f'; hands at most {max(gap)} px off' if gap else '') + ('' if stayed else f"; went to {[(s['state'], s['platform']) for s in rows if s['platform'] != plat or s['state'] != state][:2]}"))
            onto = lambda x: (lambda: (self.testcmd(f'place {x} {y - 3}'), self.testcmd('hold 60')))
            case('stands on a window', onto(640), lambda s: s.get('pose') == 'stand', 'ground', win)
            case('stands at the very end of a window', onto(440 - 16), lambda s: s.get('pose') == 'stand', 'ground', win)
            case('sits on a window edge', lambda: (self.testcmd('hold 0'), self.testcmd(f'place 640 {y - 3}'), time.sleep(1), self.say('sit seconds=70')), lambda s: s.get('pose') == 'sit' and s.get('sitLegs', 0) > 0.9, 'ground', win)
            case('hangs from a window', lambda: (self.testcmd(f'catch 640 {y + 100}'), self.testcmd('hold 60')), lambda s: s.get('hangGap') is not None, 'hang', win)
            case('hangs from the bar', lambda: (self.testcmd(f'catch 640 {top + 100}'), self.testcmd('hold 60')), lambda s: s.get('hangGap') is not None, 'hang', 'bar')
        finally:
            run(['systemctl', '--user', 'stop', unit])

    def say(self, what):
        run(['gdbus', 'call', '--session', '--dest', 'dev.alice.' + self.unit.replace('-', '_'), '--object-path', '/dev/alice/Control', '--method', 'dev.alice.Control.Do', what])

    def status_windows(self):
        out = run(['gdbus', 'call', '--session', '--dest', 'dev.alice.' + self.unit.replace('-', '_'), '--object-path', '/dev/alice/Control', '--method', 'dev.alice.Control.Status']).stdout
        return out

    def main(self):
        print('== Alice edge test', flush=True)
        try:
            self.start()
            if self.a.hang:
                txt = open(lifetest.SETTINGS).read()
                new = re.sub(r'(?m)^hang = ""', f'hang = "{self.a.hang}"', txt)
                self.check('hang clip picked', new != txt, self.a.hang)
                open(lifetest.SETTINGS, 'w').write(new)
                time.sleep(1.5)
            steps = self.a.only.split(',') if self.a.only else ['lean', 'peek', 'dangle', 'catch', 'lowtop']
            for step in steps:
                getattr(self, step)()
            errs = events(typ='error')
            self.check('no errors', not errs, '; '.join(str(e.get('msg', e))[:160] for e in errs[:3]))
        finally:
            if self.vp:                            # (steps that never used the pointer leave yours alone)
                self.pointer(5, 5)
            self.stop()
        return all(self.results)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--model')
    ap.add_argument('--only')
    ap.add_argument('--hang', default='', help='the hanging clip to use, by its label (Do > Hang); default: the automatic mix')
    ap.add_argument('--all-models', action='store_true', help='the hands check for every model in models/')
    a = ap.parse_args()
    a.films, a.sleep_pose = True, None
    if a.all_models:
        import glob
        from concurrent.futures import ThreadPoolExecutor
        from queue import Queue
        lanes = Queue()
        for x in (215, 640, 1065):
            lanes.put(x)

        def one(m):
            x, name = lanes.get(), os.path.splitext(os.path.basename(m))[0]
            try:
                r = subprocess.run([sys.executable, os.path.abspath(__file__), '--only', 'hands', '--hang', a.hang, '--model', os.path.relpath(m, ROOT)],
                                   env={**os.environ, 'EDGETEST_OUT': os.path.join(OUT, name), 'EDGETEST_X': str(x)},
                                   capture_output=True, text=True, timeout=300)
            finally:
                lanes.put(x)
            print(f'-- {name}\n{r.stdout}{r.stderr}', flush=True)
            gaps = re.findall(r'max gap (\S+) px', r.stdout) + ['-', '-']
            own = re.findall(r'\((\S+) px to her own side', r.stdout) + ['-', '-']
            return name, r.returncode == 0, gaps, own
        with ThreadPoolExecutor(3) as ex:
            rows = list(ex.map(one, sorted(glob.glob(os.path.join(ROOT, 'models', '**', '*.vrm'), recursive=True))))
        ok = all(r[1] for r in rows)
        print('\n== hands on the edge, per model (worst gap px; px to her own side)')
        for m, good, g, o in rows:
            print(f"  {'PASS' if good else 'FAIL'}  {m:34s} bar {g[0]} / {o[0]}   window {g[1]} / {o[1]}")
    else:
        ok = Edge(a).main()
    print('RESULT', 'PASS' if ok else 'FAIL')
    sys.exit(0 if ok else 1)
