"""The apps she may open, and which ones you like.

She may only name an app; what is started is its installed .desktop file, as your launcher would, without any argument. Never one that runs in
a terminal (that would be a command), a private one, or one that changes the system (BAD, and the categories Settings and System).

What you like: how often and at which hour you use an app, in ~/.local/share/alice/apps.json: {class: {"hours": {"21": ["2026-12-23", ...]},
"n": 12}}. No titles, no private apps; the panel shows it and can delete it."""
import json, os, re, threading, time

from gi.repository import Gio, GLib

from .. import settings as cfg

FILE = os.path.join(cfg.DATA_DIR, 'apps.json')
BAD = re.compile(r'install|restore|snapper|btrfs|partition|gparted|kernel|uuctl|logout|log out|shut ?down|reboot|firewall|password|keyring|kwallet|wallet|alice', re.I)
SYSTEM_BUT_FINE = {'TerminalEmulator', 'FileManager', 'Monitor'}
DAYS, HABIT = 14, 3              # so many days of an hour are kept; used at the same hour on so many of them: a habit
NOT_FOR_CHILD = ('LD_PRELOAD', '__EGL_VENDOR_LIBRARY_FILENAMES', '__GLX_VENDOR_LIBRARY_NAME', 'VK_DRIVER_FILES', 'VK_ICD_FILENAMES', 'CUDA_VISIBLE_DEVICES', 'PULSE_SINK')


def plain(s):
    return re.sub(r'[^\w]+', '', (s or '').lower())


