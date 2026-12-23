"""What Alice notices while you use the computer (Phase 3): one place that every sense reports to, and that her body,
the Awareness tab and later the AI read from.

    event    {t, what, value, since, weight, ...}     something changed; the last KEEP of them
             app, opened (at: its address), closed, workspace, switching (many in a minute), long (minutes in one app),
             away, charger, battery, heat, time, media (a player plays, pauses, stops), song (it plays another song),
             notification (app, urgency 0..2, count: a burst is one), muted (her own sound: true / false, how: mixer |
             switch), volume (her stream turned far down or up: 'down' | 'up', percent),
             screen (what is on it, a kind of thing: screen.py)
    now()    the situation at this moment; None for a sense that is switched off

All of it lives in memory while she runs. Nothing here is written to a log or a file. Window titles are `Private`: a
box that prints as "(private)" wherever it ends up, and `Secrets` knows the texts themselves, to take them out of
error messages (host.Log). An app on [awareness] private_apps, or a window whose title matches private_titles, is only
"a private app": without its name and its title.

The host feeds it: hear() with Hyprland's events, windows() with its list, laptop() every 15 s or when the charger
changes, away() from the compositor's idle signal, tick() every 15 s, player() and notified() from media.py. It never
asks for anything by itself and never waits. Song titles are Private like window titles; of a notification only its app
and urgency ever get here (media.py drops the text before anything else sees it)."""
import collections, json, re, time

from .screen import Screen

KEEP = 200
PRIVATE_APP = 'a private app'
SETTLE_MS = 300                  # a window has to keep the focus this long to count (alt-tab runs through several)
VERY_LOW = 10                    # %: this gets past quiet hours
HOT_TICKS, COOLER = 2, 15        # hot: this many readings in a row; cool again: this many degrees below
PARTS = [(5, 'morning'), (11, 'day'), (17, 'evening'), (22, 'night')]        # from this hour on
SWITCHES, SWITCH_S = 8, 60       # this many workspace switches within so many seconds: 'switching' (once a minute at most)
SENSES = ('apps', 'idle', 'power', 'heat', 'clock', 'media', 'notifications')
BURST_S = 4                      # notifications this close together are one (a burst: count goes up)
URGENCY = ('low', 'normal', 'critical')


class Private:
    """A text that must never be written down. Only show() gives it back; str(), repr(), an f-string and the log don't."""
    __slots__ = ('_text',)

    def __init__(self, text):
        self._text = text or ''

    def show(self):
        return self._text

    def __str__(self):
        return '(private)'
    __repr__ = __str__

    def __bool__(self):
        return bool(self._text)

    def __eq__(self, other):
        return isinstance(other, Private) and other._text == self._text

    def __hash__(self):
        return hash(self._text)


class Secrets:
    """The private texts seen lately, to take them out of a line that is about to be written. Needed for what other code
    puts into an error message: `KeyError: 'the title'`."""
    MOST, SHORTEST = 1000, 3

    def __init__(self):
        self.texts = collections.OrderedDict()

    def add(self, *texts):
        for t in texts:
            t = (t or '').strip()
            if len(t) < self.SHORTEST:
                continue
            if t not in self.texts:
                # as it is, and as an exception or a JSON text would spell it
                self.texts[t] = {t, repr(t)[1:-1], json.dumps(t)[1:-1]}
                if len(self.texts) > self.MOST:
                    self.texts.popitem(last=False)
            else:
                self.texts.move_to_end(t)

    def clean(self, line):
        for spelled in sorted((s for ways in self.texts.values() for s in ways if s in line), key=len, reverse=True):
            line = line.replace(spelled, '(private)')
        return line


def in_hours(hour, start, end):
    """Is `hour` in the night from start to end? The same hour twice: no night. (brain.js night() says the same.)"""
    return (hour >= start or hour < end) if start > end else start <= hour < end


def app_label(cls):
    """A name to show for a window class: what the app calls itself (its .desktop file), else the class made readable."""
    if cls not in app_label.known:
        name = None
        try:
            try:
                from gi.repository import GioUnix
                info = GioUnix.DesktopAppInfo.new(cls + '.desktop')
            except (ImportError, AttributeError):
                from gi.repository import Gio
                info = Gio.DesktopAppInfo.new(cls + '.desktop')
            name = info.get_name() if info else None
        except (TypeError, ValueError):                    # (no such file)
            pass
        tail = cls.rsplit('.', 1)[-1] if re.fullmatch(r'[\w-]+(\.[\w-]+){2,}', cls) else cls
        app_label.known[cls] = name or (tail[:1].upper() + tail[1:]) or 'a window'
    return app_label.known[cls]


