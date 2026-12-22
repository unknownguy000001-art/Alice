#!/usr/bin/env python3
"""Phase 2 movement test on the real desktop: clips, jump, climb, hang, sit, sleep, fly, fullscreen.

    python3 tools/movetest.py [--model PATH] [--only step,step] [--keep]

Opens two floating test windows (A low on the left, B higher on the right, overlapping A a little),
starts Alice as a test unit (wander off, so she only does what she is told), asks her to do each
activity through her tray "Do" menu (D-Bus, like clicking it), checks her log, and saves screenshots
of her (grim, cropped to her) to spike/results/movetest/<step>-NN.png plus one contact sheet per step.
One step pokes her (the cursor moves). Hyprland rules used are runtime-only (`hyprctl reload` drops them).
"""
import argparse, glob, json, os, shutil, subprocess, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import copies  # noqa: E402
sys.path.insert(0, os.path.join(ROOT, 'spike', 'tools'))
OUT = os.path.join(ROOT, 'spike', 'results', 'movetest')
LOG = os.path.join(OUT, 'alice.jsonl')
SETTINGS = os.path.join(OUT, 'settings.toml')
# A: low on the left (she can jump onto it from the floor); B: tall on the right (she climbs its left side
# from the floor). Sized for the default 220 px height.
TEST_KEY = 'SUPER + CTRL + ALT + SHIFT + F12'     # hide/show hotkey for the test (nobody uses this one)
VIDEO = os.path.join(OUT, 'test-video.mp4')
WINS = {'A': dict(cls='alice.test.winA', x=80, y=548, w=360, h=150),
        'B': dict(cls='alice.test.winB', x=560, y=250, w=420, h=420)}
IGPU = ['--setenv=__EGL_VENDOR_LIBRARY_FILENAMES=/usr/share/glvnd/egl_vendor.d/50_mesa.json',
        '--setenv=__GLX_VENDOR_LIBRARY_NAME=mesa', '--setenv=VK_DRIVER_FILES=/usr/share/vulkan/icd.d/intel_icd.json']
DO_IDS = {'stroll': 20, 'gesture': 21, 'sit': 22, 'sleep': 23, 'wake': 24, 'jump': 25, 'climb': 26, 'hang': 27,
          'fly': 28, 'visit': 29}


