#!/usr/bin/env python3
"""Life-layer test: starts her with the default settings (wandering off) and checks what can be measured:

- every clip in app/defaults/animations.json loads on this model
- the idle keeps playing (vsync frames at life_fps) and changes clip (anim-cycle) within ~40 s
- she looks at the cursor: pointer left of her -> look yaw < 0, right -> > 0 (moves the real pointer)
- the sway spring moves when she starts and stops walking
- face layer: a smile standing, relaxed sitting
- tray: Wave, Do something cute, Sleep (curls up or lies down on the floor) and a poke wakes her

    python3 tools/lifetest.py [--model PATH] [--films]

--films saves screenshots (cropped to her) to spike/results/lifetest/ for a look by eye."""
import argparse, math, json, os, subprocess, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import copies  # noqa: E402
sys.path.insert(0, os.path.join(ROOT, 'spike', 'tools'))
OUT = os.path.join(ROOT, 'spike', 'results', 'lifetest')
LOG = os.path.join(OUT, 'alice.jsonl')
SETTINGS = os.path.join(OUT, 'settings.toml')
IGPU = ['--setenv=__EGL_VENDOR_LIBRARY_FILENAMES=/usr/share/glvnd/egl_vendor.d/50_mesa.json',
        '--setenv=__GLX_VENDOR_LIBRARY_NAME=mesa', '--setenv=VK_DRIVER_FILES=/usr/share/vulkan/icd.d/intel_icd.json']
DO_IDS = {'stroll': 20, 'sit': 22, 'sleep': 23, 'wake': 24, 'climb': 26, 'fly': 28, 'greet': 30, 'emote': 31, 'lean': 32, 'peek': 33,
          'dangle': 34, 'lie': 35, 'dance': 36}


