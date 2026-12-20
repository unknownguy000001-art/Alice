"""Noctalia's IPC socket (what `noctalia msg` talks to), without ever waiting for it: the host's main loop runs
her tray, her windows and her input region, so a shell that is slow, stuck or gone must not hold it up.

ask(command, done): done(reply) is called on the main loop, once, after ask has returned; None when Noctalia isn't
running, or didn't answer within TIMEOUT. $ALICE_NOCTALIA_SOCK: another socket (tools/hosttest.py)."""
import os, socket
from gi.repository import GLib

TIMEOUT = 0.5
MOST = 1 << 20


def path():
    return os.environ.get('ALICE_NOCTALIA_SOCK') or os.path.join(
        os.environ.get('XDG_RUNTIME_DIR', ''), f"noctalia-{os.environ.get('WAYLAND_DISPLAY', 'wayland-1')}.sock")


def ask(command, done):
    so = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    so.setblocking(False)                                  # connect, send and recv all return at once
    got, src = [], {}

    def end(reply):
        for s in src.values():
            GLib.source_remove(s)
        src.clear()
        so.close()
        done(reply)

    def late():
        src.pop('late')
        end(None)
        return False

    def readable(_fd, cond):
        try:
            while True:
                d = so.recv(65536)
                if not d:
                    break
                got.append(d)
                if sum(map(len, got)) > MOST:
                    raise OSError('too long')
        except BlockingIOError:
            return True                                    # more to come
        except OSError:
            src.pop('read'); end(None)
            return False
        src.pop('read'); end(b''.join(got).decode(errors='replace') or None)
        return False

    try:
        so.connect(path())
        so.sendall(command.encode())
        so.shutdown(socket.SHUT_WR)
    except OSError:                                        # not there, or its queue is full
        src['late'] = GLib.idle_add(late)
        return
    src['read'] = GLib.io_add_watch(so.fileno(), GLib.PRIORITY_DEFAULT, GLib.IO_IN | GLib.IO_HUP | GLib.IO_ERR, readable)
    src['late'] = GLib.timeout_add(int(TIMEOUT * 1000), late)
