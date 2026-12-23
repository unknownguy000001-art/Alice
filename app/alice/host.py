"""Alice host: a GTK4 layer-shell overlay (OVERLAY layer, full monitor, no keyboard except while the settings
panel is open) running the
three.js / three-vrm page in WebKitGTK 6.

- The page reports her body box; it becomes the surface's input region, which Hyprland honours for
  layer surfaces, so clicks anywhere else go to the windows below.
- The desktop's geometry (monitors, windows, the bar's layer) comes from Hyprland IPC: re-read at once
  on socket2 events, and polled for moves/resizes, which 0.57 has no event for: 20 Hz while she is on a
  floating window (it can be dragged under her), 10 Hz while the cursor moves (a window may be dragged or
  resized), slower otherwise. A poll costs ~0.1 ms of IPC.
- Settings live in ~/.config/alice/settings.toml and reload when saved.
- Logs JSON lines (start, evt, rect, stats, error) to ~/.local/state/alice/alice.jsonl or $ALICE_LOG. Never a window's
  title, a song's or a notification's text: see Log and senses.py.

Run it through ./alice (systemd user unit), not directly: see run.py for the environment it needs."""
import json, os, re, shlex, signal, sys, threading, time, traceback, urllib.parse

import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Gdk', '4.0')
gi.require_version('Gtk4LayerShell', '1.0')
gi.require_version('WebKit', '6.0')
from gi.repository import Gtk, Gdk, Gio, GLib, Gtk4LayerShell as LS, WebKit  # noqa: E402
import cairo  # noqa: E402

from . import laptop, media, memory, models, noctalia, panel, reactions, senses, settings as cfg, sound, timers, world  # noqa: E402
from .hypr import Hypr  # noqa: E402
from .mind import Mind  # noqa: E402
from .parts import NAMES as PARTS, Parts  # noqa: E402
from .tray import Tray  # noqa: E402
from .idle import IdleWatch  # noqa: E402

WEB = os.path.join(cfg.ROOT, 'app', 'web')
# socket2 events after which the platforms may have changed
WORLD_EVENTS = {'openwindow', 'closewindow', 'movewindow', 'movewindowv2', 'changefloatingmode', 'workspace',
                'workspacev2', 'focusedmon', 'focusedmonv2', 'fullscreen', 'activewindowv2', 'pin', 'minimized',
                'togglegroup', 'moveintogroup', 'moveoutofgroup', 'activespecial', 'activespecialv2',
                'monitoradded', 'monitorremoved', 'monitoraddedv2', 'monitorremovedv2', 'configreloaded',
                'openlayer', 'closelayer', 'changefloatingmode', 'resizewindow'}


class Log:
    """Her log. Two things keep private texts out of it: a senses.Private is written as "(private)", and error lines and
    printed tracebacks, whose text comes from somewhere else, are searched for every title she has seen lately."""
    def __init__(self):
        self.secrets = senses.Secrets()
        path = os.environ.get('ALICE_LOG')
        if not path:
            os.makedirs(cfg.STATE_DIR, mode=0o700, exist_ok=True)
            path = os.path.join(cfg.STATE_DIR, 'alice.jsonl')
            if os.path.exists(path):
                os.replace(path, path + '.1')        # keep the previous run
        self.path = path
        self.f = open(path, 'a', buffering=1)
        self.t0 = time.time()
        self.errors, self.last_error, self.raised = 0, None, {}

    def exception(self, typ, e, tb):
        """sys.excepthook: an exception nobody caught, in any callback. Printed (alice.out) and in this log, the first
        time it happens at that place; after that it is only counted."""
        f = (traceback.extract_tb(tb) or [None])[-1]
        at = f'{os.path.basename(f.filename)}:{f.lineno} {f.name}' if f else '?'
        key = (at, typ.__name__, str(e))
        self.raised[key] = self.raised.get(key, 0) + 1
        if self.raised[key] == 1:
            print(self.secrets.clean(''.join(traceback.format_exception(typ, e, tb))), end='', file=sys.stderr, flush=True)
            self('error', where='host', msg=f'{typ.__name__}: {e}', at=at)

    def __call__(self, type_, **kw):
        if type_ == 'error':
            kw = {k: v if k in ('where', 'at') else self._clean(v) for k, v in kw.items()}
            self.errors += 1
            self.last_error = f"{kw.get('where', '')}: {kw.get('msg', '')} {kw.get('at', '')}".strip()
        self.f.write(json.dumps({'t': round(time.time() - self.t0, 3), 'type': type_, **kw}, default=self.plain) + '\n')

    def _clean(self, v):
        if isinstance(v, str):
            return self.secrets.clean(v)
        return {k: self._clean(x) for k, x in v.items()} if isinstance(v, dict) else [self._clean(x) for x in v] if isinstance(v, (list, tuple)) else v

    @staticmethod
    def plain(x):
        if isinstance(x, senses.Private):
            return str(x)
        raise TypeError(f'{type(x).__name__} can not be logged')


CONTROL_PATH = '/dev/alice/Control'
CONTROL_XML = '''<node><interface name="dev.alice.Control">
  <method name="Toggle"/>
  <method name="Stop"/>
  <method name="Do"><arg type="s" name="what" direction="in"/></method>
  <method name="Status"><arg type="s" name="json" direction="out"/></method>
</interface></node>'''


def control_name(unit):
    return 'dev.alice.' + re.sub(r'[^A-Za-z0-9_]', '_', unit)


def control_command(unit, method, *args):
    return ' '.join(['gdbus', 'call', '--session', '--dest', control_name(unit), '--object-path', CONTROL_PATH,
                     '--method', f'dev.alice.Control.{method}', *args])