app_label.known = {}


class Senses:
    def __init__(self, settings, on_event, later, on_change=lambda: None, secrets=None, clock=time.time, label=app_label):
        """on_event(event): called for each new event. on_change(): something that view() shows is different now.
        later(ms, fn): calls fn once, ms from now (a GLib timer)."""
        self.on_event, self.on_change, self.later, self.clock, self.label = on_event, on_change, later, clock, label
        self.secrets = secrets or Secrets()
        self.events = collections.deque(maxlen=KEEP)
        self.known = {}                       # address -> (class, title) of every window
        self.active = ''                      # the address that has the focus now
        self.app = None                       # {cls, title, since}: the app you are in, after SETTLE_MS
        self.space = None                     # {name, since}
        self.switches = collections.deque(maxlen=SWITCHES); self.dizzy_until = 0
        self.back_at = 0                      # when you came back to the keyboard (time in an app counts from there)
        self.settling = False
        self.gone = None                      # {on, since}: are you away from the keyboard and mouse?
        self.power = None; self.level = None  # the last reading; 'low' | 'very low' | None
        self.charger = None                   # {on, since}
        self.temp = None; self.hot = None; self.warm = 0
        self.part = None
        self.playing = None                   # {app, status, since, title (Private), _value}: the player you hear, or the last one
        self.notes = collections.deque(maxlen=50)    # when notifications came (bursts once), for "how many lately"
        self.burst = None                     # the last notification event, while more may join it
        self.muted = None; self.volume = None # her own stream: muted ({on, how, since}), its volume in the mixer
        self.screen = Screen(self)            # what kind of thing you look at
        self.stopped = lambda: False          # the stop key: quiet for a while (parts/control.py)
        self.configure(settings)

    # --- settings ---
    def configure(self, settings):
        """New settings. A sense that was switched off forgets at once what it knew."""
        self.S, B = settings['awareness'], settings['behavior']
        self.hours = (B['night_start'], B['night_end'])
        self.apps = [re.compile(p, re.I) for p in self.S['private_apps']]
        self.titles = [re.compile(p, re.I) for p in self.S['private_titles']]
        S = self.S
        if not S['apps']:
            self.app = self.space = None
        if not S['idle']:
            self.gone = None
        if not S['power']:
            self.power = self.level = self.charger = None
        if not S['heat']:
            self.temp = self.hot = None; self.warm = 0
        if not S['clock']:
            self.part = None
        if not S['media']:
            self.playing = None
        if not S['notifications']:
            self.notes.clear(); self.burst = None
        off = {w for sense, whats in {'apps': ('app', 'opened', 'closed', 'workspace', 'screen'), 'idle': ('away',), 'power': ('charger', 'battery'),
                                      'heat': ('heat',), 'clock': ('time',), 'media': ('media', 'song'), 'notifications': ('notification',)}.items()
               if not S[sense] for w in whats}
        self.events = collections.deque((e for e in self.events if e['what'] not in off), maxlen=KEEP)
        for e in self.events:                              # an app that is private from now on was private before, too
            if e['what'] == 'screen' and e.get('title') and self.private('', e['title'].show()):
                e.update(value=PRIVATE_APP, title=Private('')); e.pop('card', None)
            for k in ('value', 'before'):
                w = e.get('_' + k)
                if w and self.private(w[0], w[1].show()):
                    e[k] = PRIVATE_APP
                    if k == 'value':
                        e.pop('title', None)
            w = e.get('_player')
            if w and self.private(w[0], w[1].show()):
                e['app'] = PRIVATE_APP
        if self.playing and self.private(self.playing['_value'][0], self.playing['_value'][1].show()):
            self.playing.pop('title', None); self.playing['app'] = PRIVATE_APP
        if S['apps'] and not self.app and self.active:
            self._settle()                                 # (just switched on: the app you are in now)
        self.daytime()
        self.on_change()

    def private(self, cls, title=''):
        return any(p.fullmatch(cls or '') for p in self.apps) or any(p.search(title or '') for p in self.titles)

    def name(self, cls, title=''):
        """What may be said about a window: its app's name, or that it is private."""
        return PRIVATE_APP if self.private(cls, title) else self.label(cls or '')

    def hides(self, address):
        """Is this window one that she must not name?"""
        return address in self.known and self.private(*self.known[address])

    def public(self, cls):
        """The same for a log line, which names the class itself."""
        return PRIVATE_APP if self.private(cls) else cls

    # --- events ---
    def note(self, what, value, weight, since=None, **more):
        t = self.clock()
        e = {'t': t, 'what': what, 'value': value, 'since': since or t, 'weight': weight, **more}
        self.events.append(e)
        self.on_event(self._public(e))
        self.on_change()

    @staticmethod
    def _public(e):
        """An event without what only this file needs (the `_` keys: an app's class and title, to apply a new private_apps)."""
        return {k: v for k, v in e.items() if not k.startswith('_')}

    # --- windows (Hyprland) ---
    def windows(self, clients, workspace=None):
        """Every window there is, from Hyprland's list: their titles, and at the start which one you are in."""
        for c in clients:
            self.secrets.add(c.get('title'), c.get('initialTitle'))
            self.known[c['address']] = (c.get('class') or c.get('initialClass') or '', c.get('title') or '')
        if len(self.known) > 500:
            self.known = {c['address']: self.known[c['address']] for c in clients}
        if not self.active:
            self.active = next((c['address'] for c in clients if c.get('focusHistoryID') == 0), '')
            if self.active and not self.app:
                self._settle()
        if self.S['apps'] and self.space is None and workspace:
            self.space = {'name': str(workspace), 'since': self.clock()}

    def hear(self, name, data):
        """One of Hyprland's events (hypr.py). Titles are known to `secrets` before anything else is done with them."""
        if name == 'activewindow':                         # CLASS,TITLE (which window: the next one)
            self.secrets.add(data.partition(',')[2])
        elif name == 'activewindowv2':                     # ADDRESS, or nothing
            self.active = '0x' + data.strip().removeprefix('0x') if data.strip(' ,') else ''
            self._soon(); self._screen()
        elif name == 'windowtitlev2':                      # ADDRESS,TITLE
            a, _, title = data.partition(',')
            self.secrets.add(title)
            a = '0x' + a.removeprefix('0x')
            self.known[a] = (self.known.get(a, ('', ''))[0], title)
            if a == self.active and self.app:
                self._soon()
            if a == self.active:
                self._screen()
        elif name == 'openwindow':                         # ADDRESS,WORKSPACE,CLASS,TITLE
            a, _ws, cls, title = (data.split(',', 3) + [''] * 4)[:4]
            self.secrets.add(title)
            self.known['0x' + a.removeprefix('0x')] = (cls, title)
            if self.S['apps']:
                self.note('opened', self.name(cls, title), 0.3, at='0x' + a.removeprefix('0x'), _value=(cls, Private(title)))
                self.screen.opened()
        elif name == 'closewindow':                        # ADDRESS
            w = self.known.pop('0x' + data.strip().removeprefix('0x'), None)
            if w and self.S['apps']:
                self.note('closed', self.name(*w), 0.2, _value=(w[0], Private(w[1])))
        elif name == 'workspacev2':                        # ID,NAME
            ws = data.partition(',')[2]
            if self.S['apps'] and ws and (not self.space or ws != self.space['name']):
                t = self.clock()
                self.space = {'name': ws, 'since': t}
                self.note('workspace', ws, 0.1)
                self.switches.append(t)
                if len(self.switches) == SWITCHES and t - self.switches[0] <= SWITCH_S and t >= self.dizzy_until:
                    self.dizzy_until = t + SWITCH_S
                    self.note('switching', SWITCHES, 0.4, seconds=round(t - self.switches[0]))

    def _screen(self):
        if self.S['apps']:
            self.screen.changed()

    def _soon(self):
        if not self.settling:
            self.settling = True
            self.later(SETTLE_MS, self._settle)

    def _settle(self):
        """The focus has been still for a moment: is it another app than before?"""
        self.settling = False
        if not self.S['apps']:
            return
        w, t, was = self.known.get(self.active), self.clock(), self.app
        if not w:
            if was:                                        # no window has the focus (an empty workspace)
                self.app = None
                self.note('app', None, 0.1, **self._before(was, t))
            return
        cls, title = w
        if was and was['cls'] == cls and self.private(cls, title) == self.private(cls, was['title']):
            if was['title'] != title:
                was['title'] = title                       # another window or page of the same app: you are still in it
                self.on_change()
            return
        self.app = {'cls': cls, 'title': title, 'since': t}
        more = {} if self.private(cls, title) else {'title': Private(title)}
        self.note('app', self.name(cls, title), 0.3, _value=(cls, Private(title)), **more, **(self._before(was, t) if was else {}))

    def _before(self, was, t):
        return {'before': self.name(was['cls'], was['title']), 'before_s': round(t - was['since']), '_before': (was['cls'], Private(was['title']))}

    # --- you ---
    def away(self, on, after=0):
        """No keyboard or mouse input for `after` seconds (on), or you are back."""
        if not self.S['idle'] or bool(self.gone and self.gone['on']) == on:
            return
        t, was = self.clock(), self.gone
        self.gone = {'on': on, 'since': t - after if on else t}
        if on:
            self.note('away', True, 0.3, since=self.gone['since'])
        else:
            self.back_at = t
            if self.app:
                self.app['long'] = 0                       # (time in the app counts again from now)
            self.note('away', False, 0.7, gone_s=round(t - was['since']))

    # --- the laptop ---
    def laptop(self, power, temp):
        """power: laptop.read_power(); temp: °C or None."""
        t = self.clock()
        if self.S['power'] and power['percent'] is not None:             # (a desktop computer has no battery: nothing to notice)
            first = self.power is None
            if power != self.power:
                self.power = power
                self.on_change()
            on = power['charger']
            if self.charger is None or on != self.charger['on']:
                self.charger = {'on': on, 'since': t}
                if not first:
                    self.note('charger', on, 0.6 if on else 0.3, percent=power['percent'])
            p, low = power['percent'], self.S['battery_low']
            level = None if on else 'very low' if p <= min(VERY_LOW, low) else 'low' if p <= low else None
            if level != self.level:
                worse = level == 'very low' or (level == 'low' and self.level is None)
                self.level = level
                if worse:
                    self.note('battery', level, 1.0 if level == 'very low' else 0.8, percent=p)
        if self.S['heat'] and temp is not None:
            if self.temp is None or round(temp) != round(self.temp):
                self.on_change()
            self.temp = temp
            self.warm = self.warm + 1 if temp >= self.S['hot_degrees'] else 0
            hot = bool(self.hot and self.hot['on'])
            if not hot and self.warm >= HOT_TICKS:
                self.hot = {'on': True, 'since': t}
                self.note('heat', True, 0.6, temp=round(temp))
            elif hot and temp <= self.S['hot_degrees'] - COOLER:
                self.hot = {'on': False, 'since': t}
                self.note('heat', False, 0.2, temp=round(temp))

    # --- music and videos (media.py: the MPRIS players) ---
    def player(self, app, status, what, title=None, pid=0, at=None):
        """A player changed. app: its name on the bus ('spotify', 'firefox'); status: Playing | Paused | Stopped;
        what: 'status', 'song' (it plays another song or video) or 'gone'; title: Private; at: the address of its window."""
        if not self.S['media']:
            return
        title = title or Private('')
        hide = self.private(app, title.show())
        name = self.name(app, title.show())
        state = {'Playing': 'playing', 'Paused': 'paused'}.get(status, 'stopped') if what != 'gone' else 'stopped'
        mine = self.playing and self.playing['_value'][0] == app
        if what == 'song' or state == 'playing' or mine:
            self.playing = {'app': name, 'status': state, 'since': self.clock(), '_value': (app, title), **({} if hide else {'title': title})}
        more = {'at': at} if at else {}
        if what == 'song':
            self.note('song', name, 0.3, **more, **({} if hide else {'title': title}), _value=(app, title))
        elif what in ('status', 'gone') and (state == 'playing' or mine):
            self.note('media', state, 0.2, app=name, **more, _player=(app, title))
        else:
            self.on_change()

    # --- notifications (media.py: only the app and the urgency) ---
    def notified(self, app, urgency=1, corner=None):
        """A notification was shown (corner: where, 'top_right'). Several within BURST_S seconds are one: the first is
        noticed at once, the others only count."""
        if not self.S['notifications']:
            return
        t, u = self.clock(), max(0, min(2, int(urgency)))
        b = self.burst
        if b and t - b['last'] <= BURST_S:
            b['last'] = t
            b['e']['count'] += 1
            if u > b['e']['urgency']:
                b['e']['urgency'], b['e']['level'] = u, URGENCY[u]
            self.on_change()
            return
        self.notes.append(t)
        self.note('notification', self.public(app), 0.7 if u == 2 else 0.4, urgency=u, level=URGENCY[u], count=1, _value=(app, Private('')),
                  **({'corner': corner} if corner else {}))
        self.burst = {'last': t, 'e': self.events[-1]}

    # --- her own sound (sound.py, host.own_stream): always noticed, it is about her ---
    def own_sound(self, muted=None, volume=None, before=None, how='mixer'):
        if muted is not None:
            self.muted = {'on': bool(muted), 'how': how, 'since': self.clock()}
            self.note('muted', bool(muted), 0.8, how=how)
        if volume is not None:
            self.volume = volume
            self.note('volume', 'down' if before is not None and volume < before else 'up', 0.4, percent=volume, before=before)

    # --- the time ---
    def is_quiet(self):
        """Quiet hours: she notices, but does not react."""
        return self.stopped() or bool(self.S['quiet_hours']) and in_hours(time.localtime(self.clock()).tm_hour, *self.hours)

    def tick(self):
        """Every 15 s: the time of day, and how long you have been in the same app (without a break away from it)."""
        self.daytime()
        if self.S['apps']:
            self.screen.tick()
        a, t = self.app, self.clock()
        if not a or not self.S['apps'] or (self.gone and self.gone['on']):
            return
        minutes = (t - max(a['since'], self.back_at)) / 60
        every = max(1, self.S['long_minutes'])
        if minutes >= every * (a.get('long', 0) + 1):
            a['long'] = int(minutes // every)
            self.note('long', self.name(a['cls'], a['title']), 0.5, minutes=round(minutes))

    def daytime(self):
        hour = time.localtime(self.clock()).tm_hour
        part = next((p for h, p in reversed(PARTS) if hour >= h), 'night')
        if self.S['clock'] and part != self.part:
            first, self.part = self.part is None, part
            if not first:
                self.note('time', part, 0.2)

    # --- reading it ---
    def now(self):
        S, a, t = self.S, self.app, self.clock()
        app = None
        if a:
            hide = self.private(a['cls'], a['title'])
            app = {'name': self.name(a['cls'], a['title']), 'since': a['since'], **({} if hide else {'title': Private(a['title'])})}
        return {
            'app': app, 'workspace': self.space and dict(self.space), 'away': self.gone and dict(self.gone),
            'charger': self.charger and dict(self.charger),
            'battery': {'percent': self.power['percent'], 'status': self.power['status'], 'level': self.level} if self.power else None,
            'heat': {'temp': round(self.temp), 'hot': bool(self.hot and self.hot['on'])} if self.temp is not None else None,
            'time': {'part': self.part} if S['clock'] else None, 'quiet': self.is_quiet(),
            'media': {k: v for k, v in self.playing.items() if not k.startswith('_')} if self.playing else None,
            'notifications': {'hour': sum(1 for x in self.notes if t - x < 3600), 'last': self.notes[-1] if self.notes else None} if S['notifications'] else None,
            'sound': {'muted': bool(self.muted and self.muted['on']), 'how': self.muted and self.muted['how'], 'volume': self.volume},
        }

    def recent(self, n=KEEP):
        """The last n events, newest last."""
        return [self._public(e) for e in list(self.events)[-n:]]

    def view(self):
        """For the Awareness tab, which is drawn on the screen and nowhere else: the titles as they are."""
        def show(x):
            return x.show() if isinstance(x, Private) else {k: show(v) for k, v in x.items()} if isinstance(x, dict) else x
        return {'now': show(self.now()), 'events': [show(e) for e in self.recent(30) if e['what'] != 'screen'][-14:], 'on': {s: bool(self.S[s]) for s in SENSES}}
