#!/usr/bin/env python3
"""CPU / GPU cost of Alice in a few states, measured the Phase 1 way (docs/performance.md).

    python3 tools/perftest.py [--seconds 40] [--wander-seconds 180] [--model PATH]
                              [--only rest,panel,sleep,sit,wander,cursor,drag] [--liveliness 0..2] [--power auto|full|saver]

States: rest (standing still, wander off), panel (the same with the settings panel open), sit (sitting on the floor, resting), sleep (asleep),
wander (the body brain on, default settings: an average over a few minutes), cursor (a virtual pointer
circles 120-200 px from her, as if you were working next to her), drag (the virtual pointer holds her and
moves her slowly round in circles). --power saver = what she does on battery ([life] power_mode).
Per state: app CPU (% of one core, the test unit's cgroup = GTK host + WebKit processes), Hyprland CPU,
iGPU busy (1 - RC6 residency), RTX runtime-PM state, frames per second (her own stats).
Also measures the desktop without her first (Hyprland + iGPU baseline). Only the cursor and drag states move
the pointer (a virtual one: needs the zwlr_virtual_pointer protocol, which Hyprland has)."""
import argparse, json, math, os, subprocess, sys, threading, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import copies  # noqa: E402
OUT = os.path.join(ROOT, 'spike', 'results', 'perftest')
LOG = os.path.join(OUT, 'alice.jsonl')
SETTINGS = os.path.join(OUT, 'settings.toml')
RC6 = '/sys/class/drm/card1/gt/gt0/rc6_residency_ms'
DGPU_PM = '/sys/bus/pci/devices/0000:01:00.0/power/runtime_status'
TICK = os.sysconf('SC_CLK_TCK')
IGPU = ['--setenv=__EGL_VENDOR_LIBRARY_FILENAMES=/usr/share/glvnd/egl_vendor.d/50_mesa.json',
        '--setenv=__GLX_VENDOR_LIBRARY_NAME=mesa', '--setenv=VK_DRIVER_FILES=/usr/share/vulkan/icd.d/intel_icd.json']
DO_IDS = {'sit': 22, 'sleep': 23, 'panel': 16}
sys.path.insert(0, os.path.join(ROOT, 'spike', 'tools'))


def run(cmd):
    return subprocess.run(copies.ready(cmd), capture_output=True, text=True)


def read(p, default=''):
    try:
        with open(p) as f:
            return f.read().strip()
    except OSError:
        return default


def hypr_ticks():
    pid = run(['pgrep', '-x', 'Hyprland']).stdout.split()
    if not pid:
        return 0
    f = read(f'/proc/{pid[0]}/stat')
    f = f[f.rfind(')') + 2:].split()
    return int(f[11]) + int(f[12])


def cg_usec(unit):
    cg = run(['systemctl', '--user', 'show', '-P', 'ControlGroup', unit]).stdout.strip()
    for line in read('/sys/fs/cgroup' + cg + '/cpu.stat').splitlines() if cg else []:
        if line.startswith('usage_usec'):
            return int(line.split()[1])
    return 0


def measure(unit, secs):
    t0, c0, h0, r0 = time.time(), cg_usec(unit) if unit else 0, hypr_ticks(), int(read(RC6, '0'))
    dg = set()
    end = t0 + secs
    while time.time() < end:
        dg.add(read(DGPU_PM, '?'))
        time.sleep(1)
    dt = time.time() - t0
    c1, h1, r1 = cg_usec(unit) if unit else 0, hypr_ticks(), int(read(RC6, '0'))
    return {'app_cpu': round((c1 - c0) / 1e6 / dt * 100, 1) if unit else None,
            'hypr_cpu': round((h1 - h0) / TICK / dt * 100, 1),
            'igpu_busy': round(100 * (1 - (r1 - r0) / 1000 / dt), 1),
            'dgpu': '/'.join(sorted(dg))}


def events(kind=None, typ=None, since=0.0):
    out = []
    for line in open(LOG) if os.path.exists(LOG) else []:
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if e.get('t', 0) >= since and (not typ or e.get('type') == typ) and (not kind or e.get('kind') == kind):
            out.append(e)
    return out


def start(unit, wander, model, liveliness=None, power=None):
    with open(os.path.join(ROOT, 'app', 'defaults', 'settings.toml')) as f:
        txt = f.read()
    if not wander:
        txt = txt.replace('wander = true', 'wander = false').replace('hotkey = "SUPER + ALT + A"', 'hotkey = ""')
    else:                                   # daytime, whatever the clock says (at night she sleeps)
        txt = txt.replace('night_start = 23', 'night_start = 0').replace('night_end = 7', 'night_end = 0')
    txt = txt.replace('hotkey = "SUPER + ALT + A"', 'hotkey = ""')       # never touch the user's hotkey
    if liveliness is not None:
        txt = txt.replace('liveliness = 1.0', f'liveliness = {liveliness}')
    if model:
        txt = txt.replace('model = "models/samples/VRM1_Constraint_Twist_Sample.vrm"', f'model = "{model}"')
    if power:
        txt = txt.replace('power_mode = "auto"', f'power_mode = "{power}"')
    with open(SETTINGS, 'w') as f:
        f.write(txt)
    if os.path.exists(LOG):
        os.remove(LOG)
    run(['systemd-run', '--user', '--collect', '--quiet', f'--unit={unit}', *IGPU, f'--setenv=ALICE_LOG={LOG}',
         f'--setenv=ALICE_SETTINGS={SETTINGS}', 'python3', os.path.join(ROOT, 'app', 'run.py')])
    for _ in range(100):
        if events('clips'):
            break
        time.sleep(0.2)
    st = events(typ='start')
    return st[0]['pid'] if st else None


