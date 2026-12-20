#!/usr/bin/env python3
"""Real mouse input for automated tests, with no root and no extra packages.

Speaks the Wayland wire protocol directly and drives a zwlr_virtual_pointer_v1. Its events go
through the compositor's normal pointer path, exactly like a physical mouse, unlike
`hyprctl dispatch hl.dsp.cursor.move`, which is only a warp.

    vpointer.py globals                    list the compositor's globals
    vpointer.py move X Y                   absolute move, logical layout coordinates
    vpointer.py click X Y [left|right]     move + press + release
    vpointer.py drag X1 Y1 X2 Y2 [ms]      press at 1, move to 2 over ms, release (a throw if fast)
    vpointer.py scroll X Y [notches]       wheel scroll (positive = down)
Coordinates are logical (what hyprctl reports). The layout size is read from hyprctl.
"""
import json, os, socket, struct, subprocess, sys, time

BTN = {'left': 0x110, 'right': 0x111, 'middle': 0x112}


class Wayland:
    def __init__(self):
        path = os.path.join(os.environ['XDG_RUNTIME_DIR'], os.environ.get('WAYLAND_DISPLAY', 'wayland-0'))
        self.s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.s.connect(path)
        self.next_id = 2            # 1 is wl_display
        self.buf = b''

    def new_id(self):
        i = self.next_id; self.next_id += 1; return i

    @staticmethod
    def _arg(kind, v):
        if kind == 'u': return struct.pack('<I', v)
        if kind == 'i': return struct.pack('<i', v)
        if kind == 'f': return struct.pack('<i', int(round(v * 256)))
        if kind == 's':
            b = v.encode() + b'\0'
            return struct.pack('<I', len(b)) + b + b'\0' * (-len(b) % 4)
        raise ValueError(kind)

    def send(self, obj, opcode, sig='', *args):
        body = b''.join(self._arg(k, v) for k, v in zip(sig, args))
        self.s.sendall(struct.pack('<II', obj, ((8 + len(body)) << 16) | opcode) + body)

    def roundtrip(self):
        """wl_display.sync, then read events until its callback fires. Returns events seen."""
        cb = self.new_id()
        self.send(1, 0, 'u', cb)
        events = []
        while True:
            while len(self.buf) < 8:
                self.buf += self.s.recv(65536)
            obj, sz_op = struct.unpack_from('<II', self.buf)
            size, op = sz_op >> 16, sz_op & 0xffff
            while len(self.buf) < size:
                self.buf += self.s.recv(65536)
            payload, self.buf = self.buf[8:size], self.buf[size:]
            if obj == 1 and op == 0:      # wl_display.error
                oid, code = struct.unpack_from('<II', payload)
                n = struct.unpack_from('<I', payload, 8)[0]
                raise RuntimeError(f'wayland error obj={oid} code={code}: {payload[12:12 + n - 1].decode()}')
            events.append((obj, op, payload))
            if obj == cb and op == 0:
                return events

    def globals(self):
        reg = self.new_id()
        self.send(1, 1, 'u', reg)               # wl_display.get_registry
        out = {}
        for obj, op, p in self.roundtrip():
            if obj == reg and op == 0:          # wl_registry.global(name, interface, version)
                name, n = struct.unpack_from('<II', p)
                iface = p[8:8 + n - 1].decode()
                ver = struct.unpack_from('<I', p, 8 + n + (-n % 4))[0]
                out[iface] = (name, ver)
        self.registry = reg
        return out

    def bind(self, name, iface, ver):
        oid = self.new_id()
        self.send(self.registry, 0, 'usuu', name, iface, ver, oid)
        return oid


