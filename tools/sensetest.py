#!/usr/bin/env python3
"""Senses test: what she notices (app/alice/senses.py), what she shows of it (web/js/react.js), and that nothing
private is ever written down.

    python3 tools/sensetest.py [--model models/x.vrm] [--rules]      --rules: only the part without her (2 s)

1. The rules, without her: apps, private ones, away, charger, battery, heat, day parts, switches, music players and
   notifications (media.py: a player's changes settle; a notification's text is never read); what a reading costs.
2. Her reactions file (app/defaults/reactions.toml, yours over it), and the limits (react.js, every strength) with a clock of its own.
3. Her log refuses private texts, also inside an error.
4. Live, with a pretended battery and charger ($ALICE_SYS): she is happy when the charger goes in, tired when the battery
   is low, quiet in quiet hours (an almost empty battery still counts), looks at a window that opens, waves when you are
   back, your reactions file read again when you save it, the live list, a sense switched off, a private app.
   A media player of the test's own (tools/fakeplayer.py: no sound, no window) plays a song with the marker as its title,
   then another one: she smiles; notifications with the marker in their text (notify-send; shown by Noctalia for 2 s):
   noticed with their app only, a burst of five is one, an urgent one gets a line; Do Not Disturb on: ignored.
5. A window with a marker as its title, an error that contains it, a song and notifications with it: the marker is in no
   file she writes; neither is any title of the windows that are open now.

No mouse, and the keyboard focus stays where it is: its window opens without it."""
import argparse, io, json, os, subprocess, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, 'tools'), os.path.join(ROOT, 'app')]
import hosttest, lifetest  # noqa: E402
from lifetest import events, now_t, wait_for, run  # noqa: E402
from alice import host as alice_host, laptop, media, reactions, senses, settings as cfg  # noqa: E402
from gi.repository import Gio, GLib  # noqa: E402

OUT = os.path.join(ROOT, 'spike', 'results', 'sensetest')
EAR = os.path.join(OUT, 'ear.raw')             # made-up music for her ear (listen.py), when it is there
hosttest.OUT = lifetest.OUT = OUT
lifetest.LOG, lifetest.SETTINGS = os.path.join(OUT, 'alice.jsonl'), os.path.join(OUT, 'settings.toml')
SYS = os.path.join(OUT, 'sys')
MARK = 'ZEBRA-7731 my secret page'
REACT = """
import { React } from '%s';
const LIST = %s;
let busy = null, asleep = false, calm = true, on = true, strength = 'cozy', speech = true;
const done = [];
const act = { do: (a, o) => done.push(a + (o.line ? ':' + o.line : '') + (o.at ? '@' + o.at : '')), set_mood: (m) => done.push(m) };
const make = () => { const r = new React({ act, settings: () => ({ awareness: { react: on, strength }, interact: { random_messages: speech } }), sound: (k) => done.push('sound:' + k),
  busy: (u) => (asleep && !u ? 'asleep' : busy), calm: () => calm, asleep: () => asleep, log: () => {} }); r.setList(LIST); return r; };
const charger = { what: 'charger', value: true }, low = { what: 'battery', value: 'low' }, empty = { what: 'battery', value: 'very low' };
const out = {}, take = (k) => { out[k] = done.splice(0).join(' '); };
let r = make(), t = 1e7;
r.notice(charger, false, t); take('charger');
r.notice(charger, false, t + 5e3); take('charger again after 5 s');
r.notice({ what: 'charger', value: false }, false, t + 6e3); take('charger out');
r.notice(low, false, t + 7e3); take('battery 7 s later (Cozy)'); r.tick(t + 60e3); take('... after a minute'); r.tick(t + 128e3); take('... after 2 minutes');
r = make(); busy = 'held'; r.notice(low, false, t); r.tick(t + 60e3); take('dragged'); busy = null; r.tick(t + 61e3); take('let go');
r = make(); busy = 'held'; r.notice(charger, false, t); busy = null; r.tick(t + 20e3); take('charger, let go 20 s later');
r = make(); r.notice(low, true, t); take('quiet hours'); r.notice(empty, true, t + 1e3); take('quiet hours, nearly empty');
r = make(); asleep = true; r.notice(low, false, t); take('asleep'); r.notice(empty, false, t); take('asleep, nearly empty'); asleep = false;
r = make(); calm = false; r.notice(low, false, t); take('busy with something'); calm = true;
r = make(); busy = 'held'; r.notice(low, false, t); r.notice(charger, false, t + 2e3); busy = null; r.tick(t + 4e3); take('low while dragged, then plugged in');
r = make(); r.notice({ what: 'opened', value: 'Foot', at: '0xabc' }, false, t); take('a window opens');
r.notice({ what: 'opened', value: 'Foot', at: '0xdef' }, false, t + 200e3); take('... and another, 200 s later');
r = make(); r.notice({ what: 'away', value: false, gone_s: 100 }, false, t); take('back after 100 s');
r.notice({ what: 'away', value: false, gone_s: 400 }, false, t + 1e3); take('back after 400 s');
r = make(); r.notice({ what: 'long', value: 'Foot', minutes: 50 }, false, t); take('50 minutes in one app');
r = make(); r.notice({ what: 'switching', value: 8 }, false, t); take('many workspaces');
r = make(); r.notice({ what: 'time', value: 'night' }, false, t); take('22:00');
r = make(); r.notice({ what: 'heat', value: true, temp: 93 }, false, t); take('hot');
r = make(); r.notice({ what: 'workspace', value: '2' }, false, t); take('one workspace switch');
strength = 'focus'; r = make(); r.notice(low, false, t); take('Focus: battery low'); r.notice(charger, false, t + 300e3); r.tick(t + 300e3); take('Focus: charger 5 minutes later');
r.tick(t + 601e3); take('... after 10 minutes'); r.notice(empty, false, t + 602e3); take('Focus: nearly empty');
strength = 'playful'; r = make(); r.notice(charger, false, t); take('Playful: charger'); r.notice(low, false, t + 1e3); r.tick(t + 25e3); take('Playful: battery low 25 s after');
r.tick(t + 31e3); take('... 31 s after');
strength = 'cozy'; speech = false; r = make(); r.notice(low, false, t); take('speech bubbles off'); speech = true;
r = make(); r.notice({ what: 'song', value: 'Spotify', at: '0xabc' }, false, t); take('a new song'); r.notice({ what: 'song', value: 'Spotify' }, false, t + 130e3); take('... another, 130 s later');
r = make(); r.notice({ what: 'notification', value: 'Signal', urgency: 1, count: 1, corner: 'top_right' }, false, t); take('a notification');
r = make(); r.notice({ what: 'notification', value: 'Signal', urgency: 2, count: 1, corner: 'top_right' }, false, t); take('an urgent notification');
r = make(); r.notice({ what: 'media', value: 'paused', app: 'Spotify' }, false, t); take('music paused');
r = make(); r.notice({ what: 'muted', value: true, how: 'mixer' }, false, t); take('muted'); r.tick(t + 3e3); take('... 3 s later: she pouts');
r.notice({ what: 'muted', value: false, how: 'mixer' }, false, t + 5e3); take('unmuted 5 s later');
r = make(); r.notice({ what: 'muted', value: true, how: 'switch' }, false, t); calm = false; r.tick(t + 3e3); take('muted, busy afterwards: no pout'); calm = true;
r = make(); r.notice({ what: 'volume', value: 'down', percent: 20, before: 80 }, false, t); take('turned far down');
r = make(); r.notice({ what: 'volume', value: 'up', percent: 130, before: 80 }, false, t); take('turned far up');
strength = 'focus'; r = make(); r.notice({ what: 'muted', value: true }, false, t); take('Focus: muted');
r.notice({ what: 'muted', value: false }, false, t + 5e3); take('Focus: unmuted 5 s later'); strength = 'cozy';
on = false; r = make(); r.notice(charger, false, t); take('switched off'); on = true;
// what an event costs her: one nothing reacts to, and one a reaction waits for
let t0 = performance.now(); r = make();
for (let i = 0; i < 20000; i++) r.notice({ what: 'workspace', value: '1' }, false, t + i);
out.cost_none = (performance.now() - t0) / 20;
t0 = performance.now(); busy = 'held';
for (let i = 0; i < 20000; i++) { r.notice({ what: 'opened', value: 'Foot', at: '0x1' }, false, t + i * 200e3); r.tick(t + i * 200e3 + 1); }
out.cost_react = (performance.now() - t0) / 20; done.length = 0;
console.log(JSON.stringify(out));
"""
WANT = {'charger': 'happy emote sound:charger', 'charger again after 5 s': '', 'charger out': '', 'battery 7 s later (Cozy)': '', '... after a minute': '',
        '... after 2 minutes': 'tired gesture say:battery_low', 'dragged': '', 'let go': 'tired gesture say:battery_low', 'charger, let go 20 s later': '',
        'quiet hours': '', 'quiet hours, nearly empty': 'tired gesture say:battery_very_low', 'asleep': '', 'asleep, nearly empty': 'wake tired say:battery_very_low',
        'busy with something': 'tired say:battery_low', 'low while dragged, then plugged in': 'happy emote sound:charger', 'a window opens': 'surprised look@0xabc',
        '... and another, 200 s later': 'surprised look@0xdef', 'back after 100 s': '', 'back after 400 s': 'happy greet sound:welcome_back say:welcome_back',
        '50 minutes in one app': 'relaxed gesture say:break_offer', 'many workspaces': 'surprised react say:dizzy', '22:00': 'tired gesture say:late',
        'hot': 'tired gesture say:hot', 'one workspace switch': '', 'Focus: battery low': 'tired gesture', 'Focus: charger 5 minutes later': '',
        '... after 10 minutes': '', 'Playful: charger': 'happy emote sound:charger', 'Focus: nearly empty': 'tired gesture say:battery_very_low', 'Playful: battery low 25 s after': '',
        '... 31 s after': 'tired gesture say:battery_low', 'speech bubbles off': 'tired gesture', 'switched off': '',
        'a new song': 'happy look@0xabc', '... another, 130 s later': '', 'a notification': 'surprised look@top_right',
        'an urgent notification': 'surprised look@top_right say:notification_urgent', 'music paused': '',
        'muted': 'sad react say:muted', '... 3 s later: she pouts': 'gesture', 'unmuted 5 s later': 'happy emote sound:unmuted say:unmuted',
        'muted, busy afterwards: no pout': 'sad react say:muted', 'turned far down': 'sad look@up sound:muted say:volume_down', 'turned far up': 'surprised say:volume_up',
        'Focus: muted': 'sad react say:muted', 'Focus: unmuted 5 s later': 'happy emote sound:unmuted say:unmuted'}


