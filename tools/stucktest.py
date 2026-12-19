#!/usr/bin/env python3
"""Never-stuck test: every activity, started from every kind of place, must end with her back on her feet
(or sitting / lying) somewhere real, never left hanging, clinging to a wall, hovering, falling forever or off
the screen.

Opens two floating test windows (A low on the left, B tall on the right), starts Alice as a test unit
(wander off), and for each place x activity: puts her there (the page's test hooks, no cursor), asks for the
activity (the control interface's Do, like the tray), and watches her stats for up to --secs seconds.

Places: floor (middle), floor-left / floor-right (at the screen sides), window (on A's top), hanging (caught
B's top edge), bar (caught the bar's edge), flying (hovering mid-screen).
Stuck = hang / climb / fly for more than 25 s in a row, falling for more than 6 s, her centre off the screen
for more than 5 s, or not settled (on the ground, no task or a seated one) when the time is up.

    python3 tools/stucktest.py [--model PATH] [--places a,b] [--acts a,b] [--secs 60]

Results: one line per run, and a table at the end; the log is spike/results/stucktest/alice.jsonl."""
import argparse, json, os, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import lifetest  # noqa: E402
from lifetest import events, now_t, wait_for, run  # noqa: E402

lifetest.OUT = OUT = os.path.join(ROOT, 'spike', 'results', 'stucktest')
lifetest.LOG = os.path.join(OUT, 'alice.jsonl')
lifetest.SETTINGS = os.path.join(OUT, 'settings.toml')

WINS = {'A': dict(cls='alice.test.stuckA', x=80, y=548, w=360, h=150),
        'B': dict(cls='alice.test.stuckB', x=640, y=250, w=420, h=420)}
PLACES = ['floor', 'floor-left', 'floor-right', 'window', 'hanging', 'bar', 'flying']
ACTS = ['stroll', 'gesture', 'sit', 'sleep', 'jump', 'climb', 'hang', 'fly', 'visit', 'greet', 'emote', 'lean', 'peek',
        'dangle', 'lie', 'dance']
SETTLED_TASKS = {'rest', 'sleep', 'sit', 'perch', 'lie', 'dangle', 'lean', 'peek', 'dance'}


