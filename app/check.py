#!/usr/bin/env python3
"""./alice check: asks the running Alice what works (D-Bus Status, host.py) and compares it with the desktop itself:
the tray's own list, Hyprland's windows. Prints one line per part; exit code 1 when something is wrong."""
import json, os, re, subprocess, sys, time
from gi.repository import Gio, GLib
from alice import memory

ASKEW = 8                        # looks in a row (one a second, while she stands still) at a skirt or hair that hangs wrong: a lively pose
                                 # throws hair up for a second or two, what is stuck stays there
LOADING = 25                     # s: the most that starting may take
ASK = 0.5                        # s: the answer comes from her main loop, so a slow one means that it is stuck


def call(bus, name, path, iface, method, args=None, ms=2000):
    return bus.call_sync(name, path, iface, method, args, None, Gio.DBusCallFlags.NO_AUTO_START, ms, None).unpack()


def status(bus, unit, ms=2000):
    """(her status, seconds it took to answer); raises GLib.Error when she doesn't answer"""
    t = time.monotonic()
    s = json.loads(call(bus, 'dev.alice.' + re.sub(r'[^A-Za-z0-9_]', '_', unit), '/dev/alice/Control', 'dev.alice.Control', 'Status', ms=ms)[0])
    return s, time.monotonic() - t


def tray_items(bus):
    try:
        return call(bus, 'org.kde.StatusNotifierWatcher', '/StatusNotifierWatcher', 'org.freedesktop.DBus.Properties', 'Get',
                    GLib.Variant('(ss)', ('org.kde.StatusNotifierWatcher', 'RegisteredStatusNotifierItems')))[0]
    except GLib.Error:
        return None


def tray_shown(bus, pid):
    """Does the bar list an icon of this process? (None: no bar with a tray)"""
    items = tray_items(bus)
    if items is None:
        return None
    for it in items:
        name = it.split('/')[0]
        try:
            if call(bus, 'org.freedesktop.DBus', '/org/freedesktop/DBus', 'org.freedesktop.DBus', 'GetConnectionUnixProcessID',
                    GLib.Variant('(s)', (name,)))[0] == pid:
                return True
        except GLib.Error:
            pass
    return False


def desktop_windows():
    """Addresses of the windows on the screen, from Hyprland itself: those on the workspaces each monitor shows. By
    name: special workspaces have no id."""
    ask = lambda what: json.loads(subprocess.run(['hyprctl', '-j', what], capture_output=True, text=True, timeout=3).stdout or '[]')
    on = [m for m in ask('monitors') if m.get('focused')][:1]
    names = {(m.get(k) or {}).get('name') for m in on for k in ('activeWorkspace', 'specialWorkspace')} - {None, ''}
    return {c['address'] for c in ask('clients') if c.get('mapped') and not c.get('hidden') and min(c['size']) >= 40
            and c['workspace'].get('name') in names}


def check(unit):
    """[(ok, part, detail)]"""
    bus = Gio.bus_get_sync(Gio.BusType.SESSION)
    running = lambda: subprocess.run(['systemctl', '--user', 'is-active', '-q', unit]).returncode == 0
    end = time.monotonic() + LOADING
    while True:                                  # (just started: wait for her, her page takes a few seconds)
        try:
            s, took = status(bus, unit)
            if s['page'] or s.get('off') or time.monotonic() > end:
                break
        except GLib.Error as e:
            if time.monotonic() > end or not running():
                return [(False, 'she answers', e.message if running() else 'she is not running (./alice start)')], {}
        time.sleep(0.2)
    hangs, cloth = s.get('cloth') or {}, {'skirt': 'her skirt', 'hair': 'her long hair'}
    age, real, mem = s['world_age'], desktop_windows(), memory.read(s['pid'])
    missed = real - set(s['windows']) if s['shown'] and not s['paused'] else set()
    shown = tray_shown(bus, s['pid'])
    return [
        (took < ASK, 'she answers', f'{took * 1000:.0f} ms'),
        (s['page'], 'her page is loaded', 'it crashed too often, she stays off (./alice restart)' if s.get('off') else ''),
        (not s['tray_wanted'] or bool(shown), 'tray icon', 'switched off in the settings' if not s['tray_wanted'] else
         'no bar with a tray is running' if shown is None else 'listed by the bar' if shown else 'NOT listed by the bar'),
        (age is not None and (age < 3 or not s['shown'] or s['paused']) and not missed, 'she sees the desktop',
         'never read' if age is None else f"read {age} s ago: {len(s['windows'])} windows ({len(real)} on the screen), {s['platforms']} edges, bar {'shown' if s['bar'] else 'hidden'}"),
        (True, 'memory', f"{mem['pss']} MB and {mem['gpu']} MB of GPU buffers" + (f"; all in all {mem['total']} MB, at most {mem['peak']} MB since she started" if 'total' in mem else '')),
        (hangs.get('bad', 0) < ASKEW, 'hair and clothes', 'looked at only while she stands still' if not hangs else ', '.join(f'{cloth[k]} {hangs[k]}° from where it should hang' for k in cloth if hangs.get(k) is not None)
         + (': stuck (switch the model, or ./alice restart)' if hangs.get('bad', 0) >= ASKEW else '')),
        (s['stalls'] == 0, 'main loop', f"{s['stalls']} stalls, at most {s['late'] * 1000:.0f} ms late"),
        (s['page'] or not s['crashes'], 'crashes', f"{s['crashes']}" + ('' if not s['crashes'] else ', recovered' if s['page'] else ', she stays off' if s['off'] else ', not back yet')),
        (s['errors'] == 0, 'errors', f"{s['errors']}" + (f", last: {s['last_error']}" if s['errors'] else '')),
    ], s


if __name__ == '__main__':
    rows, _ = check(sys.argv[1] if len(sys.argv) > 1 else os.environ.get('ALICE_UNIT', 'alice'))
    for ok, part, detail in rows:
        print(f"  {'ok  ' if ok else 'BAD '} {part}{': ' + detail if detail else ''}")
    sys.exit(0 if all(r[0] for r in rows) else 1)
