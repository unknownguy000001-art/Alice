#!/usr/bin/env python3
"""Bar test (round 5): she follows the Noctalia bar being shown or hidden, live, and reacts.

Hides and shows YOUR bar for a few seconds (`noctalia msg bar-hide` / `bar-show`) and puts it back the way it
was at the end. Needs a window right under the bar (a maximized or tiled one) on the current workspace.

    python3 tools/bartest.py [--model models/x.vrm]

1. bar shown: dropped at the top she catches the bar's visible edge (stats platform 'bar', edge = the bar's
   bottom), not the window top a few px under it
2. the bar hides while she hangs there: a 'desktop' event, she keeps hanging (re-grips the window top that moved
   up), a bubble/face reaction
3. the bar comes back: she moves her hands back to the bar's edge
4. let go and caught again with the bar hidden: straight onto the window's top

Where her fingers are is measured in real screen pixels: full-resolution screenshots of the top of the screen with
her and without her (the same bar state), the first row where they differ at her hands."""
import argparse, json, os, socket, subprocess, sys, time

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


SHOT = (520, 0, 240, 60)          # logical x y w h: the top of the screen round her hands


def shot(name):
    path = os.path.join(OUT, f'{name}.png')
    run(['grim', '-g', f'{SHOT[0]},{SHOT[1]} {SHOT[2]}x{SHOT[3]}', path])
    from PIL import Image
    return Image.open(path).convert('RGB')


def finger_top(im, ref, hands, scale):
    """The highest row (real px from the top of the screen) where she covers the screen, at each hand."""
    out = []
    for hx, _y in hands:
        cx = round((hx - SHOT[0]) * scale)
        for y in range(im.height):
            n = sum(1 for x in range(max(0, cx - 14), min(im.width, cx + 15))
                    if sum(abs(a - b) for a, b in zip(im.getpixel((x, y)), ref.getpixel((x, y)))) > 60)
            if n >= 3:
                out.append(y); break
        else:
            out.append(None)
    return out


def still(name):
    """a screenshot once the top of the screen has stopped moving (the bar and the windows slide)"""
    from PIL import ImageChops
    a = shot(name)
    for _ in range(30):
        time.sleep(0.12)
        b = shot(name)
        if not ImageChops.difference(a, b).point(lambda v: 255 if v > 12 else 0).getbbox():
            return b
        a = b
    return a


