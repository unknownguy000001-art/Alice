"""What Claude Code is doing: working, waiting for you, done. (parts/__init__.py says how a part works; docs/screen.md.)

How she knows, whichever comes: herdr's list of agents and the titles of the terminals (Claude Code turns a sign in front of its title while it
works), looked at every 3 s and only while a `claude` process exists; or she is told: Do "claude prompt|tool|needs|done|end project=NAME seconds=N".
Only what you asked for yourself counts: an agent that works in another pane of herdr is none of her business, unless it needs you.

The page (js/parts/claude.js) gets 'working' | 'needs' | 'done' | 'idle' with the terminal's window and a card of screen.json, and does the rest."""
import json, os, re, shutil, subprocess, threading, time

from gi.repository import GLib

TERMINALS = re.compile(r'(.*\.)?(kitty|foot(client)?|alacritty|ghostty|konsole|wezterm.*|xterm|gnome-terminal.*|ptyxis|tilix|warp|code|codium|cursor|zed)', re.I)
WORKING, IDLE = re.compile(r'^\s*[◐◓◑◒⠁-⣿]\s'), re.compile(r'^\s*✳')
LOOK_S, CHECK_S = 3, 15          # looking at titles and herdr; looking whether there is a claude process at all
TOLD_S = 8                       # so long after she was told, what the titles say is older news
SHORT = 8                        # seconds: done that quickly is nothing to jump for
WAIT_LINE = (50, 240)            # seconds until her first "still not done?", and from one to the next
START_LINE = 1500                # she says something at the start at most this often
CALL_AGAIN = (45, 120)           # it needs you: she calls again after so long
STATUS = {'working': 'working', 'idle': 'idle', 'done': 'idle', 'blocked': 'needs'}


def running():
    """is there a claude process?"""
    for p in os.listdir('/proc'):
        if p.isdigit():
            try:
                with open(f'/proc/{p}/comm') as f:
                    if f.read().strip() == 'claude':
                        return True
            except OSError:
                pass
    return False


def herdr():
    """[(key, status, are you in that pane)] of its Claude Code agents"""
    try:
        r = subprocess.run(['herdr', 'agent', 'list'], capture_output=True, text=True, timeout=2)
        return [('herdr ' + str(a.get('pane_id')), STATUS.get(a.get('agent_status')), bool(a.get('focused'))) for a in json.loads(r.stdout)['result']['agents'] if a.get('agent') == 'claude']
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        return []


