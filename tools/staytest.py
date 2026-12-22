#!/usr/bin/env python3
"""Long-stay test: leaves her asleep, then sitting/lying on the floor, for several minutes each, and checks
that she keeps responding the whole time and afterwards (tray, hotkey interface, poke, drag, stop).

    python3 tools/staytest.py [--minutes 4] [--model PATH]

Written for the 2026-12-19 freeze: the host caught SIGUSR1 for the hotkey, which WebKit's JavaScript engine
uses to pause threads for garbage collection, so the first collection (~80 s in) froze the app. Each probe
checks both halves: the host (a tray D-Bus call must answer within 3 s) and the page (a stats line at least
every 3 s). The pointer moves once per phase (poke and drag)."""
import argparse, json, os, subprocess, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import copies  # noqa: E402
sys.path.insert(0, os.path.join(ROOT, 'spike', 'tools'))
OUT = os.path.join(ROOT, 'spike', 'results', 'staytest')
LOG = os.path.join(OUT, 'alice.jsonl')
SETTINGS = os.path.join(OUT, 'settings.toml')
IGPU = ['--setenv=__EGL_VENDOR_LIBRARY_FILENAMES=/usr/share/glvnd/egl_vendor.d/50_mesa.json',
        '--setenv=__GLX_VENDOR_LIBRARY_NAME=mesa', '--setenv=VK_DRIVER_FILES=/usr/share/vulkan/icd.d/intel_icd.json']
DO_IDS = {'stroll': 20, 'sit': 22, 'sleep': 23}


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