def do(pid, what):
    run(['gdbus', 'call', '--session', '--dest', f'org.kde.StatusNotifierItem-{pid}-1', '--object-path', '/MenuBar',
         '--method', 'com.canonical.dbusmenu.Event', str(DO_IDS[what]), 'clicked', '<"">', '0'])


def her_box():
    s = events(typ='stats')
    return s[-1].get('box') if s else None


class Pointer(threading.Thread):
    """Moves a virtual pointer for the measured seconds: round her (cursor) or holding her (drag)."""
    def __init__(self, mode, secs):
        super().__init__(daemon=True)
        from vpointer import VirtualPointer
        self.vp, self.mode, self.secs = VirtualPointer(), mode, secs
        b = her_box() or [600, 500, 100, 200]
        self.cx, self.cy = b[0] + b[2] / 2, b[1] + b[3] * 0.3
        if mode == 'drag':
            self.vp.move(self.cx, self.cy); time.sleep(0.3); self.vp.button('left', True); time.sleep(0.2)

    def run(self):
        t0 = time.time()
        while time.time() - t0 < self.secs:
            t = time.time() - t0
            if self.mode == 'cursor':        # wandering round her, 120-200 px away, ~1 turn in 4 s
                r = 160 + 40 * math.sin(t * 0.9)
                x, y = self.cx + r * math.cos(t * 1.6), self.cy + r * 0.6 * math.sin(t * 1.6)
            else:                            # holding her, a 150 x 80 px loop every 5 s
                x, y = self.cx + 150 * math.sin(t * 1.25), self.cy - 40 + 80 * math.sin(t * 2.5) / 2
            self.vp.move(max(5, min(1275, x)), max(40, min(700, y)))
            time.sleep(1 / 120)
        if self.mode == 'drag':
            self.vp.button('left', False)
        self.vp.move(1270, 715)


def fps_over(since):
    st = events(typ='stats', since=since)
    t = events()
    span = (t[-1]['t'] - since) if t else 1
    return round(sum(s.get('fps', 0) for s in st) / max(1, span), 2)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--seconds', type=int, default=40)
    ap.add_argument('--wander-seconds', type=int, default=180)
    ap.add_argument('--model')
    ap.add_argument('--only')
    ap.add_argument('--liveliness', type=float, help='[life] liveliness for the run (default: as in the defaults, 1.0)')
    ap.add_argument('--power', choices=('auto', 'full', 'saver'), help='[life] power_mode (saver = her battery behaviour)')
    a = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)
    only = set(a.only.split(',')) if a.only else {'rest', 'panel', 'sit', 'sleep', 'wander'}
    res = {'power profile': run(['powerprofilesctl', 'get']).stdout.strip() or '?', 'power_mode': a.power or 'auto'}
    res['desktop without her'] = measure(None, 20)
    unit = f'alice-perf-{os.getpid()}'
    try:
        for state in ('rest', 'panel', 'sit', 'sleep', 'wander', 'cursor', 'drag'):
            if state not in only:
                continue
            pid = start(unit, state == 'wander', a.model, a.liveliness, a.power)
            if state in DO_IDS:
                time.sleep(2); do(pid, state)
            # get past rest_after, the slow-down and the sit-down (a sit lasts 25-70 s: measure inside it)
            time.sleep(12 if state == 'sit' else 25)
            t0 = events()[-1]['t']
            secs = a.wander_seconds if state == 'wander' else min(12, a.seconds) if state == 'sit' else a.seconds
            mover = Pointer(state, secs) if state in ('cursor', 'drag') else None
            if mover:
                mover.start()
            m = measure(unit, secs)
            if mover:
                mover.join()
            m['fps'] = fps_over(t0)
            if state == 'wander':
                m['activities'] = [e.get('start') for e in events('brain', since=t0) if e.get('start')]
            if state == 'panel':                # (a measurement of a closed panel would look like a very good one)
                m['open'] = [e.get('open') for e in events('panel')] == [True]
            s = events(typ='stats')
            m['last'] = {k: s[-1].get(k) for k in ('mode', 'state', 'loop', 'pose', 'asleep')} if s else {}
            if state == 'drag':
                m['held_share'] = round(sum(1 for e in s if e.get('t', 0) >= t0 and e.get('state') == 'held') /
                                        max(1, sum(1 for e in s if e.get('t', 0) >= t0)), 2)
            res[state] = m
            run(['systemctl', '--user', 'stop', unit])
            time.sleep(2)
    finally:
        run(['systemctl', '--user', 'stop', unit])
    print(json.dumps(res, indent=1))


if __name__ == '__main__':
    sys.exit(main())
