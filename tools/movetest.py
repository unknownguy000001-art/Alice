#!/usr/bin/env python3
"""Phase 2 movement test on the real desktop: clips, jump, climb, hang, sit, sleep, fly, fullscreen.

    python3 tools/movetest.py [--model PATH] [--only step,step] [--keep]

Opens two floating test windows (A low on the left, B higher on the right, overlapping A a little),
starts Alice as a test unit (wander off, so she only does what she is told), asks her to do each
activity through her tray "Do" menu (D-Bus, like clicking it), checks her log, and saves screenshots
of her (grim, cropped to her) to spike/results/movetest/<step>-NN.png plus one contact sheet per step.
One step pokes her (the cursor moves). Hyprland rules used are runtime-only (`hyprctl reload` drops them).
"""
import argparse, glob, json, os, subprocess, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'spike', 'tools'))
OUT = os.path.join(ROOT, 'spike', 'results', 'movetest')
LOG = os.path.join(OUT, 'alice.jsonl')
SETTINGS = os.path.join(OUT, 'settings.toml')
# A: low on the left (she can jump onto it from the floor); B: tall on the right (she climbs its left side
# from the floor). Sized for the default 220 px height.
WINS = {'A': dict(cls='alice.test.winA', x=80, y=548, w=360, h=150),
        'B': dict(cls='alice.test.winB', x=560, y=250, w=420, h=420)}
IGPU = ['--setenv=__EGL_VENDOR_LIBRARY_FILENAMES=/usr/share/glvnd/egl_vendor.d/50_mesa.json',
        '--setenv=__GLX_VENDOR_LIBRARY_NAME=mesa', '--setenv=VK_DRIVER_FILES=/usr/share/vulkan/icd.d/intel_icd.json']
DO_IDS = {'stroll': 20, 'gesture': 21, 'sit': 22, 'sleep': 23, 'wake': 24, 'jump': 25, 'climb': 26, 'hang': 27,
          'fly': 28, 'visit': 29}


def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True)


def events(kind=None, typ=None, since=0.0):
    out = []
    try:
        for line in open(LOG):
            try:
                e = json.loads(line)
            except ValueError:
                continue
            if e.get('t', 0) < since or (typ and e.get('type') != typ) or (kind and e.get('kind') != kind):
                continue
            out.append(e)
    except OSError:
        pass
    return out


def now_t():
    ev = events()
    return ev[-1]['t'] if ev else 0.0


def wait_for(pred, timeout=4.0, step=0.1):
    end = time.time() + timeout
    while time.time() < end:
        v = pred()
        if v:
            return v
        time.sleep(step)
    return pred()


def clients():
    return json.loads(run(['hyprctl', '-j', 'clients']).stdout or '[]')


def client(cls):
    return next((c for c in clients() if c.get('class') == cls), None)


