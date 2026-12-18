#!/usr/bin/env python3
"""Control for the click-through test: a GTK4 window whose Wayland input region is only the
red circle's bounding box. Logs every pointer motion it receives as JSON lines on stdout.
If off-body motions show up here too, the test (cursor warps) is flawed, not the app."""
import json, sys, time, gi
gi.require_version('Gtk', '4.0')
gi.require_version('Gdk', '4.0')
from gi.repository import Gtk, Gdk, GLib
import cairo

APP_ID, SECS = sys.argv[1], float(sys.argv[2])
CX, CY, R = 200, 619, 100
t0 = time.time()


def log(**kw):
    print(json.dumps({'t': round(time.time() - t0, 3), **kw}), flush=True)


def draw(area, cr, w, h, _):
    cr.set_source_rgba(1, 0.2, 0.3, 0.9)
    cr.arc(CX, CY, R - 4, 0, 6.2832)
    cr.fill()


def activate(app):
    css = Gtk.CssProvider()
    css.load_from_string('window, window.background { background: transparent; }')
    Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), css, 800)
    win = Gtk.ApplicationWindow(application=app, title='alice-spike', decorated=False)
    win.set_default_size(1280, 720)
    da = Gtk.DrawingArea(); da.set_draw_func(draw, None)
    mc = Gtk.EventControllerMotion()
    mc.connect('motion', lambda c, x, y: log(kind='mousemove', x=round(x), y=round(y),
                                              inBody=abs(x - CX) <= R and abs(y - CY) <= R))
    da.add_controller(mc)
    gc = Gtk.GestureClick(button=0)
    gc.connect('pressed', lambda g, n, x, y: log(kind='mousedown', x=round(x), y=round(y),
                                                 inBody=abs(x - CX) <= R and abs(y - CY) <= R))
    da.add_controller(gc)
    win.set_child(da)

    def on_map(w):
        surf = w.get_surface()
        region = cairo.Region(cairo.RectangleInt(CX - R, CY - R, 2 * R, 2 * R))
        surf.set_input_region(region)
        log(kind='input-region', rect=[CX - R, CY - R, 2 * R, 2 * R])
    win.connect('map', on_map)
    win.present()
    GLib.timeout_add(int(SECS * 1000), app.quit)


app = Gtk.Application(application_id=APP_ID)
app.connect('activate', activate)
app.run([])
