"""Alarms, timers and focus sessions (Phase 3, round 3.7).

- timer: rings so many minutes from now. alarm: rings at a clock time (the next one: today, or tomorrow if it has passed).
  focus: a session of work and breaks ([timers] focus_minutes / break_minutes / focus_rounds, 25/5 x4). While you work she
  sits quietly on your window and reacts as in Focus (host.focusing); at a break she stretches and calls you.
- Kept in alarms.toml next to the settings file (~/.config/alice/alarms.toml; a test's own folder in tests), so they
  survive a restart. No labels or other texts: only kinds and times.
- Ringing: her sound player rings (sound.ring; [timers] sound and volume, also in Focus and quiet hours) and her page
  calls you. One click on her (not in the first 1.5 s), Tray > Stop the alarm, the panel or D-Bus `Do "dismiss"` stops it.
  It gives up after [timers] ring_seconds.
- The wall clock decides, checked when the next one is due but at least every 30 s (GLib's timers stand still while the
  laptop sleeps) and at once when logind says it woke up. One that came due more than MISSED_S before it could ring
  (the laptop slept, or she was not running) is told instead (missed), not rung.
All of this runs in the host's main loop and never waits: a check is a few comparisons."""
import json, os, time, tomllib

from gi.repository import Gio, GLib

KINDS = ('timer', 'alarm', 'focus')
MISSED_S = 90                  # later than this: told as missed, not rung
MAX_WAIT_S = 30                # the wall clock is looked at least this often while something is set
GUARD_S = 1.5                  # a click this soon after it starts ringing is still a poke (it was on its way already)
FIELDS = ('id', 'kind', 'at', 'clock', 'seconds', 'phase', 'round', 'rounds', 'work', 'pause')


def parse_clock(text):
    """'7:30', '07:30', '19:05' -> (h, m), else None"""
    h, sep, m = str(text).strip().partition(':')
    if not sep or not h.isdigit() or not m.isdigit() or len(m) != 2:
        return None
    h, m = int(h), int(m)
    return (h, m) if 0 <= h < 24 and 0 <= m < 60 else None


def next_at(h, m, now=None):
    """the next time the clock shows h:m (today, or tomorrow), as seconds since 1970"""
    now = time.time() if now is None else now
    t = time.localtime(now)
    at = time.mktime((t.tm_year, t.tm_mon, t.tm_mday, h, m, 0, 0, 0, -1))
    if at <= now + 1:
        t2 = time.localtime(now + 86400)
        at = time.mktime((t2.tm_year, t2.tm_mon, t2.tm_mday, h, m, 0, 0, 0, -1))
    return at