class Stuck(lifetest.Life):
    def testcmd(self, cmd):
        run(['gdbus', 'call', '--session', '--dest', 'dev.alice.' + self.unit.replace('-', '_'), '--object-path',
             '/dev/alice/Control', '--method', 'dev.alice.Control.Do', cmd])

    def open_windows(self):
        self.win_units = []
        for k, w in WINS.items():
            rule = (f'hl.window_rule({{ name = "alice-test-stuck{k}", match = {{ class = "^({w["cls"].replace(".", "\\\\.")})$" }}, '
                    f'float = true, move = {{ {w["x"]}, {w["y"]} }}, size = {{ {w["w"]}, {w["h"]} }}, no_initial_focus = true }})')
            run(['hyprctl', 'eval', rule])
            u = f'alice-stuck-{k}-{os.getpid()}'
            run(['systemd-run', '--user', '--collect', '--quiet', f'--unit={u}', 'python3',
                 os.path.join(ROOT, 'spike', 'tools', 'probe.py'), '7200', w['cls']])
            self.win_units.append(u)
        ok = wait_for(lambda: all(any(c.get('class') == w['cls'] and c.get('floating') for c in
                                      json.loads(run(['hyprctl', '-j', 'clients']).stdout or '[]')) for w in WINS.values()), 8)
        if not ok:
            raise RuntimeError('test windows did not open floating')
        time.sleep(1.5)

    def close_windows(self):
        for u in getattr(self, 'win_units', []):
            run(['systemctl', '--user', 'stop', u])

    def put(self, place):
        H = (self.state().get('box') or [0, 0, 0, 220])[3]
        top = (events('world') or [{}])[-1].get('top', 26)
        A, B = WINS['A'], WINS['B']
        cmd = {'floor': 'place 640 719', 'floor-left': 'place 40 719', 'floor-right': 'place 1240 719',
               'window': f"place {A['x'] + A['w'] / 2} {A['y'] - 2}",
               'hanging': f"catch {B['x'] + B['w'] / 2} {B['y'] + H * 0.45}",
               'bar': f"catch 900 {top + H * 0.45}",
               'flying': 'hover 640 330'}[place]
        self.testcmd('test:' + cmd)
        time.sleep(0.6)

    def one(self, place, act, secs):
        t0 = now_t()
        self.put(place)
        self.testcmd(act)
        if act == 'sleep':
            time.sleep(6); self.testcmd('wake')
        W = 1280
        runs = {'hang': 0, 'climb': 0, 'fly': 0, 'air': 0, 'off': 0}
        worst = dict(runs)
        prev_t, why, last = None, '', None
        end = time.time() + secs
        done = False
        while time.time() < end:
            time.sleep(1.0)
            for s in self.stats(t0):
                if prev_t is not None and s['t'] <= prev_t:
                    continue
                dt = 1.0 if prev_t is None else min(2.0, s['t'] - prev_t)
                prev_t = s['t']
                st = s.get('state')
                for k in ('hang', 'climb', 'fly', 'air'):
                    runs[k] = runs[k] + dt if st == k else 0
                    worst[k] = max(worst[k], runs[k])
                box = s.get('box') or [0, 0, 0, 0]
                cx = box[0] + box[2] / 2
                runs['off'] = runs['off'] + dt if (cx < 0 or cx > W) else 0
                worst['off'] = max(worst['off'], runs['off'])
                last = s
            ev = [e for e in events('brain', since=t0) if e.get('done') or e.get('abort')]
            if last and last.get('state') == 'ground' and ev and (last.get('task') in ('rest', 'sleep') or time.time() > end - 1):
                done = True
                break
        if worst['hang'] > 25 or worst['climb'] > 25 or worst['fly'] > 25:
            why = f"stuck in {max(('hang', 'climb', 'fly'), key=lambda k: worst[k])} {max(worst['hang'], worst['climb'], worst['fly']):.0f}s"
        elif worst['air'] > 6:
            why = f"falling {worst['air']:.0f}s"
        elif worst['off'] > 5:
            why = f"off screen {worst['off']:.0f}s"
        elif not last or last.get('state') != 'ground':
            why = f"not settled: state {last.get('state') if last else None}"
        elif not done and last.get('task') not in SETTLED_TASKS:
            why = f"task {last.get('task')} still running"
        ok = not why
        tasks = []
        for e in events('brain', since=t0):
            if e.get('start') and (not tasks or tasks[-1] != e['start']):
                tasks.append(e['start'])
        self.check(f'{place:11s} {act:8s}', ok, why or f"{' > '.join(tasks)}; ends {last.get('state')}/{last.get('pose')}")
        self.table.append((place, act, ok, why))
        # back to a known state: wake and stand (the next place command aborts whatever runs)
        if last and last.get('asleep'):
            self.testcmd('wake'); time.sleep(1)

    def main(self):
        print('== Alice never-stuck test', flush=True)
        self.table = []
        try:
            self.open_windows()
            self.start()
            places = self.a.places.split(',') if self.a.places else PLACES
            acts = self.a.acts.split(',') if self.a.acts else ACTS
            for p in places:
                for a in acts:
                    self.one(p, a, self.a.secs)
            errs = events(typ='error')
            self.check('no errors', not errs, '; '.join(str(e.get('msg', e))[:160] for e in errs[:3]))
        finally:
            self.stop()
            self.close_windows()
        bad = [r for r in self.table if not r[2]]
        print(f'\n== {len(self.table) - len(bad)}/{len(self.table)} runs ended well')
        for p, a, _ok, why in bad:
            print(f'  STUCK  {p} / {a}: {why}')
        return all(self.results)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--model')
    ap.add_argument('--places')
    ap.add_argument('--acts')
    ap.add_argument('--secs', type=float, default=60)
    a = ap.parse_args()
    a.films, a.sleep_pose, a.only = False, None, None
    ok = Stuck(a).main()
    print('RESULT', 'PASS' if ok else 'FAIL')
    sys.exit(0 if ok else 1)