class Part:
    def __init__(self, host):
        self.host = host
        self.jobs = {}                           # key -> {state, since, told, mine}
        self.there = self.looking = self.asking = False
        self.now, self.key, self.at = 'idle', None, None        # what the page was told, about which job, its window
        self.started_line = -1e9; self.wait_id = 0; self.calls = []
        # (a test copy sees no herdr: the agents there are the real ones)
        self.herdr = shutil.which('herdr') and os.environ.get('ALICE_UNIT', 'alice') == 'alice'
        GLib.timeout_add_seconds(CHECK_S, self.check); self.check()
        host.senses.screen.on_claude = self.titles

    # --- looking ---
    def check(self):
        def work():
            there = running()
            GLib.idle_add(lambda: (self.found(there), False)[1])
        threading.Thread(target=work, name='claude', daemon=True).start()
        return True

    def titled(self):
        """a terminal calls itself what Claude Code calls it (also in a test, without the process)"""
        return any(WORKING.match(t) and TERMINALS.fullmatch(c) for c, t in self.host.senses.known.values())

    def found(self, there):
        self.there = there
        if (there or self.titled()) and not self.looking:
            self.looking = True
            GLib.timeout_add_seconds(LOOK_S, self.look); self.look()

    def look(self):
        if not self.there and not self.titled() and not self.jobs:
            self.looking = False
            return False
        seen = self.titles()
        if self.herdr and self.there and not self.asking:
            self.asking = True

            def work():
                got = herdr()
                GLib.idle_add(lambda: (self.agents(got), False)[1])
            threading.Thread(target=work, name='herdr', daemon=True).start()
        for k in [k for k in self.jobs if k.startswith('window ') and k not in seen]:
            self.gone(k)
        return True

    def titles(self):
        """what the terminals call themselves (also at once when the title of the one in front changes)"""
        seen = set()
        for a, (cls, title) in list(self.host.senses.known.items()):
            if TERMINALS.fullmatch(cls or '') and (WORKING.match(title) or IDLE.match(title)):
                seen.add('window ' + a)
                self.set('window ' + a, 'working' if WORKING.match(title) else 'idle', at=a)
        if seen and not self.looking:
            self.looking = True
            GLib.timeout_add_seconds(LOOK_S, self.look)
        return seen

    def agents(self, got):
        self.asking = False
        for k, state, here in got:
            if state:
                self.set(k, state, here=here)
        for k in [k for k in self.jobs if k.startswith('herdr ') and k not in {g[0] for g in got}]:
            self.gone(k)

    def gone(self, key):
        if self.jobs.pop(key)['state'] != 'idle' and key == self.key:
            self.tell('idle')

    # --- told (host.do) ---
    def order(self, what, o):
        if what == 'test_screen':                # films: what comes next on the screen counts at once; move=point: she does that
            self.host.senses.screen.test_move = o.get('move')
            self.host.send('claude', state='free'); return True
        if what != 'claude':
            return False
        event, key = o.get('clip'), 'told ' + str(o.get('project') or '')
        state = {'prompt': 'working', 'tool': 'working', 'needs': 'needs', 'done': 'idle', 'end': 'end'}.get(event)
        if not state:
            self.host.log('evt', kind='act-refused', what='claude', error='claude prompt, tool, needs, done or end')
        elif state == 'end':
            if key in self.jobs:
                self.gone(key)
        else:
            try:
                seconds = float(o['seconds'])
            except (KeyError, ValueError):
                seconds = None
            if event == 'done' and key not in self.jobs and seconds is not None:
                self.jobs[key] = {'state': 'working', 'since': time.monotonic() - seconds, 'mine': True}
            self.set(key, state, seconds=seconds)
        return True

    # --- what it means ---
    def set(self, key, state, at=None, here=True, seconds=None):
        now, j = time.monotonic(), self.jobs.get(key)
        if key.startswith('told '):
            self.told = now
        elif now - getattr(self, 'told', -1e9) < TOLD_S:
            return
        if j is None:                            # the first look: what is under way already is no news
            j = self.jobs[key] = {'state': 'idle' if key.startswith('told ') else state, 'since': now, 'mine': key.startswith('told ')}
        was = j['state']
        if state == was:
            return
        j['state'] = state
        if state == 'working' and was == 'idle':
            j.update(since=now, mine=here)
        took = seconds if seconds is not None else now - j['since']
        self.at = at or self.window() or self.at
        if state == 'needs':
            self.key = key; self.tell('needs', 'claude_needs')
        elif not j['mine'] or (self.key != key and self.now == 'working' and state == 'idle'):       # (it needed you, and that came from another sign: its end is the end)
            if self.key == key:
                self.tell('idle')
        elif state == 'working':
            fresh, known = was == 'idle', self.now == 'working'
            self.key = key
            if known:                            # (the same one, noticed twice, or a second one beside it: she waits already)
                return
            card = 'claude_start' if fresh and now - self.started_line > START_LINE else None
            if card:
                self.started_line = now
            self.tell('working', card, fresh=fresh)
        elif took >= SHORT:
            self.tell('done', 'claude_done', minutes=took / 60)
        else:
            self.tell('idle')

    def window(self):
        """the terminal's window: the one in front, else one that calls itself Claude, else any"""
        s = self.host.senses
        w = {a: v for a, v in s.known.items() if TERMINALS.fullmatch(v[0] or '') and not s.private(*v)}
        return s.active if s.active in w else self.at if self.at in w else next((a for a, v in w.items() if WORKING.match(v[1]) or IDLE.match(v[1])), next(iter(w), None))

    def tell(self, state, card=None, minutes=0, **more):
        self.now = state
        for t in (self.wait_id, *self.calls):
            if t:
                GLib.source_remove(t)
        self.wait_id, self.calls = 0, []
        self.host.log('evt', kind='claude', state=state, **({'minutes': round(minutes, 1)} if minutes else {}))
        screen = self.host.senses.screen
        self.host.send('claude', state=state, at=self.at, card=screen.card(card, minutes) if card else None, call=screen.in_call(), **more)
        if state == 'working':
            self.wait_id = GLib.timeout_add_seconds(WAIT_LINE[0], self.bored)
        elif state == 'needs':
            self.calls = [GLib.timeout_add_seconds(s, self.again, i) for i, s in enumerate(CALL_AGAIN)]

    def bored(self):
        self.host.send('claude', state='bored', at=self.at, card=self.host.senses.screen.card('claude_wait'), call=self.host.senses.screen.in_call())
        self.wait_id = GLib.timeout_add_seconds(WAIT_LINE[1], self.bored)
        return False

    def again(self, i):
        self.calls[i] = 0
        if self.host.senses.active != self.at or (self.host.senses.gone or {}).get('on'):       # (you are looking at it: you know)
            self.host.send('claude', state='needs', at=self.at, card=self.host.senses.screen.card('claude_needs'), again=True)
        return False

    def page(self):
        if self.now == 'working':
            self.host.send('claude', state='working', at=self.at, card=None, fresh=False)

    def stop(self):
        self.jobs.clear()
        if self.now != 'idle':
            self.tell('idle')

    def status(self):
        return {'state': self.now, 'jobs': len(self.jobs), 'looking': self.looking}