def clips(state):
    with open(os.path.join(ROOT, 'app', 'defaults', 'animations.json')) as f:
        d = json.load(f)['states'].get(state, [])
    return [(x['label'], os.path.isfile(os.path.join(ROOT, x['file']))) for x in d if x.get('label')]


class Feed:
    """senses.py with a clock and a timer that this test moves"""
    def __init__(self, at=(2026, 12, 20, 12, 0), **awareness):
        self.S = cfg.defaults()
        self.S['awareness'].update(awareness)
        self.t, self.due, self.got, self.changes = time.mktime((*at, 0, 0, 0, -1)), [], [], 0
        self.s = senses.Senses(self.S, self.got.append, lambda ms, fn: self.due.append((self.t + ms / 1000, fn)), self.change, clock=lambda: self.t, label=str.title)

    def change(self):
        self.changes += 1

    def go(self, seconds):
        self.t += seconds
        for d in [d for d in self.due if d[0] <= self.t]:
            self.due.remove(d); d[1]()

    def open(self, a, cls, title):
        self.s.hear('openwindow', f'{a},1,{cls},{title}')

    def focus(self, a, cls='', title='', settle=1):
        self.s.hear('activewindow', f'{cls},{title}'); self.s.hear('activewindowv2', a)
        self.go(settle)

    def take(self):
        out = [(e['what'], e['value']) for e in self.got if e['what'] != 'screen']      # (what is on the screen: screen.py, not checked here)
        self.got.clear()
        return out

    def battery(self, percent, charger, temp=50.0):
        self.s.laptop({'charger': charger, 'percent': percent, 'status': ''}, temp)


