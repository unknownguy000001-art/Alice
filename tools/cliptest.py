#!/usr/bin/env python3
"""Clip menus test: picks clips the way you do (Tray > Do > Stand idle, Sit on an edge, React to a poke, ...) in a test
instance of her (your own Alice may keep running), checks that the picked clip is the one that plays, and takes a
picture of each, all on one sheet in spike/results/cliptest/ to check by eye.

    python3 tools/cliptest.py [--model PATH] [--match Quaternius] [--states idle,walk,sit] [--list]

--match: only clips whose label contains this ('' = every clip in the menus). Climbing has its own test (climbtest.py)."""
import argparse, json, os, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import climbtest, lifetest  # noqa: E402
from lifetest import events, now_t, wait_for, run  # noqa: E402

lifetest.OUT = OUT = os.path.join(ROOT, 'spike', 'results', 'cliptest')
lifetest.LOG = os.path.join(OUT, 'alice.jsonl')
lifetest.SETTINGS = os.path.join(OUT, 'settings.toml')
from alice.tray import CLIP_MENUS, CLIP_BASE, FLY_BASE  # noqa: E402

ONCE = {'poke', 'gesture', 'emote', 'dance'}      # played once over the idle; the others are loops


def menus():
    """{state: [(menu id, label)]} for every clip that can be picked"""
    defs = json.load(open(os.path.join(ROOT, 'app', 'defaults', 'animations.json')))['states']
    out = {}
    for state, base in [(m[1], CLIP_BASE + 100 * n) for n, m in enumerate(CLIP_MENUS)] + [('fly', FLY_BASE)]:
        labelled = [v for v in defs.get(state, []) if v.get('label')]
        out[state] = [(base + 1 + k, v['label'], os.path.basename(v['file'])) for k, v in enumerate(labelled)
                      if os.path.isfile(os.path.join(ROOT, v['file']))]
    return out


class Clips(climbtest.Climb):                     # (its floating test window: an edge to hang from and lean on)
    def click(self, item):
        return run(['gdbus', 'call', '--session', '--dest', f'org.kde.StatusNotifierItem-{self.pid}-1',
                    '--object-path', '/MenuBar', '--method', 'com.canonical.dbusmenu.Event', str(item), 'clicked', '<"">', '0'],
                   timeout=3).returncode == 0

    def shoot(self, name):
        """her, with room around (the same size every time, so the sheet lines up)"""
        b = self.state().get('box') or [490, 400, 300, 330]
        w, h = 300, 330
        x0 = int(max(0, min(1280 - w, b[0] + b[2] / 2 - w / 2))); y0 = int(max(0, min(720 - h, b[1] + b[3] / 2 - h / 2)))
        f = os.path.join(OUT, name)
        run(['grim', '-s', '1', '-g', f'{x0},{y0} {w}x{h}', f])
        return f

    def settle(self):
        """on the floor, doing nothing. An order that waited for her feet (the hang of "automatic") starts when she lands:
        so look at what she does after it, and put her down again if she went off."""
        for _ in range(4):
            self.control('test:hold 0'); self.control('test:place 640 715')
            t0 = now_t()
            calm = lambda s: s.get('state') == 'ground' and s.get('task') in (None, '', 'rest') and (s.get('hips') or [0, 0])[1] > 500  # noqa: E731
            if wait_for(lambda: len(self.stats(t0)) >= 2 and all(calm(s) for s in self.stats(t0)[-2:]), 4):
                return
        self.check('she stands on the floor, ready for the next clip', False, self.state().get('state'))

    def one(self, state, item, label, file):
        if state == 'held':                                   # (let go last time, she may have caught the window's edge)
            self.settle()
        t0 = now_t()
        self.click(item)
        playing = lambda s: s.get('lastShot') == file if state in ONCE else s.get('loop') == state and s.get('clip') == file  # noqa: E731
        pic = None
        if state == 'held':                                   # only while she is dragged (moves the real cursor)
            x, y = (self.state().get('hips') or [640, 630])
            self.pointer(x, y - 25); time.sleep(0.3); self.vp.button('left', True)
            for k in range(1, 21):
                self.vp.move(x, y - 25 - 9 * k); time.sleep(0.03)
        elif state in ONCE:                                   # (a picture while it plays, then the stats)
            time.sleep(0.3 if 'Flinch' in label else 1.0)
            pic = self.shoot(f'{state}-{item}.png')
        hit = wait_for(lambda: [s for s in self.stats(t0) if playing(s) and (state in ONCE or not s.get('shot'))], 30 if state in ('hang', 'lean') else 14)
        if not pic:
            time.sleep(1.0)                                   # past the cross-fade
            pic = self.shoot(f'{state}-{item}.png')
        if state == 'held':
            self.vp.button('left', False); time.sleep(1.5)
        s = self.state()
        self.check(f'{state}: {label}', bool(hit), '' if hit else f"loop {s.get('loop')} {s.get('clip')} shot {s.get('shot')} {s.get('lastShot')} task {s.get('task')}")
        return pic

    def sheet(self, pics):
        from PIL import Image, ImageDraw
        cols, w, h = 7, 225, 248
        out = Image.new('RGB', (cols * w, ((len(pics) + cols - 1) // cols) * h), (40, 40, 40))
        for k, (label, f) in enumerate(pics):
            im = Image.open(f).convert('RGB').resize((w, h)); d = ImageDraw.Draw(im)
            d.rectangle((0, 0, w, 14), fill=(0, 0, 0)); d.text((3, 1), label[:38], fill=(255, 255, 255))
            out.paste(im, ((k % cols) * w, (k // cols) * h))
        out.save(os.path.join(OUT, 'sheet.png'))
        print('  sheet:', os.path.join(OUT, 'sheet.png'))

    def main(self):
        print('== Alice clip menus test', flush=True)
        pics, self.wunit = [], None
        try:
            self.window()
            self.start()
            want = [s for s in self.a.states.split(',') if s]
            for state, items in menus().items():
                if want and state not in want:
                    continue
                todo = [i for i in items if self.a.match.lower() in i[1].lower() or state == 'hang']      # (hang: both are Mixamo's)
                if not todo:
                    continue
                self.settle()
                for item, label, file in todo:
                    f = self.one(state, item, label, file)
                    if f:
                        pics.append((f'{state}: {label}', f))
                self.click(todo[0][0] - 1 - [i[0] for i in items].index(todo[0][0]))      # back to the automatic mix
            errs = events(typ='error')
            self.check('no errors', not errs, '; '.join(str(e.get('msg', e))[:120] for e in errs[:3]))
            if pics:
                self.sheet(pics)
        finally:
            self.stop()
            if self.wunit:
                run(['systemctl', '--user', 'stop', self.wunit])
        ok = all(self.results)
        print(f"== {'PASS' if ok else 'FAIL'} ({sum(self.results)}/{len(self.results)})")
        return 0 if ok else 1


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--model'); ap.add_argument('--match', default='Quaternius'); ap.add_argument('--states', default='')
    ap.add_argument('--list', action='store_true')
    a = ap.parse_args()
    if a.list:
        for st, its in menus().items():
            print(f'{st}:', *(f'\n  {i}  {label}' for i, label, _f in its))
        sys.exit(0)
    a.films, a.sleep_pose, a.power, a.only = False, None, None, None
    sys.exit(Clips(a).main())
