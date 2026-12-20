"""The laptop's own state from small files under /sys: charger, battery, CPU temperature (0.02-0.04 ms a read), and the
kernel's message when the charger is plugged in or out. The NVIDIA card is never asked: that would wake it.

$ALICE_SYS: another folder in place of /sys (tools/sensetest.py)."""
import os, socket

from gi.repository import GLib

SYS = os.environ.get('ALICE_SYS') or '/sys'


def _read(*path):
    try:
        with open(os.path.join(*path)) as f:
            return f.read().strip()
    except (OSError, UnicodeDecodeError):
        return ''


def _names(path):
    try:
        return sorted(os.listdir(path))
    except OSError:
        return []


def read_power():
    """{charger: on mains or USB-C power, percent: of the battery or None, status}. Without a battery: on mains."""
    base, on, percent, status = os.path.join(SYS, 'class', 'power_supply'), False, None, ''
    for n in _names(base):
        typ = _read(base, n, 'type')
        if typ == 'Battery' and _read(base, n, 'scope') != 'Device':        # (not the battery of a mouse)
            if percent is None and (c := _read(base, n, 'capacity')).isdigit():
                percent, status = int(c), _read(base, n, 'status')
        elif typ in ('Mains', 'USB'):
            on = on or _read(base, n, 'online') == '1'
    return {'charger': on or percent is None, 'percent': percent, 'status': status}


def cpu_temp():
    """°C of the whole CPU package, or None."""
    base = os.path.join(SYS, 'class', 'hwmon')
    if cpu_temp.file is None:
        for n in _names(base):
            if _read(base, n, 'name') in ('coretemp', 'k10temp'):
                cpu_temp.file = os.path.join(base, n, 'temp1_input')
                break
        else:
            cpu_temp.file = ''
    t = _read(cpu_temp.file) if cpu_temp.file else ''
    return int(t) / 1000 if t.lstrip('-').isdigit() else None


cpu_temp.file = None


def watch_power(changed):
    """Calls changed() when the kernel says that something about the power changed. Returns False where it can't be heard
    (then the reading every 15 s is all there is)."""
    try:
        s = socket.socket(socket.AF_NETLINK, socket.SOCK_DGRAM | socket.SOCK_CLOEXEC | socket.SOCK_NONBLOCK, 15)      # NETLINK_KOBJECT_UEVENT
        s.bind((0, 1))
    except (OSError, AttributeError):
        return False

    def readable(_fd, _cond):
        hit = False
        try:
            while True:
                hit = b'SUBSYSTEM=power_supply' in s.recv(8192) or hit
        except BlockingIOError:
            pass
        except OSError:                                    # (too many at once: some were lost)
            hit = True
        if hit:
            changed()
        return True
    GLib.io_add_watch(s.fileno(), GLib.PRIORITY_LOW, GLib.IO_IN, readable)
    watch_power.socket = s
    return True