class VirtualPointer:
    def __init__(self):
        self.w = Wayland()
        g = self.w.globals()
        if 'zwlr_virtual_pointer_manager_v1' not in g:
            raise SystemExit('compositor does not offer zwlr_virtual_pointer_manager_v1')
        name, ver = g['zwlr_virtual_pointer_manager_v1']
        mgr = self.w.bind(name, 'zwlr_virtual_pointer_manager_v1', 1)
        self.vp = self.w.new_id()
        self.w.send(mgr, 0, 'uu', 0, self.vp)   # create_virtual_pointer(seat=null, id)
        self.w.roundtrip()
        mons = json.loads(subprocess.run(['hyprctl', '-j', 'monitors'], capture_output=True, text=True).stdout)
        self.ext_w = max(m['x'] + round(m['width'] / m['scale']) for m in mons)
        self.ext_h = max(m['y'] + round(m['height'] / m['scale']) for m in mons)
        self.t0 = time.monotonic()

    def _t(self):
        return int((time.monotonic() - self.t0) * 1000) & 0xffffffff

    def move(self, x, y):
        self.w.send(self.vp, 1, 'uuuuu', self._t(), int(x), int(y), self.ext_w, self.ext_h)
        self.w.send(self.vp, 4)                 # frame
        self.w.roundtrip()

    def button(self, btn, pressed):
        self.w.send(self.vp, 2, 'uuu', self._t(), BTN.get(btn, btn), 1 if pressed else 0)
        self.w.send(self.vp, 4)
        self.w.roundtrip()

    def scroll(self, notches):
        t = self._t()
        self.w.send(self.vp, 5, 'u', 0)                              # axis_source = wheel
        self.w.send(self.vp, 7, 'uufi', t, 0, 15.0 * notches, notches)  # axis_discrete (vertical)
        self.w.send(self.vp, 4)
        self.w.roundtrip()

    def click(self, x, y, btn='left'):
        self.move(x, y); time.sleep(0.05)
        self.button(btn, True); time.sleep(0.06); self.button(btn, False)

    def drag(self, x1, y1, x2, y2, ms=300, steps=None):
        steps = steps or max(4, ms // 16)
        self.move(x1, y1); time.sleep(0.05); self.button('left', True)
        for i in range(1, steps + 1):
            time.sleep(ms / 1000 / steps)
            self.move(x1 + (x2 - x1) * i / steps, y1 + (y2 - y1) * i / steps)
        self.button('left', False)


def keymap_text():
    """The machine's default keyboard as a text Wayland understands (libxkbcommon, which every compositor has)."""
    import ctypes
    x = ctypes.CDLL('libxkbcommon.so.0')
    for f in ('xkb_context_new', 'xkb_keymap_new_from_names', 'xkb_keymap_get_as_string'):
        getattr(x, f).restype = ctypes.c_void_p
    x.xkb_keymap_new_from_names.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int]
    x.xkb_keymap_get_as_string.argtypes = [ctypes.c_void_p, ctypes.c_int]
    names = (ctypes.c_char_p * 5)(None, None, b'us', None, None)
    return ctypes.string_at(x.xkb_keymap_get_as_string(x.xkb_keymap_new_from_names(x.xkb_context_new(0), names, 0), 1)) + b'\0'


class VirtualKeyboard:
    """Keys through the compositor's normal path (zwp_virtual_keyboard_v1): they go to whatever has the keyboard focus,
    so check what that is before every key. US layout: letters, digits and the names in KEYS."""
    KEYS = {'esc': 1, 'enter': 28, 'backspace': 14, 'tab': 15, 'space': 57, 'down': 108, 'up': 103, 'left': 105, 'right': 106, '-': 12, '.': 52, '/': 53,
            **{c: 2 + i for i, c in enumerate('1234567890')}, **{c: 16 + i for i, c in enumerate('qwertyuiop')},
            **{c: 30 + i for i, c in enumerate('asdfghjkl')}, **{c: 44 + i for i, c in enumerate('zxcvbnm')}}

    def __init__(self):
        import array, tempfile
        self.w = w = Wayland()
        g = w.globals()
        if 'zwp_virtual_keyboard_manager_v1' not in g:
            raise SystemExit('compositor does not offer zwp_virtual_keyboard_manager_v1')
        seat = w.bind(g['wl_seat'][0], 'wl_seat', 1)
        mgr = w.bind(g['zwp_virtual_keyboard_manager_v1'][0], 'zwp_virtual_keyboard_manager_v1', 1)
        self.kb = w.new_id()
        w.send(mgr, 0, 'uu', seat, self.kb)                 # create_virtual_keyboard(seat, id)
        text = keymap_text()
        with tempfile.TemporaryFile() as f:
            f.write(text); f.flush()
            msg = struct.pack('<II', self.kb, ((8 + 8) << 16) | 0) + struct.pack('<II', 1, len(text))   # keymap(xkb_v1, fd, size)
            w.s.sendmsg([msg], [(socket.SOL_SOCKET, socket.SCM_RIGHTS, array.array('i', [f.fileno()]))])
            w.roundtrip()
        self.t0 = time.monotonic()

    def press(self, key):
        t = lambda: int((time.monotonic() - self.t0) * 1000) & 0xffffffff
        self.w.send(self.kb, 1, 'uuu', t(), self.KEYS[key], 1); self.w.roundtrip()
        time.sleep(0.02)
        self.w.send(self.kb, 1, 'uuu', t(), self.KEYS[key], 0); self.w.roundtrip()


def main(argv):
    if not argv or argv[0] in ('-h', '--help'):
        print(__doc__); return
    if argv[0] == 'globals':
        for k, v in sorted(Wayland().globals().items()):
            print(f'{k} v{v[1]}')
        return
    vp = VirtualPointer()
    cmd, a = argv[0], argv[1:]
    if cmd == 'move': vp.move(float(a[0]), float(a[1]))
    elif cmd == 'click': vp.click(float(a[0]), float(a[1]), a[2] if len(a) > 2 else 'left')
    elif cmd == 'drag': vp.drag(*map(float, a[:4]), int(a[4]) if len(a) > 4 else 300)
    elif cmd == 'scroll': vp.move(float(a[0]), float(a[1])); vp.scroll(int(a[2]) if len(a) > 2 else 3)
    else: print(__doc__)


if __name__ == '__main__':
    main(sys.argv[1:])
