#!/usr/bin/env python3
"""Walking test: do her feet stay where she puts them, and does she walk as fast as her clip says? No mouse, and nothing to
see: her window is drawn too faint to notice (ALICE_GHOST), and clicks go through it.

    python3 tools/walktest.py [--model PATH] [--keep]

She walks with and without the clips, far and near, is poked in the middle of a turn, and falls in the middle of a start. The
page sends every frame (test:trace): where she is, where her soles are on the screen, where she faces and looks.

- slide   how far the sole on the ground moves sideways on the screen, per walk (px, and % of the way she went)
- speed   how fast she goes against how fast the ground goes by in her clip
--keep: the frames stay in spike/results/walktest/*.json"""
import argparse, json, os, re, subprocess, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import lifetest  # noqa: E402
from lifetest import events, now_t, run, wait_for  # noqa: E402

OUT = os.path.join(ROOT, 'spike', 'results', 'walktest')
lifetest.OUT, lifetest.LOG, lifetest.SETTINGS = OUT, os.path.join(OUT, 'alice.jsonl'), os.path.join(OUT, 'settings.toml')
T, X, VX, YAW, MODE, LOOP, CT, EYE, HEAD, HIPS, SOLES, GOAL, LW = range(13)
WALK = 'Walk (Mate Engine)'
HER = 'models/mate-engine/aldina.vrm'                      # the model the takes were made on


def slide(rows):
    """[px the sole on the ground moved between two frames]. On the ground: the lowest of the four sole points, and it was so
    for a moment before and after (a foot that swings past close to the floor is not standing on it)"""
    low = [max(range(4), key=lambda i: r[SOLES][i][1]) for r in rows]
    return [abs(rows[i + 1][SOLES][low[i]][0] - rows[i][SOLES][low[i]][0]) for i in range(2, len(rows) - 3) if len(set(low[i - 2:i + 4])) == 1]