class Bar(climbtest.Climb):
    def bar(self, visible):
        """show or hide the bar; when she has been told, the time it took (s) (None: never)"""
        t0 = now_t()
        run(['noctalia', 'msg', 'bar-show' if visible else 'bar-hide'])
        ev = wait_for(lambda: [e for e in events('desktop', since=t0) if e.get('what') == 'bar' and bool(e.get('visible')) == visible], 4)
        return round(ev[0]['t'] - t0, 2) if ev else None

    def settled(self, since, platform=None):
        """her state once she hangs (from the bar: platform 'bar', from a window: 'window') with still hands"""
        def ok():
            s = self.stats(since)[-2:]
            if len(s) < 2 or any(x.get('state') != 'hang' or not x.get('hangHands') for x in s):
                return False
            if platform and any((x.get('platform') == 'bar') != (platform == 'bar') for x in s):
                return False
            return all(abs(a[i] - b[i]) <= 1 for a, b in zip(s[0]['hangHands'], s[1]['hangHands']) for i in (0, 1))
        wait_for(ok, 8)
        return self.state()

    def fingers(self, name, ref, edge, lo, hi):
        """her fingertips reach lo..hi real px over the edge (logical y)"""
        s = self.state()
        tops = finger_top(shot(name), ref, s.get('hangHands') or [], self.scale)
        over = [None if t is None else round(edge * self.scale - t, 1) for t in tops]
        self.check(f'{name}: fingertips {lo}-{hi} real px over the edge', len(over) == 2 and all(o is not None and lo <= o <= hi for o in over),
                   f"{over} px (edge at {edge * self.scale:.0f}, hands {s.get('hangHands')}, {s.get('clip')})")

    def catch(self, top, platform):
        """drop her at the top in the middle, chest at the edge: the state once her hands are still"""
        self.control('test:hold 40')
        box = self.state().get('box') or [0, 0, 0, 230]
        t0 = now_t()
        self.control(f'test:catch 640 {top + box[3] * 0.62:.0f}')
        self.control('test:hold 40')
        return self.settled(t0, platform)

    def main(self):
        print('== Alice bar test', flush=True)
        was = bar_visible()
        if was is None:
            print('  Noctalia is not running: nothing to test'); return 0
        try:
            run(['noctalia', 'msg', 'bar-show'])
            self.start()
            w = (events('world') or [{}])[-1]
            top = w.get('top', 0)
            self.check('bar shown: world top = its visible edge', top > 4, f"top {top} bar {w.get('bar')}")
            mon = next(m for m in json.loads(subprocess.run(['hyprctl', '-j', 'monitors'], capture_output=True, text=True).stdout) if m['focused'])
            self.scale = mon['scale']
            # the top of the screen without her (she stands on the floor), bar hidden and shown
            self.home()
            self.bar(False); bare = still('ref-hidden')
            self.bar(True); ref = still('ref-shown')
            # 1. she catches the bar's edge
            s = self.catch(top, 'bar')
            self.check('catches the bar (not the window top under it)', s.get('state') == 'hang' and s.get('platform') == 'bar',
                       f"state {s.get('state')} platform {s.get('platform')} edge {s.get('hangEdge')}")
            self.check('hands on the bar edge', s.get('hangEdge') is not None and abs(s['hangEdge'] - top) < 2 and abs(s.get('hangGap') or 0) < 3,
                       f"edge {s.get('hangEdge')} gap {s.get('hangGap')}")
            self.check('hands uncrossed, each on its own side', (s.get('hangOwn') or 0) > 3, f"{s.get('hangOwn')} px")
            self.fingers('shown', ref, top, 1, 8)
            # 2. hide the bar
            t1 = now_t()
            ev = self.bar(False)
            s = self.settled(t1, 'window')
            seen = [e for e in events('desktop-seen', since=t1)]
            self.check('bar hidden: a desktop event, seen near the top', ev is not None and ev < 0.7 and any(e.get('near') for e in seen), f'{ev} s, {seen[-1:]}')
            self.check('still hanging, now from the window top that moved up', s.get('state') == 'hang' and s.get('platform') != 'bar' and (s.get('hangEdge') or 99) < top,
                       f"state {s.get('state')} platform {s.get('platform')} edge {s.get('hangEdge')}")
            regrip = events('regrip', since=t1)
            self.check('she re-gripped (and reacted)', bool(regrip), str(regrip[-1] if regrip else ''))
            self.fingers('hidden', bare, s.get('hangEdge') or 0, 1, 14)
            # 3. show it again
            t2 = now_t()
            ev = self.bar(True)
            s = self.settled(t2, 'bar')
            self.check('bar back: hands back on the bar edge', ev is not None and ev < 0.7 and s.get('state') == 'hang' and s.get('platform') == 'bar' and abs((s.get('hangEdge') or 0) - top) < 2,
                       f"{ev} s, state {s.get('state')} platform {s.get('platform')} edge {s.get('hangEdge')}")
            self.fingers('back', ref, top, 1, 8)
            self.check('no pops while re-gripping (hips)', max((x.get('hipJump') or 0) for x in self.stats(t1)) < 14,
                       f"worst {max((x.get('hipJump') or 0) for x in self.stats(t1))} px")
            # 4. the other order: the bar hidden before she grabs, then shown again while she hangs
            self.home()
            self.bar(False)
            s = self.catch(7, 'window')
            self.check('bar hidden first: catches the window top', s.get('state') == 'hang' and s.get('platform') not in (None, 'bar') and (s.get('hangEdge') or 99) < top,
                       f"state {s.get('state')} platform {s.get('platform')} edge {s.get('hangEdge')}")
            self.fingers('hidden-first', bare, s.get('hangEdge') or 0, 1, 14)
            t3 = now_t()
            self.bar(True)
            s = self.settled(t3, 'bar')
            self.check('then shown: moves to the bar', s.get('state') == 'hang' and s.get('platform') == 'bar', f"platform {s.get('platform')} edge {s.get('hangEdge')}")
            self.fingers('hidden-first-then-shown', ref, top, 1, 8)
            self.control('test:hold 0')
        finally:
            self.stop()
            run(['noctalia', 'msg', 'bar-show' if was else 'bar-hide'])
        ok = all(self.results)
        print(f"== {'PASS' if ok else 'FAIL'} ({sum(self.results)}/{len(self.results)})  pictures in {OUT}")
        return 0 if ok else 1


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--model', help='a model under models/ (default: the sample)')
    a = ap.parse_args()
    a.films = True; a.sleep_pose = a.power = None; a.route = a.pull = a.only = a.methods = ''
    sys.exit(Bar(a).main())
