"""Alice host: a GTK4 layer-shell overlay (OVERLAY layer, full monitor, no keyboard) running the
three.js / three-vrm page in WebKitGTK 6.

- The page reports her body box; it becomes the surface's input region, which Hyprland honours for
  layer surfaces, so clicks anywhere else go to the windows below.
- Platforms (window tops) come from Hyprland IPC: re-queried on events, polled while she stands on
  a window (0.57 has no move/resize event).
- Settings live in ~/.config/alice/settings.toml and reload when saved.
- Logs JSON lines (start, evt, rect, stats, error) to ~/.local/state/alice/alice.jsonl or $ALICE_LOG.

Run it through ./alice (systemd user unit), not directly: see run.py for the environment it needs."""
import json, os, signal, sys, time, urllib.parse

import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Gdk', '4.0')
gi.require_version('Gtk4LayerShell', '1.0')
gi.require_version('WebKit', '6.0')
from gi.repository import Gtk, Gdk, Gio, GLib, Gtk4LayerShell as LS, WebKit  # noqa: E402
import cairo  # noqa: E402

from . import settings as cfg, world  # noqa: E402
from .hypr import Hypr  # noqa: E402
from .tray import Tray  # noqa: E402

WEB = os.path.join(cfg.ROOT, 'app', 'web')
# socket2 events after which the platforms may have changed
WORLD_EVENTS = {'openwindow', 'closewindow', 'movewindow', 'movewindowv2', 'changefloatingmode', 'workspace',
                'workspacev2', 'focusedmon', 'focusedmonv2', 'fullscreen', 'activewindowv2', 'pin', 'minimized',
                'togglegroup', 'moveintogroup', 'moveoutofgroup', 'activespecial', 'activespecialv2',
                'monitoradded', 'monitorremoved', 'monitoraddedv2', 'monitorremovedv2', 'configreloaded'}


class Log:
    def __init__(self):
        path = os.environ.get('ALICE_LOG')
        if not path:
            os.makedirs(cfg.STATE_DIR, mode=0o700, exist_ok=True)
            path = os.path.join(cfg.STATE_DIR, 'alice.jsonl')
            if os.path.exists(path):
                os.replace(path, path + '.1')        # keep the previous run
        self.path = path
        self.f = open(path, 'a', buffering=1)
        self.t0 = time.time()

    def __call__(self, type_, **kw):
        self.f.write(json.dumps({'t': round(time.time() - self.t0, 3), 'type': type_, **kw}) + '\n')


