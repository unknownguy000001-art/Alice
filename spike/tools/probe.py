#!/usr/bin/env python3
"""Click probe: an ordinary window placed *under* the overlay that logs every press, scroll
and key it receives (JSON lines on stdout). If a click aimed at it arrives, it went through the overlay."""
import json, sys, time, gi
gi.require_version('Gtk', '4.0')
gi.require_version('Gdk', '4.0')
from gi.repository import Gdk, Gtk, GLib

SECS = float(sys.argv[1]) if len(sys.argv) > 1 else 30
APP_ID = sys.argv[2] if len(sys.argv) > 2 else 'alice.spike.probe'
TITLE = sys.argv[3] if len(sys.argv) > 3 else 'alice-spike-probe'
t0 = time.time()


def log(**kw):
    print(json.dumps({'t': round(time.time() - t0, 3), 'src': 'probe', **kw}), flush=True)


def activate(app):
    win = Gtk.ApplicationWindow(application=app, title=TITLE)
    win.set_default_size(480, 360)
    label = Gtk.Label(label='click probe\n(clicks that reach me are logged)')
    win.set_child(label)
    click = Gtk.GestureClick(button=0)
    click.connect('pressed', lambda g, n, x, y: log(kind='press', button=g.get_current_button(), x=round(x), y=round(y)))
    scroll = Gtk.EventControllerScroll(flags=Gtk.EventControllerScrollFlags.BOTH_AXES)
    scroll.connect('scroll', lambda c, dx, dy: (log(kind='scroll', dx=dx, dy=dy), False)[1])
    keys = Gtk.EventControllerKey()
    keys.connect('key-pressed', lambda c, val, code, st: (log(kind='key', key=Gdk.keyval_name(val)), False)[1])
    win.add_controller(click); win.add_controller(scroll); win.add_controller(keys)
    win.connect('map', lambda w: log(kind='mapped'))
    win.present()
    GLib.timeout_add(int(SECS * 1000), app.quit)


app = Gtk.Application(application_id=APP_ID)
app.connect('activate', activate)
app.run([])