class Stay:
    def __init__(self, a):
        self.a = a
        self.unit = f'alice-st-{os.getpid()}'
        self.res = {}

    def start(self):
        os.makedirs(OUT, exist_ok=True)
        if os.path.exists(LOG):
            os.remove(LOG)
        with open(os.path.join(ROOT, 'app', 'defaults', 'settings.toml')) as f:
            txt = f.read().replace('wander = true', 'wander = false').replace('intro = true', 'intro = false').replace('hotkey = "SUPER + ALT + A"', 'hotkey = ""')
        txt = txt.replace('night_start = 23', 'night_start = 0').replace('night_end = 7', 'night_end = 0')
        if self.a.model:
            txt = txt.replace('model = "models/samples/VRM1_Constraint_Twist_Sample.vrm"', f'model = "{self.a.model}"')
        with open(SETTINGS, 'w') as f:
            f.write(txt)
        run(['systemd-run', '--user', '--collect', '--quiet', f'--unit={self.unit}', *IGPU,
             f'--setenv=ALICE_LOG={LOG}', f'--setenv=ALICE_SETTINGS={SETTINGS}', f'--setenv=ALICE_UNIT={self.unit}',
             'python3', os.path.join(ROOT, 'app', 'run.py')])
        st = wait_for(lambda: events(typ='start'), 10)
        self.pid = st[0]['pid'] if st else None
        if not wait_for(lambda: events('clips'), 25):
            raise RuntimeError('clips never loaded')
        time.sleep(1.5)

    def do(self, what):
        return run(['gdbus', 'call', '--session', '--dest', f'org.kde.StatusNotifierItem-{self.pid}-1',
                    '--object-path', '/MenuBar', '--method', 'com.canonical.dbusmenu.Event', str(DO_IDS[what]),
                    'clicked', '<"">', '0'], timeout=3).returncode == 0

    def toggle(self):
        return run(['gdbus', 'call', '--session', '--dest', 'dev.alice.' + self.unit.replace('-', '_'),
                    '--object-path', '/dev/alice/Control', '--method', 'dev.alice.Control.Toggle'], timeout=3).returncode == 0

    def host_ok(self):
        return run(['gdbus', 'call', '--session', '--dest', f'org.kde.StatusNotifierItem-{self.pid}-1',
                    '--object-path', '/MenuBar', '--method', 'com.canonical.dbusmenu.GetLayout', '0', '1', '[]'],
                   timeout=3).returncode == 0

    def state(self):
        s = events(typ='stats')
        return s[-1] if s else {}

    def stay(self, name, minutes, keep=None):
        """Probe every 5 s for `minutes`: host answers, page keeps sending stats. keep: tray action that puts
        her back in the pose if she leaves it on her own (a sit ends after a minute or so)."""
        end = time.time() + minutes * 60
        host_fail = page_gaps = 0
        last_stats, last_seen = len(events(typ='stats')), time.time()
        while time.time() < end:
            time.sleep(5)
            if not self.host_ok():
                host_fail += 1
            elif keep and self.state().get('pose') == 'stand' and self.state().get('state') == 'ground':
                self.do(keep)
            n = len(events(typ='stats'))
            if n > last_stats:
                last_stats, last_seen = n, time.time()
            elif time.time() - last_seen > 3:
                page_gaps += 1
        self.res[f'{name}: host answered all probes ({minutes} min)'] = host_fail == 0
        self.res[f'{name}: page kept running'] = page_gaps == 0
        if host_fail or page_gaps:
            self.res[f'   {name} failures'] = f'host {host_fail}, page {page_gaps}'
        st = self.state()
        self.res[f'   {name} state at the end'] = f"{st.get('pose')}, asleep {st.get('asleep')}, {st.get('fps')} fps"

    def poke_and_drag(self, name):
        from vpointer import VirtualPointer
        vp = VirtualPointer()
        r = events(typ='rect')[-1]
        cx, cy = r['x'] + r['width'] / 2, r['y'] + r['height'] * 0.45
        t0 = now_t()
        vp.move(cx, cy); time.sleep(0.1)
        vp.button('left', True); time.sleep(0.08); vp.button('left', False)
        self.res[f'{name}: poke reaches her'] = bool(wait_for(lambda: events('mousedown', since=t0), 3))
        time.sleep(2.5)
        r = events(typ='rect')[-1]
        cx, cy = r['x'] + r['width'] / 2, r['y'] + r['height'] * 0.45
        t1 = now_t()
        vp.drag(cx, cy, cx + 120, cy - 150, ms=400)
        vp.move(40, 700)
        self.res[f'{name}: drag picks her up'] = bool(wait_for(lambda: events('dragstart', since=t1), 3))
        wait_for(lambda: self.state().get('state') == 'ground', 6)
        time.sleep(1.5)
        return t0

    def run(self):
        try:
            self.start()
            t0 = now_t()
            self.do('sleep')
            self.res['asleep'] = bool(wait_for(lambda: self.state().get('asleep'), 12))
            self.stay('asleep', self.a.minutes)
            t = self.poke_and_drag('after sleeping')
            self.res['   woke up'] = bool([e for e in events('brain', since=t) if e.get('abort') == 'woken'])
            self.do('sit')
            wait_for(lambda: self.state().get('pose', '').startswith('sit'), 12)
            self.stay('sitting on the floor', self.a.minutes, keep='sit')
            self.poke_and_drag('after sitting')
            t2 = now_t()
            self.res['tray action works'] = self.do('stroll') and bool(
                wait_for(lambda: [e for e in events('brain', since=t2) if e.get('start') == 'stroll'], 5))
            t3 = now_t()
            ok = self.toggle() and bool(wait_for(lambda: events('hotkey-pressed', since=t3), 3))
            ok = ok and self.toggle() and bool(wait_for(lambda: len(events('hotkey-pressed', since=t3)) >= 2, 3))
            self.res['hide/show interface works'] = ok
            errs = events(typ='error')
            self.res['no errors'] = not errs
            if errs:
                self.res['   first error'] = str(errs[0].get('msg'))[:200]
            _ = t0
        finally:
            t = time.time()
            run(['systemctl', '--user', 'stop', self.unit], timeout=20)
            self.res['stops within 5 s'] = time.time() - t < 5
        bad = 0
        for k, v in self.res.items():
            if isinstance(v, bool):
                print(f"  {'PASS' if v else 'FAIL'}  {k}")
                bad += not v
            else:
                print(f'           {k.strip()}: {v}')
        return bad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--minutes', type=float, default=4)
    ap.add_argument('--model')
    a = ap.parse_args()
    print('== Alice long-stay test')
    sys.exit(1 if Stay(a).run() else 0)


if __name__ == '__main__':
    main()
