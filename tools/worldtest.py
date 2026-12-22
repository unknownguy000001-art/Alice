#!/usr/bin/env python3
"""Automated Phase 1 world test on the real desktop, with real (virtual-pointer) input.

    python3 tools/worldtest.py [--keep]

Opens a test window (the click probe) as a floating window low on the screen so its top edge is a
platform, starts Alice (no wandering), then checks:
  1. the window top shows up as a platform
  2. carried over the window and let go gently, she lands on it
  3. the window moves -> she rides it
  4. the window closes -> she falls and lands on the screen bottom
  5. a hard throw upward stops at the bar (never above it) and lands with at most one small hop
  6. a hard sideways throw: at most one small hop on landing, wall bounces are weak
The cursor moves during the test. Hyprland rules used are runtime-only (`hyprctl reload` drops them).
"""
import json, os, subprocess, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import copies  # noqa: E402
sys.path.insert(0, os.path.join(ROOT, 'spike', 'tools'))
from vpointer import VirtualPointer  # noqa: E402

RES = os.path.join(ROOT, 'spike', 'results')
LOG = os.path.join(RES, 'worldtest-alice.jsonl')
PLOG = os.path.join(RES, 'worldtest-probe.jsonl')
SETTINGS = os.path.join(RES, 'worldtest-settings.toml')
WIN = dict(x=380, y=430, w=440, h=200)
APP_ID = 'alice.test.worldprobe'          # its own class, so clicktest's probe rule never moves it
RULE = ('hl.window_rule({ name = "alice-test-probe", match = { class = "^(alice\\\\.test\\\\.worldprobe)$" }, '
        f'float = true, move = {{ {WIN["x"]}, {WIN["y"]} }}, size = {{ {WIN["w"]}, {WIN["h"]} }}, no_initial_focus = true }})')
IGPU = ['--setenv=__EGL_VENDOR_LIBRARY_FILENAMES=/usr/share/glvnd/egl_vendor.d/50_mesa.json',
        '--setenv=__GLX_VENDOR_LIBRARY_NAME=mesa', '--setenv=VK_DRIVER_FILES=/usr/share/vulkan/icd.d/intel_icd.json']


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
            if e.get('t', 0) < since:
                continue
            if (typ and e.get('type') != typ) or (kind and e.get('kind') != kind):
                continue
            out.append(e)
    except OSError:
        pass
    return out


def now_t():
    ev = events()
    return ev[-1]['t'] if ev else 0.0


def last_rect():
    r = events(typ='rect')
    return r[-1] if r else None


def wait_for(pred, timeout=4.0, step=0.05):
    end = time.time() + timeout
    while time.time() < end:
        v = pred()
        if v:
            return v
        time.sleep(step)
    return pred()


def probe_client():
    for c in json.loads(run(['hyprctl', '-j', 'clients']).stdout or '[]'):
        if c.get('class') == APP_ID:
            return c
    return None