class Test:
    def __init__(self, args):
        self.args = args
        self.res = {}
        self.pid = os.getpid()
        self.units = []
        self.host_pid = None
        self.shots = {}

    def unit(self, name, *cmd, env=()):
        u = f'{name}-{self.pid}'
        run(['systemd-run', '--user', '--collect', '--quiet', f'--unit={u}', *env, *cmd])
        self.units.append(u)
        return u

    def open_windows(self):
        for k, w in WINS.items():
            rule = (f'hl.window_rule({{ name = "alice-test-{k}", match = {{ class = "^({w["cls"].replace(".", "\\\\.")})$" }}, '
                    f'float = true, move = {{ {w["x"]}, {w["y"]} }}, size = {{ {w["w"]}, {w["h"]} }}, no_initial_focus = true }})')
            run(['hyprctl', 'eval', rule])
            self.unit(f'alice-mt-{k}', 'python3', os.path.join(ROOT, 'spike', 'tools', 'probe.py'), '600', w['cls'])
            time.sleep(0.6)

    def start(self):
        with open(os.path.join(ROOT, 'app', 'defaults', 'settings.toml')) as f:
            txt = f.read().replace('wander = true', 'wander = false')
        if self.args.model:
            txt = txt.replace('model = "models/samples/VRM1_Constraint_Twist_Sample.vrm"', f'model = "{self.args.model}"')
        with open(SETTINGS, 'w') as f:
            f.write(txt)
        self.unit('alice-mt', *IGPU, f'--setenv=ALICE_LOG={LOG}', f'--setenv=ALICE_SETTINGS={SETTINGS}',
                  'python3', os.path.join(ROOT, 'app', 'run.py'))
        st = wait_for(lambda: events(typ='start'), 10)
        self.host_pid = st[0]['pid'] if st else None
        if not wait_for(lambda: events('clips'), 20):
            raise RuntimeError('clips never loaded')
        time.sleep(1.0)

    def do(self, what):
        """Click her tray menu's Do > what (dbusmenu Event over D-Bus)."""
        name = f'org.kde.StatusNotifierItem-{self.host_pid}-1'
        r = run(['gdbus', 'call', '--session', '--dest', name, '--object-path', '/MenuBar', '--method',
                 'com.canonical.dbusmenu.Event', str(DO_IDS[what]), 'clicked', '<"">', '0'])
        if r.returncode:
            raise RuntimeError(f'tray call failed: {r.stderr.strip()}')

    def rect(self):
        r = events(typ='rect')
        return r[-1] if r else None

    def snap(self, step, n):
        r = self.rect()
        if not r:
            return
        pad = 40
        x, y = max(0, r['x'] - pad), max(0, r['y'] - pad)
        g = f"{x},{y} {r['width'] + 2 * pad}x{r['height'] + 2 * pad}"
        path = os.path.join(OUT, f'{step}-{n:02d}.png')
        run(['grim', '-g', g, path])
        self.shots.setdefault(step, []).append(path)

    def film(self, step, secs, every=0.5, until=None):
        """Screenshots every `every` s for up to `secs` s (stops early when `until()` is true)."""
        end, n = time.time() + secs, 0
        while time.time() < end:
            self.snap(step, n); n += 1
            if until and until():
                self.snap(step, n); break
            time.sleep(every)

    def brain(self, what, since, key='done'):
        return [e for e in events('brain', since=since) if e.get(key) == what]

    def step(self, what, secs, film_every=0.5, check=None, done_key='done'):
        t0 = now_t()
        self.do(what)
        self.film(what, secs, film_every, until=lambda: self.brain(what, t0, done_key))
        ok = bool(self.brain(what, t0, done_key)) if done_key else True
        if check:
            ok = ok and check(t0)
        return t0, ok

    def state(self):
        s = events(typ='stats')
        return s[-1] if s else {}

    def run_all(self):
        os.makedirs(OUT, exist_ok=True)
        for p in glob.glob(os.path.join(OUT, '*')):
            os.remove(p)
        self.open_windows()
        self.start()
        a, b = client(WINS['A']['cls']), client(WINS['B']['cls'])
        if not a or not b:
            raise RuntimeError('test windows did not open')
        only = set(self.args.only.split(',')) if self.args.only else None
        want = lambda s: not only or s in only  # noqa: E731
        res = self.res
        clips = events('clips')[-1]
        res['clips loaded'] = ', '.join(clips['loaded'])
        res['clips missing'] = '; '.join(clips['missing']) or 'none'
        res['measured'] = clips['metrics']
        self.snap('start', 0)

        if want('stroll'):
            _t, ok = self.step('stroll', 12)
            res['stroll: walks and stops'] = ok
        if want('gesture'):
            _t, ok = self.step('gesture', 16, 0.8)
            res['gesture: plays (look around / happy idle)'] = ok
        if want('climb'):
            t0, _ok = self.step('climb', 30, 0.4)
            land = [e for e in events('land', since=t0) if e.get('climbed')]
            res['climb: floor -> up the side of B onto its top'] = bool(land) and land[-1].get('platform') == b['address']
        if want('hang'):
            t0, ok = self.step('hang', 16, 0.3)
            res['hang: hangs from the edge, then pulls up or drops'] = ok
        if want('sit'):
            # back on B if she dropped
            t0 = now_t()
            self.do('sit')
            self.film('sit', 6, 0.25)
            st = self.state()
            res['sit: sits on the edge'] = st.get('pose') in ('sit', 'sit_floor')
            res['   sat on'] = f"{st.get('pose')} ({'window' if self.rect() and self.rect()['y'] < 500 else 'floor'})"
        if want('sleep'):
            t0 = now_t()
            self.do('sleep')
            self.film('sleep', 22, 1.0)
            st = wait_for(lambda: self.state().get('asleep') and self.state(), 6)
            res['sleep: asleep'] = bool(st)
            time.sleep(6)
            st = self.state()
            res['   asleep frame rate'] = f"{st.get('fps')} fps ({st.get('mode')})"
            # poke wakes her
            sys.path.insert(0, os.path.join(ROOT, 'spike', 'tools'))
            from vpointer import VirtualPointer
            r = self.rect()
            vp = VirtualPointer()
            t0 = now_t()
            vp.move(r['x'] + r['width'] / 2, r['y'] + r['height'] * 0.4); time.sleep(0.1)
            vp.button('left', True); time.sleep(0.08); vp.button('left', False)
            vp.move(40, 700)
            self.film('wake', 5, 0.3)
            res['poke wakes her'] = bool([e for e in events('brain', since=t0) if e.get('abort') == 'woken'])
        if want('jump'):
            t0, _ok = self.step('jump', 10, 0.12)
            land = [e for e in events('land', since=t0) if e.get('aimed')]
            jmp = events('jump', since=t0)
            res['jump: lands where she aimed'] = bool(land) and bool(jmp) and land[-1].get('platform') == jmp[-1].get('to')
            names = {a['address']: 'window A', b['address']: 'window B', 'floor': 'the floor'}
            res['   jumped to'] = names.get(jmp[-1].get('to'), jmp[-1].get('to')) if jmp else '-'
        if want('fly'):
            t0, ok = self.step('fly', 30, 0.25)
            res['fly: flies around and lands'] = ok and bool([e for e in events('land', since=t0) if e.get('flew')])
        if want('fullscreen'):
            t0 = now_t()
            addr = a['address']
            act = lambda x: run(['hyprctl', 'dispatch', f'hl.dsp.window.fullscreen({{ mode = "fullscreen", action = "{x}", window = "address:{addr}" }})'])  # noqa: E731
            r = act('set')
            fs = wait_for(lambda: (client(WINS['A']['cls']) or {}).get('fullscreen') == 2, 3)
            hid = wait_for(lambda: [e for e in events('fullscreen-hide', since=t0) if e.get('hidden')], 3)
            res['fullscreen app -> she hides'] = bool(fs) and bool(hid)
            if not fs:
                res['   fullscreen dispatch'] = (r.stdout + r.stderr).strip()[:200]
            time.sleep(4)
            t1 = now_t()
            st = [e for e in events(typ='stats', since=hid[0]['t'] + 1.05) if e['t'] < t1] if hid else []
            res['   frames drawn while hidden (~3 s)'] = sum(s.get('fps', 0) for s in st)
            act('unset')
            shown = wait_for(lambda: [e for e in events('fullscreen-hide', since=t1) if not e.get('hidden')], 3)
            res['fullscreen ends -> she is back'] = bool(shown)
        errs = events(typ='error')
        res['no page/host errors'] = not errs
        if errs:
            res['   first error'] = errs[0].get('msg', '')[:300]

    def sheets(self):
        import cairo
        for step, paths in self.shots.items():
            imgs = []
            for p in paths:
                try:
                    imgs.append(cairo.ImageSurface.create_from_png(p))
                except Exception:  # noqa: BLE001
                    pass
            if not imgs:
                continue
            ch = max(i.get_height() for i in imgs)
            scale = min(1.0, 260 / ch)
            cols = min(8, len(imgs))
            cw = int(max(i.get_width() for i in imgs) * scale)
            rows = (len(imgs) + cols - 1) // cols
            out = cairo.ImageSurface(cairo.FORMAT_RGB24, cols * cw, rows * int(ch * scale))
            c = cairo.Context(out)
            for k, im in enumerate(imgs):
                c.save(); c.translate((k % cols) * cw, (k // cols) * int(ch * scale)); c.scale(scale, scale)
                c.set_source_surface(im, 0, 0); c.paint(); c.restore()
            out.write_to_png(os.path.join(OUT, f'sheet-{step}.png'))

    def cleanup(self):
        if not self.args.keep:
            for u in self.units:
                run(['systemctl', '--user', 'stop', u])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--model')
    ap.add_argument('--only')
    ap.add_argument('--keep', action='store_true')
    t = Test(ap.parse_args())
    try:
        t.run_all()
    except Exception as e:  # noqa: BLE001
        t.res['error'] = str(e)
    finally:
        t.cleanup()
        t.sheets()
    print('== Alice movement test')
    for k, v in t.res.items():
        print(f"  {'PASS' if v is True else 'FAIL' if v is False else '    '}  {k}{'' if isinstance(v, bool) else ': ' + str(v)}")
    print(f'  screenshots: {OUT}/sheet-*.png')
    return 0 if all(v is not False for v in t.res.values()) and 'error' not in t.res else 1


if __name__ == '__main__':
    sys.exit(main())
