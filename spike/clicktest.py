#!/usr/bin/env python3
"""Automated click-through test with real (virtual-pointer) input.

    clicktest.py CANDIDATE [--keep]       (CANDIDATE 'alice' = the Phase 1 app)

Opens the click probe (an ordinary window), puts the overlay candidate on top, then:
  1. clicks the probe through the overlay      -> PASS if the probe got the press
  2. scrolls the probe through the overlay     -> PASS if the probe got the scroll
  3. clicks her body                           -> PASS if the overlay got it (and the probe didn't)
  4. drags + throws her body                   -> PASS if the overlay logged a drag
The cursor visibly moves during the test.
"""
import json, os, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, 'tools'))
from vpointer import VirtualPointer  # noqa: E402

RES = os.path.join(HERE, 'results')
PROBE = dict(x=700, y=120, w=480, h=360)
IGPU_ONLY = ['--setenv=__EGL_VENDOR_LIBRARY_FILENAMES=/usr/share/glvnd/egl_vendor.d/50_mesa.json',
             '--setenv=__GLX_VENDOR_LIBRARY_NAME=mesa', '--setenv=VK_DRIVER_FILES=/usr/share/vulkan/icd.d/intel_icd.json']
OVERLAY_RULE = ('hl.window_rule({ name = "alice-spike-overlay", match = { class = "^(alice-spike|alice\\\\.spike\\\\.gtk)$" }, '
                'float = true, pin = PIN, no_initial_focus = true, move = { 0, 0 }, size = { "monitor_w", "monitor_h" }, '
                'border_size = 0, rounding = 0, no_shadow = true, no_blur = true, no_dim = true, no_anim = true, '
                'no_wobble = true, no_glow = true, decorate = false, opacity = "1.0 override 1.0 override" })')
PROBE_RULE = ('hl.window_rule({ name = "alice-spike-probe", match = { class = "^(alice\\\\.spike\\\\.probe)$" }, '
              f'float = true, move = {{ {PROBE["x"]}, {PROBE["y"]} }}, size = {{ {PROBE["w"]}, {PROBE["h"]} }} }})')


LAYER_PRELOAD = ['--setenv=LD_PRELOAD=/usr/lib/liblayer-shell-preload.so', '--setenv=LAYER_LAYER=overlay',
                 '--setenv=LAYER_ANCHOR=lrtb', '--setenv=LAYER_KEYBOARD=none', '--setenv=LAYER_NAMESPACE=alice-spike',
                 '--setenv=LAYER_EXCLUSIVE=0']


GODOT = ['godot', '--path', os.path.join(HERE, 'godot'), '--display-driver', 'wayland',
         '--rendering-method', 'mobile', '--rendering-driver', 'vulkan']


def candidates(log):
    """name -> (systemd-run args, command, fixed body rect or None = read from log)."""
    el = os.path.join(HERE, 'electron')
    env = [f'--setenv=SPIKE_LOG={log}', '--setenv=SPIKE_STILL=1', '--setenv=SPIKE_FPS=72', '--setenv=SPIKE_PAGE=vrm']
    # Phase 1 app: test settings (no wandering, mouse logging on) written next to the log.
    alice_settings = os.path.join(RES, 'clicktest-alice-settings.toml')
    with open(os.path.join(os.path.dirname(HERE), 'app', 'defaults', 'settings.toml')) as f:
        txt = f.read().replace('wander = true', 'wander = false').replace('hotkey = "SUPER + ALT + A"', 'hotkey = ""').replace('log_mouse = false', 'log_mouse = true').replace('intro = true', 'intro = false')
    with open(alice_settings, 'w') as f:
        f.write(txt)
    return {
        'alice': ([f'--setenv=ALICE_LOG={log}', f'--setenv=ALICE_SETTINGS={alice_settings}'],
                  ['python3', os.path.join(os.path.dirname(HERE), 'app', 'run.py')], None),
        'gtk-control': ([f'-pStandardOutput=file:{log}'],
                        ['python3', os.path.join(HERE, 'gtk', 'input_region_test.py'), 'alice.spike.gtk', '60'],
                        dict(x=100, y=519, width=200, height=200)),
        'electron-wayland': (env + ['--setenv=SPIKE_CLICK=shape'], ['electron', el], None),
        'electron-nofocus': (env + ['--setenv=SPIKE_CLICK=nofocus'], ['electron', el], None),
        # liblayer-shell-preload turns Electron's xdg window into an overlay-layer surface.
        'electron-layer': (env + ['--setenv=SPIKE_CLICK=shape'] + LAYER_PRELOAD, ['electron', el], None),
        'electron-x11': (env + ['--setenv=SPIKE_CLICK=shape', '--setenv=SPIKE_HEIGHT=450'],
                         ['electron', el, '--ozone-platform=x11'], None),
        'layershell-gtk': ([f'-pStandardOutput=file:{log}'],
                           ['python3', os.path.join(HERE, 'gtk', 'layershell_control.py'), '60'],
                           dict(x=100, y=519, width=200, height=200)),
        'webkit': (env, ['python3', os.path.join(HERE, 'webkit', 'host.py')], None),
        'godot': (env + ['--setenv=SPIKE_CLICK=nofocus'], GODOT, None),
        'godot-layer': (env + ['--setenv=SPIKE_CLICK=region'] + LAYER_PRELOAD, GODOT, None),
    }