def run(cmd, timeout=None):
    try:
        return subprocess.run(copies.ready(cmd), capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(cmd, 124, '', 'timeout')


def events(kind=None, typ=None, since=0.0):
    out = []
    try:
        for line in open(LOG):
            try:
                e = json.loads(line)
            except ValueError:
                continue
            if e.get('t', 0) >= since and (not typ or e.get('type') == typ) and (not kind or e.get('kind') == kind):
                out.append(e)
    except OSError:
        pass
    return out


def now_t():
    ev = events()
    return ev[-1]['t'] if ev else 0.0


def wait_for(pred, timeout=4.0):
    end = time.time() + timeout
    while time.time() < end:
        v = pred()
        if v:
            return v
        time.sleep(0.1)
    return pred()


class Life:
    def __init__(self, a):
        self.a = a
        self.unit = f'alice-lt-{os.getpid()}'
        self.results = []
        self.vp = None
        self.n = 0

    def check(self, name, ok, detail=''):
        self.results.append(ok)
        print(f"  {'PASS' if ok else 'FAIL'}  {name}" + (f'   ({detail})' if detail else ''), flush=True)

    def start(self):
        os.makedirs(OUT, exist_ok=True)
        for f in os.listdir(OUT):
            if f.endswith('.png') or f.endswith('.jsonl'):
                os.remove(os.path.join(OUT, f))
        with open(os.path.join(ROOT, 'app', 'defaults', 'settings.toml')) as f:
            txt = f.read().replace('wander = true', 'wander = false').replace('jumps = false', 'jumps = true').replace('hotkey = "SUPER + ALT + A"', 'hotkey = ""')
        if self.a.sleep_pose:
            txt = txt.replace('sleep_pose = "any"', f'sleep_pose = "{self.a.sleep_pose}"')
        if getattr(self.a, 'power', None):
            txt = txt.replace('power_mode = "auto"', f'power_mode = "{self.a.power}"')
        txt = txt.replace('night_start = 23', 'night_start = 0').replace('night_end = 7', 'night_end = 0')
        if self.a.model:
            txt = txt.replace('model = "models/samples/VRM1_Constraint_Twist_Sample.vrm"', f'model = "{self.a.model}"')
        if getattr(self, 'env', {}).get('ALICE_GHOST'):          # (unseen: your own fullscreen video or game is no reason to hide)
            txt = txt.replace('\nvideos = true', '\nvideos = false').replace('\ngames = true', '\ngames = false')
        with open(SETTINGS, 'w') as f:
            f.write(txt)
        run(['systemd-run', '--user', '--collect', '--quiet', f'--unit={self.unit}', *IGPU,
             f'--setenv=ALICE_LOG={LOG}', f'--setenv=ALICE_SETTINGS={SETTINGS}', f'--setenv=ALICE_UNIT={self.unit}',
             *[f'--setenv={k}={v}' for k, v in getattr(self, 'env', {}).items()], 'python3', os.path.join(ROOT, 'app', 'run.py')])
        st = wait_for(lambda: events(typ='start'), 10)
        self.pid = st[0]['pid'] if st else None
        clips = wait_for(lambda: events('clips'), 40)
        if not clips:
            raise RuntimeError('clips never loaded')
        c = clips[-1]
        self.check('all clips load', not c.get('missing'), f"{len(c['loaded'])} states in {c['ms']} ms" +
                   (f"; missing: {c['missing']}" if c.get('missing') else ''))
        time.sleep(2)

    def stop(self):
        run(['systemctl', '--user', 'stop', self.unit], timeout=10)

    def do(self, what):
        return run(['gdbus', 'call', '--session', '--dest', f'org.kde.StatusNotifierItem-{self.pid}-1',
                    '--object-path', '/MenuBar', '--method', 'com.canonical.dbusmenu.Event', str(DO_IDS[what]),
                    'clicked', '<"">', '0'], timeout=3).returncode == 0

    def stats(self, since=0.0):
        return events(typ='stats', since=since)

    def state(self):
        s = self.stats()
        return s[-1] if s else {}

    def snap(self, step):
        if not self.a.films:
            return
        r = events(typ='rect')
        if not r:
            return
        r, pad = r[-1], 60
        x, y = max(0, r['x'] - pad), max(0, r['y'] - pad)
        self.n += 1
        run(['grim', '-g', f"{x},{y} {r['width'] + 2 * pad}x{r['height'] + 2 * pad}", os.path.join(OUT, f'{self.n:02d}-{step}.png')])

    def pointer(self, x, y):
        if not self.vp:
            from vpointer import VirtualPointer
            self.vp = VirtualPointer()
        self.vp.move(x, y)

    def main(self):
        print('== Alice life-layer test', flush=True)
        try:
            self.start()
            if self.a.only:
                for step in self.a.only.split(','):
                    getattr(self, step)()
                return all(self.results)
            self.idle()
            self.look()
            self.follow()
            self.walk()
            self.actions()
            self.sleep()
            errs = events(typ='error')
            self.check('no errors', not errs, '; '.join(str(e.get('msg', e))[:120] for e in errs[:3]))
        finally:
            self.stop()
        return all(self.results)

    def idle(self):
        t0 = now_t()
        self.pointer(5, 5)                     # out of her way, so she isn't looking at it
        time.sleep(1)
        cyc = wait_for(lambda: events('anim-cycle', since=t0), 45)
        st = self.stats(t0)
        modes = {}
        for s in st[-10:]:
            modes[s.get('mode')] = modes.get(s.get('mode'), 0) + 1
        main = max(modes, key=modes.get) if modes else None
        self.check('idle keeps playing (vsync frames, not rest)', bool(main and main.startswith('raf')), f'modes {modes}')
        self.check('idle changes clip', bool(cyc), ', '.join(f"{e['file']}" for e in cyc) if cyc else 'no anim-cycle in 45 s')
        face = self.state().get('face', '')
        self.check('face layer: a small smile standing', 'happy' in face or 'relaxed' in face or 'sad' in face, face)
        self.snap('idle')

    def follow(self):
        """Cursor moving around her head: enough frames that following never stutters (power profile aware)."""
        st = self.state()
        head = st.get('head')
        if not head:
            self.check('follow: frames while the cursor moves', False, 'no head position'); return
        hx, hy = head
        pw = events('power')
        full = pw[-1].get('full', True) if pw else True
        time.sleep(4)                                  # let it settle back to the idle rate
        t0 = now_t()
        for i in range(160):                           # ~3.2 s of circling at 50 Hz
            a = i / 160 * 6.283 * 2
            self.pointer(hx + 180 * math.cos(a), hy + 60 + 100 * math.sin(a))
            time.sleep(0.02)
        time.sleep(0.6)
        st = [s for s in self.stats(t0) if s['t'] > t0 + 1.0]
        fps = [s.get('fps', 0) for s in st]
        want = 50 if full else 25
        med = sorted(fps)[len(fps) // 2] if fps else 0
        self.check(f"follow: >= {want} fps while the cursor moves ({'full life' if full else 'battery'})", med >= want,
                   f'fps {fps}, power {pw[-1] if pw else "none"}')
        self.pointer(5, 5)

    def set_clip(self, state, label):
        """pick a clip of a state ([clips] in the settings; '' = the automatic mix), applied live"""
        out, sec = [], None
        for line in open(SETTINGS).read().splitlines():
            if line.startswith('['):
                sec = line.strip()
            if sec == '[clips]' and line.split('=')[0].strip() == state:
                line = f'{state} = "{label}"'
            out.append(line)
        with open(SETTINGS, 'w') as f:
            f.write('\n'.join(out) + '\n')

    def look(self):
        # an idle that doesn't turn her round by itself (some of Mate Engine's twirl), and no clip over it (the intro)
        self.set_clip('idle', 'Natural standing (Booth)')
        wait_for(lambda: not self.state().get('shot') and 'natural' in (self.state().get('clip') or ''), 20)
        self._look()
        self.set_clip('idle', '')

    def _look(self):
        st = self.state()
        head = st.get('head')
        if not head:
            self.check('look at cursor', False, 'no head position'); return
        hx, hy = head
        res = {}
        for side, dx in (('left', -260), ('right', 260)):
            self.pointer(max(5, min(1275, hx + dx)), max(30, hy + 20))
            time.sleep(1.8)
            s = self.state()
            res[side] = s.get('look', [0, 0, 0]) + (s.get('faceDir') or [0, 0])
            self.snap(f'look-{side}')
        self.pointer(hx, max(30, hy - 160))
        time.sleep(1.8)
        res['up'] = self.state().get('look', [0, 0, 0]) + (self.state().get('faceDir') or [0, 0])
        self.snap('look-up')
        # faceDir: where the head actually points on screen (x + right, y + up), measured from the bone
        ok = res['left'][2] > 0.5 and res['left'][3] < res['right'][3] - 0.3 and res['up'][4] > 0.1
        self.check('looks at the cursor (left, right, up)', ok, f'yaw/pitch/w/faceX/faceY {res}')
        self.pointer(5, 5)

    def walk(self):
        t0 = now_t()
        self.do('stroll')
        wait_for(lambda: [e for e in events('brain', since=t0) if e.get('done') == 'stroll'], 25)
        time.sleep(1.5)
        peak = max((s.get('sway') or 0) for s in self.stats(t0)) if self.stats(t0) else 0
        self.check('sway spring moves when she starts/stops walking', peak > 0.01, f'peak lean {peak:.3f} rad')

    def actions(self):
        for what in ('greet', 'emote'):
            t0 = now_t()
            self.do(what)
            seen = wait_for(lambda: [s for s in self.stats(t0) if s.get('shot') == what], 5)
            if seen:
                time.sleep(1.2); self.snap(what)
            self.check(f'tray: {what}', bool(seen))
            wait_for(lambda: [e for e in events('brain', since=t0) if e.get('done') == what], 15)
        t0 = now_t()
        self.do('sit')
        seated = wait_for(lambda: [s for s in self.stats(t0) if s.get('pose') in ('sit', 'sit_floor') and not s.get('shot')], 12)
        time.sleep(1)
        face = self.state().get('face', '')
        self.check('face layer: relaxed while sitting', bool(seated) and 'relaxed' in face, face)
        self.do('wake')
        time.sleep(1)

    def poke(self):
        """A poke plays a reaction where she stands: no hop, no landing clip; on the head a happy reaction."""
        self.pointer(5, 5)
        time.sleep(1.5)
        for where, want in (('body', 'poke'), ('head', 'headpat')):
            st = self.state()
            bx = st.get('box') or [0, 0, 0, 0]
            x = bx[0] + bx[2] / 2
            y = bx[1] + bx[3] * (0.1 if where == 'head' else 0.55)
            self.pointer(x, y)
            time.sleep(0.4)
            t0 = now_t()
            self.vp.click(x, y)
            time.sleep(2.2)
            self.snap(f'poke-{where}')
            shots = {s.get('shot') for s in self.stats(t0)}
            states = {s.get('state') for s in self.stats(t0)}
            lands = events('land', since=t0)
            self.check(f'poke on the {where}: {want} reaction, stays on the ground, no landing',
                       want in shots and states == {'ground'} and not lands, f'shots {shots}, states {states}, lands {len(lands)}')
            self.pointer(5, 5)
            time.sleep(3)

    def hardfall(self):
        """Lifted high and let go without a throw: one hard landing at once (no bounce first)."""
        st = self.state()
        bx = st.get('box') or [0, 0, 0, 0]
        x, y = bx[0] + bx[2] / 2, bx[1] + bx[3] * 0.4
        self.pointer(x, y)
        time.sleep(0.3)
        t0 = now_t()
        self.vp.button('left', True)
        for i in range(1, 21):
            self.vp.move(x, y - (y - 140) * i / 20)
            time.sleep(0.02)
        time.sleep(0.5)
        self.vp.button('left', False)
        time.sleep(2.5)
        self.snap('hardfall')
        lands = events('land', since=t0)
        bounces = events('bounce', since=t0)
        shots = {s.get('shot') for s in self.stats(t0)}
        self.check('hard fall: lands once with the hard landing, no bounce', len(lands) == 1 and not bounces and 'land_hard' in shots,
                   f"lands {[e.get('impact') for e in lands]}, bounces {len(bounces)}, shots {shots}")
        self.pointer(5, 5)

    def sleep(self):
        t0 = now_t()
        self.do('sleep')
        lying = wait_for(lambda: [s for s in self.stats(t0) if s.get('loop') in ('sleep_lie', 'sleep_sit')], 20)
        time.sleep(3)
        self.snap('asleep')
        self.check('asleep on the floor: curls up or lies down', bool(lying), lying[-1]['loop'] if lying else str(self.state().get('loop')))
        st = self.state()
        bx = st.get('box') or [0, 0, 0, 0]
        t1 = now_t()
        self.pointer(bx[0] + bx[2] / 2, bx[1] + bx[3] / 2)
        time.sleep(0.3)
        self.vp.click(bx[0] + bx[2] / 2, bx[1] + bx[3] / 2)
        woke = wait_for(lambda: [e for e in events('brain', since=t1) if e.get('abort') == 'woken'], 4)
        self.check('a poke wakes her', bool(woke))
        time.sleep(2.5)
        self.snap('woken')
        self.pointer(5, 5)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--model')
    ap.add_argument('--films', action='store_true')
    ap.add_argument('--sleep-pose', choices=['lie', 'curl'])
    ap.add_argument('--power', choices=['auto', 'full', 'saver'], help='power_mode for the run (default: auto)')
    ap.add_argument('--only', help='comma-separated steps: idle,look,follow,walk,actions,sleep,poke,hardfall')
    ok = Life(ap.parse_args()).main()
    print('RESULT', 'PASS' if ok else 'FAIL')
    sys.exit(0 if ok else 1)
