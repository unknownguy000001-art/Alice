"""What she does on the computer: apps, music, windows, pranks; the stop key; the log of what she did. (parts/__init__.py says how a part
works; docs/control.md is the whole of it.)

Her body does it (js/parts/control.js: her hands are on the window) and asks here for each thing, by a fixed name with checked arguments; there
is no shell anywhere. The answer says whether it was done, or which refusal she speaks (app/defaults/pranks.json, "no").
The stop key needs nothing of her page: Hyprland runs `gdbus call ... Stop`, and stop() here puts everything back."""
import json, os, random, re, time

from gi.repository import Gio, GLib

from .. import settings as cfg
from ..control.apps import Apps, HABIT
from ..control.windows import Windows
from ..idle import IdleWatch

DID, KEEP = os.path.join(cfg.DATA_DIR, 'did.jsonl'), 400
STATE = os.path.join(cfg.DATA_DIR, 'control.json')
KEYS = ('SUPER + ESCAPE', 'SUPER + ALT + ESCAPE', 'SUPER + SHIFT + ESCAPE', 'SUPER + CTRL + ESCAPE', 'SUPER + F12')      # the stop key: yours, else the first that is free
STOP_DESC = 'alice: stop everything'
MODS = {'SUPER': 64, 'WIN': 64, 'ALT': 8, 'CTRL': 4, 'CONTROL': 4, 'SHIFT': 1}
QUIET_S = 300                    # after the stop key
A_DAY, APART_S, FIRST_S = 2, 2 * 3600, 25 * 60        # her own pranks: so many a day, so far apart, not so soon after she started
RELAXED_S, SWITCH_S = 10, 5      # no key and no mouse for so long: she may play; she may change the workspace
PRESS = {'play': 'Play', 'pause': 'Pause', 'next': 'Next', 'previous': 'Previous'}
LOUDEST, STEP = 70, 5            # %