class Apps:
    def __init__(self, private, log):
        """private(class or name) -> must she not know it?"""
        self.private, self.log = private, log
        self.list = []                           # [{id, name, cls, keys}]
        try:
            with open(FILE, encoding='utf-8') as f:
                d = json.load(f)
            self.used = {k: {'hours': {h: [str(x) for x in v][-DAYS:] for h, v in u['hours'].items()}, 'n': int(u['n'])} for k, u in d.items()}
        except (OSError, ValueError, KeyError, AttributeError, TypeError):
            self.used = {}
        self.read()
        self.monitor = Gio.AppInfoMonitor.get()
        self.monitor.connect('changed', lambda *_a: self.read())

    def read(self):
        def work():
            out = []
            for a in Gio.AppInfo.get_all():
                try:
                    cats = set((a.get_categories() or '').split(';'))
                    text = f'{a.get_id()} {a.get_name()}'
                    if not a.should_show() or a.get_nodisplay() or a.get_boolean('Terminal') or BAD.search(text) or (cats & {'System', 'Settings'} and not cats & SYSTEM_BUT_FINE):
                        continue
                    stem = a.get_id().removesuffix('.desktop')
                    wm = a.get_startup_wm_class()
                    out.append({'id': a.get_id(), 'name': a.get_name(), 'cls': wm or stem, 'dbus': a.get_boolean('DBusActivatable'),
                                'keys': {plain(x) for x in (stem, stem.rsplit('.', 1)[-1], wm, a.get_name()) if x}})
                except (TypeError, AttributeError):
                    continue
            GLib.idle_add(lambda: (setattr(self, 'list', out), False)[1])
        threading.Thread(target=work, name='apps', daemon=True).start()

    def allowed(self, a):
        return not any(self.private(x) for x in (a['cls'], a['name'], a['id'].removesuffix('.desktop'), a['name'].lower().replace(' ', '-')))

    def find(self, name):
        """what you or the model called it -> one of the list, or None: the whole name, then its beginning, then a word of it"""
        n = plain(name)
        if len(n) < 2:
            return None
        ok = [a for a in self.list if self.allowed(a)]
        return next((a for test in (lambda a: n in a['keys'], lambda a: any(k.startswith(n) for k in a['keys']), lambda a: len(n) > 3 and any(n in k for k in a['keys'])) for a in ok if test(a)), None)

    def open(self, a, done):
        """done(why): None when it was started"""
        info = next((x for x in Gio.AppInfo.get_all() if x.get_id() == a['id']), None)
        if not info:
            return done('gone')
        ctx = Gio.AppLaunchContext()
        for k in NOT_FOR_CHILD:                  # (what only she needs)
            ctx.unsetenv(k)
        ctx.connect('launched', lambda _c, _i, data: self.leave_nest((data.unpack() or {}).get('pid')))
        here = os.getcwd()
        try:
            os.chdir(os.path.expanduser('~'))    # (it starts at home, not in her folder)
            ok = info.launch([], ctx)
        except (GLib.Error, OSError) as e:
            self.log('error', where='open', msg=str(e)); ok = False
        finally:
            os.chdir(here)
        done(None if ok else 'failed')

    def leave_nest(self, pid):
        """An app she started must not end when she does: out of her systemd unit, into a scope of its own."""
        if not pid:
            return
        args = GLib.Variant('(ssa(sv)a(sa(sv)))', (f'app-alice-{pid}.scope', 'fail', [('PIDs', GLib.Variant('au', [pid])), ('CollectMode', GLib.Variant('s', 'inactive-or-failed')), ('Slice', GLib.Variant('s', 'app.slice'))], []))

        def done(bus, res):
            try:
                bus.call_finish(res)
            except GLib.Error as e:
                self.log('evt', kind='app-scope', why=e.message[:80])
        Gio.bus_get_sync(Gio.BusType.SESSION).call('org.freedesktop.systemd1', '/org/freedesktop/systemd1', 'org.freedesktop.systemd1.Manager', 'StartTransientUnit', args, None,
                                                   Gio.DBusCallFlags.NONE, 3000, None, done)

    # --- what you like ---
    def of_class(self, cls):
        c = plain(cls)
        return next((a for a in self.list if c in a['keys'] or c == plain(a['cls'])), None)

    def use(self, cls, t=None):
        """you are in this app now"""
        a = self.of_class(cls)
        if not a or not self.allowed(a) or self.private(cls):
            return
        now = time.localtime(t or time.time())
        u = self.used.setdefault(a['id'], {'hours': {}, 'n': 0})
        days, day = u['hours'].setdefault(str(now.tm_hour), []), time.strftime('%F', now)
        if day not in days:
            days.append(day); del days[:-DAYS]
        u['n'] += 1
        self.save()

    def clean(self):
        """an app that became private is forgotten"""
        bad = [k for k in self.used for a in self.list if a['id'] == k and not self.allowed(a)]
        for k in bad:
            del self.used[k]
        if bad:
            self.save()

    def forget(self, key=None):
        if key is None:
            self.used = {}
        else:
            self.used.pop(key, None)
        self.save()

    def save(self):
        try:
            os.makedirs(cfg.DATA_DIR, mode=0o700, exist_ok=True)
            with open(FILE + '.new', 'w', encoding='utf-8') as f:
                json.dump(self.used, f)
            os.replace(FILE + '.new', FILE)
        except OSError as e:
            self.log('error', where='apps', msg=str(e))

    def liked(self, hour=None):
        """[(app, how much, days at this hour)], the best first"""
        h = time.localtime().tm_hour if hour is None else hour
        out = []
        for k, u in self.used.items():
            a = next((a for a in self.list if a['id'] == k), None)
            if a and self.allowed(a):
                days = len(u['hours'].get(str(h), []))
                out.append((a, days * 5 + min(20, u['n']) / 4, days))
        return sorted(out, key=lambda x: -x[1])

    def view(self):
        out = []
        for k, u in sorted(self.used.items(), key=lambda x: -x[1]['n'])[:12]:
            a = next((a for a in self.list if a['id'] == k), None)
            best = max(u['hours'].items(), key=lambda x: len(x[1]), default=(None, []))
            if a and self.allowed(a):
                out.append({'id': k, 'name': a['name'], 'times': u['n'], 'hour': int(best[0]) if len(best[1]) >= HABIT else None})
        return out
