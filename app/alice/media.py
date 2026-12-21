"""Music players and notifications, without ever waiting (Phase 3, round 3.4).

Players: the MPRIS media players on the session bus (Spotify, browsers, mpv, ...). Everything is asked
asynchronously and then kept up to date by their signals (PropertiesChanged, NameOwnerChanged), so that reading what
plays (`playing()`, `status()`) is a look into a dict: no call ever waits on a player that is slow or stuck. Song
titles, artists and page addresses are `senses.Private` (they print as "(private)") and go into the log's secrets.

Notifications: a D-Bus connection of its own that becomes a monitor (org.freedesktop.DBus.Monitoring.BecomeMonitor)
for the Notify calls to the notification daemon (Noctalia). A monitor connection can do nothing else, so it is never
the one the tray, the D-Bus control or the players use. Noctalia keeps showing every notification as before. Of each
call only the app's name and the urgency are taken; the summary and the body are never read: the message is dropped
in the filter, in GDBus's own thread, before anything else sees it."""
import time

from gi.repository import Gio, GLib

from .senses import Private

MPRIS = 'org.mpris.MediaPlayer2.'
PATH = '/org/mpris/MediaPlayer2'
PLAYER = 'org.mpris.MediaPlayer2.Player'
SETTLE_MS = 1200                 # a player sends several changes for one new song (metadata, then status): one look
NOTIFY_RULE = "type='method_call',interface='org.freedesktop.Notifications',member='Notify'"


def app_of(bus_name):
    """'org.mpris.MediaPlayer2.firefox.instance_1_42' -> 'firefox'"""
    rest = bus_name[len(MPRIS):] if bus_name.startswith(MPRIS) else bus_name
    return rest.split('.instance', 1)[0].split('.', 1)[0] or rest


class Players:
    """The media players and what they play. on_change(player, what): what is 'status' (playing / paused / stopped),
    'song' (another song or video, while it plays) or 'gone'. A player: {name, app, pid, status, title, url, since}."""

    def __init__(self, on_change, secrets, log):
        self.on_change, self.secrets, self.log = on_change, secrets, log
        self.players = {}                # unique bus name (':1.42') -> player
        self.owners = {}                 # well-known name -> unique name
        self.bus = None
        self.subs = []
        self.settling = {}               # unique name -> GLib source (a song change waits SETTLE_MS)

    def start(self):
        try:
            self.bus = Gio.bus_get_sync(Gio.BusType.SESSION)      # (the connection she already has: no waiting)
        except GLib.Error as e:
            self.log('error', where='mpris', msg=e.message); return
        self.subs = [
            self.bus.signal_subscribe('org.freedesktop.DBus', 'org.freedesktop.DBus', 'NameOwnerChanged', '/org/freedesktop/DBus',
                                      MPRIS.rstrip('.'), Gio.DBusSignalFlags.MATCH_ARG0_NAMESPACE, self._owner_changed),
            self.bus.signal_subscribe(None, 'org.freedesktop.DBus.Properties', 'PropertiesChanged', PATH, PLAYER,
                                      Gio.DBusSignalFlags.NONE, self._props_changed)]
        self._call('org.freedesktop.DBus', '/org/freedesktop/DBus', 'org.freedesktop.DBus', 'ListNames', None, self._names)

    def stop(self):
        for s in self.subs:
            self.bus.signal_unsubscribe(s)
        self.subs = []

    def _call(self, dest, path, iface, method, args, done, timeout=1000):
        def finish(bus, res):
            try:
                out = bus.call_finish(res).unpack()
            except GLib.Error:
                return                                         # a player that went away or doesn't answer
            done(out)
        self.bus.call(dest, path, iface, method, args, None, Gio.DBusCallFlags.NONE, timeout, None, finish)

    def _names(self, out):
        for n in out[0]:
            if n.startswith(MPRIS):
                self._found(n, None, startup=True)

    def _owner_changed(self, _bus, _sender, _path, _iface, _sig, params):
        name, old, new = params.unpack()
        if not name.startswith(MPRIS):
            return
        if old and self.owners.get(name) == old:
            self.owners.pop(name)
            p = self.players.pop(old, None)
            if p:
                self.on_change(p, 'gone')
        if new:
            self._found(name, new)

    def _found(self, name, unique, startup=False):
        """A player is there: who it is (unique name, process) and what it plays now. What plays when she starts is no
        news; a player that appears later and plays at once has started to play."""
        def owner(out):
            u = out[0]
            self.owners[name] = u
            p = self.players.setdefault(u, {'name': name, 'app': app_of(name), 'pid': 0, 'status': 'Stopped', 'title': Private(''),
                                            'url': Private(''), 'key': None, 'since': time.time(), 'told': None, 'heard': None})
            self._call('org.freedesktop.DBus', '/org/freedesktop/DBus', 'org.freedesktop.DBus', 'GetConnectionUnixProcessID',
                       GLib.Variant('(s)', (u,)), lambda o: p.update(pid=o[0]))

            def first(o):
                self._update(u, o[0], tell=False)
                p['heard'] = p['key']
                p['told'] = 'Stopped' if not startup else p['status']
                if not startup:
                    self._soon(u)
            self._call(u, PATH, 'org.freedesktop.DBus.Properties', 'GetAll', GLib.Variant('(s)', (PLAYER,)), first)
        if unique:
            owner((unique,))
        else:
            self._call('org.freedesktop.DBus', '/org/freedesktop/DBus', 'org.freedesktop.DBus', 'GetNameOwner', GLib.Variant('(s)', (name,)), owner)

    def _props_changed(self, _bus, sender, _path, _iface, _sig, params):
        _i, changed, _gone = params.unpack()
        if sender in self.players:
            self._update(sender, changed)

    def _update(self, u, props, tell=True):
        p = self.players.get(u)
        if not p:
            return
        meta = props.get('Metadata')
        if meta is not None:
            title, url = str(meta.get('xesam:title') or ''), str(meta.get('xesam:url') or '')
            artists = meta.get('xesam:artist') or []
            self.secrets.add(title, url, str(meta.get('xesam:album') or ''), *(a for a in artists if isinstance(a, str)))
            p['title'], p['url'] = Private(title), Private(url)
            p['key'] = hash((str(meta.get('mpris:trackid') or ''), title))      # (which song: never the title itself)
        if props.get('PlaybackStatus'):
            p['status'] = props['PlaybackStatus']
        if tell and p['told'] is not None:
            self._soon(u)

    def _soon(self, u):
        """Players send several changes for one thing (a new song: its metadata, then its status; seeking: paused and
        playing again): what counts is how it is SETTLE_MS later."""
        if u not in self.settling:
            self.settling[u] = GLib.timeout_add(SETTLE_MS, self._settled, u)

    def _settled(self, u):
        self.settling.pop(u, None)
        p = self.players.get(u)
        if not p:
            return False
        if p['status'] != p['told']:
            p['told'], p['since'] = p['status'], time.time()
            self.on_change(p, 'status')
        if p['status'] == 'Playing' and p['key'] != p['heard']:
            news = p['heard'] is not None or bool(p['title'])
            p['heard'] = p['key']
            if news and (p['title'] or p['url']):
                self.on_change(p, 'song')
        return False

    # --- reading it: no call, only what is known ---
    def playing(self):
        """{pid: [page or file addresses]} of the players that play now (for hiding her over a fullscreen video)."""
        out = {}
        for p in self.players.values():
            if p['status'] == 'Playing' and p['pid']:
                out.setdefault(p['pid'], []).append(p['url'].show())
        return out

    def status(self):
        """{pid: set of PlaybackStatus}"""
        out = {}
        for p in self.players.values():
            if p['pid']:
                out.setdefault(p['pid'], set()).add(p['status'])
        return out