class Walk(lifetest.Life):
    env = {'ALICE_GHOST': '1'}

    def control(self, what):
        run(['gdbus', 'call', '--session', '--dest', 'dev.alice.' + re.sub(r'[^A-Za-z0-9_]', '_', self.unit), '--object-path',
             '/dev/alice/Control', '--method', 'dev.alice.Control.Do', what], timeout=3)

    def pick(self, **clips):
        for k, v in clips.items():
            self.control(f'test:set clips.{k} {json.dumps(v)}')
        time.sleep(0.6)

    def walk(self, name, dx, x=None, secs=9, meanwhile=None, go=None):
        """walk dx px; all her frames until she stands again"""
        x = x if x is not None else (400 if dx > 0 else 900)
        self.control(f'test:place {x} 719'); self.control('test:hold 0' if go else 'test:hold 60')
        time.sleep(2.2)
        t0 = now_t()
        self.control(f'test:trace {secs}'); self.control(go or f'test:walk {dx}')
        if meanwhile:
            meanwhile(t0)
        ev = wait_for(lambda: [e for e in events('trace', since=t0) if e.get('done')] and events('trace', since=t0), secs + 6) or []
        rows = [r for e in ev for r in e['rows']]
        gait = events('gait', since=t0)
        if self.a.keep:
            json.dump({'ppm': ev[0]['ppm'] if ev else 0, 'gait': gait, 'rows': rows}, open(os.path.join(OUT, name.replace(' ', '_') + '.json'), 'w'))
        self.gait = gait[0]['how'] if gait else None
        return rows

    def far(self, name, dx, how, top):
        """one long walk: her feet stay put, her speed is her clip's, she gets there and stands still"""
        rows = self.walk(name, dx, secs=7.5)
        on = [r for r in rows if r[GOAL] is not None]
        if len(on) < 20:
            self.check(f'{name}: she walks', False, f'{len(rows)} frames'); return rows
        s = slide([r for r in on if r[LW] > 0.99 or r[MODE] != 'turn']); way = abs(on[-1][X] - on[0][X])      # (the blend out of another idle: not yet)
        self.check(f'{name}: she goes by "{how}"', self.gait == how, self.gait)
        self.check(f'{name}: she gets there', abs(rows[-1][X] - on[0][GOAL]) < 1.5 and rows[-1][GOAL] is None, f'{rows[-1][X]:.0f} of {on[0][GOAL]:.0f}, {on[-1][T] - on[0][T]:.1f} s')
        if top is None:
            print(f'        ({name}, for comparison: her feet slide {sum(s):.1f} px on a way of {way:.0f} px, {100 * sum(s) / way:.1f}%)'); return rows
        self.check(f'{name}: her feet stay put', sum(s) < top / 100 * way, f'{sum(s):.1f} px in all on a way of {way:.0f} px ({100 * sum(s) / way:.1f}%), at most {max(s):.1f} px in a frame')
        return rows

    def main(self, part):
        try:
            self.start()
            for k in ('life.glances', 'life.look_at_cursor', 'interact.hand_holding'):
                self.control(f'test:set {k} false')            # (her eyes rest: what they do is the walk's)
            self.pick(walk=WALK)                                # (else one of several, by chance)
            if part == 'b':
                self.part_b(); return self.end()
            rows = self.far('turn and start, right', 330, 'turn', 8)
            self.order(rows, 1)
            self.speed(rows)
            self.order(self.far('turn and start, left', -330, 'turn', 8), -1)
            self.pick(walk='Casual walk (Quaternius)')
            self.far('another walk clip', 330, 'turn', 12)
            self.pick(walk=WALK)
            rows = self.walk('very short', 50, secs=4)
            self.check('a very short walk only starts slowly', self.gait == 'ease' and abs(rows[-1][X] - 450) < 1.5, f'{self.gait}, at {rows[-1][X]:.0f}')
            return self.end()
        finally:
            self.stop()

    def part_b(self):
            self.cut('poked in a turn', lambda: self.control('test:click'), 'turn')
            self.cut('falling in a start', lambda: self.control('test:fall'), 'start')
            self.pick(start_walk='', turn='')
            old = self.far('no clips', 330, 'today', None)
            self.check('no clips: at full speed at once, as before', bool(old) and max(abs(r[VX]) for r in old[:12]) > 60)
            self.pick(start_walk='Take 1', turn='Take 1', walk='Jog (Quaternius)')
            self.far('a jog', 330, 'ease', None)
            self.pick(walk=WALK)
            self.pick(start_walk='Take 3', turn='Take 3', stop_walk='Take 1')
            rows = self.far('takes 3, 3 and stop 1', 420, 'turn', None)
            self.check('... picked while she runs, and used', {'turn', 'start', 'stop'} <= {r[MODE] for r in rows})

    def end(self):
            errs = events(typ='error')
            self.check('no errors', not errs, '; '.join(str(e.get('msg', e))[:200] for e in errs[:3]))
            return self.results

    def order(self, rows, dir):
        """eyes, then head, then body; no second standstill between the turn and the first step"""
        on = [r for r in rows if r[GOAL] is not None]
        if len(on) < 20:
            return
        t0 = on[0][T]
        first = lambda f: next((r[T] - t0 for r in on if f(r)), 9)  # noqa: E731
        eye, head = first(lambda r: r[EYE] * dir > 5), first(lambda r: (r[HEAD] - on[0][HEAD]) * dir > 0.17)
        body, start = first(lambda r: r[YAW] * dir > 0.17), first(lambda r: r[MODE] == 'start')
        go = first(lambda r: abs(r[X] - on[0][X]) > 6)
        self.check('... her eyes first, then her head, then her body', eye <= head < body, f'{eye:.2f}, {head:.2f}, {body:.2f} s; start clip {start:.2f} s, under way {go:.2f} s')
        self.check('... and off she goes from the turn', go - start < 0.8 and max(abs(r[YAW]) for r in on) < 1.2, f'{go - start:.2f} s from the turn to the way')

    def speed(self, rows):
        """in the walk loop: her speed on the screen against the ground under her clip"""
        w = [r for r in rows if r[MODE] == 'walk' and r[LW] > 0.99 and r[GOAL] is not None]
        if len(w) < 10:
            self.check('speed', False, f'{len(w)} frames'); return
        d = [abs(b[X] - a[X]) for a, b in zip(w, w[1:])]
        self.check('her speed goes with her steps', sum(slide(w)) < 0.08 * sum(d), f'{sum(d) / (w[-1][T] - w[0][T]):.0f} px/s on average, {min(d) and min(d):.2f} to {max(d):.2f} px a frame, slide {100 * sum(slide(w)) / sum(d):.1f}%')

    def cut(self, name, act, mode):
        """interrupted while a clip moves her: it is over at once"""
        def when(t0):
            time.sleep(0.7 if mode == 'turn' else 1.75)
            act()
        rows = self.walk(name, 330, secs=4, meanwhile=when, go='stroll dir=right')      # (her brain's own walk: a poke ends it)
        i = next((k for k in range(1, len(rows)) if rows[k - 1][MODE] and not rows[k][MODE]), None)
        was = rows[i - 1][MODE] if i else None
        jump = max((max(abs(p[0] - q[0]) + abs(p[1] - q[1]) for p, q in zip(a[SOLES], b[SOLES])) for a, b in zip(rows[i - 1:i + 6], rows[i:i + 7])), default=0) if i else 99
        self.check(f'{name}: the clip stops at once, no pop', was == mode and jump < 9 and not any(r[MODE] for r in rows[i:]), f'in "{was}", her soles move at most {jump:.1f} px a frame after it')


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--model', default=HER if os.path.exists(os.path.join(ROOT, HER)) else None); ap.add_argument('--keep', action='store_true')
    ap.add_argument('--part', choices=('a', 'b'), help='only this half (both run at the same time, each on its own copy of her)')
    a = ap.parse_args()
    a.films, a.sleep_pose, a.power = False, None, None
    if not a.part:
        print('== Alice walking test', flush=True)
        ps = [subprocess.Popen([sys.executable, __file__, '--part', p, *(['--model', a.model] if a.model else []), *(['--keep'] if a.keep else [])], stdout=subprocess.PIPE, text=True) for p in 'ab']
        out = [p.communicate()[0] for p in ps]
        print(''.join(out), end='')
        n, bad = ''.join(out).count('  PASS  '), ''.join(out).count('  FAIL  ')
        ok = not bad and not any(p.returncode for p in ps)
        print(f"== {'PASS' if ok else 'FAIL'} ({n}/{n + bad})")
        return 0 if ok else 1
    global OUT
    OUT = os.path.join(OUT, a.part)
    lifetest.OUT, lifetest.LOG, lifetest.SETTINGS = OUT, os.path.join(OUT, 'alice.jsonl'), os.path.join(OUT, 'settings.toml')
    return 0 if all(Walk(a).main(a.part)) else 1


if __name__ == '__main__':
    sys.exit(main())