class Alice:
    def __init__(self, app):
        self.app = app
        self.log = Log()
        self.settings, errors = cfg.load()
        for e in errors:
            self.log('error', where='settings', msg=e)
        self.visible = True                # the user's choice (tray)
        self.auto_hidden = False           # hidden by her while a fullscreen app runs
        self.paused = False
        self.page_ready = False
        self.standing = 'floor'            # platform id she stands on, None in the air
        self.screencast_seen = 0.0
        self.screencast = False
        self.screencast_timer = 0
        self.screencast_last = False             # value of the last screencast event
        self.world_key = None
        self.clients_raw = None
        self.monitor = None
        self.monitor_name = None
        self.floating = set()
        self.poll_id = 0
        self.poll_ms = 0
        self.refresh_id = 0
        self.hypr = Hypr()

        css = Gtk.CssProvider()
        css.load_from_string('window, window.background { background: transparent; }')
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), css, 800)
        self.win = win = Gtk.ApplicationWindow(application=app, title='alice', decorated=False)
        LS.init_for_window(win)
        LS.set_namespace(win, 'alice')
        LS.set_layer(win, LS.Layer.OVERLAY)
        for edge in (LS.Edge.TOP, LS.Edge.BOTTOM, LS.Edge.LEFT, LS.Edge.RIGHT):
            LS.set_anchor(win, edge, True)
        LS.set_exclusive_zone(win, -1)      # cover the bar area too; her physics keeps her below it
        LS.set_keyboard_mode(win, LS.KeyboardMode.NONE)
        self.pick_monitor()

        ucm = WebKit.UserContentManager()
        ucm.register_script_message_handler('alice', None)
        ucm.connect('script-message-received::alice', self.on_message)
        self.web = WebKit.WebView(user_content_manager=ucm)
        self.web.set_background_color(Gdk.RGBA(red=0, green=0, blue=0, alpha=0))
        s = self.web.get_settings()
        s.set_allow_file_access_from_file_urls(True)
        s.set_enable_webgl(True)
        s.set_hardware_acceleration_policy(WebKit.HardwareAccelerationPolicy.ALWAYS)
        s.set_enable_write_console_messages_to_stdout(True)
        # WebKit paces rendering "near 60" (144 Hz -> 72) and halves that in the power-saver profile
        # (-> 36). Off: 144 (72 in power-saver); the page picks its own rate below that.
        feats = WebKit.Settings.get_all_features()
        for i in range(feats.get_length()):
            f = feats.get(i)
            if f.get_identifier() == 'PreferPageRenderingUpdatesNear60FPS':
                s.set_feature_enabled(f, False)
        self.web.connect('web-process-terminated', lambda _w, r: self.log('error', where='webprocess', msg=str(r)))
        win.set_child(self.web)
        win.connect('map', lambda _w: self.set_region(None))

        self.load_page()
        self.log('start', host='alice', pid=os.getpid(),
                 webkit=f'{WebKit.get_major_version()}.{WebKit.get_minor_version()}.{WebKit.get_micro_version()}',
                 gtk=f'{Gtk.get_major_version()}.{Gtk.get_minor_version()}', settings=cfg.user_path(),
                 egl=os.environ.get('__EGL_VENDOR_LIBRARY_FILENAMES'))
        win.present()

        self.hypr.listen(self.on_hypr_event)
        self.refresh_world()
        self.set_poll()
        self.tray = Tray(self, self.log) if self.settings['tray']['enabled'] else None
        self.watch_settings()
        secs = float(os.environ.get('ALICE_SECONDS') or 0)
        if secs > 0:
            GLib.timeout_add(int(secs * 1000), self.quit)

    # --- monitor ---
    def pick_monitor(self):
        try:
            mons = self.hypr.json('monitors')
        except (OSError, ValueError) as e:
            self.log('error', where='monitors', msg=str(e)); mons = []
        self.monitor = next((m for m in mons if m.get('focused')), mons[0] if mons else None)
        if not self.monitor:
            return
        self.monitor_name = self.monitor['name']
        gmons = Gdk.Display.get_default().get_monitors()
        for i in range(gmons.get_n_items()):
            gm = gmons.get_item(i)
            if gm.get_connector() == self.monitor['name']:
                LS.set_monitor(self.win, gm)

    # --- page ---
    def model_url(self, fallback):
        """file:// URL of the configured model; if the file is missing, log it and use `fallback`."""
        path = cfg.model_path(self.settings)
        if os.path.isfile(path):
            return 'file://' + path
        self.log('error', where='settings', msg=f'avatar.model not found: {path} (keeping {fallback})')
        return fallback

    def load_page(self):
        self.model = self.model_url('file://' + os.path.join(cfg.ROOT, 'models', 'samples', 'VRM1_Constraint_Twist_Sample.vrm'))
        boot = {'settings': self.settings, 'model': self.model}
        q = urllib.parse.urlencode({'boot': json.dumps(boot)})
        self.page_ready = False
        self.web.load_uri('file://' + os.path.join(WEB, 'index.html') + '?' + q)

    def send(self, type_, **data):
        if not self.page_ready:
            return
        js = f'aliceReceive({json.dumps({"type": type_, **data})})'
        self.web.evaluate_javascript(js, -1, None, None, None, None, None)

    def on_message(self, _ucm, value):
        try:
            msg = json.loads(value.to_string())
        except (ValueError, TypeError) as e:
            self.log('error', where='message', msg=str(e)); return
        kind = msg.pop('type', '')
        if kind == 'rect':
            self.set_region(msg)
            self.log('rect', **msg)
        elif kind == 'ready':
            self.page_ready = True
            self.log('evt', kind='ready', **msg)
            self.world_key = None
            self.refresh_world()
            self.send('screencast', active=self.screencast)
            if self.paused:
                self.send('command', name='pause')
        elif kind == 'evt':
            k = msg.get('kind')
            if k == 'mousemove' and not self.settings['debug']['log_mouse']:
                return
            if k == 'land':
                self.standing = msg.get('platform')
                self.set_poll()
            elif k in ('fall', 'dragstart'):
                self.standing = None
                self.set_poll()
            self.log('evt', **msg)
        elif kind in ('stats', 'error'):
            self.log(kind, **msg)

    def set_region(self, r):
        surf = self.win.get_surface()
        if not surf:
            return
        if r is None or not self.shown:
            surf.set_input_region(cairo.Region())
            return
        surf.set_input_region(cairo.Region(cairo.RectangleInt(
            int(r['x']), int(r['y']), max(1, int(r['width'])), max(1, int(r['height'])))))

    # --- Hyprland ---
    def on_hypr_event(self, name, data):
        if name in ('screencast', 'screencastv2'):
            # Recorders using wlr-screencopy (wf-recorder) send 1/0 around every captured frame;
            # portal shares send 1 at the start and 0 at the end. Any 1 in the last 1.5 s = active.
            # Called per captured frame, so keep it to a timestamp and at most one pending timer.
            if name == 'screencast':
                on = data.startswith('1')
                if on:
                    self.screencast_seen = time.monotonic()
                if on != self.screencast_last:
                    self.screencast_last = on
                    if on != self.screencast:
                        self.check_screencast()
            return
        if name in WORLD_EVENTS and not self.refresh_id:
            if name in ('focusedmon', 'focusedmonv2', 'monitoradded', 'monitorremoved', 'monitoraddedv2',
                        'monitorremovedv2', 'workspace', 'workspacev2', 'activespecial', 'activespecialv2', 'configreloaded'):
                self.monitor = None              # re-read the monitor too
            self.refresh_id = GLib.timeout_add(30, self._refresh_soon)

    def check_screencast(self):
        active = self.screencast_last or time.monotonic() - self.screencast_seen < 1.5
        if active != self.screencast:
            self.screencast = active
            self.log('evt', kind='screencast', active=active)
            self.send('screencast', active=active)
        if active and not self.screencast_timer:
            self.screencast_timer = GLib.timeout_add(500, self._screencast_tick)

    def _screencast_tick(self):
        self.screencast_timer = 0
        self.check_screencast()
        return False

    def _refresh_soon(self):
        self.refresh_id = 0
        self.refresh_world()
        return False

    def refresh_world(self):
        try:
            if self.monitor is None:
                mons = self.hypr.json('monitors')
                self.monitor = next((m for m in mons if m['name'] == self.monitor_name), None) or \
                    next((m for m in mons if m.get('focused')), mons[0])
                self.monitor_name = self.monitor['name']
                self.clients_raw = None
            raw = self.hypr.request('j/clients')
        except (OSError, ValueError, IndexError) as e:
            self.log('error', where='hypr', msg=str(e)); return
        if raw == self.clients_raw and self.world_key is not None:
            return
        self.clients_raw = raw
        w = world.build(json.loads(raw), self.monitor, self.settings, self.settings['avatar']['height'])
        key = json.dumps(w, sort_keys=True)
        self.set_auto_hidden(bool(w['fullscreen']) and self.settings['behavior']['hide_on_fullscreen'])
        if key != self.world_key:
            self.world_key = key
            self.floating = {p['id'] for p in w['platforms'] if p['floating']}
            self.send('world', world=w)
            self.log('evt', kind='world', platforms=len(w['platforms']), top=w['top'], fullscreen=w['fullscreen'])
        self.set_poll()

    def set_poll(self):
        """Poll fast only while she stands on a floating window (it can be dragged without events)."""
        st = self.standing
        if not self.shown or self.paused:
            ms = 0                       # events alone bring her back (fullscreen>>, workspace>>, closewindow>>)
        elif st and st != 'floor' and st in getattr(self, 'floating', ()):
            ms = 100
        elif st and st != 'floor':
            ms = 500
        else:
            ms = 1000
        if ms == self.poll_ms:
            return
        if self.poll_id:
            GLib.source_remove(self.poll_id)
            self.poll_id = 0
        self.poll_ms = ms
        if ms:
            self.poll_id = GLib.timeout_add(ms, lambda: (self.refresh_world(), True)[1])

    # --- settings ---
    def watch_settings(self):
        self.mon_settings = Gio.File.new_for_path(cfg.user_path()).monitor_file(Gio.FileMonitorFlags.WATCH_MOVES, None)
        self.settings_timer = 0

        def changed(*_a):
            if self.settings_timer:
                GLib.source_remove(self.settings_timer)
            self.settings_timer = GLib.timeout_add(250, lambda: (self.reload_settings(), False)[1])
        self.mon_settings.connect('changed', changed)

    def reload_settings(self):
        self.settings_timer = 0
        old = self.settings
        self.settings, errors = cfg.load()
        for e in errors:
            self.log('error', where='settings', msg=e)
        self.log('evt', kind='settings-reloaded', errors=len(errors))
        if old['avatar']['height'] != self.settings['avatar']['height'] or old['physics'] != self.settings['physics']:
            self.world_key = None
            self.clients_raw = None
        self.model = self.model_url(self.model)
        self.send('settings', settings=self.settings, model=self.model)
        self.refresh_world()

    # --- visibility: the user's tray choice, and hiding while a fullscreen app runs ---
    @property
    def shown(self):
        return self.visible and not self.auto_hidden

    def apply_visibility(self, refresh=True):
        self.send('command', name='shown' if self.shown else 'hidden')
        self.win.set_visible(self.shown)        # unmapped: Hyprland and the GPU do no work for her
        if self.shown and refresh:
            self.refresh_world()
        self.set_poll()
        if self.tray:
            self.tray.changed()

    def set_auto_hidden(self, on):
        if on == self.auto_hidden:
            return
        self.auto_hidden = on
        self.log('evt', kind='fullscreen-hide', hidden=on)
        GLib.idle_add(lambda: (self.apply_visibility(), False)[1])

    # --- tray actions ---
    def toggle_visible(self):
        self.visible = not self.visible
        self.apply_visibility()

    def do(self, what):
        """Ask her to do something now (tray "Do" menu)."""
        if not self.visible:
            self.toggle_visible()
        self.log('evt', kind='do', what=what)
        self.send('command', name='do', what=what)

    def toggle_pause(self):
        self.paused = not self.paused
        self.send('command', name='pause' if self.paused else 'resume')
        self.set_poll()
        if self.tray:
            self.tray.changed()

    def reset(self):
        if not self.visible:
            self.toggle_visible()
        self.send('command', name='reset')

    def open_settings(self):
        Gio.AppInfo.launch_default_for_uri('file://' + cfg.user_path(), None)

    def quit(self):
        self.log('quit')
        self.app.quit()
        return False


def main():
    app = Gtk.Application(application_id='dev.alice.companion', flags=Gio.ApplicationFlags.NON_UNIQUE)
    app.connect('activate', lambda a: setattr(a, 'alice', Alice(a)))
    for sig in (signal.SIGINT, signal.SIGTERM):
        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, sig, lambda: (app.quit(), False)[1])
    app.run([])
    sys.exit(0)
