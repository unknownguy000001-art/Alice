#!/usr/bin/env python3
"""Hand-holding test (round 6, section 4): moves the real pointer, so keep your hands off the mouse for a minute.

    python3 tools/handtest.py [--model PATH]

- near: the pointer comes near one of her hands: she notices it (looks, smiles), then reaches out
- hold: at her hand: she holds on (her knuckles at the pointer), blushes
- led: moved slowly sideways, she walks along, still holding
- still: kept still, she keeps holding (and swings your hands)
- pull: pulled away fast, she lets go with a wave or a pout
- seated: the same while she sits on the screen's edge: no standing up, legs untouched
- tray: Do > Hold my hand: she holds a hand out, takes the pointer, and lets go when asked for something else
- hanging: the pointer at her hands does nothing (the layer is off there)
Pictures in spike/results/handtest/."""
import argparse, math, os, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import lifetest  # noqa: E402
import climbtest  # noqa: E402
from lifetest import events, now_t, wait_for  # noqa: E402

OUT = os.path.join(ROOT, 'spike', 'results', 'handtest')
lifetest.OUT = climbtest.OUT = OUT
lifetest.LOG = os.path.join(OUT, 'alice.jsonl')
lifetest.SETTINGS = os.path.join(OUT, 'settings.toml')


