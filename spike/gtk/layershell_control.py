#!/usr/bin/env python3
"""Click-through control, done the way Hyprland supports it: a GTK4 *layer-shell* surface on the
OVERLAY layer, full screen, whose input region is only the red circle's box.

Hyprland hit-tests layer surfaces against their input region (ViewHitTester::layerSurfaceAt ->
effectiveInputRegion), but ordinary xdg windows only by their bounding box. See docs/phase0-report.md.
Logs motion and presses as JSON lines on stdout."""
import os, sys

LIB = '/usr/lib/libgtk4-layer-shell.so'
if LIB not in os.environ.get('LD_PRELOAD', ''):
    # gtk4-layer-shell has to be loaded before libwayland-client.
    os.environ['LD_PRELOAD'] = (LIB + ' ' + os.environ.get('LD_PRELOAD', '')).strip()
    os.execv(sys.executable, [sys.executable] + sys.argv)

import json, time  # noqa: E402
import gi  # noqa: E402
gi.require_version('Gtk', '4.0')
gi.require_version('Gdk', '4.0')
gi.require_version('Gtk4LayerShell', '1.0')
from gi.repository import Gtk, Gdk, GLib, Gtk4LayerShell as LS  # noqa: E402
import cairo  # noqa: E402

SECS = float(sys.argv[1]) if len(sys.argv) > 1 else 30
CX, CY, R = 200, 619, 100
t0 = time.time()


def log(**kw):
    print(json.dumps({'t': round(time.time() - t0, 3), **kw}), flush=True)


def in_body(x, y):
    return abs(x - CX) <= R and abs(y - CY) <= R


def draw(area, cr, w, h, _):
    cr.set_source_rgba(1, 0.2, 0.3, 0.9)
    cr.arc(CX, CY, R - 4, 0, 6.2832)
    cr.fill()


def activate(app):
    css = Gtk.CssProvider()
    css.load_from_string('window, window.background { background: transparent; }')
    Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), css, 800)
    win = Gtk.ApplicationWindow(application=app, title='alice-spike', decorated=False)
    LS.init_for_window(win)
    LS.set_namespace(win, 'alice-spike')
    LS.set_layer(win, LS.Layer.OVERLAY)
    for edge in (LS.Edge.TOP, LS.Edge.BOTTOM, LS.Edge.LEFT, LS.Edge.RIGHT):
        LS.set_anchor(win, edge, True)
    LS.set_exclusive_zone(win, -1)                       # cover the bar area too; don't push anything
    LS.set_keyboard_mode(win, LS.KeyboardMode.NONE)      # never steal the keyboard
    da = Gtk.DrawingArea(); da.set_draw_func(draw, None)
    mc = Gtk.EventControllerMotion()
    mc.connect('motion', lambda c, x, y: log(kind='mousemove', x=round(x), y=round(y), inBody=in_body(x, y)))
    gc = Gtk.GestureClick(button=0)
    gc.connect('pressed', lambda g, n, x, y: log(kind='mousedown', x=round(x), y=round(y), inBody=in_body(x, y)))
    da.add_controller(mc); da.add_controller(gc)
    win.set_child(da)

    def on_map(w):
        w.get_surface().set_input_region(cairo.Region(cairo.RectangleInt(CX - R, CY - R, 2 * R, 2 * R)))
        log(kind='input-region', rect=[CX - R, CY - R, 2 * R, 2 * R])
    win.connect('map', on_map)
    win.present()
    GLib.timeout_add(int(SECS * 1000), app.quit)


app = Gtk.Application(application_id='alice.spike.layer')
app.connect('activate', activate)
app.run([])
