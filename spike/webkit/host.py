#!/usr/bin/env python3
"""Phase 0 stack (b): GTK4 + gtk4-layer-shell + WebKitGTK 6 overlay running the shared spike/web
VRM scene. The page reports her body rect; we make it the layer surface's input region, which
Hyprland honours for layer surfaces (unlike normal windows).

Env (same knobs as the Electron host): SPIKE_FPS, SPIKE_STILL, SPIKE_HEIGHT, SPIKE_MODEL,
SPIKE_SECONDS, SPIKE_LOG, SPIKE_LAYER (overlay|top; default overlay)."""
import os, sys

LIB = '/usr/lib/libgtk4-layer-shell.so'
if LIB not in os.environ.get('LD_PRELOAD', ''):
    os.environ['LD_PRELOAD'] = (LIB + ' ' + os.environ.get('LD_PRELOAD', '')).strip()
    os.execv(sys.executable, [sys.executable] + sys.argv)

import json, time, urllib.parse  # noqa: E402
import gi  # noqa: E402
gi.require_version('Gtk', '4.0')
gi.require_version('Gdk', '4.0')
gi.require_version('Gtk4LayerShell', '1.0')
gi.require_version('WebKit', '6.0')
from gi.repository import Gtk, Gdk, GLib, Gtk4LayerShell as LS, WebKit  # noqa: E402
import cairo  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
WEB = os.path.join(os.path.dirname(HERE), 'web')
MODEL = os.environ.get('SPIKE_MODEL') or os.path.join(ROOT, 'models', 'samples', 'VRM1_Constraint_Twist_Sample.vrm')
LOG = os.environ.get('SPIKE_LOG') or os.path.join(os.path.dirname(HERE), 'results', f'webkit-{int(time.time())}.jsonl')
SECONDS = float(os.environ.get('SPIKE_SECONDS') or 0)
t0 = time.time()
os.makedirs(os.path.dirname(LOG), exist_ok=True)
logf = open(LOG, 'a', buffering=1)


def log(type_, **kw):
    logf.write(json.dumps({'t': round(time.time() - t0, 3), 'type': type_, **kw}) + '\n')


