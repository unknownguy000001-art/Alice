#!/usr/bin/env python3
"""Bar test (round 5): she follows the Noctalia bar being shown or hidden, live, and reacts.

Hides and shows YOUR bar for a few seconds (`noctalia msg bar-hide` / `bar-show`) and puts it back the way it
was at the end. Needs a window right under the bar (a maximized or tiled one) on the current workspace.

    python3 tools/bartest.py

1. bar shown: dropped at the top she catches the bar's visible edge (stats platform 'bar', edge = the bar's
   bottom), not the window top a few px under it
2. the bar hides while she hangs there: a 'desktop' event, she keeps hanging (re-grips the window top that moved
   up), a bubble/face reaction
3. the bar comes back: she moves her hands back to the bar's edge"""
import json, os, socket, subprocess, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import lifetest  # noqa: E402
import climbtest  # noqa: E402
from lifetest import events, now_t, wait_for, run  # noqa: E402

OUT = os.path.join(ROOT, 'spike', 'results', 'bartest')
lifetest.OUT = climbtest.OUT = OUT
lifetest.LOG = os.path.join(OUT, 'alice.jsonl')
lifetest.SETTINGS = os.path.join(OUT, 'settings.toml')


def bar_visible():
    path = os.path.join(os.environ.get('XDG_RUNTIME_DIR', ''), f"noctalia-{os.environ.get('WAYLAND_DISPLAY', 'wayland-1')}.sock")
    try:
        with socket.socket(socket.AF_UNIX) as s:
            s.settimeout(0.3); s.connect(path); s.sendall(b'status'); s.shutdown(socket.SHUT_WR)
            return json.loads(s.recv(8192)).get('barVisible')
    except (OSError, ValueError):
        return None


class Bar(climbtest.Climb):
    def hanging(self, t0):
        return [s for s in self.stats(t0) if s.get('state') == 'hang']

    def main(self):
        print('== Alice bar test', flush=True)
        was = bar_visible()
        if was is None:
            print('  Noctalia is not running: nothing to test'); return 0
        try:
            run(['noctalia', 'msg', 'bar-show']); time.sleep(1.0)
            self.start()
            w = (events('world') or [{}])[-1]
            top = w.get('top', 0)
            self.check('bar shown: world top = its visible edge', top > 4, f"top {top} bar {w.get('bar')}")
            # 1. drop her at the top in the middle, chest at the bar: she catches the bar's edge
            box = self.state().get('box') or [0, 0, 0, 230]
            self.control('test:hold 40')
            t0 = now_t()
            self.control(f'test:catch 640 {top + box[3] * 0.62:.0f}')
            self.control('test:hold 40')
            st = wait_for(lambda: self.hanging(t0), 6)
            time.sleep(1.5)
            s = self.state()
            self.check('catches the bar (not the window top under it)', bool(st) and s.get('platform') == 'bar',
                       f"state {s.get('state')} platform {s.get('platform')} edge {s.get('hangEdge')}")
            self.check('hands on the bar edge', s.get('hangEdge') is not None and abs(s['hangEdge'] - top) < 2 and abs(s.get('hangGap') or 0) < 3,
                       f"edge {s.get('hangEdge')} gap {s.get('hangGap')}")
            self.check('hands uncrossed, each on its own side', (s.get('hangOwn') or 0) > 3, f"{s.get('hangOwn')} px")
            self.film('shown', 1.0, 0.25, region='440,0 400x300')
            # 2. hide the bar
            t1 = now_t()
            run(['noctalia', 'msg', 'bar-hide'])
            ev = wait_for(lambda: [e for e in events('desktop', since=t1) if e.get('what') == 'bar' and not e.get('visible')], 4)
            time.sleep(1.8)
            s = self.state()
            seen = [e for e in events('desktop-seen', since=t1)]
            self.check('bar hidden: a desktop event, seen near the top', bool(ev) and any(e.get('near') for e in seen), str(seen[-1] if seen else ev))
            self.check('still hanging, now from the window top that moved up', s.get('state') == 'hang' and s.get('platform') != 'bar' and (s.get('hangEdge') or 99) < top,
                       f"state {s.get('state')} platform {s.get('platform')} edge {s.get('hangEdge')}")
            regrip = events('regrip', since=t1)
            self.check('she re-gripped (and reacted)', bool(regrip), str(regrip[-1] if regrip else ''))
            self.film('hidden', 1.0, 0.25, region='440,0 400x300')
            # 3. show it again
            t2 = now_t()
            run(['noctalia', 'msg', 'bar-show'])
            ev = wait_for(lambda: [e for e in events('desktop', since=t2) if e.get('what') == 'bar' and e.get('visible')], 4)
            time.sleep(1.8)
            s = self.state()
            self.check('bar back: hands back on the bar edge', bool(ev) and s.get('state') == 'hang' and s.get('platform') == 'bar' and abs((s.get('hangEdge') or 0) - top) < 2,
                       f"state {s.get('state')} platform {s.get('platform')} edge {s.get('hangEdge')}")
            self.film('back', 1.0, 0.25, region='440,0 400x300')
            self.check('no pops while re-gripping (hips)', max((x.get('hipJump') or 0) for x in self.stats(t1)) < 14,
                       f"worst {max((x.get('hipJump') or 0) for x in self.stats(t1))} px")
            self.control('test:hold 0')
        finally:
            self.stop()
            run(['noctalia', 'msg', 'bar-show' if was else 'bar-hide'])
        ok = all(self.results)
        print(f"== {'PASS' if ok else 'FAIL'} ({sum(self.results)}/{len(self.results)})  pictures in {OUT}")
        return 0 if ok else 1


if __name__ == '__main__':
    class A:
        model = None; films = True; sleep_pose = None; power = None; route = ''; pull = ''; only = ''; methods = ''
    sys.exit(Bar(A()).main())
