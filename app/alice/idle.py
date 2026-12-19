"""How long you have been away from the keyboard and mouse: the Wayland ext-idle-notify-v1 protocol.

The compositor tells us when no input arrived for `timeout` seconds (idled) and when input comes back
(resumed). It counts keyboard and mouse alike, so typing without moving the mouse is not "idle". Used for
the screen saver ([bigscreen]). Speaks the Wayland wire protocol directly on its own connection (no extra
packages); events are read from the GLib main loop.
"""
import os, socket, struct

from gi.repository import GLib


class IdleWatch:
    def __init__(self, on_change, log):
        """on_change(idle: bool) is called when the state changes."""
        self.on_change, self.log = on_change, log
        self.sock = None
        self.buf = b''
        self.next_id = 2                    # 1 is wl_display
        self.notifier = self.seat = self.note = None
        self.watch = 0
        self.timeout = 0
        self.idle = False

    # --- wire protocol ---
    def _new(self):
        i = self.next_id
        self.next_id += 1
        return i

    def _send(self, obj, opcode, sig='', *args):
        body = b''
        for kind, v in zip(sig, args):
            if kind in 'uo':
                body += struct.pack('<I', v)
            elif kind == 's':
                b = v.encode() + b'\0'
                body += struct.pack('<I', len(b)) + b + b'\0' * (-len(b) % 4)
        self.sock.sendall(struct.pack('<II', obj, ((8 + len(body)) << 16) | opcode) + body)

    def _messages(self):
        while len(self.buf) >= 8:
            obj, sz_op = struct.unpack_from('<II', self.buf)
            size = sz_op >> 16
            if size < 8 or len(self.buf) < size:
                return
            payload, self.buf = self.buf[8:size], self.buf[size:]
            yield obj, sz_op & 0xffff, payload

    # --- setup ---
    def start(self, timeout_s):
        """Watch for `timeout_s` seconds without input (0 = stop)."""
        timeout_s = max(0, int(timeout_s))
        if timeout_s == self.timeout and (self.note or not timeout_s):
            return
        self.timeout = timeout_s
        if not timeout_s:
            self.stop()
            return
        try:
            if not self.sock:
                self._connect()
            if self.note:
                self._send(self.note, 0)            # ext_idle_notification_v1.destroy
            self.note = self._new()
            # ext_idle_notifier_v1.get_idle_notification(id, timeout ms, seat)
            self._send(self.notifier, 1, 'uuo', self.note, timeout_s * 1000, self.seat)
        except (OSError, RuntimeError) as e:
            self.log('error', where='idle', msg=str(e))
            self.stop()

    def _connect(self):
        path = os.path.join(os.environ['XDG_RUNTIME_DIR'], os.environ.get('WAYLAND_DISPLAY', 'wayland-0'))
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.connect(path)
        reg = self._new()
        self._send(1, 1, 'u', reg)                  # wl_display.get_registry
        cb = self._new()
        self._send(1, 0, 'u', cb)                   # wl_display.sync
        found, done = {}, False
        while not done:
            data = self.sock.recv(65536)
            if not data:
                raise RuntimeError('wayland connection closed')
            self.buf += data
            for obj, op, p in self._messages():
                if obj == reg and op == 0:           # wl_registry.global(name, interface, version)
                    name, n = struct.unpack_from('<II', p)
                    found[p[8:8 + n - 1].decode()] = name
                elif obj == cb:
                    done = True
        if 'ext_idle_notifier_v1' not in found or 'wl_seat' not in found:
            raise RuntimeError('the compositor has no ext_idle_notifier_v1')
        self.seat, self.notifier = self._new(), self._new()
        self._send(reg, 0, 'usuu', found['wl_seat'], 'wl_seat', 1, self.seat)
        self._send(reg, 0, 'usuu', found['ext_idle_notifier_v1'], 'ext_idle_notifier_v1', 1, self.notifier)
        self.watch = GLib.io_add_watch(self.sock.fileno(), GLib.PRIORITY_LOW, GLib.IO_IN | GLib.IO_HUP | GLib.IO_ERR,
                                       self._readable)

    def _readable(self, _fd, cond):
        try:
            data = self.sock.recv(65536) if cond & GLib.IO_IN else b''
        except OSError:
            data = b''
        if not data:
            self.log('error', where='idle', msg='wayland connection closed')
            self.watch = 0
            self.stop()
            return False
        self.buf += data
        for obj, op, p in self._messages():
            if obj == 1 and op == 0:                 # wl_display.error
                self.log('error', where='idle', msg='wayland protocol error')
            elif obj == self.note and op in (0, 1):  # idled / resumed
                idle = op == 0
                if idle != self.idle:
                    self.idle = idle
                    self.on_change(idle)
        return True

    def stop(self):
        if self.watch:
            GLib.source_remove(self.watch)
            self.watch = 0
        if self.sock:
            try:
                self.sock.close()
            except OSError:
                pass
        self.sock, self.buf, self.note, self.next_id = None, b'', None, 2
        if self.idle:
            self.idle = False
            self.on_change(False)