class Hand(climbtest.Climb):
    at = (5, 5)

    def glide(self, x, y, speed=160):
        """the pointer in a straight line at `speed` px/s, 100 steps a second"""
        x0, y0 = self.at
        n = max(1, int(math.hypot(x - x0, y - y0) / speed * 100))
        for i in range(1, n + 1):
            self.pointer(x0 + (x - x0) * i / n, y0 + (y - y0) * i / n)
            time.sleep(0.01)
        self.at = (x, y)

    def jump(self, x, y):
        self.pointer(x, y); self.at = (x, y)

    def fresh(self):
        """the next stats line (they come once a second)"""
        t = now_t()
        s = wait_for(lambda: self.stats(t + 0.001), 4)
        return s[-1] if s else self.state()

    def hand(self, t0, state):
        return wait_for(lambda: [e for e in events('hand', since=t0) if e.get('state') == state], 6)

    def take(self, side=0):
        """bring the pointer near her hand (0: her left one), then onto it; returns the 'hold' event"""
        t0 = now_t()
        h = self.fresh()['hands'][side]
        out = 1 if side == 0 else -1                 # her left hand is on the right of the screen
        self.jump(h[0] + out * 190, h[1] - 10)
        for _ in range(3):                           # (her idle moves her hand: come to where it is now)
            self.glide(h[0] + out * 45, h[1], 220)
            reach = self.hand(t0, 'reach')
            if reach:
                break
            h = self.fresh()['hands'][side]
        # she reaches for it: meet her hand
        for _ in range(12):
            if [e for e in events('hand', since=t0) if e.get('state') == 'hold']:
                break
            g = self.state().get('hands')[side]
            self.glide(self.at[0] + (g[0] - self.at[0]) * 0.5, self.at[1] + (g[1] - self.at[1]) * 0.5, 90)
            time.sleep(0.25)
        return reach, [e for e in events('hand', since=t0) if e.get('state') == 'hold']

    def standing(self):
        self.control('test:place 560 715')
        wait_for(lambda: self.state().get('state') == 'ground' and self.state().get('loop') == 'idle', 8)
        reach, hold = self.take()
        self.check('near her hand: she notices it and reaches out', bool(reach), str(reach[-1] if reach else self.state().get('handGap')))
        s = self.fresh()
        self.check('at her hand: she holds on', bool(hold) and s.get('hand') == 'hold', f"hand {s.get('hand')} gap {s.get('handGap')}")
        self.snap('hold')
        s = self.fresh()
        self.check('holding: her knuckles at the pointer, a blush, a smile', s.get('handGap') is not None and s['handGap'] <= 9 and s.get('blush', 0) > 0.4 and s['look'][2] > 0.5,
                   f"gap {s.get('handGap')} px, blush {s.get('blush')}, look {s.get('look')}")
        x0, t1 = s['hips'][0], now_t()
        self.glide(self.at[0] + 330, self.at[1], 85)
        st = self.stats(t1); walked = [q for q in st if q.get('loop') == 'walk']
        self.snap('led')
        s = self.fresh()
        self.check('led slowly sideways: she walks along, still holding', len(walked) >= 2 and s['hips'][0] - x0 > 180 and s.get('hand') == 'hold',
                   f"{s['hips'][0] - x0} px, walking in {len(walked)}/{len(st)} s at {[q.get('led') for q in st]} px/s, gaps {[q.get('handGap') for q in st]}")
        time.sleep(3)                                   # (kept still for a while: that is the test)
        s = self.fresh()
        self.film_hand('still')
        self.check('kept still: she stands and keeps holding', s.get('hand') == 'hold' and s.get('loop') == 'idle' and not s.get('led'), f"loop {s.get('loop')} gap {s.get('handGap')}")
        t2 = now_t()
        self.glide(self.at[0] + 60, self.at[1] - 420, 2200)
        off = self.hand(t2, 'off')
        self.check('pulled away fast: she lets go, a wave or a pout', bool(off) and off[-1].get('how') in ('wave', 'pout'), str(off[-1] if off else ''))
        time.sleep(1.2); self.snap('let-go')

    def film_hand(self, name):
        for _ in range(3):
            self.snap(name); time.sleep(0.35)

    def seated(self):
        self.jump(5, 5)
        self.do('dangle')
        ok = wait_for(lambda: self.state().get('pose') == 'sit' and not self.state().get('shot') and self.state().get('sitLegs', 0) > 0.95, 20)
        reach, hold = self.take(1)
        s = self.fresh(); self.snap('seated')
        self.check('seated: she takes your hand sitting down', bool(ok) and bool(hold) and s.get('pose') == 'sit' and s.get('sitLegs', 0) > 0.9,
                   f"pose {s.get('pose')} hand {s.get('hand')} gap {s.get('handGap')} legs {s.get('sitLegs')}")
        t = now_t(); self.glide(self.at[0] - 60, self.at[1] - 420, 2200)
        self.check('seated: lets go', bool(self.hand(t, 'off')))
        self.do('wake')

    def tray(self):
        self.do('stroll')
        wait_for(lambda: self.state().get('pose') == 'stand' and self.state().get('loop') == 'idle', 25)
        s = self.state()
        self.jump(max(60, min(1220, s['hips'][0] + (300 if s['hips'][0] < 640 else -300))), 560)
        t = now_t(); self.control('holdhand')
        off = wait_for(lambda: [e for e in events('hand', since=t) if e.get('state') == 'offer'], 15)
        s = self.fresh(); s = self.fresh(); self.snap('offer')
        side = 0 if (off or [{}])[-1].get('side') == 'left' else 1
        self.glide(*s['hands'][side], 400)
        hold = self.hand(t, 'hold')
        self.check('tray: Hold my hand: walks over, offers a hand, takes yours', bool(off) and bool(hold), f"offer {bool(off)}, hold {bool(hold)}")
        t = now_t(); self.control('greet')
        gone = self.hand(t, 'off')
        self.check('asked for something else: she lets go and does it', bool(gone) and bool(wait_for(lambda: [e for e in events('brain', since=t) if e.get('start') == 'greet'], 4)))

    def hanging(self):
        self.jump(5, 5)
        self.control('test:hold 30')
        self.control('test:catch 640 120')
        wait_for(lambda: self.state().get('state') == 'hang', 6)
        h = (self.fresh().get('hands') or [[640, 30]])[0]
        t = now_t(); self.glide(h[0] + 30, h[1] + 20, 300); self.fresh(); self.fresh()
        self.check('hanging: no hand holding', not events('hand', since=t) and self.state().get('state') == 'hang', self.state().get('state'))
        self.control('test:hold 0')

    def main(self):
        print('== Alice hand-holding test', flush=True)
        try:
            self.start()
            self.standing(); self.seated(); self.tray(); self.hanging()
            errs = events(typ='error') + [e for e in events('brain') if e.get('error')]
            self.check('no errors', not errs, '; '.join(str(e.get('msg') or e.get('error') or e)[:200] for e in errs[:3]))
        finally:
            self.pointer(5, 5); self.stop()
        ok = all(self.results)
        print(f"== {'PASS' if ok else 'FAIL'} ({sum(self.results)}/{len(self.results)})  pictures in {OUT}")
        return 0 if ok else 1


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--model')
    a = ap.parse_args(); a.films, a.sleep_pose, a.power = True, None, None
    sys.exit(Hand(a).main())