def carry(vp, x1, y1, x2, y2, ms=500, hold=0.35):
    """Press on her, move to (x2, y2), stand still for `hold` s (no throw), release."""
    vp.move(x1, y1); time.sleep(0.05)
    vp.button('left', True); time.sleep(0.05)
    steps = max(2, ms // 16)
    for i in range(1, steps + 1):
        vp.move(x1 + (x2 - x1) * i / steps, y1 + (y2 - y1) * i / steps); time.sleep(ms / steps / 1000)
    time.sleep(hold)
    vp.button('left', False)


def body_point(r):
    return r['x'] + r['width'] / 2, r['y'] + r['height'] * 0.45


def main():
    keep = '--keep' in sys.argv
    os.makedirs(RES, exist_ok=True)
    for p in (LOG, PLOG):
        if os.path.exists(p):
            os.remove(p)
    with open(os.path.join(ROOT, 'app', 'defaults', 'settings.toml')) as f:
        txt = f.read().replace('wander = true', 'wander = false').replace('intro = true', 'intro = false').replace('hotkey = "SUPER + ALT + A"', 'hotkey = ""')
    with open(SETTINGS, 'w') as f:
        f.write(txt)
    run(['hyprctl', 'eval', RULE])
    pid = os.getpid()
    pu, au = f'alice-wprobe-{pid}', f'alice-wtest-{pid}'
    run(['systemd-run', '--user', '--collect', '--quiet', f'--unit={pu}', f'-pStandardOutput=file:{PLOG}',
         'python3', os.path.join(ROOT, 'spike', 'tools', 'probe.py'), '120', APP_ID])
    time.sleep(1.2)
    run(['systemd-run', '--user', '--collect', '--quiet', f'--unit={au}', *IGPU,
         f'--setenv=ALICE_LOG={LOG}', f'--setenv=ALICE_SETTINGS={SETTINGS}', 'python3', os.path.join(ROOT, 'app', 'run.py')])
    res = {}
    try:
        if not wait_for(lambda: events('ready'), 15):
            raise RuntimeError('Alice never became ready')
        time.sleep(1.5)
        pc = probe_client()
        if not pc:
            raise RuntimeError('test window did not open')
        addr = pc['address']
        top = pc['at'][1]
        vp = VirtualPointer()

        # 1 platform
        w = wait_for(lambda: [e for e in events('world') if e['platforms'] >= 1], 3)
        res['1 window top is a platform'] = bool(w)

        # 2 carry her over the window and let go
        r = wait_for(last_rect)
        bx, by = body_point(r)
        tx = pc['at'][0] + pc['size'][0] / 2
        t0 = now_t()
        carry(vp, bx, by, tx, top - 200)
        land = wait_for(lambda: [e for e in events('land', since=t0) if e.get('platform') == addr], 4)
        res['2 dropped over the window, she lands on it'] = bool(land)
        time.sleep(1.0)

        # 3 move the window -> she rides it
        r0 = last_rect()
        t0 = now_t()
        run(['hyprctl', 'dispatch', f'hl.dsp.window.move({{ x = 120, y = -50, relative = true, window = "address:{addr}" }})'])
        def moved():
            r1 = last_rect()
            return r1 if r1 and abs((r1['x'] - r0['x']) - 120) <= 8 and abs((r1['y'] - r0['y']) + 50) <= 8 else None
        r1 = wait_for(moved, 3)
        fell = events('fall', since=t0)
        res['3 window moves, she rides it'] = bool(r1) and not fell
        if r1:
            res['   ride latency (s)'] = round(r1['t'] - t0, 2) if 't' in r1 else ''

        # 4 close the window -> she falls to the floor
        t0 = now_t()
        run(['systemctl', '--user', 'stop', pu])
        f = wait_for(lambda: events('fall', since=t0), 3)
        landf = wait_for(lambda: [e for e in events('land', since=t0) if e.get('platform') == 'floor'], 4)
        res['4 window closes, she falls to the floor'] = bool(f) and bool(landf)
        time.sleep(1.2)

        # 5 hard throw upward: stops at the bar, at most one small hop
        world = events('world')
        top_reserved = world[-1]['top'] if world else 26
        r = last_rect(); bx, by = body_point(r)
        t0 = now_t()
        vp.drag(bx, by, bx + 30, by - 260, ms=90)
        wait_for(lambda: [e for e in events('land', since=t0) if e.get('platform') == 'floor'], 6)
        time.sleep(0.3)
        rects = events(typ='rect', since=t0)
        min_y = min((e['y'] for e in rects), default=999)
        bounces = events('bounce', since=t0)
        rel = events('release', since=t0)
        res['5 thrown up: speed at release'] = f"vx {rel[0]['vx']} vy {rel[0]['vy']}" if rel else 'no release'
        # bar_overlap (default on): she may overlap the bar, never leave the screen
        res['5 thrown up: never above the screen top'] = min_y >= -2
        res['5 thrown up: lands with <= 1 small hop'] = len(bounces) <= 1 and bool(events('land', since=t0))
        res['   top of her box reached (px)'] = min_y

        # 6 hard sideways throw
        time.sleep(1.0)
        r = last_rect(); bx, by = body_point(r)
        t0 = now_t()
        vp.drag(bx, by, bx + 320, by - 120, ms=80)
        wait_for(lambda: [e for e in events('land', since=t0) if e.get('platform') == 'floor'], 6)
        time.sleep(0.3)
        res['6 thrown sideways: lands with <= 1 small hop'] = len(events('bounce', since=t0)) <= 1 and bool(events('land', since=t0))
        rel = events('release', since=t0)
        res['   release speed'] = f"vx {rel[0]['vx']} vy {rel[0]['vy']}" if rel else 'no release'
        errs = events(typ='error')
        res['no page/host errors'] = not errs
        if errs:
            res['   first error'] = errs[0].get('msg', '')[:200]
    except Exception as e:  # noqa: BLE001
        res['error'] = str(e)
    finally:
        if not keep:
            for u in (au, pu):                  # one call per unit: stop fails as a whole if one is already gone
                run(['systemctl', '--user', 'stop', u])
    print('== Alice world test')
    for k, v in res.items():
        print(f"  {'PASS' if v is True else 'FAIL' if v is False else '    '}  {k}{'' if isinstance(v, bool) else ': ' + str(v)}")
    return 0 if all(v is not False for v in res.values()) and 'error' not in res else 1


if __name__ == '__main__':
    sys.exit(main())