class Part:
    def __init__(self, host):
        self.host = host
        self.test = os.environ.get('ALICE_UNIT', 'alice') != 'alice'       # (a test copy: never your real players, speakers or D-Bus apps)
        self.quiet_until = 0
        self.key = self.key_note = None
        self.started = None                      # the player she started
        self.born = time.monotonic()
        self.idle = {}                           # seconds -> since when no key and no mouse for so long
        try:
            with open(STATE) as f:
                self.day = json.load(f)
        except (OSError, ValueError):
            self.day = {}
        senses = host.senses
        self.apps = Apps(lambda x: senses.private(x) or senses.private('', x), host.log)
        self.windows = Windows(host, lambda a, why: host.send('control', what='back', at=a, why=why))
        senses.stopped = self.quiet
        self.settings()
        self.watches = []
        for s in (SWITCH_S, RELAXED_S):
            w = IdleWatch(lambda on, s=s: self.still(s, on), host.log); w.start(s); self.watches.append(w)
        self.bind()
        GLib.timeout_add_seconds(30, self.tick)
        host.app.connect('shutdown', lambda _a: self.bye())

    def settings(self):
        c = self.host.settings['control']
        self.pranks = c['pranks']
        if getattr(self, 'apps', None):
            self.apps.clean()
        if self.key_note is not None and c['stop_key'] != self.key_note:
            self.bind()

    # --- the stop key: bound while she runs, like the hide hotkey, never in your files ---
    def bind(self):
        self.unbind()
        self.key_note = want = (self.host.settings['control']['stop_key'] or '').strip()
        if not want:
            return
        from ..host import control_command
        cmd = control_command(os.environ.get('ALICE_UNIT', 'alice'), 'Stop')
        try:
            taken = [(b['modmask'], b['key'].upper(), b.get('description')) for b in self.host.hypr.json('binds') if not b['submap']]
            for key in dict.fromkeys((want, *KEYS)):
                *mods, k = [p.strip().upper() for p in key.split('+')]
                mask = sum(MODS.get(m, 0) for m in mods)
                if any(t[:2] == (mask, k) and t[2] != STOP_DESC for t in taken):
                    continue
                if any(t[:2] == (mask, k) for t in taken):         # (ours, left by a crashed run)
                    self.host.hypr.eval(f'hl.unbind({json.dumps(key)})')
                self.host.hypr.eval(f'hl.bind({json.dumps(key)}, hl.dsp.exec_cmd({json.dumps(cmd)}), {{ description = {json.dumps(STOP_DESC)} }})')
                self.key = key
                self.host.log('evt', kind='stop-key', key=key, wanted=want)
                return
        except (OSError, ValueError, KeyError) as e:
            self.host.log('error', where='stop key', msg=str(e))

    def unbind(self):
        if self.key:
            try:
                self.host.hypr.eval(f'hl.unbind({json.dumps(self.key)})')
            except OSError:
                pass
            self.key = None

    def reloaded(self):
        """Hyprland read its config again: runtime binds are gone"""
        self.key = None; self.bind()

    def stop_all(self):
        """The stop key, the tray, D-Bus Stop. First what is yours, here and at once; her body hears of it last."""
        t = time.monotonic()
        self.quiet_until = t + QUIET_S
        self.windows.back('stop'); self.windows.restore(away_only=True)
        self.pause_mine()
        self.host.parts.tell('stop')
        self.host.send('control', what='stop', seconds=QUIET_S)
        self.did('stopped everything', 'you pressed the stop key')
        self.host.log('evt', kind='stopped', ms=round((time.monotonic() - t) * 1000))

    def quiet(self):
        return time.monotonic() < self.quiet_until

    def stop(self):
        self.windows.back('stop'); self.windows.restore(away_only=True)

    def bye(self):
        self.stop(); self.unbind()
        for w in self.watches:
            w.stop()

    def pause_mine(self):
        p, self.started = self.host.players.players.get(self.started), None
        if p and p['status'] == 'Playing':
            self.press(p, 'Pause')

    # --- the log of what she did ---
    def did(self, what, why):
        """never a title: an app's public name at most"""
        try:
            os.makedirs(cfg.DATA_DIR, mode=0o700, exist_ok=True)
            with open(DID, 'a', encoding='utf-8') as f:
                f.write(json.dumps({'t': time.strftime('%F %T'), 'what': what, 'why': why}, ensure_ascii=False) + '\n')
        except OSError as e:
            self.host.log('error', where='did', msg=str(e))
        if self.host.panel_open:
            self.show()

    def lately(self, n=30):
        try:
            with open(DID, encoding='utf-8') as f:
                lines = f.readlines()
            if len(lines) > KEEP * 1.5:
                with open(DID, 'w', encoding='utf-8') as f:
                    f.writelines(lines[-KEEP:])
            out = []
            for x in reversed(lines[-n:]):
                try:
                    out.append(json.loads(x))
                except ValueError:
                    pass
            return out
        except OSError:
            return []

    def show(self, what=None):
        """the panel's "What she did" (panel.js): also: 'clear', 'forget ID'"""
        if what == 'clear':
            try:
                os.unlink(DID)
            except OSError:
                pass
        elif isinstance(what, str) and what.startswith('forget'):
            self.apps.forget(what[7:] or None)
        self.host.send('did', list=self.lately(), apps=self.apps.view(), key=self.key)

    # --- what she notices ---
    def still(self, seconds, on):
        self.idle[seconds] = time.monotonic() if on else None
        if on and seconds == RELAXED_S:
            GLib.timeout_add(random.randint(500, 4000), lambda: (self.own_idea(), False)[1])

    def sense(self, e):
        if e['what'] == 'app' and self.host.senses.app and not (self.host.senses.gone or {}).get('on'):
            a = self.host.senses.app
            if not self.host.senses.private(a['cls'], a['title']):
                GLib.timeout_add_seconds(20, self.stayed, a['cls'], a['since'])

    def stayed(self, cls, since):
        """20 seconds in it: that is using it"""
        a = self.host.senses.app
        if a and a['cls'] == cls and a['since'] == since and not self.host.senses.private(a['cls'], a['title']):
            self.apps.use(cls)
        return False

    def tick(self):
        self.habit()
        return True

    # --- her own ideas ---
    def today(self):
        d = time.strftime('%F', time.localtime(time.time() - 4 * 3600))
        if self.day.get('day') != d:
            self.day = {'day': d, 'pranks': 0, 'last': self.day.get('last', 0), 'opened': [], 'which': self.day.get('which', [])}
        return self.day

    def save_day(self):
        try:
            os.makedirs(cfg.DATA_DIR, mode=0o700, exist_ok=True)
            with open(STATE, 'w') as f:
                json.dump(self.day, f)
        except OSError as e:
            self.host.log('error', where='control', msg=str(e))

    def busy(self, seconds):
        """why she must not play or open something by herself now (None: she may)"""
        h, s = self.host, self.host.senses
        claude = h.parts and h.parts.get('claude')
        return ('stopped' if self.quiet() else 'hidden' if not h.page_ready or not h.shown or h.paused else 'fullscreen' if h.fullscreen or h.big else 'a call' if s.screen.in_call()
                else 'focus' if h.strength() == 'focus' else 'quiet hours' if s.is_quiet() else 'claude waits' if claude and claude.now == 'needs' else 'it rings' if h.timers.ringing
                else 'panel or chat' if h.panel_open or h.mind.open else 'away' if (s.gone or {}).get('on') else 'private' if s.app and s.private(s.app['cls'], s.app['title'])
                else 'you are busy' if not self.idle.get(seconds) else 'you have left' if time.monotonic() - self.idle[seconds] > 90 else None)

    def own_idea(self):
        """you have not touched anything for ten seconds: a prank, now and then"""
        d, now = self.today(), time.time()
        if not self.pranks or d['pranks'] >= A_DAY or now - d['last'] < APART_S or time.monotonic() - self.born < FIRST_S or self.busy(RELAXED_S) or random.random() > 0.2:
            return
        self.host.send('control', what='idea', do='prank')

    def habit(self):
        """at the hour you always open it, and it is not open: she does it for you"""
        d = self.today()
        if len(d['opened']) >= A_DAY or not self.pranks or self.busy(SWITCH_S):
            return
        for a, _much, days in self.apps.liked():
            if days >= HABIT and a['id'] not in d['opened'] and not self.is_open(a):
                self.host.send('control', what='idea', do='open_app', app=a['id'], hour=time.localtime().tm_hour)
                return

    def is_open(self, a):
        return any(self.apps.of_class(cls) is a for cls, _t in self.host.senses.known.values() if cls)

    # --- asked for by her body ---
    def heard(self, m):
        what = m.get('what')
        if what == 'move':
            if all(isinstance(m.get(k), (int, float)) for k in 'xy'):
                self.windows.move(m['x'] + self.origin()[0], m['y'] + self.origin()[1])
        elif what == 'back':
            self.windows.back()
        elif what == 'leave':
            self.windows.leave(); self.did('pushed a window', 'you asked')
        elif isinstance(m.get('id'), int):
            f = getattr(self, 'do_' + str(what), None)
            if not f:
                return self.host.log('evt', kind='act-refused', what=str(what)[:20], error='no such thing')
            say = lambda ok=True, **more: (self.host.log('evt', kind='control', what=what, ok=ok, **{k: v for k, v in more.items() if k == 'no'}), self.host.send('control', what='answer', id=m['id'], ok=ok, **more))
            if self.quiet() and what != 'take' and m.get('by') not in ('you', 'mind'):       # (take: the prank itself was asked for before)
                return say(False, no='busy')
            f(m, say)

    def why(self, m):
        return {'you': 'you asked', 'mind': 'you two talked'}.get(m.get('by')) or str(m.get('why') or 'her idea')[:80]

    def origin(self):
        """her page counts from the corner of her monitor, Hyprland from that of the desktop"""
        return (self.host.monitor or {}).get('x', 0), (self.host.monitor or {}).get('y', 0)

    def open_window(self, m):
        a = m.get('at')
        return a if isinstance(a, str) and re.fullmatch(r'0x[0-9a-f]+', a) and a in self.host.senses.known else None

    def do_prank(self, m, say):
        """may she, and with which windows? own: she thought of it herself, so it counts"""
        which, own = str(m.get('which') or '')[:12], m.get('by') not in ('you', 'mind') or (m.get('by') == 'mind' and not self.host.mind.open)
        d = self.today()
        if own and (not self.pranks or d['pranks'] >= A_DAY or self.busy(RELAXED_S)):
            return say(False, no='busy')
        say(windows=self.windows.free(), seen=self.windows.seen(), lately=d['which'][-3:], which=which)

    def do_begins(self, m, say):
        """a prank really begins"""
        d, which = self.today(), str(m.get('which'))
        if not re.fullmatch(r'[a-z]{2,10}', which):
            return say(False)
        if m.get('by') not in ('you', 'mind') or not self.host.mind.open and m.get('by') == 'mind':
            d['pranks'] += 1; d['last'] = time.time()
        d['which'] = [*d['which'], which][-6:]
        self.save_day()
        self.did('a prank: ' + {'carry': 'pushed a window off the screen and brought it back', 'push': 'pushed a window with her shoulder', 'hide': 'made a window disappear', 'close': 'held the close button',
                                'cursor': 'ran after your cursor', 'wifi': '"turned off" the Wi-Fi (a toy switch)'}.get(which, which), self.why(m))
        say()

    def do_take(self, m, say):
        a = self.open_window(m)
        got = a and self.windows.take(a)
        ox, oy = self.origin()
        say(bool(got), **({'at': [got[0] - ox, got[1] - oy, *got[2:]]} if got else {'no': 'window'}))

    def do_open_app(self, m, say):
        name, by = str(m.get('app') or ''), m.get('by')
        if by == 'idea':
            a = next((a for a in self.apps.list if a['id'] == name and self.apps.allowed(a)), None)
            if not a or self.busy(SWITCH_S) or self.is_open(a):
                return say(False, no='busy')
        elif name.lower() in ('', 'something', 'something i like', 'favorite', 'favourite', 'anything'):
            a = next((a for a, _m, _d in self.apps.liked() if not self.is_open(a)), None)
            if not a:
                return say(False, no='likes')
        else:
            if self.host.senses.private(name) or self.host.senses.private('', name):
                return say(False, no='private')
            a = self.apps.find(name)
        if not a or (self.test and a['dbus']):
            return say(False, no='app')

        def done(why):
            if why:
                return say(False, no='app')
            if by == 'idea':
                self.today()['opened'].append(a['id']); self.save_day()
            self.did(f"opened {a['name']}", f"you always open it at {time.localtime().tm_hour} o'clock" if by == 'idea' else self.why(m))
            say(name=a['name'])
        self.apps.open(a, done)

    # --- music and the volume ---
    def player(self, press):
        s = self.host.senses
        ps = [p for p in self.host.players.players.values() if not s.private(p['app'], p['title'].show()) and (not self.test or p['app'].startswith('alicetest'))]
        playing = [p for p in ps if p['status'] == 'Playing']
        if press == 'play' and not playing:
            playing = [p for p in ps if p['status'] == 'Paused'] or ps
        return max(playing or (ps if press in ('next', 'previous') else []), key=lambda p: p['since'], default=None)

    def press(self, p, method, done=lambda ok: None):
        def finish(bus, res):
            try:
                bus.call_finish(res); done(True)
            except GLib.Error:
                done(False)
        Gio.bus_get_sync(Gio.BusType.SESSION).call(p['name'], '/org/mpris/MediaPlayer2', 'org.mpris.MediaPlayer2.Player', method, None, None, Gio.DBusCallFlags.NO_AUTO_START, 1500, None, finish)

    def do_media(self, m, say):
        press = m.get('press')
        if press in ('louder', 'quieter'):
            return self.volume(press, m, say)
        if press not in PRESS:
            return say(False, no='what')
        p = self.player(press)
        if not p:
            return say(False, no='music')
        was = p['status']

        def done(ok):
            if ok:
                if press == 'play' and was != 'Playing':
                    self.started = next((u for u, x in self.host.players.players.items() if x is p), None)
                elif press == 'pause':
                    self.started = None
                self.did({'play': 'started the music', 'pause': 'paused the music', 'next': 'next song', 'previous': 'the song before'}[press], self.why(m))
            say(ok, **({} if ok else {'no': 'music'}))
        self.press(p, PRESS[press], done)

    def volume(self, press, m, say):
        sink = os.environ.get('PULSE_SINK') or ('' if self.test else '@DEFAULT_SINK@')
        if not sink:
            return say(False, no='what')

        def got(text):
            v = [int(x) for x in re.findall(r'(\d+)%', text)]
            if not v:
                return say(False, no='what')
            now = max(v)
            if press == 'louder' and now >= LOUDEST:
                return say(False, no='loud')
            to = min(LOUDEST, now + STEP) if press == 'louder' else max(0, now - STEP)
            self.run(['pactl', 'set-sink-volume', sink, f'{to}%'], lambda _t: (self.did(f'volume {to}%', self.why(m)), say(percent=to)))
        self.run(['pactl', 'get-sink-volume', sink], got)

    @staticmethod
    def run(args, then):
        def done(p, res):
            try:
                then(p.communicate_utf8_finish(res)[1] or '')
            except GLib.Error:
                then('')
        try:
            Gio.Subprocess.new(args, Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_SILENCE).communicate_utf8_async(None, None, done)
        except GLib.Error:
            then('')

    # --- windows you ask for ---
    def do_tidy(self, m, say):
        n = self.windows.tidy()
        if n:
            self.did(f'put {n} windows side by side', self.why(m))
        say(bool(n), **({} if n else {'no': 'tidy'}))

    def do_minimize(self, m, say):
        a = self.open_window(m); ok = bool(a) and self.windows.minimize(a)
        if ok:
            self.did('put a window away', self.why(m))
        say(ok, **({} if ok else {'no': 'window'}))

    def do_restore(self, m, say):
        n = self.windows.restore()
        if n:
            self.did('put your windows back' if n > 1 else 'put your window back', self.why(m))
        say(bool(n), **({} if n else {'no': 'nothing'}))

    def do_bring(self, m, say):
        a = self.open_window(m)
        ok = bool(a and self.idle.get(SWITCH_S)) and self.windows.bring(a)
        if ok:
            self.did('brought a window to the front', self.why(m))
        say(ok, **({} if ok else {'no': 'typing' if a and not self.idle.get(SWITCH_S) else 'window'}))

    def do_workspace(self, m, say):
        try:
            n = int(m.get('number'))
        except (TypeError, ValueError):
            n = 0
        if not 1 <= n <= 10:
            return say(False, no='what')
        if not self.idle.get(SWITCH_S):
            return say(False, no='typing')
        if self.windows.do(f'focus({{ workspace = "{n}" }})'):
            self.did(f'went to workspace {n}', self.why(m))
            return say()
        say(False, no='what')

    # --- orders of the app's own (host.do) ---
    def order(self, what, o):
        if what == 'stop':
            self.stop_all(); return True
        if what == 'test_idea' and self.test:    # films: as if the moment had come. habit HOUR of an app
            self.host.send('control', what='idea', do=o.get('clip') or 'prank', app=o.get('app'), hour=time.localtime().tm_hour); return True
        return False

    def status(self):
        d = self.today()
        return {'key': self.key, 'apps': len(self.apps.list), 'known': len(self.apps.used), 'pranks_today': d['pranks'], 'held': bool(self.windows.held), 'kept': len(self.windows.kept),
                'quiet_s': max(0, round(self.quiet_until - time.monotonic())), 'busy': self.busy(RELAXED_S), 'still': [k for k, v in self.idle.items() if v]}