class Overlay:
    def __init__(self, app):
        css = Gtk.CssProvider()
        css.load_from_string('window, window.background { background: transparent; }')
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), css, 800)

        win = self.win = Gtk.ApplicationWindow(application=app, title='alice-spike', decorated=False)
        self.plain = os.environ.get('SPIKE_SURFACE') == 'window'    # ordinary xdg window, for comparison
        if not self.plain:
            self.init_layer(win)
        ucm = WebKit.UserContentManager()
        self._rest(win, ucm, app)

    def init_layer(self, win):
        LS.init_for_window(win)
        LS.set_namespace(win, 'alice-spike')
        LS.set_layer(win, LS.Layer.TOP if os.environ.get('SPIKE_LAYER') == 'top' else LS.Layer.OVERLAY)
        # SPIKE_SURFACE=full: one screen-sized surface; input region = her rect.
        # SPIKE_SURFACE=body: a body-sized surface anchored top-left and moved with margins.
        self.body_mode = os.environ.get('SPIKE_SURFACE', 'full') == 'body'
        edges = (LS.Edge.TOP, LS.Edge.LEFT) if self.body_mode else (LS.Edge.TOP, LS.Edge.BOTTOM, LS.Edge.LEFT, LS.Edge.RIGHT)
        for edge in edges:
            LS.set_anchor(win, edge, True)
        if self.body_mode:
            h = int(os.environ.get('SPIKE_HEIGHT', '300'))
            win.set_default_size(round(h * 0.75), round(h * 1.12))
        LS.set_exclusive_zone(win, -1)
        LS.set_keyboard_mode(win, LS.KeyboardMode.NONE)

    def _rest(self, win, ucm, app):
        ucm.register_script_message_handler('spike', None)
        ucm.connect('script-message-received::spike', self.on_message)
        self.web = WebKit.WebView(user_content_manager=ucm)
        self.web.set_background_color(Gdk.RGBA(red=0, green=0, blue=0, alpha=0))
        s = self.web.get_settings()
        s.set_allow_file_access_from_file_urls(True)
        s.set_allow_universal_access_from_file_urls(True)
        s.set_enable_webgl(True)
        s.set_hardware_acceleration_policy(WebKit.HardwareAccelerationPolicy.ALWAYS)
        s.set_enable_write_console_messages_to_stdout(True)
        # WebKit paces rendering at the rate "nearest 60" (144 Hz -> 72) and halves that in the
        # power-saver profile (-> 36). Turning the near-60 preference off gives 144 (72 in power-saver);
        # the page caps its own rate on top.
        feats = WebKit.Settings.get_all_features()
        for i in range(feats.get_length()):
            f = feats.get(i)
            if f.get_identifier() == 'PreferPageRenderingUpdatesNear60FPS':
                s.set_feature_enabled(f, os.environ.get('SPIKE_NEAR60') == '1')
        # SPIKE_FEATURES="Name=0,Other=1": override any WebKit feature, for A/B tests.
        over = dict(kv.split('=') for kv in os.environ.get('SPIKE_FEATURES', '').split(',') if '=' in kv)
        for i in range(feats.get_length()):
            f = feats.get(i)
            if f.get_identifier() in over:
                s.set_feature_enabled(f, over[f.get_identifier()] == '1')
        win.set_child(self.web)

        self.rect = None
        mon = Gdk.Display.get_default().get_monitors().get_item(0).get_geometry()
        self.screen = (mon.width, mon.height)                   # logical px
        win.connect('map', lambda w: self.apply_region())      # empty until the page reports her rect
        q = urllib.parse.urlencode({
            'fps': os.environ.get('SPIKE_FPS', '72'), 'still': os.environ.get('SPIKE_STILL', '0'),
            'h': os.environ.get('SPIKE_HEIGHT', '300'), 'model': 'file://' + MODEL,
            'pr': os.environ.get('SPIKE_PR', '0'),
            'surface': 'body' if self.body_mode else 'full', 'sw': self.screen[0], 'sh': self.screen[1]})
        page = 'raf.html' if os.environ.get('SPIKE_PAGE') == 'raf' else 'index.html'
        self.web.load_uri('file://' + os.path.join(WEB, page) + '?' + q)
        log('start', host='webkit', webkit=f'{WebKit.get_major_version()}.{WebKit.get_minor_version()}.{WebKit.get_micro_version()}',
            gtk=f'{Gtk.get_major_version()}.{Gtk.get_minor_version()}', scale=win.get_scale_factor(),
            env={'egl': os.environ.get('__EGL_VENDOR_LIBRARY_FILENAMES'), 'gsk': os.environ.get('GSK_RENDERER')})
        win.present()
        if SECONDS > 0:
            GLib.timeout_add(int(SECONDS * 1000), lambda: (log('quit'), app.quit()))

    def apply_region(self):
        surf = self.win.get_surface()
        if not surf:
            return
        r = self.rect
        if self.body_mode:
            # Move the whole (body-sized) surface; it takes input everywhere it is.
            if r is not None:
                LS.set_margin(self.win, LS.Edge.LEFT, int(round(r['x'])))
                LS.set_margin(self.win, LS.Edge.TOP, int(round(r['y'])))
            return
        region = cairo.Region() if r is None else cairo.Region(cairo.RectangleInt(
            int(r['x']), int(r['y']), max(1, int(r['width'])), max(1, int(r['height']))))
        surf.set_input_region(region)

    def on_message(self, _ucm, value):
        try:
            msg = json.loads(value.to_string())
        except Exception as e:  # noqa: BLE001
            log('error', where='message', msg=str(e)); return
        kind = msg.pop('type', '')
        if kind == 'rect':
            self.rect = msg
            self.apply_region()
            log('rect', **msg)
        elif kind == 'stats':
            log('stats', **msg)
        elif kind == 'evt':
            log('evt', **msg)


def main():
    app = Gtk.Application(application_id='alice.spike.webkit')
    app.connect('activate', lambda a: setattr(a, '_overlay', Overlay(a)))
    app.run([])


if __name__ == '__main__':
    main()