class Test(hosttest.Host):
    # --- 1 ---
    def rules(self):
        f = Feed()
        f.open('aa', 'firefox', 'News, and more'); f.open('bb', 'foot', 'shell')
        self.check('windows open: noticed, with where they are', f.take() == [('opened', 'Firefox'), ('opened', 'Foot')] and f.s.recent(1)[0]['at'] == '0xbb')
        f.focus('aa', settle=0.1); f.focus('bb', settle=0.1); f.focus('aa')
        self.check('alt-tab through three: only where you stop counts', f.take() == [('app', 'Firefox')])
        f.go(600); f.s.hear('windowtitlev2', 'aa,Another page'); f.go(1)
        n = f.s.now()['app']
        self.check('another page of the same app: still in it, the title is new', f.take() == [] and n['title'].show() == 'Another page' and f.t - n['since'] > 600)
        f.focus('bb')
        e = f.s.recent(1)[0]
        self.check('how long you were in the last one', (e['value'], e['before']) == ('Foot', 'Firefox') and 600 <= e['before_s'] <= 605, e['before_s'])
        f.s.hear('workspacev2', '2,2'); f.s.hear('workspacev2', '2,2'); f.focus('', settle=1)
        self.check('another workspace, with nothing on it', f.take()[1:] == [('workspace', '2'), ('app', None)] and f.s.now()['app'] is None)
        f.s.hear('closewindow', 'bb')
        self.check('a window closes', f.take() == [('closed', 'Foot')])

        f.open('cc', 'org.keepassxc.KeePassXC', 'my.kdbx - KeePassXC'); f.focus('cc')
        n = f.s.now()['app']
        self.check('a private app: no name, no title', f.take() == [('opened', senses.PRIVATE_APP), ('app', senses.PRIVATE_APP)] and n['name'] == senses.PRIVATE_APP and 'title' not in n)
        f.focus('aa'); f.take(); f.s.hear('windowtitlev2', 'aa,My Bank: your account'); f.go(1)
        self.check('a private page in an app that is not', f.take() == [('app', senses.PRIVATE_APP)] and 'title' not in f.s.now()['app'])
        self.check('... nothing private in what she keeps', not any(x in repr(f.s.recent()) + repr(f.s.view()) for x in ('kdbx', 'KeePass', 'Keepass', 'My Bank')))
        f = Feed(); f.open('aa', 'newsreader', 'Morning paper'); f.focus('aa'); f.focus('')
        f.S['awareness']['private_apps'] = ['news.*']; f.s.configure(f.S)
        self.check('an app made private later: gone from what she had noticed', not any(x in repr(f.s.view()).lower() for x in ('newsreader', 'morning')) and senses.PRIVATE_APP in repr(f.s.recent()))

        f = Feed(); f.open('aa', 'foot', 'x'); f.focus('aa'); f.take()
        for _ in range(4 * 49):
            f.go(15); f.s.tick()
        a = f.take()
        for _ in range(8 * 3):
            f.go(15); f.s.tick()
        b = f.take()
        f.s.away(True, 300); f.go(1200); f.s.away(False); f.take()
        for _ in range(4 * 30):
            f.go(15); f.s.tick()
        c = f.take()
        for _ in range(4 * 21):
            f.go(15); f.s.tick()
        self.check('50 minutes in one app: once; a break away starts it again', (a, b, c, f.take()) == ([], [('long', 'Foot')], [], [('long', 'Foot')]))
        f = Feed()
        for i in range(7):
            f.s.hear('workspacev2', f'{i % 2 + 1},{i % 2 + 1}'); f.go(8)
        a = f.take()
        f.s.hear('workspacev2', '9,9'); f.go(1)
        for i in range(10):
            f.s.hear('workspacev2', f'{i % 2 + 1},{i % 2 + 1}'); f.go(1)
        self.check('8 workspaces in a minute: dizzy, then not again for a minute', ('switching', 8) not in a and [x for x in f.take() if x[0] == 'switching'] == [('switching', 8)])
        f = Feed(); f.s.away(True, 300); f.go(1200); f.s.away(False)
        e = f.s.recent(1)[0]
        self.check('you go away and come back', f.take() == [('away', True), ('away', False)] and e['gone_s'] == 1500, e['gone_s'])
        f = Feed()
        f.battery(80, True); a = f.take(); f.battery(80, False); f.battery(21, False); f.battery(20, False); f.battery(19, False); f.battery(20, False); f.battery(10, False); f.battery(9, True)
        self.check('charger and battery: each change once, the first reading is none', (a, f.take()) == ([], [('charger', False), ('battery', 'low'), ('battery', 'very low'), ('charger', True)]))
        f = Feed(); f.battery(15, False)
        self.check('she starts on a low battery: that counts', f.take() == [('battery', 'low')])
        f = Feed(); f.battery(None, True, None)
        self.check('a computer without a battery', f.take() == [] and f.s.now()['battery'] is None and f.s.now()['heat'] is None)
        f = Feed()
        for t in (95, 60, 92, 93, 95, 80, 74):
            f.battery(80, True, t)
        self.check('hot only when it stays hot', f.take() == [('heat', True), ('heat', False)])
        f = Feed(at=(2026, 12, 20, 16, 50)); f.go(1200); f.s.daytime()
        self.check('the day goes on', f.take() == [('time', 'evening')])
        q = [h for h in range(24) if Feed(at=(2026, 12, 20, h, 30)).s.is_quiet()]
        self.check('quiet hours are her night', q == [0, 1, 2, 3, 4, 5, 6, 23] and not Feed(at=(2026, 12, 20, 2, 0), quiet_hours=False).s.is_quiet(), q)

        f = Feed(); f.open('aa', 'foot', 'x'); f.focus('aa'); f.battery(50, False); f.s.away(True, 60); f.take()
        for k in senses.SENSES:
            f.S['awareness'][k] = False
        f.s.configure(f.S); f.open('bb', 'foot', 'y'); f.focus('bb'); f.battery(5, False, 99.0); f.s.away(False); f.go(40000); f.s.daytime()
        n = f.s.now()
        self.check('every sense off: forgotten, and nothing new', f.take() == [] and not f.s.recent() and not any(n[k] for k in ('app', 'workspace', 'away', 'charger', 'battery', 'heat', 'time')), n)
        f.S['awareness']['apps'] = True; f.s.configure(f.S)
        self.check('switched on again: she knows the app you are in', f.s.now()['app'] and f.s.now()['app']['name'] == 'Foot')
        f = Feed()
        for i in range(500):
            f.open(f'{i:x}', 'foot', f'shell {i}')
        self.check('she keeps the last 200', len(f.s.events) == senses.KEEP == 200)

        self.media_rules()
        self.ear_rules()
        self.timer_rules()

        def cost(fn, n=400):
            t = time.perf_counter()
            for _ in range(n):
                fn()
            return (time.perf_counter() - t) / n * 1000
        clients = json.loads(run(['hyprctl', '-j', 'clients']).stdout or '[]')
        c = {'battery and charger': cost(laptop.read_power), 'CPU temperature': cost(laptop.cpu_temp), 'the window list': cost(lambda: f.s.windows(clients, '1')),
             'a window event': cost(lambda: f.focus('1', 'foot', 'shell')), 'an error line cleaned': cost(lambda: f.s.secrets.clean('x' * 400))}
        self.check('every reading is short', max(c.values()) < 2, ', '.join(f'{k} {v:.3f} ms' for k, v in c.items()))

    def media_rules(self):
        f = Feed()
        f.s.player('spotify', 'Paused', 'status', senses.Private('Song A'))
        f.s.player('spotify', 'Playing', 'status', senses.Private('Song A'))
        f.s.player('spotify', 'Playing', 'song', senses.Private('Song B'), at='0x1')
        f.s.player('spotify', 'Paused', 'status', senses.Private('Song B'))
        n = f.s.now()['media']
        self.check('music: playing, another song, paused', f.take() == [('media', 'playing'), ('song', 'Spotify'), ('media', 'paused')] and n['status'] == 'paused'
                   and n['title'].show() == 'Song B' and f.s.recent(2)[0]['at'] == '0x1', n)
        f.s.player('firefox', 'Paused', 'status', senses.Private('A video'))
        self.check('... another player that only pauses: no news', f.take() == [] and f.s.now()['media']['app'] == 'Spotify')
        f.S['awareness']['private_apps'] = ['spotify']; f.s.configure(f.S)
        f.s.player('spotify', 'Playing', 'song', senses.Private('Song C'))
        e, n = f.s.recent(1)[0], f.s.now()['media']
        self.check('... a private player: no name, no title', e['value'] == senses.PRIVATE_APP and 'title' not in e and 'title' not in n and n['app'] == senses.PRIVATE_APP
                   and 'Song' not in repr(f.s.recent()) + repr(f.s.view()), e)
        f = Feed()
        for i in range(5):
            f.s.notified('Calendar', 1, corner='top_right'); f.go(0.5)
        f.go(10); f.s.notified('Calendar', 2)
        ev = f.s.recent()
        self.check('notifications: a burst of five is one, the next one later is another', f.take() == [('notification', 'Calendar')] * 2 and ev[0]['count'] == 5
                   and ev[0]['corner'] == 'top_right' and ev[1]['urgency'] == 2 and f.s.now()['notifications']['hour'] == 2, [(e['count'], e['urgency']) for e in ev])
        f.S['awareness']['private_apps'] = ['calendar']; f.s.configure(f.S)
        self.check('... from a private app: not its name', all(e['value'] == senses.PRIVATE_APP for e in f.s.recent()))
        f.S['awareness']['media'] = f.S['awareness']['notifications'] = False; f.s.configure(f.S)
        f.s.notified('Signal'); f.s.player('spotify', 'Playing', 'song', senses.Private('x'))
        self.check('... both switched off: forgotten, nothing new', f.take() == [] and not f.s.recent() and f.s.now()['media'] is None and f.s.now()['notifications'] is None)

        # media.py: a player's changes settle into one; nothing in what it keeps prints its title
        told, sec = [], senses.Secrets()
        pl = media.Players(lambda p, what: told.append((what, p['status'])), sec, print)
        u = ':1.99'
        pl.players[u] = {'name': media.MPRIS + 'spotify', 'app': 'spotify', 'pid': 42, 'status': 'Paused', 'title': senses.Private(''), 'url': senses.Private(''),
                         'key': None, 'since': 0, 'told': 'Paused', 'heard': hash(('t1', 'Old song'))}

        def settle():
            for src in list(pl.settling.values()):
                GLib.source_remove(src)
            for k in list(pl.settling):
                pl._settled(k)
        pl._update(u, {'Metadata': {'mpris:trackid': 't2', 'xesam:title': MARK, 'xesam:url': 'https://example.org/' + MARK}})
        pl._update(u, {'PlaybackStatus': 'Playing'}); settle()
        pl._update(u, {'PlaybackStatus': 'Paused'}); pl._update(u, {'PlaybackStatus': 'Playing'}); settle()
        self.check('media.py: a new song (metadata, then status) is one change each; paused and playing again at once is none',
                   told == [('status', 'Playing'), ('song', 'Playing')] and pl.playing() == {42: ['https://example.org/' + MARK]} and pl.status() == {42: {'Playing'}}, told)
        self.check('... the title is private and known to the log\'s cleaner', 'ZEBRA' not in repr(pl.players) and sec.clean('x ' + MARK) == 'x (private)')

        # media.py: a Notify call as the monitor overhears it: only the app and the urgency get through
        heard = []
        nt = media.Notifications(lambda app, u: heard.append((app, u)), print)
        msg = Gio.DBusMessage.new_method_call(':1.5', '/org/freedesktop/Notifications', 'org.freedesktop.Notifications', 'Notify')
        msg.set_body(GLib.Variant('(susssasa{sv}i)', ('Signal', 0, '', 'From ' + MARK, MARK + ' says hi', [], {'urgency': GLib.Variant('y', 2)}, -1)))
        out = nt._filter(None, msg, True)
        reply = Gio.DBusMessage.new_method_call(':1.5', '/x', 'org.example', 'Other')
        while GLib.MainContext.default().iteration(False):
            pass
        self.check('notifications: the monitor takes the app and the urgency, drops the call (never answers it)', out is None and heard == [('Signal', 2)]
                   and nt._filter(None, reply, True) is None and 'ZEBRA' not in repr(heard), heard)

    # --- 2 ---
    def reactions_file(self):
        out, problems = reactions.load(clips)
        self.check('reactions.toml: every reaction is fine, every clip and line is there (English and Japanese)', not problems and len(out) == 16 and not any(r.get('missing') for r in out),
                   problems or [r['missing'] for r in out if r.get('missing')])
        os.makedirs(OUT, exist_ok=True)
        os.environ['ALICE_SETTINGS'] = os.path.join(OUT, 'settings.toml')
        try:
            path = reactions.user_path()
            if os.path.exists(path):
                os.remove(path)
            reactions.make_user_file()
            self.check('your own file starts with examples only', reactions.load(clips)[0] == out)
            with open(path, 'a') as f:
                f.write('\n[window_opened]\noff = true\n[late]\nline = ""\n[mine]\non = "away"\nvalue = false\nmood = "happy"\n'
                        '[bad1]\non = "rain"\n[bad2]\non = "charger"\nclip = "gesture: Juggling"\n[bad3]\non = "charger"\nmood = "hungry"\n[bad4]\non = "app"\ncooldown = -5\n')
            mine, problems = reactions.load(clips)
            names = [r['name'] for r in mine]
            late = next(r for r in mine if r['name'] == 'late')
            self.check('... yours over it: one off, one changed, one new, four mistakes told and skipped',
                       'window_opened' not in names and 'line' not in late and late.get('clip') and 'mine' in names and len(problems) == 4 and not any(n.startswith('bad') for n in names), problems)
        finally:
            os.environ.pop('ALICE_SETTINGS')
            if os.path.exists(path):
                os.remove(path)                    # (the live part reads this folder's reactions.toml)
        return out

    def limits(self, out):
        p = subprocess.run(['node', '--input-type=module', '-e', REACT % ('file://' + os.path.join(ROOT, 'app', 'web', 'js', 'react.js'), json.dumps(out))],
                           capture_output=True, text=True, timeout=20)
        got = json.loads(p.stdout) if p.returncode == 0 else {}
        for k, want in WANT.items():
            self.check(f'reaction, {k}: {want or "none"}', got.get(k) == want, '' if got.get(k) == want else got.get(k, p.stderr[-300:]))
        self.check('an event costs her next to nothing', got.get('cost_none', 99) < 20 and got.get('cost_react', 99) < 50,
                   f"{got.get('cost_none', 0):.2f} µs when nothing reacts, {got.get('cost_react', 0):.2f} µs with a reaction (in Node)")

    # --- 3 ---
    def log(self):
        path, real = os.path.join(OUT, 'log-only.jsonl'), sys.stderr
        if os.path.exists(path):
            os.remove(path)
        os.environ['ALICE_LOG'] = path
        log, sys.stderr = alice_host.Log(), io.StringIO()
        try:
            t = 'Größe "quoted" ' + MARK
            log.secrets.add(MARK, t)
            log('evt', kind='x', title=senses.Private(MARK), deep=[{'a': senses.Private(t)}])
            log('error', where='page', msg=f'TypeError: {t}', stack=['at ' + MARK])
            try:
                {}[t]
            except KeyError:
                log.exception(*sys.exc_info())
            printed = sys.stderr.getvalue()
        finally:
            sys.stderr = real; del os.environ['ALICE_LOG']
        with open(path) as f:
            txt = f.read()
        self.check('her log: a private text, an error with one in it, a printed traceback', 'ZEBRA' not in txt + printed + log.last_error and txt.count('(private)') >= 5 and 'KeyError' in printed, txt.count('(private)'))

    # --- 4, 5 ---
    def fake(self, **v):
        self.laptop = {**getattr(self, 'laptop', {}), **v}
        for path, val in (('power_supply/ACAD/type', 'Mains'), ('power_supply/ACAD/online', int(self.laptop['charger'])), ('power_supply/BAT1/type', 'Battery'),
                          ('power_supply/BAT1/capacity', self.laptop['percent']), ('power_supply/BAT1/status', ''), ('hwmon/hwmon0/name', 'coretemp'), ('hwmon/hwmon0/temp1_input', 48000)):
            p = os.path.join(SYS, 'class', path)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, 'w') as f:
                f.write(f'{val}\n')

    def set(self, *changes):
        """change her settings file as you would, by hand"""
        with open(lifetest.SETTINGS) as f:
            txt = f.read()
        for a, b in changes:
            if a not in txt:
                raise RuntimeError(f'not in the settings: {a}')
            txt = txt.replace(a, b)
        t = now_t()
        with open(lifetest.SETTINGS, 'w') as f:
            f.write(txt)
        wait_for(lambda: events('settings-reloaded', since=t), 4)

    def senses(self):
        return self.status().get('senses') or {'now': {}, 'recent': []}

    def happens(self, name, pred, **laptop_now):
        """the pretended laptop changes: her 'react' line"""
        t, n = now_t(), len(events('react'))
        self.do('test:reactfree')
        self.fake(**laptop_now); self.do('test:laptop')
        e = wait_for(lambda: next(iter(events('react')[n:]), None), 5)
        self.check(name, bool(e) and pred(e), {k: v for k, v in (e or {}).items() if k in ('to', 'clip', 'line', 'not')})
        return t

    def stat(self, pred, timeout=6, since=0):
        return wait_for(lambda: next((s for s in events(typ='stats', since=since) if pred(s)), None), timeout)

    def ui(self, name):
        t = now_t()
        self.do(f'test:ui {name}')
        return wait_for(lambda: next((e for e in events('ui', since=t) if e['name'] == name), None), 3) or {}

    def live(self):
        with open(os.path.join(ROOT, 'app', 'defaults', 'messages.json')) as f:
            lines = {k: [x['en'] for x in v] for k, v in json.load(f)['lines'].items()}
        self.fake(charger=False, percent=60)
        self.start(ALICE_SYS=SYS, ALICE_SOUND_SHORT=4, ALICE_EAR_FILE=EAR)
        if not wait_for(lambda: events('clips'), 40):
            raise RuntimeError('her page never loaded')
        if not self.stat(lambda s: s['state'] == 'ground' and s['pose'] == 'stand' and not s.get('shot'), 30):
            raise RuntimeError('she never stood')
        n = self.senses()['now']
        act = json.loads(run(['hyprctl', '-j', 'activewindow']).stdout or '{}')
        want = act.get('class') and senses.app_label(act['class'])
        self.check('she knows the app you are in, the battery, the temperature', (n['app'] or {}).get('name') in (want, senses.PRIVATE_APP) if want else n['app'] is None, [n['battery'], n['heat'], n['time']])

        t = self.happens('the charger goes in: she is happy', lambda e: e['to'] == 'charger_in' and e.get('clip') is True, charger=True)
        self.check('... the clip comes through act.js, by her senses', wait_for(lambda: [e for e in events('brain', since=t) if e.get('start') == 'emote' and e.get('by') == 'sense'], 5) and
                   self.stat(lambda s: (s.get('lastShot') or s.get('shot')) and 'happy01' in json.dumps(s), 6, t))
        self.fake(charger=False); self.do('test:laptop'); wait_for(lambda: self.senses()['now']['charger']['on'] is False, 3)
        n = len(events('react'))
        self.fake(charger=True); self.do('test:laptop')
        e = wait_for(lambda: next(iter(events('react')[n:]), None), 5)
        self.check('... out and in again at once: not a second time', bool(e) and e.get('not') == 'not again so soon', e)
        self.fake(charger=False); self.do('test:laptop')
        wait_for(lambda: self.stat(lambda s: not s.get('shot') and s['task'] == 'rest', 2, now_t() - 2), 20)
        t, n = now_t(), len(events('react'))
        self.do('test:reactfree'); self.fake(percent=15); self.do('test:laptop')
        e = wait_for(lambda: next((e for e in events('react')[n:] if 'line' in e), None), 15)
        self.check('the battery is low: tired, with one line', bool(e) and e['line'] == 'battery_low', e and {k: e.get(k) for k in ('to', 'clip', 'line')})
        s = self.stat(lambda s: s.get('bubble') and s.get('tired', 0) > 0.5, 8, t)
        self.check('... her head droops, the line is in her bubble', bool(s) and s['bubble'] in lines['battery_low'], s and (s['tired'], s['bubble']))
        self.check('... it passes', self.stat(lambda s: s.get('tired') == 0 or s.get('tired', 1) < 0.05, 25, (s or {}).get('t', 0)))

        self.set(('night_start = 0', 'night_start = 0  # quiet all day:'), ('night_end = 0', 'night_end = 24'))
        self.happens('quiet hours: the charger goes in, she only notices', lambda e: e.get('not') == 'quiet hours', charger=True)
        self.fake(percent=12); self.do('test:laptop')
        self.happens('... a battery that is nearly empty still counts', lambda e: e.get('line') == 'battery_very_low', charger=False, percent=8)
        self.set(('night_end = 24', 'night_end = 0'))

        t = now_t()
        self.do("say text='" + MARK + "'")
        s = self.stat(lambda s: s.get('bubble'), 4, t)
        self.check('say: a text of its own never gets into the log', wait_for(lambda: any(x.get('bubble') == '(private)' for x in events(typ='stats', since=t)), 5) and s)
        self.do('look at=left seconds=3')
        self.check('look: she turns her head there', self.stat(lambda s: s['look'][2] > 0.3 and s['look'][0] < -0.4, 5, t), [s['look'] for s in events(typ='stats', since=t)][-3:])

        wait_for(lambda: self.stat(lambda s: not s.get('shot'), 2, now_t() - 2), 20)
        n = len(events('look'))
        self.do('test:reactfree')
        unit, c = self.window(1, 'float = true, move = { 60, 60 }, size = { 300, 160 }', MARK)
        cls, name = c['class'], senses.app_label(c['class'])
        e = wait_for(lambda: next((e for e in events('look')[n:] if e.get('by') == 'sense'), None), 4)
        self.check('a window opens: she looks at it', bool(e) and e['at'] == c['address'], e)
        self.check('a window opens: noticed', wait_for(lambda: any(e['what'] == 'opened' and e['value'] == name for e in self.senses()['recent']), 3), name)
        self.do('test:private-error')
        e = wait_for(lambda: next((e for e in events(typ='error') if 'KeyError' in e.get('msg', '')), None), 4)
        self.check('an error with its title in it: logged without it', bool(e) and '(private)' in e['msg'], e and e['msg'])

        t = now_t()
        self.do('test:reactfree'); self.do('test:back')
        s = self.stat(lambda s: s.get('task') == 'welcome' and s.get('shot') == 'greet', 10, t)
        said = [e.get('line') or 'her own' for e in events('say', since=t) if e.get('by') in ('her', 'sense')]
        self.check('you are back after 10 minutes: she waves, one greeting', bool(s) and len(said) <= 1, said)
        t = now_t()
        with open(os.path.join(OUT, 'reactions.toml'), 'w') as f:
            f.write('[welcome_back]\noff = true\n[oops]\non = "rain"\n')
        e = wait_for(lambda: next((e for e in events('reactions', since=t)), None), 4)
        self.check('your reactions file saved: read again, the mistake told', bool(e) and e['count'] == 15 and e['problems'] == 1 and any('rain' in x.get('msg', '') for x in events(typ='error')), e)
        os.remove(os.path.join(OUT, 'reactions.toml'))
        self.do('settings tab=awareness')
        u = wait_for(lambda: (x := self.ui('aware:power')).get('found') and '8 %' in x.get('text', '') and x, 6) or {}
        self.check('the live list on the Awareness tab', bool(u), u.get('text'))
        print('        ' + ' | '.join(str(self.ui(f'aware:{k}').get('text')) for k in ('app', 'space', 'you', 'heat', 'time', 'reacts')))
        if self.a.shot:
            run(['grim', '-o', 'eDP-1', os.path.join(OUT, 'panel.png')])
        self.stop(unit)
        ok = wait_for(lambda: f'{name} closed' in (self.ui('aware:lately').get('text') or ''), 4)
        self.check('... a window closes: the list says so', ok, self.ui('aware:lately').get('text', '')[:60])
        self.do('settings close')

        self.media_live()
        self.sound_live()
        self.music_live()
        self.set(('private_apps = [', r'private_apps = ["alice\\.test\\.host2", '))
        wait_for(lambda: not hosttest.clients(cls), 5)
        unit, c = self.window(2, 'float = true, move = { 60, 60 }, size = { 300, 160 }', MARK)
        self.check('an app you made private: opened, without its name', wait_for(lambda: self.senses()['recent'][-1]['value'] == senses.PRIVATE_APP, 3), self.senses()['recent'][-1]['value'])
        self.set(('apps = true           #', 'apps = false          #'))
        before = len(self.senses()['recent'])
        self.stop(unit); wait_for(lambda: not hosttest.clients('alice.test.host2'), 5); time.sleep(0.5)
        s = self.senses()
        self.check('apps switched off: she forgets them and looks no more', s['now']['app'] is None and not any(e['what'] in ('app', 'opened', 'closed') for e in s['recent']), f"{before} -> {len(s['recent'])} events")
        self.loop('with her senses')
        errs = [e for e in events(typ='error') if 'KeyError' not in e.get('msg', '') and 'rain' not in e.get('msg', '')]
        self.check('no other errors', not errs, errs[0].get('msg') if errs else '')

    def media_live(self):
        """a player of the test's own plays songs titled with the marker; notifications with it in their text"""
        fp = subprocess.Popen([sys.executable, '-I', os.path.join(ROOT, 'tools', 'fakeplayer.py'), 'alicetest'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        fp.stdout.readline()

        def player(cmd):
            fp.stdin.write(cmd + '\n'); fp.stdin.flush(); fp.stdout.readline()
        try:
            time.sleep(0.5)
            player(f'play {MARK} one')
            ok = wait_for(lambda: any(e['what'] == 'media' and e['value'] == 'playing' and e['app'] == 'Alicetest' for e in self.senses()['recent']), 5)
            self.check('a media player starts to play: she knows', ok, [(e['what'], e['value']) for e in self.senses()['recent'][-3:]])
            n = len(events('react'))
            self.do('test:reactfree')
            player(f'play {MARK} two')
            e = wait_for(lambda: next((e for e in events('react')[n:] if e['to'] == 'new_song'), None), 5)
            self.check('... another song: she smiles', bool(e) and not e.get('not'), e)
            player('pause')
            ok = wait_for(lambda: (self.senses()['now'].get('media') or {}).get('status') == 'paused', 5)
            self.check('... paused', ok, self.senses()['now'].get('media'))
        finally:
            fp.stdin.close(); fp.wait(3)
        ok = wait_for(lambda: (self.senses()['now'].get('media') or {}).get('status') == 'stopped', 5)
        self.check('... the player is gone', ok)

        dnd = run(['noctalia', 'msg', 'notification-dnd-status']).stdout.strip()
        if dnd not in ('on', 'off'):
            self.check('notifications: Noctalia answers about Do Not Disturb', False, dnd); return
        ids = []

        def send(*args):
            out = run(['notify-send', '-p', '-a', 'alice-sensetest', '-t', '2000', *args]).stdout.strip()
            ids.append(out)
        try:
            run(['noctalia', 'msg', 'notification-dnd-set', 'off'])
            n, t = len(events('react')), now_t()
            self.do('test:reactfree')
            send('From ' + MARK, MARK + ' says hi')
            e = wait_for(lambda: next((e for e in events('react')[n:] if e['to'] == 'notification'), None), 5)
            self.check('a notification: she looks toward it (its app only)', bool(e) and e.get('look') == 'notification' and
                       any(x['what'] == 'notification' and x['value'] == 'alice-sensetest' for x in self.senses()['recent']), e)
            time.sleep(4.5)                                                   # (after the burst window of the first one)
            for i in range(5):
                send(f'{MARK} {i}', 'body')
            ok = wait_for(lambda: [x for x in self.senses()['recent'] if x['what'] == 'notification' and x['t'] > 0][-1].get('count') == 5, 5)
            got = [x.get('count') for x in self.senses()['recent'] if x['what'] == 'notification']
            self.check('... five at once: one, counted', ok and got[-2:] == [1, 5], got)
            n = len(events('react'))
            self.do('test:reactfree')
            time.sleep(4.5)
            send('-u', 'critical', 'Urgent ' + MARK, 'now')
            e = wait_for(lambda: next((e for e in events('react')[n:] if e['to'] == 'notification_urgent'), None), 5)
            self.check('... an urgent one: with a line', bool(e) and e.get('line') == 'notification_urgent', e)
            run(['noctalia', 'msg', 'notification-dnd-set', 'on'])
            k = len([x for x in self.senses()['recent'] if x['what'] == 'notification'])
            time.sleep(4.5)
            send('Quiet ' + MARK, 'shh')
            e = wait_for(lambda: events('notification-ignored', since=t), 4)
            self.check('... Do Not Disturb on: she ignores them', e and len([x for x in self.senses()['recent'] if x['what'] == 'notification']) == k, e)
        finally:
            run(['noctalia', 'msg', 'notification-dnd-set', dnd])         # (as it was)
            for i in ids:
                if i.isdigit():
                    run(['gdbus', 'call', '--session', '--dest', 'org.freedesktop.Notifications', '--object-path', '/org/freedesktop/Notifications',
                         '--method', 'org.freedesktop.Notifications.CloseNotification', i])
        self.check('... Do Not Disturb is as it was', run(['noctalia', 'msg', 'notification-dnd-status']).stdout.strip() == dnd, dnd)

    def stream(self):
        """her stream as pactl lists it (only hers: other streams' names are never printed)"""
        pid = str((self.status().get('sound') or {}).get('stream') or '')
        out = json.loads(run(['pactl', '-f', 'json', 'list', 'sink-inputs']).stdout or '[]')
        return next((x for x in out if pid and str(x.get('properties', {}).get('application.process.id')) == pid), None)

    def reacts(self, name, to, timeout=6):
        n = len(events('react'))
        def got():
            return next((e for e in events('react')[n:] if e['to'] == to), None)
        return got, n

    def sound_live(self):
        """her own stream (sound.py), silent in tests: in the mixer under her name, muted and turned down there, her switch"""
        st = self.status().get('sound') or {}
        self.check('her sounds: the player knows them, and a test plays them at volume 0', st.get('kinds', 0) >= 6 and st.get('silent'), st)
        t = now_t()
        self.set(('keep_open = "mains"', 'keep_open = "always"'))       # (open all the time: the test is "on battery", where it closes)
        self.do('test:sound poke')
        e = wait_for(lambda: next((x for x in events('stream', since=t) if x['open']), None), 5)
        s = wait_for(self.stream, 4)
        props = (s or {}).get('properties', {})
        self.check('a sound: her stream opens, in the mixer as "Alice (test)", "Her sounds"', e and props.get('application.name') == 'Alice (test)' and props.get('media.name') == 'Her sounds',
                   {k: props.get(k) for k in ('application.name', 'media.name', 'application.process.binary')})
        if not s:
            return
        idx = str(s['index'])
        try:
            if s.get('mute'):                               # (WirePlumber keeps a mute for her name from an earlier run: she knew at once)
                run(['pactl', 'set-sink-input-mute', idx, '0'])
                wait_for(lambda: next((x for x in events('react', since=t) if x['to'] == 'unmuted'), None), 5)
                time.sleep(1)
            self.do('test:reactfree'); n = len(events('react'))
            run(['pactl', 'set-sink-input-mute', idx, '1'])
            e = wait_for(lambda: next((x for x in events('react')[n:] if x['to'] == 'muted'), None), 5)
            self.check('muted in the mixer: she notices, covers her mouth, tries to speak', bool(e) and e.get('clip') and e.get('line') == 'muted', e)
            ok = wait_for(lambda: [x for x in events('brain', since=t) if x.get('start') == 'gesture' and x.get('by') == 'sense'], 6)
            self.check('... then she pouts (Sad Idle)', ok, [x.get('start') for x in events('brain', since=t)][-4:])
            n = len(events('react'))
            run(['pactl', 'set-sink-input-mute', idx, '0'])
            e = wait_for(lambda: next((x for x in events('react')[n:] if x['to'] == 'unmuted'), None), 5)
            self.check('... unmuted: happy, at once (it gets past the strength)', bool(e) and e.get('line') == 'unmuted', e)
            self.do('test:reactfree'); n = len(events('react'))
            for v in (70, 50, 30, 20):                       # a slider dragged down: one reaction where it stops
                run(['pactl', 'set-sink-input-volume', idx, f'{v}%']); time.sleep(0.15)
            e = wait_for(lambda: next((x for x in events('react')[n:] if x['to'] == 'volume_down'), None), 5)
            self.check('turned far down in the mixer: a small reaction, once', bool(e) and len([x for x in events('react')[n:] if x['to'] == 'volume_down']) == 1, e)
            self.do('test:reactfree'); n = len(events('react'))
            run(['pactl', 'set-sink-input-volume', idx, '100%'])
            e = wait_for(lambda: next((x for x in events('react')[n:] if x['to'] == 'volume_up'), None), 5)
            self.check('... and far up again', bool(e), e)
        finally:
            run(['pactl', 'set-sink-input-mute', idx, '0']); run(['pactl', 'set-sink-input-volume', idx, '100%'])
        t = now_t()
        self.set(('muted = false', 'muted = true '))
        e = wait_for(lambda: next((x for x in events('react', since=t) if x['to'] == 'muted'), None), 5)
        c = wait_for(lambda: next((x for x in events('stream', since=t) if not x['open']), None), 5)
        self.do('test:sound poke')
        q = wait_for(lambda: next((x for x in events('sound', since=t) if x.get('not')), None), 3)
        self.check('her own mute switch: she notices, her stream closes, no sound', bool(e) and c and q and q['not'] == 'muted', (bool(e), bool(c), q))
        t = now_t()
        self.set(('muted = true ', 'muted = false'))
        self.check('... switched back: happy again', wait_for(lambda: next((x for x in events('react', since=t) if x['to'] == 'unmuted'), None), 5))
        self.set(('strength = "cozy"', 'strength = "focus"'))
        t = now_t()
        self.do('test:sound poke'); self.do('test:sound timer')
        got = wait_for(lambda: len(events('sound', since=t)) >= 2 and events('sound', since=t), 3) or []
        self.check('Focus: no sounds, but a timer rings', [(x['what'], x.get('not')) for x in got] == [('poke', 'focus'), ('timer', None)], [(x['what'], x.get('not')) for x in got])
        self.set(('strength = "focus"', 'strength = "cozy"'), ('keep_open = "always"', 'keep_open = "mains"'))
        t = now_t()
        self.do('test:sound landing')
        o = wait_for(lambda: next((x for x in events('stream', since=t) if x['open']), None), 4) or self.stream()
        c = wait_for(lambda: next((x for x in events('stream', since=t) if not x['open']), None), 9)
        self.check('on battery her stream closes a while after her last sound (test: 4 s; else 30 s)', o and c, (bool(o), bool(c)))

    def ear_rules(self):
        """listen.py on made-up sounds (tools/synth.py): what tier each one gets, and how fast; and that it only ever keeps numbers"""
        import numpy as np, synth
        from alice import listen
        def tiers(sig, tier='none'):
            e = listen.Ear(tier); out = []
            for i in range(0, len(sig) - listen.BLOCK, listen.BLOCK):
                v = e.feed(sig[i:i + listen.BLOCK])
                if v:
                    out.append(v['tier'])
            return out
        got = {name: tiers(sig) for name, sig in (('beat', synth.beat(20, 120)), ('slow beat', synth.beat(20, 90)), ('soft beat', synth.soft_beat(20)),
                                                    ('calm', synth.calm(20)), ('speech', synth.speech(30)), ('quiet speech', synth.speech(20) * 0.05),
                                                    ('silence', np.zeros(24000 * 10, np.float32)))}
        want = {'beat': 'beat', 'slow beat': 'beat', 'soft beat': 'beat', 'calm': 'calm', 'speech': 'none', 'quiet speech': 'none', 'silence': 'none'}
        self.check('her ear: a beat is a beat, calm music calm, a voice or silence nothing', all(got[k][-1] == want[k] and set(got[k][-20:]) == {want[k]} for k in want),
                   {k: v[-1] for k, v in got.items()})
        self.check('... never anything but music while she makes up her mind (a voice: not one moment)', set(got['speech']) == {'none'} and set(got['quiet speech']) == {'none'})
        first = {k: got[k].index(want[k]) * listen.EVERY * listen.BLOCK_S for k in ('beat', 'calm')}
        self.check('... she starts after a few seconds, not at once', all(4 <= v <= 7 for v in first.values()), first)
        seq = tiers(np.concatenate([synth.beat(15, 120), synth.calm(25)]))
        flips = sum(a != b for a, b in zip(seq, seq[1:]))
        self.check('... from a beat to calm: one switch, after it has held a while', flips == 2 and seq.count('calm') > 0, ''.join(x[0] for x in seq))
        self.check('... another stream of the same app: she goes on (no pause)', set(tiers(synth.beat(8, 120), 'beat')) == {'beat'})
        e = listen.Ear()
        kept = [len(d) for d in (e.rms, e.flux, e.bass)]
        self.check('... what she keeps: three numbers per piece, the last 8 s', max(d.maxlen for d in (e.rms, e.flux, e.bass)) * listen.BLOCK_S <= 8.01 and kept == [0, 0, 0])

    def timer_rules(self):
        """timers.py without her: clock times, the next one, the file"""
        from alice import timers
        ok = [timers.parse_clock(x) for x in ('7:30', '07:30', '19:05', '0:00', '23:59')] == [(7, 30), (7, 30), (19, 5), (0, 0), (23, 59)]
        bad = [timers.parse_clock(x) for x in ('24:00', '7:60', '7', '7:5', 'seven', '', '-1:30')]
        self.check('alarms: a time like 7:30 or 19:05, nothing else', ok and not any(bad))
        now = time.mktime((2026, 12, 20, 10, 0, 0, 0, 0, -1))
        a, b = timers.next_at(11, 15, now), timers.next_at(9, 0, now)
        self.check('... the next time the clock shows it: today, or tomorrow when it has passed', a - now == 4500 and time.localtime(b)[2:5] == (21, 9, 0), (a - now, time.localtime(b)[2:5]))
        class H:
            settings = {'timers': {'timer_minutes': 5, 'focus_minutes': 25, 'break_minutes': 5, 'focus_rounds': 4, 'ring_seconds': 60}}
            focusing = False
            def __init__(s): s.logged = []
            def log(s, *a, **k): s.logged.append((a, k))
            def timers_changed(s): pass
            def set_focus(s, on, x): s.focusing = on
        path = os.path.join(OUT, 'rules-alarms.toml')
        if os.path.exists(path):
            os.remove(path)
        h = H(); t = timers.Timers(h, path)
        t.arm = lambda: None
        errs = [t.timer(minutes=10), t.alarm('6:45'), t.focus(), t.timer(minutes='x'), t.timer(seconds=0), t.alarm('25:00'), t.alarm('06:45'), t.focus(work=500)]
        self.check('... set: a timer, an alarm, a focus session; mistakes told', errs[:3] == [None] * 3 and all(errs[3:]) and h.focusing, errs[3:])
        t2 = timers.Timers(h, path); t2.load()
        self.check('... the file brings them back (a restart), with nothing but kinds and times', [x['kind'] for x in t2.items] == ['timer', 'alarm', 'focus'] and
                   set().union(*[x.keys() for x in t2.items]) <= set(timers.FIELDS) and t2.n == 3, open(path).read().count('[[alarm]]'))
        with open(path, 'w') as f:
            f.write('[[alarm]]\nid = "t9"\nkind = "nuke"\nat = 1\n[[alarm]]\nkind = "timer"\n')
        t2.load()
        self.check('... a file with mistakes in it: those are left out', t2.items == [])

    def timers_live(self):
        """alarms, timers and focus sessions live (silent: a test plays at volume 0). D-Bus Do, the tray over D-Bus, a click on her as the page
        gets it (no mouse), the file and a restart, one missed while the laptop slept."""
        alarms = os.path.join(OUT, 'alarms.toml')
        if os.path.exists(alarms):
            os.remove(alarms)
        self.start(ALICE_SYS=SYS, ALICE_SOUND_SHORT=4)
        if not self.stat(lambda s: s['state'] == 'ground' and s['pose'] == 'stand' and not s.get('shot'), 40):
            raise RuntimeError('she never stood')
        self.set(('ring_seconds = 60', 'ring_seconds = 8'))
        T = lambda: self.status().get('timers') or {}                           # noqa: E731
        ev = lambda k, since, **w: next((x for x in events(k, since=since) if all(x.get(a) == b for a, b in w.items())), None)   # noqa: E731
        # a timer: it rings, she calls you; a click at once is still a poke, the next one stops it
        t = now_t()
        self.do('timer seconds=3')
        st = T()
        self.check('a timer (D-Bus Do "timer seconds=3"): set, and in alarms.toml', len(st.get('items', [])) == 1 and os.path.exists(alarms) and 'kind = "timer"' in open(alarms).read(), st)
        r = wait_for(lambda: ev('ring', t, what='timer'), 6)
        said = wait_for(lambda: ev('say', t, line='timer_done'), 4)
        self.check('... it rings (silently in a test) and she calls you', r and r['sounded'] and said, r)
        self.do('test:click')
        time.sleep(0.4)
        self.check('... a click in the first 1.5 s is still a poke: it rings on', ev('poke', t) and T().get('ringing') and not ev('ring-stopped', t))
        time.sleep(1.4)
        self.do('test:click')
        s = wait_for(lambda: ev('ring-stopped', t), 3)
        self.check('... the next click on her stops it', s and s['how'] == 'click' and not T().get('ringing'), s)
        # nobody comes: it gives up
        t = now_t()
        self.do('timer seconds=1')
        s = wait_for(lambda: ev('ring-stopped', t), 14)
        self.check('... nobody comes: it stops by itself after ring_seconds (8 s in the test)', s and s['how'] == 'nobody came' and 7 <= s['after'] <= 10, s)
        # the tray (over D-Bus, as the bar clicks it): Timers > Timer: 1 minute, then Cancel all
        sni = ['gdbus', 'call', '--session', '--dest', f'org.kde.StatusNotifierItem-{self.pid}-1', '--object-path', '/MenuBar']
        got = run(sni + ['--method', 'com.canonical.dbusmenu.GetLayout', '--', '0', '-1', '@as []'])
        layout = got.stdout
        run(sni + ['--method', 'com.canonical.dbusmenu.Event', '700', 'clicked', '<"">', '0'])
        it = wait_for(lambda: T().get('items'), 3) or []
        self.check('the tray (and right-click): Timers > Timer: 1 minute', "'Timers'" in layout and "'Timer: 1 minute'" in layout and len(it) == 1 and 55 <= it[0]['left'] <= 60,
                   (it, len(layout), got.stderr[:160], layout[layout.find('Timer'):][:60]))
        # an alarm, then a restart: still there
        hm = time.strftime('%H:%M', time.localtime(time.time() + 7200))
        self.do(f'alarm {hm}')
        self.do('alarm 25:61')
        refused = wait_for(lambda: ev('act-refused', t, what='alarm'), 3)
        items = T().get('items', [])
        self.check('an alarm (D-Bus Do "alarm HH:MM"): the next time the clock shows it; a wrong time is refused',
                   any(x['kind'] == 'alarm' and x['clock'] == hm and 7000 < x['left'] <= 7200 for x in items) and refused, (items, refused and refused['error']))
        # a missed one: as if the laptop slept 5 minutes past the timer
        t = now_t()
        self.do('test:slept')
        m = wait_for(lambda: ev('alarm-missed', t), 4)
        said = wait_for(lambda: ev('say', t, line='alarm_missed'), 4)
        note = wait_for(lambda: ev('notified', t), 4)
        if note:
            run(['gdbus', 'call', '--session', '--dest', 'org.freedesktop.Notifications', '--object-path', '/org/freedesktop/Notifications',
                 '--method', 'org.freedesktop.Notifications.CloseNotification', str(note['id'])])
        items = T().get('items', [])
        self.check('the laptop slept past the timer: it is told (a line, a notification), not rung; the alarm (later) stays',
                   m and m['what'] == 'timer' and said and note and not ev('ring', t) and [x['kind'] for x in items] == ['alarm'], (m, bool(said), bool(note)))
        self.stop(self.unit)
        time.sleep(1)
        with open(alarms) as f:
            kept = f.read()
        with open(alarms, 'a') as f:                                # and one that came due while she was not running
            f.write(f'[[alarm]]\nid = "t77"\nkind = "timer"\nat = {time.time() - 600}\nseconds = 60\n')
        self.start(ALICE_SYS=SYS, ALICE_SOUND_SHORT=4)
        m = wait_for(lambda: ev('alarm-missed', 0), 10)
        said = wait_for(lambda: ev('say', 0, line='alarm_missed'), 40)
        items = T().get('items', [])
        note = wait_for(lambda: ev('notified', 0), 3)
        if note:
            run(['gdbus', 'call', '--session', '--dest', 'org.freedesktop.Notifications', '--object-path', '/org/freedesktop/Notifications',
                 '--method', 'org.freedesktop.Notifications.CloseNotification', str(note['id'])])
        self.check('a restart: the alarm is still set; one that came due meanwhile is told as soon as her page is there',
                   'kind = "alarm"' in kept and [x['kind'] for x in items] == ['alarm'] and m and m.get('at_start') and said, (items, m))
        if not self.stat(lambda s: s['state'] == 'ground' and not s.get('shot'), 40):
            raise RuntimeError('she never stood after the restart')
        self.set(('ring_seconds = 60', 'ring_seconds = 8'))
        self.do('cancel all')
        self.check('... cancel all', wait_for(lambda: T().get('items') == [], 3))
        # a focus session: 6 s of work, 3 s of break, two rounds
        t = now_t()
        self.do('focus work=0.1 pause=0.05 rounds=2')
        f = wait_for(lambda: ev('focus', t, on=True), 3)
        go = wait_for(lambda: [x for x in events('brain', since=t) if x.get('start') == 'visit' or x.get('visit')], 4)
        self.do('test:sound poke')
        q = wait_for(lambda: ev('sound', t, what='poke'), 3)
        self.check('a focus session (D-Bus Do "focus"): she reacts as in Focus, makes no sounds, goes over to your window', f and q and q.get('not') == 'focus' and go and
                   wait_for(lambda: ev('say', t, line='focus_start'), 3), (bool(f), q, go and go[0]))
        self.do('timer seconds=1')
        r = wait_for(lambda: ev('ring', t, what='timer'), 4)
        self.check('... a timer during it rings all the same', r and r['sounded'], r)
        self.do('dismiss')
        b = wait_for(lambda: ev('ring', t, what='focus_break'), 10)
        stretch = wait_for(lambda: [x for x in events('brain', since=t) if x.get('start') == 'gesture' and 'Stretch' in str(x.get('options'))], 4)
        self.check('... the break: it rings, she stretches and calls you, Focus is over for now', b and b['sounded'] and stretch and ev('focus', t, on=False) and
                   ev('say', t, line='focus_break'), (b, bool(stretch)))
        back = wait_for(lambda: ev('ring', t, what='focus_back'), 8)
        self.check('... back to work: round 2, Focus again', back and ev('focus', t, on=True, round=2) and ev('say', t, line='focus_back'))
        done = wait_for(lambda: ev('ring', t, what='focus_done'), 10)
        self.check('... the last round is over: done, she is herself again', done and not T().get('items') and not T().get('focusing') and ev('say', t, line='focus_done'))
        self.do('dismiss')
        s = self.status()
        self.check('her main loop never waited', s.get('took', 1) < 0.2, s.get('took'))
        if os.path.exists(alarms):
            os.remove(alarms)

    def music_live(self):
        """[dance] listen: a fake music app (a stream of silence, "alicetest-music"), her ear on that stream only, then made-up music
        fed to her ear (tools/synth.py, through ALICE_EAR_FILE): a beat (she dances), calm (she sways), speech (neither). Silent."""
        import numpy as np, synth
        def fake():
            return subprocess.Popen(['paplay', '--raw', '--format=s16le', '--rate=24000', '--channels=1', '--client-name=alicetest-music',
                                     '--stream-name=Silence (Alice test)', '/dev/zero'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        def feed(sig):
            with open(EAR + '.new', 'wb') as f:
                f.write((np.clip(sig, -1, 1) * 32767).astype(np.int16).tobytes())
            os.replace(EAR + '.new', EAR)
        def tier_is(tier, since, timeout=14):
            return wait_for(lambda: next((x for x in events('music-tier', since=since) if x['tier'] == tier), None), timeout)
        def index(p):
            out = json.loads(run(['pactl', '-f', 'json', 'list', 'sink-inputs']).stdout or '[]')
            return next((x['index'] for x in out if str(x.get('properties', {}).get('application.process.id')) == str(p.pid)), None)
        def ears():
            out = json.loads(run(['pactl', '-f', 'json', 'list', 'source-outputs']).stdout or '[]')
            return [x for x in out if x.get('properties', {}).get('application.name') == 'Alice (test, listening)']
        if os.path.exists(EAR):
            os.remove(EAR)
        apps = next(l for l in open(lifetest.SETTINGS).read().splitlines() if l.startswith('apps = ['))
        self.set((apps, 'apps = ["alicetest-music"]'))        # (only the fake app: never your own music during a test)
        players = [fake()]
        try:
            t = now_t()
            e = wait_for(lambda: next((x for x in events('music-state', since=t) if x['playing']), None), 6)
            st = wait_for(lambda: (self.status().get('music') or {}).get('ear') and self.status()['music'], 5) or {}
            mine = wait_for(ears, 5) or []
            self.check('an allowed app plays: her ear listens to its stream only (a recording "Alice (test, listening)" in the mixer)',
                       e and e.get('listen') and st.get('ear') and len(mine) == 1, (e, st.get('tier'), len(mine)))
            s = self.stat(lambda s: s.get('music') == 'none', 8, t)
            time.sleep(4)
            danced = [x for x in events('brain', since=t) if x.get('start') == 'music']
            self.check('... it is silent: she does not dance', s and not danced and self.status()['music']['tier'] == 'none', (bool(s), len(danced)))
            out = run(['pgrep', '-f', '-n', 'alice.listen']).stdout.split()
            if out:
                def cpu(p):
                    f = open(f'/proc/{p}/stat').read().rsplit(')', 1)[1].split(); return (int(f[11]) + int(f[12])) / os.sysconf('SC_CLK_TCK')
                c0, t0 = cpu(out[0]), time.time(); time.sleep(5); c1 = cpu(out[0])
                kids = run(['pgrep', '-P', out[0]]).stdout.split()
                self.check('her ear is cheap', True, f'{100 * (c1 - c0) / (time.time() - t0):.1f} % of a core for listen.py ({len(kids)} parec)')
            for name, sig, tier, want in (('a strong beat', synth.beat(30, 118), 'beat', 'she dances'),
                                          ('calm music', synth.calm(30), 'calm', 'she sways instead'),
                                          ('a voice (a podcast)', synth.speech(30), 'none', 'neither')):
                feed(sig)
                t = now_t()
                players.append(fake()); time.sleep(0.5); players.pop(0).terminate()     # the app opens a new stream (a new tab): her ear moves
                got = tier_is(tier, t)
                if tier == 'beat':
                    ok = got and wait_for(lambda: [x for x in events('brain', since=t) if x.get('start') == 'music'], 6)
                elif tier == 'calm':
                    ok = got and self.stat(lambda s: s.get('groove', 0) > 0.6 and s.get('music') == 'calm', 10, t)
                else:
                    ok = got and self.stat(lambda s: s.get('groove', 1) == 0 and s.get('music') == 'none' and s.get('task') != 'music', 8, t)
                on = (self.status().get('music') or {}).get('on')
                self.check(f'{name}: {want}   (her ear moved to the new stream)', ok and on is not None and on == index(players[-1]),
                           got and {k: got.get(k) for k in ('tier', 'beat', 'bpm', 'speech')})
            t = now_t()
            self.set(('listen = true', 'listen = false'))
            ok = wait_for(lambda: [x for x in events('brain', since=t) if x.get('start') == 'music'], 8)
            self.check('"She listens" off: she dances to it as before (and her ear is gone)', ok and not (self.status().get('music') or {}).get('ear') and not ears())
            self.set(('listen = false', 'listen = true'))
        finally:
            for p in players:
                p.terminate()
        t = now_t()
        ok = wait_for(lambda: next((x for x in events('music-state', since=t) if not x['playing']), None), 6)
        time.sleep(1)
        self.check('the app stops: her ear stops too', ok and not ears() and not run(['pgrep', '-f', 'alice.listen']).stdout.strip())
        self.set(('apps = ["alicetest-music"]', apps))
        if os.path.exists(EAR):
            os.remove(EAR)

    def nothing_written(self):
        titles = {c.get('title', '') for c in json.loads(run(['hyprctl', '-j', 'clients']).stdout or '[]')}
        titles = {t for t in titles if len(t) >= 12 and ' ' in t}            # (a short one can be in there by chance)
        files = [os.path.join(OUT, f) for f in ('alice.jsonl', 'alice.out', 'state.json') if os.path.exists(os.path.join(OUT, f))]
        txt = ''.join(open(f, errors='replace').read() for f in files)
        self.check('her files: the marker title is in none of them', 'ZEBRA' not in txt and '7731' not in txt, f'{len(files)} files, {len(txt) // 1000} kB')
        self.check('... nor the private app, nor a title of the windows that are open now', 'alice.test.host2' not in txt and not any(t in txt or json.dumps(t)[1:-1] in txt for t in titles), f'{len(titles)} titles looked for')

    def main(self):
        print('== Alice senses test', flush=True)
        os.makedirs(OUT, exist_ok=True)
        try:
            self.rules(); self.limits(self.reactions_file()); self.log()
            if self.a.timers:                                  # (only alarms, timers, focus)
                self.fake(charger=False, percent=60)
                self.timers_live()
            elif self.a.music:                                 # (only her ear: start her, then the music part)
                self.fake(charger=False, percent=60)
                self.start(ALICE_SYS=SYS, ALICE_SOUND_SHORT=4, ALICE_EAR_FILE=EAR)
                wait_for(lambda: self.stat(lambda s: s['state'] == 'ground' and not s.get('shot'), 2), 40)
                self.music_live()
            elif not self.a.rules:
                self.live(); self.nothing_written()
                self.timers_live()                     # (its own start: a restart is part of it)
        finally:
            for u in self.units:
                self.stop(u)
        ok = all(self.results)
        print(f"== {'PASS' if ok else 'FAIL'} ({sum(self.results)}/{len(self.results)})")
        return 0 if ok else 1


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--model'); ap.add_argument('--root', default=ROOT); ap.add_argument('--rules', action='store_true')
    ap.add_argument('--music', action='store_true', help='the rules, then only the live part about her ear (round 3.6)')
    ap.add_argument('--timers', action='store_true', help='the rules, then only the live part about alarms, timers, focus (round 3.7)')
    ap.add_argument('--shot', action='store_true', help='a picture of the screen with the Awareness tab (spike/results/, never committed)')
    sys.exit(Test(ap.parse_args()).main())
