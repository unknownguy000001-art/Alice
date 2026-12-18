#!/usr/bin/env python3
"""Phase 0 bench: run an overlay candidate and measure it on the real desktop.

usage: bench.py NAME [--gpu igpu|dgpu] [--seconds N] [--clicktest] [--baseline] -- CMD...
Env vars for the candidate (SPIKE_*) are passed through.

Measures over the steady-state window:
  app CPU %      (sum of the launched process tree, % of one core)
  Hyprland CPU % (the compositor's extra cost of compositing the overlay)
  iGPU busy %    (1 - RC6 residency delta / wall time, i915 sysfs)
  dGPU state     (PCI runtime PM: suspended/active) and nvidia-smi util if awake
  frame stats    (from the candidate's JSON log, if it writes one)
--clicktest moves the cursor off/on the body and reports which mouse events reached the overlay.
"""
import argparse, json, os, subprocess, time

TICK = os.sysconf('SC_CLK_TCK')
RC6 = '/sys/class/drm/card1/gt/gt0/rc6_residency_ms'
DGPU_PM = '/sys/bus/pci/devices/0000:01:00.0/power/runtime_status'
DGPU_ENV = {
    '__NV_PRIME_RENDER_OFFLOAD': '1',
    '__VK_LAYER_NV_optimus': 'NVIDIA_only',
    '__GLX_VENDOR_LIBRARY_NAME': 'nvidia',
    '__EGL_VENDOR_LIBRARY_FILENAMES': '/usr/share/glvnd/egl_vendor.d/10_nvidia.json',
}


# Hide NVIDIA from EGL/GLX/Vulkan loaders so the app never opens the dGPU (lets it stay suspended).
IGPU_ONLY_ENV = {
    '__EGL_VENDOR_LIBRARY_FILENAMES': '/usr/share/glvnd/egl_vendor.d/50_mesa.json',
    '__GLX_VENDOR_LIBRARY_NAME': 'mesa',
    'VK_DRIVER_FILES': '/usr/share/vulkan/icd.d/intel_icd.json',
}


def read(p, default=''):
    try:
        with open(p) as f:
            return f.read().strip()
    except OSError:
        return default


def proc_ticks(pid):
    s = read(f'/proc/{pid}/stat')
    if not s:
        return 0
    f = s[s.rfind(')') + 2:].split()
    return int(f[11]) + int(f[12])


def pid_of(name):
    r = subprocess.run(['pgrep', '-x', name], capture_output=True, text=True)
    return int(r.stdout.split()[0]) if r.stdout.split() else None


def cg_usec(cg):
    for line in read(cg).splitlines() if cg else []:
        if line.startswith('usage_usec'):
            return int(line.split()[1])
    return 0


def sample(cg, hypr):
    # (time, app CPU ticks, Hyprland CPU ticks, RC6 ms)
    return (time.monotonic(), cg_usec(cg) * TICK / 1e6, proc_ticks(hypr) if hypr else 0,
            int(read(RC6, '0') or 0))


def hypr_cursor(x, y):
    subprocess.run(['hyprctl', 'dispatch', f'hl.dsp.cursor.move({{ x = {x}, y = {y} }})'],
                   capture_output=True)