class Notifications:
    """Listens along to the Notify calls on the session bus. heard(app, urgency 0 low | 1 normal | 2 critical) is
    called on the main loop. The text of a notification is never read."""

    def __init__(self, heard, log):
        self.heard, self.log = heard, log
        self.conn = None
        self.wanted = False

    def start(self):
        if self.wanted:
            return
        self.wanted = True
        try:
            addr = Gio.dbus_address_get_for_bus_sync(Gio.BusType.SESSION, None)
        except GLib.Error as e:
            self.log('error', where='notifications', msg=e.message); return
        flags = Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION
        Gio.DBusConnection.new_for_address(addr, flags, None, None, self._connected)

    def stop(self):
        self.wanted = False
        if self.conn:
            self.conn.close(None, None, None)                  # (a monitor can only stop by going away)
            self.conn = None

    def _connected(self, _src, res):
        try:
            conn = Gio.DBusConnection.new_for_address_finish(res)
        except GLib.Error as e:
            self.log('error', where='notifications', msg=e.message); return
        if not self.wanted:
            conn.close(None, None, None); return
        self.conn = conn
        conn.add_filter(self._filter)
        conn.call('org.freedesktop.DBus', '/org/freedesktop/DBus', 'org.freedesktop.DBus.Monitoring', 'BecomeMonitor',
                  GLib.Variant('(asu)', ([NOTIFY_RULE], 0)), None, Gio.DBusCallFlags.NONE, 2000, None, self._monitoring)

    def _monitoring(self, conn, res):
        try:
            conn.call_finish(res)
            self.log('evt', kind='notifications', listening=True)
        except GLib.Error as e:
            self.log('error', where='notifications', msg=e.message)

    def _filter(self, _conn, msg, incoming):
        """In GDBus's thread. Every call that arrives here is someone else's (a monitor only overhears): it is dropped,
        never answered (a monitor that sends anything is thrown off the bus)."""
        if not incoming or msg.get_message_type() != Gio.DBusMessageType.METHOD_CALL:
            return msg
        if msg.get_member() == 'Notify' and msg.get_interface() == 'org.freedesktop.Notifications':
            try:
                body = msg.get_body()
                app = body.get_child_value(0).get_string()
                hints = body.get_child_value(6)
                u = hints.lookup_value('urgency', GLib.VariantType.new('y'))
                entry = hints.lookup_value('desktop-entry', GLib.VariantType.new('s'))
                if not app or app == 'notify-send':
                    app = entry.get_string() if entry else app
                urgency = u.get_byte() if u else 1
            except (TypeError, ValueError, AttributeError):
                return None
            GLib.idle_add(lambda: (self.heard(app or 'an app', min(2, urgency)), False)[1])
        return None