def read(path):
    out = []
    try:
        for line in open(path):
            try: out.append(json.loads(line))
            except ValueError: pass
    except OSError:
        pass
    return out


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def main():
    name = sys.argv[1] if len(sys.argv) > 1 else ''
    keep = '--keep' in sys.argv
    os.makedirs(RES, exist_ok=True)
    log, plog = os.path.join(RES, f'click-{name}.jsonl'), os.path.join(RES, 'click-probe.jsonl')
    cands = candidates(log)
    if name not in cands:
        print(__doc__, '\ncandidates:', ', '.join(cands)); sys.exit(2)
    for p in (log, plog):
        if os.path.exists(p): os.remove(p)
    rule = OVERLAY_RULE.replace('pin = PIN', 'pin = ' + os.environ.get('RULE_PIN', 'true'))
    rule = rule.replace(' })', os.environ.get('RULE_EXTRA', '') + ' })') if os.environ.get('RULE_EXTRA') else rule
    run(['hyprctl', 'eval', rule]); run(['hyprctl', 'eval', PROBE_RULE])

    pid = os.getpid()
    probe_unit, cand_unit = f'alice-probe-{pid}', f'alice-cand-{pid}'
    run(['systemd-run', '--user', '--collect', '--quiet', f'--unit={probe_unit}', f'-pStandardOutput=file:{plog}',
         'python3', os.path.join(HERE, 'tools', 'probe.py'), '90'])
    time.sleep(1.5)
    extra, cmd, fixed_rect = cands[name]
    r = run(['systemd-run', '--user', '--collect', '--quiet', f'--unit={cand_unit}', f'--working-directory={HERE}',
             f'-pStandardError=file:{log[:-6]}.stderr', *IGPU_ONLY, *extra, *cmd])
    if r.returncode:
        print(r.stderr); sys.exit(1)
    if name == 'alice':                # until her clips are loaded (her page is busy before that) and she stands, nothing else playing
        end, ready = time.time() + 40, False
        while time.time() < end and not ready:
            time.sleep(0.2)
            at = next((e['t'] for e in read(log) if e.get('kind') == 'clips'), None)
            st = [e for e in read(log) if e.get('type') == 'stats' and at is not None and e['t'] > at]
            ready = bool(st) and st[-1].get('state') == 'ground' and not st[-1].get('shot')
    else:
        time.sleep(6)

    rect = fixed_rect
    if rect is None:
        rects = [e for e in read(log) if e.get('type') == 'rect']
        rect = rects[-1] if rects else None
    results = {}
    try:
        if rect is None:
            raise RuntimeError('candidate never reported a body rect (did it start?)')
        # X11 coordinates are physical pixels; convert the body rect to logical for the pointer.
        scale = 1.5 if name == 'electron-x11' else 1.0
        bx = (rect['x'] + rect['width'] / 2) / scale
        by = (rect['y'] + rect['height'] * 0.55) / scale
        px, py = PROBE['x'] + PROBE['w'] / 2, PROBE['y'] + PROBE['h'] / 2
        vp = VirtualPointer()

        def probe_events(kind): return [e for e in read(plog) if e.get('kind') == kind]
        def cand_events(kind): return [e for e in read(log) if e.get('kind') == kind]

        # Wiggle first so the compositor has settled pointer focus.
        for dx in (0, 4, -4, 0):
            vp.move(px + dx, py); time.sleep(0.05)
        n0 = len(probe_events('press'))
        vp.click(px, py); time.sleep(0.4)
        results['1 click passes through to the window below'] = len(probe_events('press')) > n0

        n0 = len(probe_events('scroll'))
        vp.move(px, py); vp.scroll(2); time.sleep(0.4)
        results['2 scroll passes through'] = len(probe_events('scroll')) > n0

        if fixed_rect is None:         # (where she is now: she sways)
            rect = [e for e in read(log) if e.get('type') == 'rect'][-1]
            bx, by = (rect['x'] + rect['width'] / 2) / scale, (rect['y'] + rect['height'] * 0.55) / scale
        for dy in (0, 3, -3, 0):
            vp.move(bx, by + dy); time.sleep(0.05)
        n0, p0 = len([e for e in cand_events('mousedown') if e.get('inBody')]), len(probe_events('press'))
        vp.click(bx, by); time.sleep(0.4)
        results['3 click on her body reaches her'] = (
            len([e for e in cand_events('mousedown') if e.get('inBody')]) > n0 and len(probe_events('press')) == p0)

        if name not in ('gtk-control', 'layershell-gtk'):
            n0 = len(cand_events('dragend'))
            vp.drag(bx, by, bx + 220, by - 160, ms=180); time.sleep(0.6)
            results['4 drag + throw'] = len(cand_events('dragend')) > n0

        moves = [e for e in read(log) if e.get('kind') == 'mousemove']
        results['(info) overlay motion events on/off body'] = (
            f"{sum(1 for e in moves if e.get('inBody'))} / {sum(1 for e in moves if not e.get('inBody'))}")
    except Exception as e:  # noqa: BLE001
        results['error'] = str(e)
    finally:
        if not keep:
            run(['systemctl', '--user', 'stop', cand_unit, probe_unit])

    print(f'== click-through test: {name}')
    for k, v in results.items():
        print(f"  {'PASS' if v is True else 'FAIL' if v is False else '    '}  {k}{'' if isinstance(v, bool) else ': ' + str(v)}")
    with open(os.path.join(RES, 'clicktest-summary.jsonl'), 'a') as f:
        f.write(json.dumps({'name': name, **{k: v for k, v in results.items()}}) + '\n')


if __name__ == '__main__':
    main()