def run(cmd):
    return subprocess.run(copies.ready(cmd), capture_output=True, text=True)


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
            txt = f.read().replace('wander = true', 'wander = false').replace('intro = true', 'intro = false').replace('hotkey = "SUPER + ALT + A"', f'hotkey = "{TEST_KEY}"')
        txt = txt.replace('video_sites = [', 'video_sites = ["alice-video-test", ')   # the browser test's page
        if self.args.model:
            txt = txt.replace('model = "models/samples/VRM1_Constraint_Twist_Sample.vrm"', f'model = "{self.args.model}"')
        with open(SETTINGS, 'w') as f:
            f.write(txt)
        self.alice_unit = f'alice-mt-{self.pid}'
        self.unit('alice-mt', *IGPU, f'--setenv=ALICE_LOG={LOG}', f'--setenv=ALICE_SETTINGS={SETTINGS}',
                  f'--setenv=ALICE_UNIT={self.alice_unit}', 'python3', os.path.join(ROOT, 'app', 'run.py'))
        st = wait_for(lambda: events(typ='start'), 10)
        self.host_pid = st[0]['pid'] if st else None
        if not wait_for(lambda: events('clips'), 20):
            raise RuntimeError('clips never loaded')
        time.sleep(1.0)

    def toggle(self):
        """What the hide/show hotkey runs (the control interface on D-Bus)."""
        run(['gdbus', 'call', '--session', '--dest', 'dev.alice.' + self.alice_unit.replace('-', '_'),
             '--object-path', '/dev/alice/Control', '--method', 'dev.alice.Control.Toggle'])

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
            if os.path.isdir(p):
                shutil.rmtree(p)          # the browser step's throwaway profile
            elif not p.endswith('test-video-audio.mp4'):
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
            _t, ok = self.step('gesture', 32, 0.8)          # the longest gesture clip is 25 s
            res['gesture: plays (look around / happy idle)'] = ok
        if want('climb'):
            t0, _ok = self.step('climb', 30, 0.4)
            land = [e for e in events('land', since=t0) if e.get('climbed')]
            res['climb: floor -> up the side of B onto its top'] = bool(land) and land[-1].get('platform') == b['address']
        if want('hang'):
            t0, ok = self.step('hang', 16, 0.3)
            hung = any(x.get('state') == 'hang' for x in events(typ='stats', since=t0))
            pulled = any(x.get('shot') == 'pull_up' for x in events(typ='stats', since=t0))
            res['hang: hangs from the edge, then pulls up or drops'] = ok and hung
            res['   then'] = 'pulled up' if pulled else 'dropped (or pulled up between stats)'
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
            # 1. a fullscreen window that plays nothing (like a browser kept fullscreen): she stays
            t0 = now_t()
            addr = a['address']
            act = lambda x: run(['hyprctl', 'dispatch', f'hl.dsp.window.fullscreen({{ mode = "fullscreen", action = "{x}", window = "address:{addr}" }})'])  # noqa: E731
            r = act('set')
            fs = wait_for(lambda: (client(WINS['A']['cls']) or {}).get('fullscreen') == 2, 3)
            time.sleep(2.5)
            res['fullscreen window, no video -> she stays'] = bool(fs) and not events('fullscreen-hide', since=t0)
            if not fs:
                res['   fullscreen dispatch'] = (r.stdout + r.stderr).strip()[:200]
            act('unset')
            time.sleep(1)
            # 2. a fullscreen video player she doesn't know by name (only the video signals): she hides
            if not os.path.exists(VIDEO):
                run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i', 'testsrc2=size=640x360:rate=30',
                     '-t', '20', '-pix_fmt', 'yuv420p', VIDEO])
            t1 = now_t()
            self.unit('alice-mt-video', 'mpv', '--no-config', '--wayland-app-id=alice.test.video', '--fs',
                      '--loop', '--no-audio', '--really-quiet', VIDEO)
            v = wait_for(lambda: (client('alice.test.video') or {}).get('fullscreen') == 2, 6)
            hid = wait_for(lambda: [e for e in events('fullscreen-hide', since=t1) if e.get('hidden')], 4)
            vc = client('alice.test.video') or {}
            res['fullscreen video -> she hides'] = bool(v) and bool(hid)
            res['   signals'] = f"reason {hid[0].get('reason') if hid else '-'}; inhibitingIdle {vc.get('inhibitingIdle')}, contentType {vc.get('contentType')}"
            time.sleep(3)
            t2 = now_t()
            st = [e for e in events(typ='stats', since=hid[0]['t'] + 1.05) if e['t'] < t2] if hid else []
            res['   frames drawn while hidden (~2 s)'] = sum(s.get('fps', 0) for s in st)
            # 3. the hotkey shows her over it (same command the Hyprland bind runs)
            bound = [b for b in json.loads(run(['hyprctl', '-j', 'binds']).stdout)
                     if b.get('description') == 'alice: hide/show' and b['key'] == 'F12']
            res['hotkey bound in Hyprland (runtime only)'] = len(bound) == 1
            self.toggle()
            sh = wait_for(lambda: [e for e in events('hotkey-pressed', since=t2) if e.get('shown')], 3)
            time.sleep(1.5)
            st = [e for e in events(typ='stats', since=t2 + 0.5)]
            res['hotkey -> she shows over the video'] = bool(sh) and sum(s.get('fps', 0) for s in st) > 0
            t3 = now_t()
            self.toggle()
            hd = wait_for(lambda: [e for e in events('hotkey-pressed', since=t3) if not e.get('shown')], 3)
            self.toggle()
            res['hotkey again -> hides, again -> shows'] = bool(hd) and bool(
                wait_for(lambda: [e for e in events('hotkey-pressed', since=t3) if e.get('shown')], 3))
            run(['systemctl', '--user', 'stop', [u for u in self.units if u.startswith('alice-mt-video')][0]])
            time.sleep(1.5)
            res['video closed -> still shown'] = not [e for e in events('fullscreen-hide', since=t3) if e.get('hidden')]
        if want('browser'):
            self.browser_step(res)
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

    def browser_step(self, res):
        """Zen (Firefox family) playing video in a fullscreen window: it tells only MPRIS (with the page
        URL), not Hyprland. Separate throwaway profile; its sound goes to a temporary null sink."""
        zen = shutil.which('zen-browser') or shutil.which('firefox')
        if not zen:
            res['browser: skipped (no zen-browser/firefox)'] = True
            return
        prof = os.path.join(OUT, 'browser-profile')
        os.makedirs(prof, exist_ok=True)
        with open(os.path.join(prof, 'user.js'), 'w') as f:
            f.write('user_pref("media.autoplay.default", 0);\nuser_pref("media.autoplay.blocking_policy", 0);\n'
                    'user_pref("browser.shell.checkDefaultBrowser", false);\n')
        av = os.path.join(OUT, 'test-video-audio.mp4')
        if not os.path.exists(av):
            run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i', 'testsrc2=size=640x360:rate=30', '-f', 'lavfi',
                 '-i', 'sine=frequency=440', '-t', '30', '-pix_fmt', 'yuv420p', '-c:a', 'aac', av])
        page = os.path.join(OUT, 'alice-video-test.html')
        with open(page, 'w') as f:
            f.write('<!doctype html><title>alice-video-test</title><body style="margin:0;background:#000">'
                    '<video id=v src="test-video-audio.mp4" loop autoplay style="width:100%"></video>'
                    '<script>setTimeout(()=>v.pause(), 12000)</script>')
        mod = run(['pactl', 'load-module', 'module-null-sink', 'sink_name=alice_test_sink']).stdout.strip()
        self.sink_module = mod
        t0 = now_t()
        self.unit('alice-mt-browser', '--setenv=PULSE_SINK=alice_test_sink', zen, '--no-remote', '--profile', prof,
                  '--new-window', 'file://' + page)
        win = wait_for(lambda: next((c for c in clients() if c['title'].startswith('alice-video-test')), None), 15)
        if not win:
            res['browser: window opened'] = False
            return
        if win.get('fullscreen') != 2:
            run(['hyprctl', 'dispatch', f'hl.dsp.window.fullscreen({{ mode = "fullscreen", action = "set", window = "address:{win["address"]}" }})'])
        hid = wait_for(lambda: [e for e in events('fullscreen-hide', since=t0) if e.get('hidden')], 8)
        res['fullscreen browser playing a video site -> she hides'] = bool(hid)
        if hid:
            res['   reason'] = hid[0].get('reason')
        back = wait_for(lambda: [e for e in events('fullscreen-hide', since=hid[0]['t']) if not e.get('hidden')], 14) if hid else None
        res['video paused (still fullscreen) -> she is back'] = bool(back)

    def cleanup(self):
        if getattr(self, 'sink_module', None):
            run(['pactl', 'unload-module', self.sink_module])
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
