#!/usr/bin/env python3
"""Minimal GTK4 transparent fullscreen-size window: isolates compositor vs Electron behaviour."""
import sys, gi
gi.require_version('Gtk', '4.0')
from gi.repository import Gtk, GLib

APP_ID = sys.argv[1] if len(sys.argv) > 1 else 'alice-spike'
SECS = float(sys.argv[2]) if len(sys.argv) > 2 else 8

css = Gtk.CssProvider()
css.load_from_string('window, window.background { background: transparent; }')

def draw(area, cr, w, h, _):
    cr.set_source_rgba(1, 0.2, 0.3, 0.9)
    cr.arc(200, h - 100, 90, 0, 6.2832)
    cr.fill()

def activate(app):
    Gtk.StyleContext.add_provider_for_display(app.get_windows()[0].get_display() if app.get_windows() else
        __import__('gi.repository.Gdk', fromlist=['Display']).Display.get_default(), css, 800)
    win = Gtk.ApplicationWindow(application=app, title='alice-spike', decorated=False)
    win.set_default_size(1280, 720)
    da = Gtk.DrawingArea(); da.set_draw_func(draw, None)
    win.set_child(da); win.present()
    GLib.timeout_add(int(SECS * 1000), app.quit)

app = Gtk.Application(application_id=APP_ID.replace('-', '_') if '.' not in APP_ID else APP_ID)
app.connect('activate', activate)
app.run([])
