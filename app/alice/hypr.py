"""Hyprland IPC over its UNIX sockets (no hyprctl processes).

.socket.sock  : requests, e.g. 'j/clients' -> JSON (~1 ms round trip)
.socket2.sock : event stream, lines 'name>>data'

Hyprland 0.57 has no event for a window being moved or resized, so the world is re-queried on
events and polled at a rate that depends on where she stands (see host.py)."""
import json, os, socket
from gi.repository import GLib


def _base():
    return os.path.join(os.environ['XDG_RUNTIME_DIR'], 'hypr', os.environ['HYPRLAND_INSTANCE_SIGNATURE'])


class Hypr:
    def __init__(self):
        self.base = _base()
        self.ev_sock = None
        self.ev_buf = b''
        self.on_event = None

    def request(self, cmd):
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(1.0)
        try:
            s.connect(os.path.join(self.base, '.socket.sock'))
            s.sendall(cmd.encode())
            chunks = []
            while True:
                d = s.recv(65536)
                if not d:
                    break
                chunks.append(d)
            return b''.join(chunks)
        finally:
            s.close()

    def eval(self, lua):
        """Run Lua in Hyprland (like hyprctl eval). Raises OSError on a Lua error."""
        r = self.request('eval ' + lua)
        r = r.decode(errors='replace') if isinstance(r, bytes) else r
        if r.strip() != 'ok':
            raise OSError(f'hyprland eval: {r.strip()}')
        return r

    def json(self, what):
        return json.loads(self.request('j/' + what))

    # --- events ---
    def listen(self, on_event):
        """on_event(name, data) is called on the GLib main loop. Reconnects if Hyprland restarts."""
        self.on_event = on_event
        self._connect()

    def _connect(self):
        try:
            s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            s.connect(os.path.join(self.base, '.socket2.sock'))
            s.setblocking(False)
        except OSError:
            GLib.timeout_add_seconds(2, lambda: (self._connect(), False)[1])
            return
        self.ev_sock = s
        GLib.io_add_watch(s.fileno(), GLib.PRIORITY_DEFAULT, GLib.IO_IN | GLib.IO_HUP | GLib.IO_ERR, self._readable)

    def _readable(self, _fd, cond):
        try:
            d = self.ev_sock.recv(65536) if cond & GLib.IO_IN else b''
        except BlockingIOError:
            return True
        except OSError:
            d = b''
        if not d:
            self.ev_sock.close()
            self.ev_sock = None
            GLib.timeout_add_seconds(2, lambda: (self._connect(), False)[1])
            return False
        self.ev_buf += d
        *lines, self.ev_buf = self.ev_buf.split(b'\n')
        for line in lines:
            name, _, data = line.decode(errors='replace').partition('>>')
            if self.on_event:
                self.on_event(name, data)
        return True