def load_log(path):
    out = []
    try:
        for line in open(path):
            try:
                out.append(json.loads(line))
            except ValueError:
                pass
    except OSError:
        pass
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('name')
    ap.add_argument('--gpu', default='igpu')
    ap.add_argument('--seconds', type=float, default=12)
    ap.add_argument('--warmup', type=float, default=4)
    ap.add_argument('--clicktest', action='store_true')
    ap.add_argument('--baseline', action='store_true', help='measure the idle desktop, no app')
    ap.add_argument('cmd', nargs='*')
    a = ap.parse_args()

    here = os.path.dirname(os.path.abspath(__file__))
    os.makedirs(os.path.join(here, 'results'), exist_ok=True)
    logp = os.path.join(here, 'results', f'{a.name}.jsonl')
    if os.path.exists(logp):
        os.remove(logp)
    env = dict(os.environ, SPIKE_LOG=logp)
    if a.gpu == 'dgpu':
        env.update(DGPU_ENV)
    elif a.gpu == 'igpu-only':
        env.update(IGPU_ONLY_ENV)
    hypr = pid_of('Hyprland')

    # Launch through systemd --user, not as our child: Hyprland's window swallowing would otherwise
    # hide the terminal we run from, and the unit's cgroup gives exact CPU time for the whole app.
    unit = None
    if not a.baseline:
        unit = f'alice-spike-{os.getpid()}'
        sets = [f'--setenv={k}={v}' for k, v in env.items()
                if k.startswith(('SPIKE_', 'GIO_', 'GSK_', 'WEBKIT_', '__NV', '__VK', '__GLX', '__EGL', 'VK_', 'WAYLAND', 'XDG_', 'HYPRLAND',
                                 'DISPLAY', 'DBUS', 'PATH', 'HOME', 'LANG', 'LIBVA', 'MESA', 'GSK', 'GDK'))]
        cmd = [c if os.path.isabs(c) or c.startswith('-') or '/' not in c else os.path.abspath(c) for c in a.cmd]
        subprocess.run(['systemd-run', '--user', '--collect', '--quiet', f'--unit={unit}',
                        f'--working-directory={here}', '-p', f'StandardError=file:{logp[:-6]}.stderr',
                        *sets, *cmd], check=True)
    time.sleep(a.warmup)
    cg = None
    if unit:
        cgp = subprocess.run(['systemctl', '--user', 'show', '-P', 'ControlGroup', unit],
                             capture_output=True, text=True).stdout.strip()
        cg = '/sys/fs/cgroup' + cgp + '/cpu.stat' if cgp else None
    proc = unit
    dgpu_before = read(DGPU_PM)
    s0 = sample(cg, hypr)
    nv = []
    t_end = time.monotonic() + a.seconds
    while time.monotonic() < t_end:
        time.sleep(1)
        if a.gpu == 'dgpu':
            r = subprocess.run(['nvidia-smi', '--query-gpu=utilization.gpu,power.draw,memory.used',
                                '--format=csv,noheader,nounits'], capture_output=True, text=True)
            nv.append(r.stdout.strip())
    s1 = sample(cg, hypr)
    dgpu_during = read(DGPU_PM)

    click = None
    if a.clicktest and proc:
        rects = [e for e in load_log(logp) if e.get('type') == 'rect']
        r = rects[-1] if rects else None
        if r:
            cx, cy = r['x'] + r['width'] / 2, r['y'] + r['height'] / 2
            phases = [('off', 640, 300), ('on', cx, cy), ('off2', 900, 300)]
            click = {}
            for ph, x, y in phases:
                hypr_cursor(int(x), int(y))
                time.sleep(0.4)
                mark = time.time()
                for k in range(6):                      # wiggle so motion events fire
                    hypr_cursor(int(x) + (k % 2) * 6, int(y) + (k % 3) * 4)
                    time.sleep(0.12)
                time.sleep(0.3)
                act = json.loads(subprocess.run(['hyprctl', '-j', 'activewindow'],
                                                capture_output=True, text=True).stdout or '{}')
                click[ph] = {'at': [int(x), int(y)], 'activewindow': act.get('class')}
                if ph == 'on':
                    shot = os.path.join(os.environ.get('SPIKE_SHOTS', here + '/results'), f'{a.name}.png')
                    subprocess.run(['grim', shot])
                    click['screenshot'] = shot
                click[ph]['t_mark'] = mark
            time.sleep(0.3)

    if unit:
        subprocess.run(['systemctl', '--user', 'stop', unit], capture_output=True)

    dt = s1[0] - s0[0]
    res = {
        'name': a.name, 'gpu': a.gpu, 'seconds': round(dt, 1),
        'app_cpu_pct': round(100 * (s1[1] - s0[1]) / TICK / dt, 1),
        'hyprland_cpu_pct': round(100 * (s1[2] - s0[2]) / TICK / dt, 1),
        'igpu_busy_pct': round(100 * (1 - (s1[3] - s0[3]) / (dt * 1000)), 1),
        'dgpu_pm_before': dgpu_before, 'dgpu_pm_during': dgpu_during,
    }
    if nv:
        res['nvidia_smi_util_power_mem'] = nv[len(nv) // 2]
    ev = load_log(logp)
    stats = [e for e in ev if e.get('type') == 'stats'][2:]   # drop warm-up seconds
    if stats:
        res['fps_avg'] = round(sum(s['fps'] for s in stats) / len(stats), 1)
        res['frame_p50_ms'] = sorted(s['p50'] for s in stats)[len(stats) // 2]
        res['frame_p99_worst_ms'] = max(s['p99'] for s in stats)
        res['late_frames_total'] = sum(s['late'] for s in stats)
    gl = [e for e in ev if e.get('kind') == 'webgl' or e.get('type') == 'gl']
    if gl:
        res['renderer'] = gl[0].get('renderer')
    if click is not None:
        for ph in ('off', 'on', 'off2'):
            click[ph].pop('t_mark')
        mm = [e for e in ev if e.get('type') == 'evt' and e.get('kind') in ('mousemove', 'mouseenter', 'mouseleave')]
        res['overlay_mouse_events'] = {
            'total': len(mm),
            'on_body': sum(1 for e in mm if e.get('inBody')),
            'off_body': sum(1 for e in mm if e.get('kind') == 'mousemove' and not e.get('inBody')),
        }
        res['click'] = click
    print(json.dumps(res, indent=1))
    with open(os.path.join(here, 'results', 'summary.jsonl'), 'a') as f:
        f.write(json.dumps(res) + '\n')


if __name__ == '__main__':
    main()