class Alice:
    def __init__(self, app):
        self.app = app
        self.log = Log()
        sys.excepthook = self.log.exception
        self.settings, errors = cfg.load()
        for e in errors:
            self.log('error', where='settings', msg=e)
        if cfg.load.added:
            self.log('evt', kind='settings-upgraded', added=cfg.load.added)
        self.visible = True                # the user's choice (tray, hotkey)
        self.auto_hidden = False           # hidden by her while a fullscreen video/game runs
        self.hide_reason = None            # why ('video:mpv', 'game:steam_app_1', ...)
        self.hide_window = None            # the fullscreen window that hides her
        self.override = None               # hotkey pressed over that window: stay shown while it is fullscreen
        self.fullscreen = []               # addresses of fullscreen windows on her monitor
        self.players = media.Players(self.on_player, self.log.secrets, self.log)      # the media players (MPRIS), never waited for
        self.notes = media.Notifications(self.on_notification, self.log)               # notifications: their app and urgency only
        self.note_corner = 'top_right'     # where Noctalia shows them (asked again with each one)
        unit = os.environ.get('ALICE_UNIT', 'alice')
        self.sound = sound.Sound(self, cfg.ROOT, 'Alice' if unit == 'alice' else 'Alice (test)')    # her own stream in the mixer
        self.own_mute = self.own_vol = None; self.vol_id = 0; self.vol_seen = None    # what the mixer says about her stream
        self.music_proc = None; self.music_in = None; self.music_id = 0; self.music_on = False
        self.ear = None; self.ear_idx = None; self.tier = 'none'; self.ear_fails = []     # listening to the music (listen.py, round 3.6)
        self.heard = {}                                 # what her ear said last (numbers only: loudness, beat, ...)
        self.focusing = False                           # a focus session's work time (round 3.7): she reacts as in Focus, makes no sounds
        self.timers = timers.Timers(self, os.path.join(os.path.dirname(cfg.user_path()), 'alarms.toml'))
        self.missed_list = []                           # missed alarms to tell, as soon as her page is there
        self.big = False; self.saver = False
        self.rect = None                   # her input box (the page reports it)
        self.panel_open = False; self.panel_rect = None; self.panel_want = None    # the settings panel, in the page
        self.settings_text = None          # the settings file as last read
        self.idle_watch = IdleWatch(self.on_idle, self.log)
        self.away_watch = IdleWatch(self.on_away, self.log)
        self.aware_shown = False; self.aware_id = 0; self.power_id = 0      # (the Awareness tab's live list is on the screen)
        self.senses = senses.Senses(self.settings, self.on_sense, lambda ms, fn: GLib.timeout_add(ms, lambda: (fn(), False)[1]), self.aware_soon, self.log.secrets)
        self.mind = Mind(self)             # the chat box and who answers in it
        self.parts = None                  # voice, control, corner, ... (parts/), once everything else is there
        self.hotkey = None                 # the key combo we bound in Hyprland (runtime only)
        self.paused = False
        self.page_ready = False
        self.crashes = []                  # when her page crashed lately (page_died)
        self.crashed = 0                   # ... and how often since she started
        self.off = False                   # it crashed too often: she stays off until you ask for her
        self.last_stats = {}               # her last 'stats' message: where she is, for coming back after a crash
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
        self.cursor_id = 0
        self.cursor_last = None
        self.bar_vis = None                      # is the bar shown (Noctalia; None: not running, or not known yet)
        self.bar_top = None; self.bar_settles = 0.0; self.bar_size = 0; self.bar_misses = 0; self.bar_asking = False
        self.tray = None
        self.world_at = None; self.worlds = 0    # when the desktop was last read without trouble; how many times it had changed
        self.beat_at = None; self.late = 0.0; self.late_at = 0; self.stalls = 0
        self.hypr = Hypr()

        css = Gtk.CssProvider()
        css.load_from_string('window.alice-overlay, window.alice-overlay.background { background: transparent; }')
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), css, 800)
        self.win = win = Gtk.ApplicationWindow(application=app, title='alice', decorated=False)
        win.add_css_class('alice-overlay')      # transparent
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
        self.web.connect('web-process-terminated', lambda _w, r: self.page_died(str(r)))
        win.set_child(self.web)
        win.connect('map', lambda _w: self.update_region())
        self.ghost = os.environ.get('ALICE_GHOST') == '1'       # tests nobody has to watch: drawn, but too faint to see, and no clicks
        if self.ghost:
            win.set_opacity(0.004)                              # (0 would stop her frames)

        self.load_page()
        self.log('start', host='alice', pid=os.getpid(),
                 webkit=f'{WebKit.get_major_version()}.{WebKit.get_minor_version()}.{WebKit.get_micro_version()}',
                 gtk=f'{Gtk.get_major_version()}.{Gtk.get_minor_version()}', settings=cfg.user_path(),
                 egl=os.environ.get('__EGL_VENDOR_LIBRARY_FILENAMES'))
        win.present()

        self.app.connect('shutdown', lambda _a: self.unbind_hotkey())
        self.on_ac = True
        self.reactions = []
        for part in (self.load_reactions, self.own_control, self.start_tray, self.start_world, self.watch_settings, self.bind_hotkey,
                     self.start_power, self.set_cursor_poll, self.start_media, self.start_sound, self.watch_music, self.watch_idle, self.start_beat, self.start_memory,
                     self.timers.start, self.start_parts):
            try:                                 # each on its own: one that fails never takes the others with it
                part()
            except Exception:  # noqa: BLE001
                self.log.exception(*sys.exc_info())
        secs = float(os.environ.get('ALICE_SECONDS') or 0)
        if secs > 0:
            GLib.timeout_add(int(secs * 1000), self.quit)

    def start_parts(self):
        self.senses.screen.start()
        self.parts = Parts(self)
        if self.page_ready:
            self.parts.tell('page')

    def start_tray(self):
        if self.settings['tray']['enabled']:
            self.tray = Tray(self, self.log)

    def start_world(self):
        self.hypr.listen(self.on_hypr_event)
        self.bar_tick()
        GLib.timeout_add(self.BAR_POLL_MS, self.bar_tick)
        self.set_poll()
        self.refresh_world()

    def start_power(self):
        self.on_ac = laptop.read_power()['charger']
        self._power_tick()
        GLib.timeout_add_seconds(15, self._power_tick)
        laptop.watch_power(self.power_soon)           # plugged in or out: at once

    # --- is the main loop alive? ---
    # Everything here shares one thread: whatever waits in it stops the tray, the windows and her input region.
    BEAT_MS, STALL = 100, 0.4

    def start_beat(self):
        self.beat_at = time.monotonic()
        GLib.timeout_add(self.BEAT_MS, self._beat)

    def _beat(self):
        now = time.monotonic()
        late, self.beat_at = now - self.beat_at - self.BEAT_MS / 1000, now
        if late > self.late:
            self.late, self.late_at = late, round(time.time() - self.log.t0, 1)
        if late > self.STALL:
            self.stalls += 1
            self.log('evt', kind='stall', seconds=round(late, 2))
        return True

    # --- her memory, once a minute in her log (so that the next question about it can be answered from there) ---
    MEMORY_S = 60

    def start_memory(self):
        GLib.timeout_add_seconds(self.MEMORY_S, self._memory_tick)

    def _memory_tick(self):
        def work():                                # (a thread: it takes about 50 ms, the main loop must not wait)
            try:
                m = memory.read(os.getpid())
            except Exception:  # noqa: BLE001
                GLib.idle_add(lambda e=sys.exc_info(): (self.log.exception(*e), False)[1]); return
            GLib.idle_add(lambda: (self.log('memory', **m, height=self.settings['avatar']['height'], model=os.path.basename(self.model)), False)[1])
        threading.Thread(target=work, daemon=True).start()
        return True

    def status(self):
        """What works right now (D-Bus Status, ./alice check, tools/hosttest.py)."""
        w, now = getattr(self, 'last_world', None) or {}, time.monotonic()
        return {'pid': os.getpid(), 'page': self.page_ready, 'off': self.off, 'crashes': self.crashed, 'shown': self.shown, 'paused': self.paused,
                'tray': bool(self.tray and self.tray.registered), 'tray_wanted': bool(self.settings['tray']['enabled']),
                'world_age': None if self.world_at is None else round(now - self.world_at, 2), 'worlds': self.worlds,
                'windows': [x['id'] for x in w.get('windows', [])], 'platforms': len(w.get('platforms', [])), 'ws': w.get('ws'),
                'panel': self.panel_open, 'keyboard': LS.get_keyboard_mode(self.win).name, 'focus': self.win.is_active(), 'region': len(self.region()),
                'bar': bool(w.get('bar')), 'on': self.standing, 'late': round(self.late, 3), 'late_at': self.late_at, 'stalls': self.stalls,
                'senses': {'now': self.senses.now(), 'recent': self.senses.recent(20), 'count': len(self.senses.events)},
                'timers': self.timers.view(), 'mind': {'open': self.mind.open, **self.mind.view()},
                'music': {'playing': self.music_on, 'tier': self.tier, 'ear': bool(self.ear), 'on': self.ear_idx, 'heard': self.heard},
                'sound': {'player': bool(self.sound.proc), 'stream': self.sound.pid, 'kinds': len(self.sound.files), 'silent': self.sound.silent,
                          'pack': self.sound.pack, 'mine': sorted(self.sound.choices), 'converting': len(self.sound.converting)},
                'parts': self.parts.tell('status') if self.parts else {}, 'cloth': self.last_stats.get('cloth'), 'errors': self.log.errors + sum(n - 1 for n in self.log.raised.values()), 'last_error': self.log.last_error}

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

    def load_page(self, back=None):
        """back: after a crash, where she was ({at, state, platform}); the model stays the one she has on."""
        if not back and self.settings['avatar'].get('random_model'):
            import random
            ms = cfg.models()
            if ms:
                self.settings['avatar']['model'] = random.choice(ms)[0]    # this run only; the file keeps yours
                self.own_model_settings()
        if not back:
            self.model = self.model_url('file://' + os.path.join(cfg.ROOT, 'models', 'samples', 'VRM1_Constraint_Twist_Sample.vrm'))
        boot = {'settings': self.settings, 'model': self.model, **({'back': back} if back else {})}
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
            self.rect = msg
            self.update_region()
            self.log('rect', **msg)
        elif kind == 'mind':
            self.mind.heard(msg)
        elif kind in PARTS:
            if self.parts and hasattr(self.parts.get(kind), 'heard'):
                self.parts.get(kind).heard(msg)
        elif kind == 'ready':
            self.page_ready = True
            self.log('evt', kind='ready', **msg)
            self.world_key = None
            self.refresh_world()
            self.send('screencast', active=self.screencast)
            self.send('power', ac=self.on_ac, full=self.full_life())
            self.send('reactions', list=self.reactions)
            if self.music_on:
                self.send('music', playing=True, tier=self.tier, bpm=self.bpm())
            self.send('timers', **self.timers.view())
            if self.focusing:
                self.send('focus', on=True, start=False)
            if self.timers.ringing:
                self.send('ring', on=True, what=self.timers.ringing['what'])
            for kind, clock in self.missed_list:
                self.send('missed', what=kind, clock=clock)
            self.missed_list = []
            if self.big:
                self.send('bigscreen', on=True, saver=self.saver)
            self.first_run_hint()
            if self.panel_want is not None:
                self.open_panel(self.panel_want)
            if self.paused:
                self.send('command', name='pause')
            if not self.shown:
                self.send('command', name='hidden')
            if self.parts:
                self.parts.tell('page')
        elif kind == 'shown':                          # she reacted to what is on the screen (react.js)
            self.senses.screen.shown(self.mind, msg.get('kind', ''), msg.get('n'))
        elif kind == 'evt':
            k = msg.get('kind')
            if k == 'mousemove' and not self.settings['debug']['log_mouse']:
                return
            self.log('evt', **msg)
            self.mind.touched(msg)
        elif kind == 'sound':
            k = msg.get('kind')
            if k in sound.KINDS and k not in sound.ALARMS:
                why = self.sound.play(k)
                self.log('evt', kind='sound', what=k, **({'not': why} if why else {}))
        elif kind == 'dismiss':                       # a click on her while an alarm rings
            why = self.timers.dismiss('click')
            if why:
                self.log('evt', kind='ring-not-stopped', why=why)
        elif kind == 'picture' and msg.get('film'):
            self.save_film(msg.get('data', ''), msg['film'])
        elif kind == 'picture':
            self.save_picture(msg.get('data', ''))
        elif kind == 'menu':
            self.show_menu(int(msg.get('x', 0)), int(msg.get('y', 0)))
        elif kind == 'set':
            # you changed a setting (the panel, the mouse wheel over her); show: then she shows it
            if self.change([(msg.get('section'), msg.get('key'), msg.get('value'))]) and msg.get('show'):
                self.do(msg['show'])
        elif kind == 'set-many':
            self.change([tuple(c) for c in msg.get('changes', []) if len(c) == 3])
        elif kind == 'panel':
            if msg.get('open') and self.shown:
                self.panel_opened()
            else:
                self.panel_closed()
        elif kind == 'panelrect':
            if self.panel_open:
                self.panel_rect = msg
                self.update_region()
        elif kind == 'panel-do':
            self.panel_do(msg.get('name'), msg.get('what'))
        elif kind == 'portrait':
            self.save_portrait(msg.get('path', ''), msg.get('data', ''))
        elif kind == 'attach':
            # the platform she is on, hangs from, climbs, or flies to (the poll rate depends on it)
            self.standing = msg.get('platform')
            self.set_poll()
        elif kind in ('stats', 'error'):
            if kind == 'stats':
                self.last_stats = msg
            self.log(kind, **msg)

    def region(self):
        """Where clicks are hers: her box, and the settings panel and the chat box while they are open. Everywhere else they go through."""
        rects = [self.rect, self.panel_rect if self.panel_open else None, self.mind.rect, *(self.parts.rects() if self.parts else ())] if self.shown and not self.ghost else []
        return [cairo.RectangleInt(int(r['x']), int(r['y']), max(1, int(r['width'])), max(1, int(r['height']))) for r in rects if r]

    def update_region(self):
        surf = self.win.get_surface()
        if surf:
            surf.set_input_region(cairo.Region(self.region()))

    # --- the settings panel (panel.py says what is on it, web/js/panel.js draws it) ---
    # The page opens and closes it and tells us; only then do we give the surface the panel's rectangle and keyboard
    # focus ON_DEMAND (you click into it, like any window; never EXCLUSIVE, which would lock the keyboard away from
    # every other app). Closing takes both back at once, also when she is hidden or the page dies.
    def open_panel(self, tab=''):
        if not self.page_ready:
            self.panel_want = tab or ''             # (still loading: as soon as she is there)
            return
        self.panel_want = None
        if not self.shown:
            self.hotkey_pressed()                   # you asked for it: show her, also over a fullscreen video
        self.send('panel', panel=panel.build(self.state_clips), state=self.panel_state(), root=cfg.ROOT, tab=tab or None)

    def panel_opened(self):
        if not self.panel_open:
            self.panel_open = True
            self.keyboard()
            self.log('evt', kind='panel', open=True)

    def keyboard(self):
        """The keyboard only while the panel or the chat box is open: something to type into."""
        on = self.panel_open or self.mind.open
        LS.set_keyboard_mode(self.win, LS.KeyboardMode.ON_DEMAND if on else LS.KeyboardMode.NONE)
        if on:
            self.web.grab_focus()

    def panel_closed(self):
        if self.panel_open:
            self.panel_open = False
            self.keyboard()
            self.log('evt', kind='panel', open=False)
        self.panel_rect = None
        self.aware_shown = False
        self.update_region()

    # --- what she notices (senses.py) ---
    def on_sense(self, e):
        """To her body, which decides whether she shows it (web/js/react.js). Without a title: she has no use for one there."""
        mind = {'mind': True} if e.get('what') == 'away' and not e.get('value') and self.mind.first_words.greets(e) else {}       # (then the words are her mind's)
        self.send('sense', event={**{k: v for k, v in e.items() if k != 'title'}, **mind}, quiet=self.senses.is_quiet())
        if self.page_ready:
            self.mind.life.noticed(e)
        if self.parts:
            self.parts.tell('sense', e)

    def aware_soon(self):
        """The live list on the Awareness tab, while it is on the screen."""
        if self.aware_shown and not self.aware_id:
            self.aware_id = GLib.timeout_add(100, self._aware_send)

    def _aware_send(self):
        self.aware_id = 0
        if self.aware_shown:
            self.send('aware', **self.senses.view(), ear=self.ear_view())
        return False

    def ear_view(self):
        """what her ear hears now, for the live list (numbers only)"""
        if not self.music_on:
            return None
        if not self.ear:
            return {'tier': self.tier, 'listen': False}
        return {'tier': self.tier, 'listen': True, 'bpm': self.bpm(), 'speech': (self.heard or {}).get('speech', 0) >= 0.5}

    def aware_show(self, on):
        self.aware_shown = bool(on)
        self.aware_soon()

    def load_reactions(self, watch=True):
        """app/defaults/reactions.toml with your own file over it; read again when you save yours."""
        seen = {}
        self.reactions, problems = reactions.load(lambda s: seen.setdefault(s, self.state_clips(s)))
        for p in problems:
            self.log('error', where='reactions', msg=p)
        missing = [r['missing'] for r in self.reactions if r.get('missing')]
        self.log('evt', kind='reactions', count=len(self.reactions), problems=len(problems), **({'clips_not_there': sorted(set(missing))} if missing else {}))
        if problems and self.panel_open:
            self.send('note', text=f'Her reactions file: {problems[0]}', keys=[])
        self.send('reactions', list=self.reactions)
        if watch:
            self.mon_reactions = Gio.File.new_for_path(reactions.user_path()).monitor_file(Gio.FileMonitorFlags.WATCH_MOVES, None)
            self.reactions_timer = 0

            def changed(*_a):
                if self.reactions_timer:
                    GLib.source_remove(self.reactions_timer)
                self.reactions_timer = GLib.timeout_add(250, lambda: (setattr(self, 'reactions_timer', 0), self.load_reactions(False), False)[2])
            self.mon_reactions.connect('changed', changed)

    def on_away(self, away):
        self.senses.away(away, float(self.settings['awareness']['away_minutes']) * 60)

    # --- her page crashes: she comes back by herself, where she was, with the model she has on ---
    CRASHES, CRASH_S = 3, 300             # this many within so many seconds: something is really wrong, she stays off
    GONE = {'en': ('Alice crashed', 'It happened 3 times in 5 minutes, so she stays off. Her icon in the bar > Bring her back, or ./alice restart.'),
            'ja': ('アリスが落ちました', '5分間に3回落ちたので、お休みしています。バーのアイコン > Bring her back、または ./alice restart で戻ります。')}

    def page_died(self, why):
        """Her page has crashed: nothing is drawn any more, so no clicks and no keys may stay with it."""
        self.crashed += 1
        self.log('evt', kind='page-crashed', why=why, count=self.crashed)       # (not an error line: she comes back from it)
        self.page_ready, self.rect = False, None
        self.mind.page_gone()
        self.panel_closed(); self.keyboard()
        now = time.monotonic()
        self.crashes = [t for t in self.crashes if now - t < self.CRASH_S] + [now]
        if len(self.crashes) < self.CRASHES:
            GLib.timeout_add(300, lambda: (self.come_back(), False)[1])
            return
        self.off = True
        self.log('evt', kind='stays-off', crashes=len(self.crashes))
        self.menus_changed()
        self.notify(*self.GONE.get(self.settings['interact'].get('message_language'), self.GONE['en']))

    def come_back(self, asked=False):
        """Load her page again. asked: you want her back although it crashed too often (the tray)."""
        if asked:
            self.crashes, self.off = [], False
            self.menus_changed()
        s = self.last_stats
        back = {'at': s.get('at'), 'state': s.get('state'), 'platform': s.get('platform')}
        self.log('evt', kind='comes-back', after=len(self.crashes), **back)
        self.load_page(back)

    def notify(self, title, text):
        """A desktop notification in her name. Only fixed texts of ours: never a window's or a song's title."""
        def sent(bus, res):
            try:
                self.log('evt', kind='notified', id=bus.call_finish(res).unpack()[0])
            except GLib.Error as e:
                self.log('error', where='notify', msg=e.message)
        Gio.bus_get_sync(Gio.BusType.SESSION).call(
            'org.freedesktop.Notifications', '/org/freedesktop/Notifications', 'org.freedesktop.Notifications', 'Notify',
            GLib.Variant('(susssasa{sv}i)', ('Alice', 0, '', title, text, [], {}, -1)), None, Gio.DBusCallFlags.NONE, 3000, None, sent)

    def panel_state(self):
        return {'autostart': self.autostart, 'paused': self.paused, 'big': self.big}

    def menus_changed(self):
        """Something the tray menu and the panel show has changed."""
        if self.tray:
            self.tray.changed()
        if self.panel_open:
            self.send('panel-state', state=self.panel_state())

    def change(self, changes):
        """Write settings (all of them or none) and apply them. A refusal is shown on the panel."""
        try:
            done = cfg.set_values(changes, self.settings['avatar']['model'])
        except (OSError, KeyError, ValueError, TypeError) as e:
            why = e.args[0] if isinstance(e, (ValueError, TypeError)) and e.args else str(e)
            keys = [f'{s}.{k}' for s, k, _v in changes]
            hush = any(k.startswith('private_') for _s, k, _v in changes)
            self.log('evt', kind='setting-refused', keys=keys, why=senses.Private(str(why)) if hush else str(why))
            self.send('note', text=f"Not saved: {keys[0].split('.')[-1].replace('_', ' ') if len(keys) == 1 else 'these settings'} {why}", keys=keys)
            return False
        for s, k, v in done[:8]:
            self.log('evt', kind='setting', section=s, key=k, value=senses.Private(str(v)) if k.startswith('private_') else v)
        if len(done) > 8:
            self.log('evt', kind='settings-changed', count=len(done))
        self.reload_settings()
        self.menus_changed()
        return True

    def panel_do(self, name, what=None):
        act = {'pause': self.toggle_pause, 'hide': self.toggle_visible, 'bigscreen': self.toggle_big, 'picture': self.take_picture, 'reset': self.reset,
               'autostart': self.toggle_autostart, 'restart': self.restart, 'quit': self.quit, 'open-settings': self.open_settings, 'credits': self.open_credits,
               'open-reactions': lambda: self.open_path(reactions.make_user_file()),
               'open-models': lambda: self.open_path(os.path.join(cfg.ROOT, 'models')), 'open-pictures': lambda: self.open_path(self.pictures()),
               'rescan': lambda: setattr(self, '_models', None), 'models': self.scan_models, 'suggest': lambda: self.suggest(what),
               'show': lambda: self.do(what or ''), 'aware': lambda: self.aware_show(what == 'on'),
               'timer': lambda: self.do('timer', minutes=what), 'alarm': lambda: self.do('alarm', at=what or ''), 'dismiss': lambda: self.do('dismiss'),
               'focus': lambda: self.do('cancel', what='focus') if self.timers.focus_item() else self.do('focus'),
               'did': lambda: self.parts.get('control').show(what),
               'cancel': lambda: self.do('cancel', what=what or ''), 'timers': lambda: self.timers_changed(),
               'sound-actions': lambda: self.sound_view(), 'sound-set': lambda: self.sound_set(what), 'sound-test': lambda: self.sound_test(what),
               'sound-preview': lambda: self.sound_said(self.sound.preview(what if isinstance(what, str) else '')),
               'sound-library': lambda: self.send('sound-library', files=self.sound.scan_library(), root=sound.tilde(sound.LIBRARY),
                                                  home=os.path.expanduser('~'), pack=self.sound.pack, pack_src=self.sound.pack_sources())}.get(name)
        if act:
            self.log('evt', kind='panel-do', name=name, what=what)
            act()

    # --- the Sound tab's per-action rows (sound_choices.toml) ---
    def sound_view(self):
        acts = self.sound.actions()
        paths = {p for a in acts.values() for x in ('pack', 'now') for p in a[x]['voices'] + a[x]['effects']}
        self.send('sound-actions', pack=self.sound.pack, actions=acts, labels=self.sound.labels(paths), converting=len(self.sound.converting))

    def sound_said(self, why):
        if why:
            self.send('sound-said', text=why)

    def sound_set(self, what):
        """{kind, fields: {mode, volume, chance, cooldown, voices, effects}} or {reset: kind}: saved at once, live."""
        what = what if isinstance(what, dict) else {}
        k = what.get('reset') or what.get('kind')
        if k not in sound.KINDS:
            return
        fields = what.get('fields')
        why = self.sound.reset(k) if 'reset' in what else self.sound.choose(k, **fields) if isinstance(fields, dict) else 'nothing to change'
        self.sound_said(why)
        self.sound_view()

    def sound_test(self, k):
        if k not in sound.KINDS:
            return
        why = self.sound.test(k)
        self.log('evt', kind='sound', what=k, test=True, **({'not': why} if why else {}))
        self.sound_said({'chance': 'Test: the chance said no this time', 'off': 'Test: this one is off', 'muted': 'Test: she is muted',
                         'voice busy': 'Test: a voice is still playing', 'no file': 'Test: no file ready yet (being converted?)'}.get(why, why))

    def open_path(self, path):
        os.makedirs(path, exist_ok=True) if not os.path.exists(path) else None
        Gio.AppInfo.launch_default_for_uri_async(GLib.filename_to_uri(path, None), None, None, None)

    def restart(self):
        """./alice restart, from outside her own unit (stopping that would take the restart with it)."""
        keep = ('WAYLAND_DISPLAY', 'XDG_RUNTIME_DIR', 'HYPRLAND_INSTANCE_SIGNATURE', 'DBUS_SESSION_BUS_ADDRESS', 'XDG_CURRENT_DESKTOP', 'XDG_SESSION_TYPE',
                'XDG_CONFIG_HOME', 'XDG_STATE_HOME', 'XDG_DATA_HOME', 'XDG_CACHE_HOME', 'XDG_DATA_DIRS', 'PATH', 'HOME', 'LANG', 'ALICE_LOG', 'ALICE_SETTINGS', 'ALICE_UNIT', 'ALICE_MIND_RECORD')
        try:
            Gio.Subprocess.new(['systemd-run', '--user', '--collect', '--quiet', *[f'--setenv={k}={os.environ[k]}' for k in keep if os.environ.get(k)],
                                os.path.join(cfg.ROOT, 'alice'), 'restart'], Gio.SubprocessFlags.NONE)
        except GLib.Error as e:
            self.log('error', where='restart', msg=e.message)

    def scan_models(self):
        """The Models tab's cards: read by another process (models.py), because the files are large."""
        run = Gio.SubprocessLauncher.new(Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_SILENCE)
        run.unsetenv('LD_PRELOAD')
        run.set_cwd(os.path.join(cfg.ROOT, 'app'))

        def done(p, res):
            try:
                found = json.loads(p.communicate_utf8_finish(res)[1] or '[]')
            except (GLib.Error, ValueError) as e:
                self.log('error', where='models', msg=str(e)); return
            self.log('evt', kind='models', count=len(found), pictures=sum('thumb' in m for m in found), damaged=[m['path'] for m in found if m.get('error')])
            self.send('models', models=found)
        try:
            run.spawnv([sys.executable, '-m', 'alice.models']).communicate_utf8_async(None, None, done)
        except GLib.Error as e:
            self.log('error', where='models', msg=e.message)

    def save_portrait(self, path, data):
        """The page's picture of a model whose file has none: kept next to the other thumbnails."""
        import base64
        head, _, b64 = data.partition(',')
        if path not in [p for p, _l in self.models()] or head != 'data:image/png;base64' or len(b64) > 2_000_000:
            return
        try:
            out = models.portrait_path(os.path.join(cfg.ROOT, path))
            os.makedirs(os.path.dirname(out), exist_ok=True)
            with open(out, 'wb') as f:
                f.write(base64.b64decode(b64))
        except (OSError, ValueError) as e:
            self.log('error', where='portrait', msg=str(e)); return
        self.log('evt', kind='portrait', path=path)
        self.scan_models()

    def suggest(self, what):
        """Names to offer for a list of apps: what plays audio now, or the windows that are open now."""
        if what == 'windows':
            names = {w.get('cls') for w in (getattr(self, 'last_world', None) or {}).get('windows', [])}
            self.send('suggest', what=what, names=sorted(n for n in names if n and not self.senses.private(n)))
        elif what == 'audio':
            def found(streams):
                props = [s.get('properties', {}) for s in streams]
                names = {p.get('application.process.binary') or p.get('application.name') for p in props}
                self.send('suggest', what=what, names=sorted(n for n in names if n))
            self.list_streams(found)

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
        self.senses.hear(name, data)
        if name == 'configreloaded':
            self.hotkey = None                   # a config reload drops runtime binds: add it again
            self.bind_hotkey()
            if self.parts:
                self.parts.tell('reloaded')
        if name in WORLD_EVENTS and not self.refresh_id:
            # at once (next main-loop turn): a burst of events (a workspace switch sends several) is one read
            self.refresh_id = GLib.idle_add(self._refresh_soon)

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

    def refresh_world(self, force=False):
        """Read monitors, layers and clients (one IPC round each, ~0.1 ms) and send the world when it changed."""
        try:
            raw_m = self.hypr.request('j/monitors')
            raw_l = self.hypr.request('j/layers')
            raw = self.hypr.request('j/clients')
        except (OSError, ValueError) as e:
            self.log('error', where='hypr', msg=str(e)); return
        both = (raw_m, raw_l, raw)
        if both == self.clients_raw and self.world_key is not None and not force:
            self.world_at = time.monotonic()
            return
        self.clients_raw = both
        try:
            mons, layers, clients = json.loads(raw_m), json.loads(raw_l), json.loads(raw)
            self.monitor = next((m for m in mons if m['name'] == self.monitor_name), None) or \
                next((m for m in mons if m.get('focused')), mons[0])
        except (ValueError, IndexError, KeyError) as e:
            self.log('error', where='hypr', msg=str(e)); return
        self.monitor_name = self.monitor['name']
        try:
            self.senses.windows(clients, (self.monitor.get('activeWorkspace') or {}).get('name'))
            media = self.playing_media() if any(c.get('fullscreen') == 2 for c in clients) else None
            shell = self.shell_state()
            w = world.build(clients, self.monitor, self.settings, self.settings['avatar']['height'], media, layers, mons, shell)
        except Exception:  # noqa: BLE001        # something Hyprland says that we don't expect: she keeps the last
            self.log.exception(*sys.exc_info())  # desktop she knew, and the next change is read again
            self.clients_raw = None
            return
        self.world_at = time.monotonic(); self.worlds += 1
        seen = {x['id'] for x in w['windows']}
        self.win_pids = {c['pid']: c['address'] for c in clients if c.get('address') in seen and c.get('pid')}   # (a player's window)
        self.fullscreen = w['fullscreen']
        self.set_hide(w.pop('hide'))
        key = json.dumps(w, sort_keys=True)
        if key != self.world_key:
            self.desktop_changes(getattr(self, 'last_world', None), w)
            self.last_world = w
            self.world_key = key
            self.floating = {p['id'] for p in w['platforms'] if p['floating']}
            self.send('world', world=w)
            self.log('evt', kind='world', platforms=len(w['platforms']), top=w['top'], bar=w['bar'], windows=len(w['windows']),
                     fullscreen=w['fullscreen'])
        self.set_poll()

    # --- the bar (Noctalia) ---
    # Nothing announces that the bar hides or shows: Noctalia 5.8 has no hook for it (`noctalia msg config-get hooks`
    # lists them all) and its layer stays mapped. So its status is read from its own socket, here in this process,
    # four times a second, without waiting for the answer (noctalia.py). Hyprland's side (reserved space, window
    # positions) changes at once, the status 50-160 ms later: for that moment the reserved space is the truth, after
    # it the status is.
    BAR_POLL_MS, BAR_SETTLE = 250, 0.4

    def bar_tick(self, then=False):
        """Ask whether the bar is shown. then: read the desktop again after the answer, also when it is the same."""
        if not self.shown or self.paused:
            if then:
                self.refresh_world(force=True)
            return True
        if self.bar_asking and not then:
            return True
        self.bar_asking = True

        def answer(reply):
            """Noctalia's barVisible, or None when it isn't running (another bar: only its layer counts)."""
            self.bar_asking = False
            try:
                vis = bool(json.loads(reply or 'null')['barVisible'])
            except (ValueError, KeyError, TypeError):
                vis = None
            self.bar_misses = self.bar_misses + 1 if vis is None else 0
            if vis is None and self.bar_misses < 8:                # one late answer doesn't mean it is gone
                vis = self.bar_vis
            if vis != self.bar_vis or then:
                self.bar_vis = vis
                self.refresh_world(force=True)
        noctalia.ask('status', answer)
        return True

    def bar_measure(self):
        """The bar's thickness from Noctalia's config (only used while it reserves no space)."""
        got = {}

        def answer(key, reply):
            try:
                got[key] = float(reply)
            except (ValueError, TypeError):
                return                                             # no answer: keep what it was
            if len(got) == 2 and sum(got.values()) != self.bar_size:
                self.bar_size = sum(got.values())
                self.refresh_world(force=True)
        for k in ('thickness', 'margin_edge'):
            noctalia.ask(f'config-get bar.default.{k}', lambda r, k=k: answer(k, r))

    def shell_state(self):
        """What world.build needs to know about the bar: is it shown, how thick is it. None without Noctalia."""
        now, top = time.monotonic(), (self.monitor.get('reserved') or [0, 0])[1]
        if self.bar_vis is None:                                   # not known yet: the reserved space tells
            return {'bar_visible': top > 0, 'bar_size': self.bar_size} if self.bar_misses < 8 else None
        if top != self.bar_top:
            if self.bar_top is not None:
                self.bar_settles = now + self.BAR_SETTLE
                GLib.timeout_add(int(self.BAR_SETTLE * 1000) + 30, lambda: (self.bar_tick(then=True), False)[1])
            self.bar_top = top
            self.bar_measure()                                     # (its settings may have changed: ask again)
        return {'bar_visible': top > 0 if now < self.bar_settles else self.bar_vis, 'bar_size': self.bar_size}

    def desktop_changes(self, old, new):
        """Tell her what changed on the desktop since the last world, as 'desktop' events: the bar shown or
        hidden (or moved), the workspace, the monitors. (Windows opening/closing/moving are in the world.)"""
        if not old:
            return
        ch = []
        ob, nb = old.get('bar'), new.get('bar')
        if bool(ob) != bool(nb):
            ch.append({'what': 'bar', 'visible': bool(nb), 'top': new.get('top')})
        elif ob and nb and (ob.get('y2') != nb.get('y2')):
            ch.append({'what': 'bar', 'visible': True, 'moved': True, 'top': new.get('top')})
        if old.get('ws') != new.get('ws'):
            ch.append({'what': 'workspace', 'ws': new.get('ws')})
        if [m['name'] for m in old.get('monitors', [])] != [m['name'] for m in new.get('monitors', [])]:
            ch.append({'what': 'monitors', 'names': [m['name'] for m in new.get('monitors', [])]})
        for c in ch:
            self.log('evt', kind='desktop', **c)
            self.send('desktop', **c)

    def set_poll(self):
        """Poll for window moves/resizes (no event for them in Hyprland 0.57): fast while she is on a
        floating window (ground, hanging, climbing it, or flying to it), quicker while the cursor moves
        (someone may be dragging or resizing a window), slow otherwise."""
        st = self.standing
        moving = time.monotonic() - getattr(self, 'cursor_moved', 0) < 1.5
        if not self.shown or self.paused:
            ms = 0                       # events alone bring her back (fullscreen>>, workspace>>, closewindow>>)
        elif st and st != 'floor' and st in getattr(self, 'floating', ()):
            ms = 50
        elif moving:
            ms = 100
        elif st and st != 'floor':
            ms = 300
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

        def saved():
            self.settings_timer = 0
            if self.read_settings() != self.settings_text:          # (the same text: our own change, applied already)
                self.reload_settings()
            return False

        def changed(*_a):
            if self.settings_timer:
                GLib.source_remove(self.settings_timer)
            self.settings_timer = GLib.timeout_add(250, saved)
        self.mon_settings.connect('changed', changed)

    @staticmethod
    def read_settings():
        try:
            with open(cfg.user_path()) as f:
                return f.read()
        except OSError:
            return None

    def own_model_settings(self):
        """the settings kept for each model (hair weight, ...), for the model she wears now"""
        try:
            cfg.for_model(self.settings)
        except (OSError, ValueError) as e:
            self.log('error', where='settings', msg=f'model_choices.toml: {e}')

    def reload_settings(self):
        old = self.settings
        self.settings, errors = cfg.load()
        self.settings_text = self.read_settings()
        for e in errors:
            self.log('error', where='settings', msg=e)
        self.log('evt', kind='settings-reloaded', errors=len(errors))
        if why := self.bind_hotkey():
            self.send('note', text=why, keys=[])
        self.set_cursor_poll()
        self.watch_music()
        self.senses.configure(self.settings)
        self.mind.refresh()
        if self.parts:
            self.parts.tell('settings')
        self.watch_notifications()
        if old['sound']['muted'] != self.settings['sound']['muted']:
            self.senses.own_sound(muted=self.settings['sound']['muted'], how='switch')
        if old['sound'].get('pack') != self.settings['sound'].get('pack'):
            self.sound.load_list()                   # another sound pack: live, no restart
            if self.panel_open:
                self.sound_view()
        self.sound.configure()
        self.watch_idle()
        if old['avatar']['height'] != self.settings['avatar']['height'] or old['physics'] != self.settings['physics']:
            self.world_key = None
            self.clients_raw = None
        self.model = self.model_url(self.model)
        self.send('settings', settings=self.settings, model=self.model)
        self.refresh_world()

    # --- power: full life on mains power, cheaper on battery ([life] power_mode) ---
    def full_life(self):
        mode = self.settings['life']['power_mode']
        return mode == 'full' or (mode != 'saver' and self.on_ac)

    def power_soon(self):
        if not self.power_id:                        # (the kernel says it several times)
            self.power_id = GLib.timeout_add(100, lambda: (setattr(self, 'power_id', 0), self._power_tick(), False)[2])

    def _power_tick(self):
        """The laptop's state, every 15 s and when the charger goes in or out."""
        power = laptop.read_power()
        if power['charger'] != self.on_ac:
            GLib.idle_add(lambda: (self.sound.configure(), False)[1])     # (her stream: kept open on mains only)
        self.senses.laptop(power, laptop.cpu_temp() if self.settings['awareness']['heat'] else None)
        self.senses.tick()
        ac = power['charger']
        if ac != self.on_ac:
            self.on_ac = ac
            self.log('evt', kind='power', ac=ac, full=self.full_life())
            if self.page_ready:
                self.send('power', ac=ac, full=self.full_life())
            self.set_cursor_poll()
        return True

    # --- cursor (she looks at it): the overlay only gets pointer events over her body, so ask Hyprland ---
    # Read slowly (cursor_hz) while the pointer is still, fast (cursor_hz_active) while it moves, so her
    # head follows it smoothly without polling fast all the time.
    def cursor_rates(self):
        life = self.settings['life']
        if not life['look_at_cursor'] or life['liveliness'] <= 0:
            return 0.0, 0.0
        scale = 1.0 if self.full_life() else float(life['battery_fps_scale'])
        slow = float(life['cursor_hz'])
        return slow, max(slow, float(life['cursor_hz_active']) * scale)

    def set_cursor_poll(self, fast=False):
        slow, quick = self.cursor_rates()
        hz = quick if fast else slow
        if self.cursor_id:
            GLib.source_remove(self.cursor_id)
            self.cursor_id = 0
        self.cursor_fast = fast
        if hz > 0:
            self.cursor_id = GLib.timeout_add(max(8, int(1000 / hz)), self._cursor_tick)

    def _cursor_tick(self):
        if not self.shown or self.paused or not self.page_ready or not self.monitor:
            return True
        try:
            c = self.hypr.json('cursorpos')
        except (OSError, ValueError):
            return True
        p = (round(c['x'] - self.monitor['x']), round(c['y'] - self.monitor['y']))
        now = time.monotonic()
        if p != self.cursor_last:
            self.cursor_last = p
            self.cursor_moved = now
            self.send('cursor', x=p[0], y=p[1])
        fast = now - getattr(self, 'cursor_moved', 0) < 1.5
        if fast != getattr(self, 'cursor_fast', False):
            self.cursor_id = 0                         # this source ends (return False); a new one at the new rate
            self.set_cursor_poll(fast)
            self.set_poll()
            return False
        return True

    # --- visibility: the user's tray choice, and hiding while a fullscreen app runs ---
    @property
    def shown(self):
        return self.visible and not self.auto_hidden

    def apply_visibility(self, refresh=True):
        self.send('command', name='shown' if self.shown else 'hidden')
        if not self.shown:
            self.mind.page_gone()                # (the page closes both too)
            self.panel_closed(); self.keyboard()
        self.win.set_visible(self.shown)        # unmapped: Hyprland and the GPU do no work for her
        if self.shown and refresh:
            self.refresh_world()
        self.set_poll()
        self.menus_changed()

    def set_hide(self, hide):
        reason, window = (hide or {}).get('reason'), (hide or {}).get('window')
        if self.override and self.override not in self.fullscreen:
            self.override = None                  # that window left fullscreen (or closed): override ends
        self.hide_reason, self.hide_window = reason, window
        on = bool(reason) and window != self.override
        if on == self.auto_hidden:
            return
        self.auto_hidden = on
        if reason and self.senses.hides(window):     # 'video:CLASS'
            reason = f"{reason.partition(':')[0]}:{senses.PRIVATE_APP}"
        self.log('evt', kind='fullscreen-hide', hidden=on, reason=reason)
        GLib.idle_add(lambda: (self.apply_visibility(), False)[1])

    def playing_media(self):
        """{pid: [page/file urls]} of the media players that play now: what is known, no call (media.py)."""
        return self.players.playing()

    # --- music players and notifications (media.py): what she hears of them, without ever waiting ---
    def start_media(self):
        self.players.start()
        self.watch_notifications()

    def watch_notifications(self):
        if self.settings['awareness']['notifications']:
            self.notes.start()
        else:
            self.notes.stop()

    def on_player(self, p, what):
        """A player plays, pauses, stops, plays another song, or is gone."""
        at = getattr(self, 'win_pids', {}).get(p['pid'])
        self.senses.player(p['app'], p['status'], what, p['title'], p['pid'], at)
        if self.music_proc:
            self.music_soon()
        if self.fullscreen and not self.refresh_id:
            self.clients_raw = None               # same windows, different media: re-check anyway
            self.refresh_id = GLib.timeout_add(150, self._refresh_soon)

    def on_notification(self, app, urgency):
        """A notification was shown (of someone else's: hers are no news to her). Noctalia's Do Not Disturb is asked
        each time (it announces no change; one short question, never waited for): while it is on she ignores them."""
        if app == 'Alice' or not self.settings['awareness']['notifications']:
            return

        def dnd(reply):
            if (reply or '').strip() == 'on':
                self.log('evt', kind='notification-ignored', why='do not disturb')
                return
            self.senses.notified(app, urgency, corner=self.note_corner)
        noctalia.ask('notification-dnd-status', dnd)
        noctalia.ask('config-get notification.position', lambda r: setattr(self, 'note_corner', (r or '').strip().strip("'\"") or self.note_corner))

    # --- hide/show hotkey: a Hyprland bind added at runtime (hyprctl eval), never in the config files ---
    HOTKEY_DESC = 'alice: hide/show'

    def bind_hotkey(self):
        """Returns why it could not be done, or None."""
        key = (self.settings['hide']['hotkey'] or '').strip()
        if key == self.hotkey:
            return None
        self.unbind_hotkey()
        if not key:
            return None
        mods = {'SUPER': 64, 'WIN': 64, 'ALT': 8, 'CTRL': 4, 'CONTROL': 4, 'SHIFT': 1}
        parts = [p.strip() for p in key.split('+')]
        mask, k = sum(mods.get(p.upper(), 0) for p in parts[:-1]), parts[-1]
        try:
            for b in self.hypr.json('binds'):
                if b['modmask'] == mask and b['key'].upper() == k.upper() and not b['submap']:
                    if b.get('description') != self.HOTKEY_DESC:     # someone else's bind: keep it
                        why = f'{key} is already used by Hyprland: choose another hotkey.'
                        self.log('error', where='hotkey', msg=why)
                        return why
                    self.hypr.eval(f'hl.unbind({json.dumps(key)})')  # ours, left by a crashed run
            cmd = control_command(os.environ.get('ALICE_UNIT', 'alice'), 'Toggle')
            self.hypr.eval(f'hl.bind({json.dumps(key)}, hl.dsp.exec_cmd({json.dumps(cmd)}), '
                           f'{{ description = {json.dumps(self.HOTKEY_DESC)} }})')
            self.hotkey = key
            self.log('evt', kind='hotkey', key=key)
        except (OSError, ValueError, KeyError) as e:
            self.log('error', where='hotkey', msg=str(e))
            return f'The hotkey could not be set: {e}'
        return None

    def unbind_hotkey(self):
        if self.hotkey:
            try:
                self.hypr.eval(f'hl.unbind({json.dumps(self.hotkey)})')
            except OSError:
                pass
            self.hotkey = None

    # --- control interface on the session bus (hotkey, ./alice toggle, tests) ---
    # Not a Unix signal: WebKit's JavaScript engine uses SIGUSR1 to pause threads for garbage collection,
    # and catching it froze the whole app at the first collection (Phase 2 bug, 2026-12-19).
    def own_control(self):
        self.control_name = control_name(os.environ.get('ALICE_UNIT', 'alice'))
        iface = Gio.DBusNodeInfo.new_for_xml(CONTROL_XML).interfaces[0]

        def acquired(conn, _name):
            conn.register_object(CONTROL_PATH, iface, self._control_call, None, None)

        Gio.bus_own_name(Gio.BusType.SESSION, self.control_name, Gio.BusNameOwnerFlags.REPLACE |
                         Gio.BusNameOwnerFlags.ALLOW_REPLACEMENT, acquired, None, None)

    def _control_call(self, _conn, _sender, _path, _iface, method, params, inv):
        if method == 'Toggle':
            self.hotkey_pressed()
        elif method == 'Stop':                       # the stop key (parts/control.py): never through her page
            self.do('stop')
        elif method == 'Do':
            self.do(params.unpack()[0])
        inv.return_value(GLib.Variant('(s)', (json.dumps(self.status(), default=Log.plain),)) if method == 'Status' else None)

    def hotkey_pressed(self):
        """Hide her; or show her, also over the fullscreen video/game that hid her."""
        if self.shown:
            self.visible = False
        else:
            self.visible = True
            if self.auto_hidden:
                self.override = self.hide_window
                self.auto_hidden = False
        self.log('evt', kind='hotkey-pressed', shown=self.shown)
        self.apply_visibility()
        return True

    # --- tray actions ---
    def toggle_visible(self):
        self.visible = not self.visible
        self.apply_visibility()

    def do(self, what, **options):
        """The one way to ask for something (Tray > Do, the right-click menu, D-Bus, later an AI): an action of
        docs/actions.md with its options, or one written out: 'sit', 'climb route=front', 'go_to bar',
        'set_mood happy seconds=5'. She does it with her body (web/js/act.js); APP is what the app does itself."""
        if not what.startswith('test:'):
            try:
                what, *words = shlex.split(what)
            except ValueError as e:                          # nothing in it, or an open quote
                self.log('error', where='do', msg=str(e)); return
            for w in words:
                k, eq, v = w.partition('=')
                options[k if eq else {'go_to': 'surface', 'set_mood': 'name', 'say': 'text', 'look': 'at', 'timer': 'minutes', 'alarm': 'at',
                                      'cancel': 'what', 'preview_sound': 'path', 'open_app': 'app', 'media': 'press', 'prank': 'which', 'minimize': 'to', 'bring': 'to', 'shove': 'to', 'workspace': 'number'}.get(what, 'clip')] = v if eq else w
        said = {k: senses.Private(v) if k in ('text', 'ja', 'project', 'why') else v for k, v in options.items()}        # (what she is to say may hold a title)
        self.log('evt', kind='do', what=what, **({'options': said} if said else {}))
        if what == 'settings':                   # 'settings', 'settings tab=models', 'settings close'
            how = options.get('tab') or options.get('clip') or ''
            self.send('command', name='panel-close') if how == 'close' else self.open_panel(how)
            return
        if what == 'chat':                       # 'chat', 'chat close' (mind/mind.py)
            if not self.shown:
                self.hotkey_pressed()
            self.mind.show(options.get('clip') != 'close', options.get('text')); return
        if what == 'preview_sound':                    # one file through her stream (the Sound tab; also in Focus and quiet hours)
            why = self.sound.preview(options.get('path', ''))
            if why:
                self.log('evt', kind='act-refused', what=what, error=why)
            return
        if what in self.APP:
            self.APP[what](self); return
        if self.parts and self.parts.order(what, options):
            return
        if what in self.TIMER_DO:                      # alarms, timers, focus (timers.py): the app's own, not her body's
            t = self.timers
            why = {'timer': lambda: t.timer(options.get('minutes'), options.get('seconds')), 'alarm': lambda: t.alarm(options.get('at', '')),
                   'focus': lambda: t.focus(options.get('work'), options.get('pause'), options.get('rounds')),
                   'dismiss': lambda: t.dismiss(), 'cancel': lambda: t.cancel(options.get('what', ''))}[what]()
            if why:
                self.log('evt', kind='act-refused', what=what, error=why)
            return
        if what.startswith('test:sound '):            # tools/sensetest.py: one of her sounds, as if her page asked for it
            k = what.split()[1]
            why = self.sound.play(k) if k not in sound.ALARMS else (None if self.sound.ring('test', k, times=1) else 'silent')
            self.log('evt', kind='sound', what=k, **({'not': why} if why else {}))
            return
        if what in self.TEST:
            self.TEST[what](self); return
        if what.startswith('test:notice '):           # as if she had noticed it: 'test:notice app kitty', 'test:notice media playing'
            _t, kind, value = what.split(' ', 2)
            if kind == 'app':
                self.senses.app = {'cls': value, 'title': '', 'since': time.time()}
            if kind == 'away':                       # 'test:notice away 1' gone, 'test:notice away 0' back after 10 minutes
                self.senses.gone = {'on': value == '1', 'since': time.time()}
                self.senses.note(kind, value == '1', 0.5, **({} if value == '1' else {'gone_s': 600})); return
            self.senses.note(kind, value, 0.3); return
        if not self.visible:
            self.toggle_visible()
        self.send('command', name='do', what=what, options=options)

    def _set_visible(self, on):
        if self.visible != on:
            self.toggle_visible()

    def _set_paused(self, on):
        if self.paused != on:
            self.toggle_pause()

    TIMER_DO = ('timer', 'alarm', 'focus', 'dismiss', 'cancel')
    APP = {'show': lambda a: a._set_visible(True), 'hide': lambda a: a._set_visible(False), 'pause': lambda a: a._set_paused(True),
           'resume': lambda a: a._set_paused(False), 'reset': lambda a: a.reset(), 'picture': lambda a: a.take_picture(),
           'bigscreen': lambda a: a.toggle_big()}

    # tools/sensetest.py: read the (pretended) laptop now; you were away for 10 minutes and are back; fail with a window's title in the error, as other code might
    TEST = {'test:laptop': lambda a: a.power_soon(), 'test:back': lambda a: (a.senses.away(True, 600), a.senses.away(False)),
            'test:private-error': lambda a: {}[next(reversed(a.senses.known.values()))[1]],
            # as if the laptop had slept 5 minutes: everything set came due that much earlier, and logind says it woke up
            'test:slept': lambda a: ([x.update(at=x['at'] - 300) for x in a.timers.items], a.timers.check())}

    def state_clips(self, state):
        """[(label, file exists)] of a state's labelled clips in animations.json (Tray > Do > Fly / Climb)."""
        try:
            with open(os.path.join(cfg.ROOT, 'app', 'defaults', 'animations.json')) as f:
                defs = json.load(f)
        except (OSError, ValueError):
            return []
        return [(d['label'], os.path.isfile(os.path.join(cfg.ROOT, d['file'])))
                for d in defs.get('states', {}).get(state, []) if d.get('label')]

    def fly_clips(self):
        return self.state_clips('fly')

    def has_clip(self, state):
        """Is any clip file of this state there (e.g. climb_down, which you download yourself)?"""
        try:
            with open(os.path.join(cfg.ROOT, 'app', 'defaults', 'animations.json')) as f:
                defs = json.load(f)
        except (OSError, ValueError):
            return False
        return any(os.path.isfile(os.path.join(cfg.ROOT, d['file'])) for d in defs.get('states', {}).get(state, []) if d.get('file'))

    def pick_clip(self, state, label, then):
        """Tray > Do > Sit, Hang, Stand idle...: use this clip for a state from now on ([clips], applied live), and
        do it now so you see it."""
        try:
            cfg.set_value('clips', state, label)
        except (OSError, KeyError, ValueError) as e:
            self.log('error', where='settings', msg=str(e)); return
        self.settings['clips'][state] = label
        self.log('evt', kind='clip', state=state, label=label)
        self.send('settings', settings=self.settings, model=self.model)
        if then:
            self.do(then)
        self.menus_changed()

    def pick_choice(self, key, value, then):
        """Tray > Do > Climb / Climb down: keep this choice ([avatar] key, applied live) and do it now."""
        try:
            cfg.set_value('avatar', key, value)
        except (OSError, KeyError, ValueError) as e:
            self.log('error', where='settings', msg=str(e)); return
        self.settings['avatar'][key] = value
        self.log('evt', kind='choice', key=key, value=value)
        self.send('settings', settings=self.settings, model=self.model)
        self.do(then)
        self.menus_changed()

    def models(self):
        """[(path, label)] for Tray > Model: every .vrm in models/, by its own title and author."""
        if getattr(self, '_models', None) is None:
            self._models = [(p, f'{t} ({a})' if a else t) for p, t, a in cfg.models()]
        return self._models

    @property
    def model_rel(self):
        return self.settings['avatar']['model']

    def pick_model(self, path):
        """Switch to this model (written to settings.toml; she reloads live)."""
        try:
            cfg.set_value('avatar', 'model', path)
        except (OSError, KeyError, ValueError) as e:
            self.log('error', where='settings', msg=str(e)); return
        self.log('evt', kind='model-picked', path=path)
        self._models = None
        self.reload_settings()
        self.menus_changed()

    # --- right-click menu on her (Mate Engine's pie menu): the tray's menu as a popover at the cursor ---
    def show_menu(self, x, y):
        menu = self.tray or Tray(self, self.log, register=False)
        if not getattr(self, '_menu_actions', None):
            group = Gio.SimpleActionGroup()
            act = Gio.SimpleAction.new('pick', GLib.VariantType.new('i'))
            act.connect('activate', lambda _a, v: (self.tray or Tray(self, self.log, register=False)).activate(v.get_int32()))
            group.add_action(act)
            self.win.insert_action_group('menu', group)
            self._menu_actions = group
        # nested: each submenu opens beside it at its own width (sliding pages would all be as wide as the widest)
        pop = Gtk.PopoverMenu.new_from_model_full(menu.menu_model(), Gtk.PopoverMenuFlags.NESTED)
        pop.set_parent(self.web)
        r = Gdk.Rectangle(); r.x, r.y, r.width, r.height = x, y, 1, 1
        pop.set_pointing_to(r)
        pop.set_has_arrow(False)
        pop.connect('closed', lambda p: GLib.idle_add(lambda: (p.unparent(), False)[1]))
        pop.popup()
        self.log('evt', kind='menu', x=x, y=y)

    # --- first start: one hint bubble (Mate Engine's tutorial, short); remembered in state.json next to the settings
    HINT = {'en': "Hi, I'm here! Drag me around, rub my head, or right-click me for the menu.",
            'ja': 'やっほー！ドラッグで動かしたり、頭をなでたり、右クリックでメニューが出るよ。'}

    def first_run_hint(self):
        path = os.path.join(os.path.dirname(cfg.user_path()), 'state.json')
        try:
            with open(path) as f:
                state = json.load(f)
        except (OSError, ValueError):
            state = {}
        if state.get('hint_shown') or self.mind.option('provider') not in ('', 'off'):      # (with her mind on she speaks for herself)
            return
        state['hint_shown'] = True
        try:
            with open(path, 'w') as f:
                json.dump(state, f)
        except OSError as e:
            self.log('error', where='state', msg=str(e)); return
        text = self.HINT.get(self.settings['interact'].get('message_language'), self.HINT['en'])
        GLib.timeout_add(12000, lambda: (self.send('command', name='hint', text=text), False)[1])

    # --- start with the desktop: an XDG autostart entry (uwsm/systemd start those; no Hyprland config is touched).
    # Off until you tick it in the tray.
    @staticmethod
    def autostart_path():
        return os.path.join(GLib.get_user_config_dir(), 'autostart', 'alice.desktop')

    @property
    def autostart(self):
        return os.path.exists(self.autostart_path())

    def toggle_autostart(self):
        path = self.autostart_path()
        try:
            if os.path.exists(path):
                os.remove(path)
            else:
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, 'w') as f:
                    f.write('[Desktop Entry]\nType=Application\nName=Alice\nComment=Desktop companion\n'
                            f'Exec="{os.path.join(cfg.ROOT, "alice")}" start\nNoDisplay=true\n'
                            'X-GNOME-Autostart-enabled=true\n')
        except OSError as e:
            self.log('error', where='autostart', msg=str(e)); return
        self.log('evt', kind='autostart', on=self.autostart)
        self.menus_changed()

    # --- Big Screen and the screen saver ([bigscreen]; Mate Engine's) ---
    def toggle_big(self):
        self.set_big(not self.big, False)

    def set_big(self, on, saver):
        if on == self.big and saver == self.saver:
            return
        self.big, self.saver = on, on and saver
        self.log('evt', kind='bigscreen', on=on, saver=self.saver)
        if self.page_ready:
            self.send('bigscreen', on=on, saver=self.saver)
        self.menus_changed()

    def watch_idle(self):
        b = self.settings['bigscreen']
        self.idle_watch.start(float(b['screensaver_minutes']) * 60 if b['screensaver'] else 0)
        a = self.settings['awareness']
        self.away_watch.start(max(1, float(a['away_minutes']) * 60) if a['idle'] else 0)

    def on_idle(self, idle):
        """No keyboard or mouse input for screensaver_minutes: the screen saver; any input ends it."""
        if idle and not self.big and self.shown and not self.paused and not self.fullscreen:
            self.set_big(True, True)
        elif not idle and self.saver:
            self.set_big(False, False)

    # --- a picture of her (transparent PNG) ---
    def take_picture(self):
        self.send('command', name='picture')

    @staticmethod
    def pictures():
        return os.environ.get('ALICE_PICTURES') or os.path.join(GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_PICTURES) or os.path.expanduser('~/Pictures'), 'Alice')

    def save_film(self, data, f):
        """tests: one picture of a film (web/js/film.js), with where she was"""
        import base64
        folder = os.environ.get('ALICE_PICTURES')
        if folder and data.startswith('data:image/png;base64,'):
            name = f"f{float(f['t']):08.3f}"
            with open(os.path.join(folder, name + '.png'), 'wb') as out:
                out.write(base64.b64decode(data.partition(',')[2]))
            with open(os.path.join(folder, name + '.json'), 'w') as out:
                json.dump(f, out)

    def save_picture(self, data):
        import base64
        head, _, b64 = data.partition(',')
        if head != 'data:image/png;base64' or not b64:
            self.log('error', where='picture', msg='no picture data'); return
        folder = self.pictures()
        try:
            os.makedirs(folder, exist_ok=True)
            path = os.path.join(folder, time.strftime('alice-%Y%m%d-%H%M%S.png'))
            with open(path, 'wb') as f:
                f.write(base64.b64decode(b64))
        except (OSError, ValueError) as e:
            self.log('error', where='picture', msg=str(e)); return
        self.log('evt', kind='picture-saved', file=os.path.basename(path))
        self.send('command', name='picture-saved')

    def toggle_setting(self, section, key):
        """Flip an on/off setting (tray checkmarks): written to settings.toml and applied at once."""
        value = not bool(self.settings[section].get(key))
        try:
            cfg.set_value(section, key, value)
        except (OSError, KeyError, ValueError) as e:
            self.log('error', where='settings', msg=str(e)); return
        self.log('evt', kind='setting', section=section, key=key, value=value)
        self.reload_settings()
        self.menus_changed()

    @property
    def fly_clip(self):
        return self.settings['avatar'].get('fly_clip', '')

    def pick_fly(self, label):
        """Use this fly clip from now on (written to settings.toml, applied live) and fly with it now."""
        try:
            cfg.set_value('avatar', 'fly_clip', label)
        except (OSError, KeyError, ValueError) as e:
            self.log('error', where='settings', msg=str(e)); return
        self.settings['avatar']['fly_clip'] = label
        self.log('evt', kind='fly-clip', label=label)
        self.send('settings', settings=self.settings, model=self.model)
        self.do('fly')
        self.menus_changed()

    def toggle_pause(self):
        self.paused = not self.paused
        self.send('command', name='pause' if self.paused else 'resume')
        self.set_poll()
        self.menus_changed()

    def reset(self):
        if not self.visible:
            self.toggle_visible()
        self.send('command', name='reset')

    def open_settings(self):
        self.open_path(cfg.user_path())

    def open_credits(self):
        self.open_path(os.path.join(cfg.ROOT, 'assets', 'animations', 'CREDITS.md'))

    def mate_engine_clips(self):
        # converted locally by tools/mate_engine/convert.mjs (never committed)
        return os.path.isfile(os.path.join(cfg.ROOT, 'assets', 'animations', 'mate-engine', 'manifest.json'))

    def mate_engine_avatars(self):
        # copied locally by tools/mate_engine/avatars.py (models/ is git-ignored)
        return os.path.isfile(os.path.join(cfg.ROOT, 'models', 'mate-engine', 'CREDITS.txt'))

    # --- music: she dances while an allowed app plays audio ([dance], Mate Engine's dance to music) ---
    # `pactl subscribe` tells us when audio streams appear, change (pause = cork) or go; each time we list
    # them: an allowed app with a stream that is not paused, muted or at zero volume, whose MPRIS player (if it
    # has one) says Playing, counts as music. No polling; no audio is read.
    def watch_music(self):
        """`pactl subscribe` runs while she dances to music or has her own sound (to see it muted in the mixer)."""
        want = bool(self.settings['dance']['to_music']) or bool(self.settings['sound']['on'])
        if want and not self.music_proc:
            try:
                self.music_proc = Gio.Subprocess.new(['pactl', 'subscribe'], Gio.SubprocessFlags.STDOUT_PIPE)
            except GLib.Error as e:
                self.log('error', where='music', msg=e.message); return
            self.music_in = Gio.DataInputStream.new(self.music_proc.get_stdout_pipe())
            self.music_in.read_line_async(GLib.PRIORITY_LOW, None, self._music_line)
            self.music_soon()
        elif want:
            self.music_soon()                           # the app list may have changed
        elif not want and self.music_proc:
            self.music_proc.force_exit(); self.music_proc = None
            self.set_music(False, '')
        if self.ear and not self.settings['dance'].get('listen', True):
            self.set_music(self.music_on, '', self.ear_idx)   # her ear switched off: she dances as before

    def _music_line(self, stream, res):
        try:
            line, _n = stream.read_line_finish_utf8(res)
        except GLib.Error:
            line = None
        if line is None or not self.music_proc:
            return                                     # pactl ended (or we stopped it)
        if 'sink-input' in line:
            self.music_soon()
        self.senses.screen.audio(line)
        stream.read_line_async(GLib.PRIORITY_LOW, None, self._music_line)

    def music_soon(self):
        if not self.music_id:
            self.music_id = GLib.timeout_add(400, self._music_check)

    def mpris_status(self):
        """{pid: set of PlaybackStatus} of the media players: what is known, no call (media.py)."""
        return self.players.status()

    def _music_check(self):
        """List the audio streams (pactl, without waiting for it)."""
        self.music_id = 0
        self.list_streams(self._music_streams)
        return False

    def list_streams(self, then):
        """then(the audio streams as pactl describes them), without waiting for it"""
        try:
            p = Gio.Subprocess.new(['pactl', '-f', 'json', 'list', 'sink-inputs'],
                                   Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_SILENCE)
        except GLib.Error as e:
            self.log('error', where='music', msg=e.message); return

        def done(p, res):
            try:
                streams = json.loads(p.communicate_utf8_finish(res)[1] or '[]')
            except (GLib.Error, ValueError) as e:
                self.log('error', where='music', msg=str(e)); return
            then(streams)
        p.communicate_utf8_async(None, None, done)
        GLib.timeout_add(2000, lambda: (p.force_exit(), False)[1])       # (nothing happens when it has ended)

    def _music_streams(self, streams):
        if not self.music_proc:
            return                                     # switched off meanwhile
        mine = str(self.sound.pid or '')
        own = next((s for s in streams if mine and str(s.get('properties', {}).get('application.process.id')) == mine), None)
        if own:
            self.own_stream(own)
        D = self.settings['dance']
        pats = [re.compile(p, re.I) for p in D['apps']] if D['to_music'] else []
        players = None
        playing, app, idx = False, '', None
        for s in streams:
            p = s.get('properties', {})
            if s is own:
                continue
            names = [p.get(k, '') for k in ('application.process.binary', 'application.name', 'application.id')]
            if not any(pt.fullmatch(n) for pt in pats for n in names if n):
                continue
            vols = [v.get('value_percent', '100%') for v in (s.get('volume') or {}).values()]
            if s.get('corked') or s.get('mute') or all(str(v).rstrip('%') in ('0', '0.0') for v in vols):
                continue
            if players is None:
                players = self.mpris_status()
            pid = int(p.get('application.process.id', 0) or 0)
            if pid in players and 'Playing' not in players[pid]:
                continue                               # its player says paused / stopped (stream left open)
            playing, app, idx = True, names[0] or names[1], s.get('index')
            break
        self.set_music(playing, app, idx)

    # --- alarms, timers, focus sessions (timers.py) ---
    def set_focus(self, on, item):
        """A focus session's work time starts (on) or ends (a break, its end, cancelled)."""
        was, self.focusing = self.focusing, bool(on)
        if was != self.focusing:
            self.log('evt', kind='focus', on=self.focusing, **({'round': item['round'], 'rounds': item['rounds'], 'phase': item['phase']} if item else {}))
            if self.page_ready:
                self.send('focus', on=self.focusing, start=bool(on and item and item['round'] == 1 and item['phase'] == 'work'))
            self.sound.configure()

    def timers_changed(self):
        if self.page_ready:
            self.send('timers', **self.timers.view())
        self.menus_changed()

    def on_ring(self, r, how=None):
        """Something rings now (r), or stopped ringing (how)."""
        if self.page_ready:
            self.send('ring', on=bool(r), what=r and r['what'], how=how)
            self.send('timers', **self.timers.view())
        if r and not self.shown and r['what'] in ('alarm', 'timer'):
            self.notify('Alice', 'Your alarm' if r['what'] == 'alarm' else 'Your timer')   # (hidden behind a fullscreen window: the sound and this)
        self.menus_changed()

    def on_missed(self, kind, clock):
        """One came due while the laptop slept or she wasn't running: she tells you, and a notification says when."""
        self.notify('Alice', {'alarm': f'Your alarm at {clock} went off while I was away.', 'timer': f'Your timer ran out at {clock}, while I was away.',
                              'focus': 'Your focus session ended while I was away.'}[kind])
        if self.page_ready:
            self.send('missed', what=kind, clock=clock)
        else:
            self.missed_list.append((kind, clock))

    # --- her own stream (sound.py): muted or turned down in the mixer, she notices ---
    def start_sound(self):
        self.sound.configure()

    def strength(self):
        """How often she may react (and whether she makes sounds) now: [awareness] strength, or Focus during a focus session."""
        return 'focus' if getattr(self, 'focusing', False) else self.settings['awareness']['strength']

    def on_stream(self, pid):
        """Her stream opened (paplay's pid) or closed (None)."""
        self.log('evt', kind='stream', open=bool(pid))
        if pid:
            self.music_soon()

    VOL_SETTLE_MS = 1500

    def own_stream(self, s):
        mute = bool(s.get('mute'))
        vols = [int(str(v.get('value_percent', '100')).rstrip('%') or 0) for v in (s.get('volume') or {}).values()]
        vol = round(sum(vols) / len(vols)) if vols else 100
        if mute != self.own_mute:
            first, self.own_mute = self.own_mute is None, mute
            if mute or not first:                      # (muted when her stream opens: WirePlumber kept your mute from before)
                self.senses.own_sound(muted=mute, how='mixer')
        if self.own_vol is None:
            self.own_vol = vol
        self.vol_seen = vol
        if vol != self.own_vol and not self.vol_id:    # a slider being dragged: what counts is where it stops
            self.vol_id = GLib.timeout_add(self.VOL_SETTLE_MS, self._vol_settled)

    def _vol_settled(self):
        self.vol_id = 0
        was, vol = self.own_vol, self.vol_seen
        self.own_vol = vol
        if vol <= 35 and vol <= was - 25:
            self.senses.own_sound(volume=vol, before=was)
        elif vol >= 100 and vol >= was + 25:
            self.senses.own_sound(volume=vol, before=was)
        return False

    def set_music(self, playing, app, idx=None):
        """An allowed app plays (its stream: idx) or nothing does. With [dance] listen she listens to that one stream
        (listen.py) and the page hears the tier: beat (dance), calm (sway), none (a podcast, a quiet part). Without it, 'beat'."""
        listen = bool(self.settings['dance'].get('listen', True)) and playing and idx is not None
        if listen and idx != self.ear_idx:
            self.ear_start(idx)                         # a new stream of the app (another tab): her ear moves over, she goes on
        elif not listen and self.ear:
            self.ear_stop(keep=True)
        tier = self.tier if listen else ('beat' if playing else 'none')
        if playing == self.music_on and tier == self.tier:
            return
        changed = playing != self.music_on
        self.music_on = playing
        if changed:
            self.log('evt', kind='music-state', playing=playing, app=self.senses.public(app), listen=listen)
        if tier != self.tier:
            self.set_tier(tier)                         # (tells the page)
        elif self.page_ready:
            self.send('music', playing=playing, tier=self.tier, bpm=self.bpm())

    def set_tier(self, tier, heard=None):
        if tier == self.tier:
            return
        self.tier = tier
        self.log('evt', kind='music-tier', tier=tier, **(heard or {}))
        if self.page_ready:
            self.send('music', playing=self.music_on, tier=tier, bpm=self.bpm())

    def bpm(self):
        """the tempo her ear heard, if the beat was steady enough to sway to (else 0: a slow sway)"""
        h = self.heard or {}
        return h.get('bpm', 0) if (h.get('beat') or 0) >= 0.2 else 0

    def ear_start(self, idx):
        """listen.py on sink input idx: only that app's stream, never the whole output nor the microphone"""
        self.ear_stop(keep=True)
        name = 'Alice (listening)' if os.environ.get('ALICE_UNIT', 'alice') == 'alice' else 'Alice (test, listening)'
        try:
            launcher = Gio.SubprocessLauncher.new(Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_SILENCE)
            launcher.unsetenv('LD_PRELOAD'); launcher.set_cwd(os.path.join(cfg.ROOT, 'app'))
            self.ear = launcher.spawnv([sys.executable, '-m', 'alice.listen', str(idx), name, self.tier])
        except GLib.Error as e:
            self.log('error', where='listen', msg=e.message); self.ear = None
            self.set_tier('beat'); return                # she can't listen: she dances as before
        self.ear_idx = idx
        ear = self.ear
        stream = Gio.DataInputStream.new(ear.get_stdout_pipe())

        def line(st, res):
            try:
                text, _n = st.read_line_finish_utf8(res)
            except GLib.Error:
                text = None
            if ear is not self.ear:
                return                                  # an ear we stopped
            if text is None:
                self.ear = None; self.ear_idx = None    # it ended: the stream went away (the music check follows), or it failed
                now = time.monotonic()
                self.ear_fails = [t for t in self.ear_fails if now - t < 60] + [now]
                if len(self.ear_fails) >= 3:
                    self.log('error', where='listen', msg='her ear keeps stopping: she dances as before')
                    self.settings['dance']['listen'] = False
                self.music_soon(); return
            try:
                v = json.loads(text)
            except ValueError:
                v = {}
            if v.get('tier') in ('none', 'calm', 'beat'):
                self.heard = v
                self.set_tier(v['tier'], {k: v.get(k) for k in ('beat', 'bpm', 'speech', 'level')})
                self.aware_soon()
            st.read_line_async(GLib.PRIORITY_LOW, None, line)
        stream.read_line_async(GLib.PRIORITY_LOW, None, line)

    def ear_stop(self, keep=False):
        if self.ear:
            self.ear.send_signal(signal.SIGTERM)
        self.ear = None; self.ear_idx = None
        if not keep:
            self.set_tier('none')

    def quit(self):
        self.timers.stop(); self.mind.stop()
        if self.parts:
            self.parts.tell('stop')
        self.idle_watch.stop(); self.away_watch.stop(); self.notes.stop(); self.sound.close(); self.ear_stop(keep=True)
        if self.music_proc:
            self.music_proc.force_exit(); self.music_proc = None
        self.unbind_hotkey()
        self.log('quit')
        self.app.quit()
        return False


def main():
    app = Gtk.Application(application_id='dev.alice.companion', flags=Gio.ApplicationFlags.NON_UNIQUE)
    app.connect('activate', lambda a: setattr(a, 'alice', Alice(a)))

    def end():                                   # (stopped, or the laptop shuts down: what happened today is kept first)
        try:
            app.alice.quit()
        finally:
            app.quit()
        return False
    for sig in (signal.SIGINT, signal.SIGTERM):
        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, sig, end)
    app.run([])
    sys.exit(0)