class Timers:
    def __init__(self, host, path):
        self.h, self.path = host, path
        self.items = []                # {id, kind, at, ...}: what is set
        self.ringing = None            # {id, kind, what, since}: what rings now
        self.src = 0                   # the GLib timeout for the next check
        self.give_up = 0
        self.n = 0
        self.system = None; self.sleep_sub = 0

    def T(self):
        return self.h.settings['timers']

    # --- the file ---
    def load(self):
        try:
            with open(self.path, 'rb') as f:
                d = tomllib.load(f)
        except FileNotFoundError:
            d = {}
        except (OSError, tomllib.TOMLDecodeError) as e:
            self.h.log('error', where='alarms', msg=str(e)); d = {}
        self.items = []
        for x in d.get('alarm', []) if isinstance(d.get('alarm'), list) else []:
            if isinstance(x, dict) and x.get('kind') in KINDS and isinstance(x.get('at'), (int, float)) and isinstance(x.get('id'), str):
                self.items.append({k: x[k] for k in FIELDS if k in x})
        self.n = max([int(x['id'][1:]) for x in self.items if x['id'][1:].isdigit()] + [0])

    def save(self):
        lines = ["# Alice's alarms, timers and focus session. She writes this file and reads it when she starts,",
                 '# so they survive a restart. at: seconds since 1970 (the comment says when, in your time).', '']
        for x in self.items:
            lines.append(f"[[alarm]]   # {time.strftime('%a %Y-%m-%d %H:%M:%S', time.localtime(x['at']))}")
            lines += [f'{k} = {json.dumps(x[k])}' for k in FIELDS if k in x]
            lines.append('')
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            with open(self.path + '.new', 'w') as f:
                f.write('\n'.join(lines))
            os.replace(self.path + '.new', self.path)
        except OSError as e:
            self.h.log('error', where='alarms', msg=str(e))

    # --- start, stop ---
    def start(self):
        self.load()
        f = self.focus_item()
        if f and f['phase'] == 'work' and f['at'] > time.time():
            self.h.set_focus(True, f)                   # a session that was running when she restarted
        self.check(first=True)
        Gio.bus_get(Gio.BusType.SYSTEM, None, self._on_system)

    def _on_system(self, _src, res):
        try:
            self.system = Gio.bus_get_finish(res)
        except GLib.Error as e:
            self.h.log('error', where='alarms', msg=f'no system bus (no wake-up check): {e.message}'); return
        self.sleep_sub = self.system.signal_subscribe('org.freedesktop.login1', 'org.freedesktop.login1.Manager', 'PrepareForSleep',
                                                      '/org/freedesktop/login1', None, Gio.DBusSignalFlags.NONE, self._sleep, None)

    def _sleep(self, _conn, _sender, _path, _iface, _signal, params, _data):
        if not params.unpack()[0]:                      # it woke up
            self.h.log('evt', kind='woke')
            GLib.idle_add(lambda: (self.check(), False)[1])

    def stop(self):
        if self.src:
            GLib.source_remove(self.src); self.src = 0
        if self.ringing:
            self.h.sound.stop(self.ringing['id'])
        if self.system and self.sleep_sub:
            self.system.signal_unsubscribe(self.sleep_sub); self.sleep_sub = 0

    # --- what you set ---
    def new_id(self, kind):
        self.n += 1
        return f'{kind[0]}{self.n}'

    def timer(self, minutes=None, seconds=None):
        try:
            s = float(seconds) if seconds not in (None, '') else float(minutes if minutes not in (None, '') else self.T()['timer_minutes']) * 60
        except ValueError:
            return 'minutes must be a number'
        if not 1 <= s <= 24 * 3600:
            return 'a timer is from 1 second to 24 hours'
        x = {'id': self.new_id('timer'), 'kind': 'timer', 'at': time.time() + s, 'seconds': round(s, 1)}
        return self.add(x)

    def alarm(self, at):
        hm = parse_clock(at)
        if not hm:
            return 'at must be a time like 7:30 or 19:05'
        clock = f'{hm[0]:02d}:{hm[1]:02d}'
        if any(x['kind'] == 'alarm' and x.get('clock') == clock for x in self.items):
            return f'there is an alarm at {clock} already'
        return self.add({'id': self.new_id('alarm'), 'kind': 'alarm', 'at': next_at(*hm), 'clock': clock})

    def focus(self, work=None, pause=None, rounds=None):
        T = self.T()
        try:
            work = float(work or T['focus_minutes']); pause = float(pause or T['break_minutes']); rounds = int(rounds or T['focus_rounds'])
        except ValueError:
            return 'work, pause and rounds must be numbers'
        if not (0.05 <= work <= 240 and 0.05 <= pause <= 60 and 1 <= rounds <= 20):
            return 'work is 0.05-240 minutes, pause 0.05-60, rounds 1-20'
        old = self.focus_item()
        if old:
            self.items.remove(old)
        x = {'id': self.new_id('focus'), 'kind': 'focus', 'at': time.time() + work * 60, 'phase': 'work', 'round': 1, 'rounds': rounds,
             'work': work, 'pause': pause}
        err = self.add(x)
        self.h.set_focus(True, x)
        return err

    def add(self, x):
        self.items.append(x)
        self.h.log('evt', kind='alarm-set', id=x['id'], what=x['kind'], **{k: x[k] for k in ('clock', 'seconds', 'work', 'pause', 'rounds') if k in x})
        self.save(); self.arm(); self.h.timers_changed()
        return None

    def cancel(self, what=''):
        """what: an id, a kind (timer, alarm, focus) or all/'' (everything)"""
        gone = [x for x in self.items if what in ('', 'all', x['id'], x['kind'])]
        if not gone:
            return f'nothing to cancel: {what}' if what else 'nothing is set'
        for x in gone:
            self.items.remove(x)
            if x['kind'] == 'focus':
                self.h.set_focus(False, None)
        if self.ringing and what in ('', 'all', self.ringing['id'], self.ringing['kind']):
            self.dismiss('cancelled')
        self.h.log('evt', kind='alarm-cancelled', ids=[x['id'] for x in gone])
        self.save(); self.arm(); self.h.timers_changed()
        return None

    def focus_item(self):
        return next((x for x in self.items if x['kind'] == 'focus'), None)

    # --- the clock ---
    def arm(self):
        if self.src:
            GLib.source_remove(self.src); self.src = 0
        if self.items:
            wait = min(x['at'] for x in self.items) - time.time()
            self.src = GLib.timeout_add(int(max(0.05, min(wait + 0.02, MAX_WAIT_S)) * 1000), self._due)

    def _due(self):
        self.src = 0
        self.check()
        return False

    def check(self, first=False):
        now, changed = time.time(), False
        for x in sorted(self.items, key=lambda x: x['at']):
            if x['at'] > now:
                continue
            changed = True
            late = now - x['at']
            if x['kind'] != 'focus':
                self.items.remove(x)
                self.missed(x, first) if late > MISSED_S else self.ring(x, x['kind'])
            elif late > MISSED_S:                         # a session the laptop slept through: it is over
                self.items.remove(x); self.h.set_focus(False, None); self.missed(x, first)
            elif x['phase'] == 'work' and x['round'] >= x['rounds']:
                self.items.remove(x); self.h.set_focus(False, None); self.ring(x, 'focus_done')
            elif x['phase'] == 'work':
                x.update(phase='break', at=now + x['pause'] * 60); self.h.set_focus(False, x); self.ring(x, 'focus_break')
            else:
                x.update(phase='work', at=now + x['work'] * 60, round=x['round'] + 1); self.h.set_focus(True, x); self.ring(x, 'focus_back')
        if changed:
            self.save(); self.h.timers_changed()
        self.arm()

    # --- ringing ---
    SOUND = {'alarm': ('alarm', 1.6, 999), 'timer': ('timer', 1.6, 999), 'focus_done': ('timer', 1.6, 999),
             'focus_break': ('break', 2.0, 999), 'focus_back': ('timer', 1.0, 2)}

    def ring(self, x, what):
        if self.ringing:
            self.dismiss('replaced')
        kind, every, times = self.SOUND[what]
        ring_s = float(self.T()['ring_seconds'])
        times = min(times, max(1, int(ring_s / every)))
        sounded = self.h.sound.ring(x['id'], kind, every=every, times=times)
        self.ringing = {'id': x['id'], 'kind': x['kind'], 'what': what, 'since': time.time(), 'clock': x.get('clock')}
        self.h.log('evt', kind='ring', id=x['id'], what=what, sounded=sounded)
        if what != 'focus_back':                        # (the way back to work is a short call: no need to stop it)
            self.give_up = GLib.timeout_add(int(ring_s * 1000), self._give_up, x['id'])
        self.h.on_ring(self.ringing)

    def _give_up(self, rid):
        self.give_up = 0
        if self.ringing and self.ringing['id'] == rid:
            self.dismiss('nobody came')
        return False

    def dismiss(self, how='you'):
        """Stop the ringing. how: you (a click on her, the tray, the panel, D-Bus), nobody came, replaced, cancelled"""
        r = self.ringing
        if not r:
            return 'nothing is ringing'
        if how == 'click' and time.time() - r['since'] < GUARD_S:
            return 'too soon: a click already on its way'
        self.ringing = None
        if self.give_up:
            GLib.source_remove(self.give_up); self.give_up = 0
        self.h.sound.stop(r['id'])
        self.h.log('evt', kind='ring-stopped', id=r['id'], how=how, after=round(time.time() - r['since'], 1))
        self.h.on_ring(None, how)
        return None

    def missed(self, x, first):
        clock = x.get('clock') or time.strftime('%H:%M', time.localtime(x['at']))
        self.h.log('evt', kind='alarm-missed', id=x['id'], what=x['kind'], clock=clock, at_start=first)
        self.h.on_missed(x['kind'], clock)

    # --- for the page, the panel, the tray and Status ---
    def view(self):
        now = time.time()
        return {'items': [{'id': x['id'], 'kind': x['kind'], 'left': round(x['at'] - now), 'at': time.strftime('%H:%M', time.localtime(x['at'])),
                           **{k: x[k] for k in ('clock', 'phase', 'round', 'rounds') if k in x}} for x in sorted(self.items, key=lambda x: x['at'])],
                'ringing': self.ringing and {k: self.ringing[k] for k in ('id', 'kind', 'what')}, 'focusing': bool(getattr(self.h, 'focusing', False))}
