"""Moving your windows, and putting them back.

A prank holds one window at a time: take() writes down how it was (also into ~/.local/share/alice/moved.json, before anything moves), move()
moves it, back() puts it back exactly. It comes back by itself MOST_S after its first move, when she stops or quits, and, after a crash, at her next start.
What you asked for (tidy, minimize) stays until restore(); a minimized window also comes back when she quits: nobody else would find it.

A tiled window that is alone on its workspace floats while she has it and is tiled again after: the same place, tried out on Hyprland 0.57.2.
Beside others it could come back on another side, so she leaves those alone."""
import json, os, time

from gi.repository import GLib

from .. import settings as cfg

FILE = os.path.join(cfg.DATA_DIR, 'moved.json')
AWAY = 'special:alice'
MOST_S = 9.6                     # so long a prank may keep a window from its place (js LONGEST is 9 s; with the check after it: under 10)
HELD_S = 20.0                    # ... and so long she may hold it without moving it
FRAME_MS = 14


def geometry(c):
    return [*c['at'], *c['size']]


class Windows:
    def __init__(self, host, told_back):
        """told_back(address, why): a prank's window is home again"""
        self.h, self.told_back = host, told_back
        self.sig = os.environ.get('HYPRLAND_INSTANCE_SIGNATURE', '')
        self.held = None                         # the prank's window: how it was, and what she did with it
        self.kept = []                           # what you asked for: how those windows were
        self.timer = self.frame = 0; self.want = None
        self.after_crash()

    # --- Hyprland ---
    def clients(self):
        try:
            return self.h.hypr.json('clients')
        except (OSError, ValueError):
            return []

    def do(self, *calls):
        try:
            self.h.hypr.eval(' '.join(f'hl.dispatch(hl.dsp.{c})' for c in calls))
            return True
        except OSError as e:
            self.h.log('error', where='windows', msg=str(e))
            return False

    def write(self):
        d = {'sig': self.sig, 'held': self.held, 'kept': self.kept}
        try:
            if not self.held and not self.kept:
                if os.path.exists(FILE):
                    os.unlink(FILE)
                return True
            os.makedirs(cfg.DATA_DIR, mode=0o700, exist_ok=True)
            with open(FILE + '.new', 'w') as f:
                json.dump(d, f)
            os.replace(FILE + '.new', FILE)
            return True
        except OSError as e:
            self.h.log('error', where='windows', msg=str(e))
            return False

    def after_crash(self):
        try:
            with open(FILE) as f:
                d = json.load(f)
        except (OSError, ValueError):
            return
        if d.get('sig') == self.sig:
            self.held, self.kept = d.get('held'), d.get('kept') or []
            if self.held:
                self.back('after a crash')
            self.restore(away_only=True)
        self.held, self.kept = None, []
        self.write()

    # --- which ones ---
    def here(self, clients=None):
        """the windows on the workspace you see"""
        ws = ((self.h.monitor or {}).get('activeWorkspace') or {}).get('name')
        return [c for c in (self.clients() if clients is None else clients) if c.get('mapped', True) and not c.get('hidden') and (c.get('workspace') or {}).get('name') == ws and c.get('monitor') == (self.h.monitor or {}).get('id')]

    def private(self, c):
        return self.h.senses.hides(c['address']) or self.h.senses.private(c.get('class', ''), c.get('title', ''))

    def may(self, c, mates):
        """may she take it in her hands?"""
        return not self.private(c) and not c.get('fullscreen') and not c.get('pinned') and not c.get('grouped') and (c.get('floating') or sum(not x.get('floating') for x in mates) == 1)

    def free(self):
        here = self.here()
        return [c['address'] for c in here if self.may(c, here)]

    def seen(self):
        """those she may play beside without moving them (the close button): tiled ones beside others too"""
        return [c['address'] for c in self.here() if not self.private(c) and c.get('fullscreen') != 2]

    # --- a prank ---
    @staticmethod
    def was(c, clients):
        order = [x['address'] for x in clients if x.get('floating') and x['workspace'] == c['workspace']]        # (from the bottom to the top)
        return {'a': c['address'], 'at': geometry(c), 'floating': bool(c.get('floating')), 'ws': c['workspace']['name'], 'focused': c.get('focusHistoryID') == 0,
                'under': order[order.index(c['address']) + 1:] if c['address'] in order else []}

    def take(self, address):
        """-> [x, y, w, h], or None"""
        if self.held:
            return None
        clients = self.clients(); here = self.here(clients)
        c = next((c for c in here if c['address'] == address), None)
        if not c or not self.may(c, here):
            return None
        self.held = {**self.was(c, clients), 'moved': None}
        if not self.write():                     # (nothing moves that would not come back after a crash)
            self.held = None
            return None
        x, y, w, h = self.held['at']; win = f'window = "address:{address}"'
        self.do(f'window.set_prop({{ prop = "no_anim", value = "1", {win} }})',
                *(() if self.held['floating'] else (f'window.float({{ action = "enable", {win} }})', f'window.resize({{ x = {w}, y = {h}, {win} }})', f'window.move({{ x = {x}, y = {y}, {win} }})')))
        self.limit(HELD_S)
        return self.held['at']

    def limit(self, seconds):
        if self.timer:
            GLib.source_remove(self.timer)
        self.timer = GLib.timeout_add(int(seconds * 1000), lambda: (setattr(self, 'timer', 0), self.back('time is up'), False)[2])

    def move(self, x, y):
        """at most once a frame: only the newest place counts"""
        if not self.held:
            return
        if not self.held['moved']:
            self.held['since'] = time.time(); self.limit(MOST_S)
        self.want = [round(x), round(y)]
        if not self.frame:
            self._move()
            self.frame = GLib.timeout_add(FRAME_MS, self._next)

    def _next(self):
        if self.want and self.held:
            self._move()
            return True
        self.frame = 0
        return False

    def _move(self):
        (x, y), self.want = self.want, None
        self.held['moved'] = [x, y]
        self.do(f'window.move({{ x = {x}, y = {y}, window = "address:{self.held["a"]}" }})')

    def back(self, why='done'):
        """home, at once and exactly"""
        w, self.held, self.want = self.held, None, None
        if self.timer:
            GLib.source_remove(self.timer); self.timer = 0
        if not w:
            return
        self.put(w)
        self.write()
        GLib.timeout_add(150, self.check, w, why, 0)

    def put(self, w):
        now = next((c for c in self.clients() if c['address'] == w['a']), None)
        if not now:
            return False
        win = f'window = "address:{w["a"]}"'; x, y, ww, hh = w['at']; calls = []
        if now['workspace']['name'] != w['ws']:
            calls.append(f'window.move({{ workspace = {json.dumps(w["ws"])}, follow = false, {win} }})')
        if w['floating']:
            if not now.get('floating'):
                calls.append(f'window.float({{ action = "enable", {win} }})')
            calls += [f'window.resize({{ x = {ww}, y = {hh}, {win} }})', f'window.move({{ x = {x}, y = {y}, {win} }})']
        elif now.get('floating'):
            calls += [f'window.move({{ x = {x}, y = {y}, {win} }})', f'window.float({{ action = "disable", {win} }})']
        if now['workspace']['name'] != w['ws'] and w['focused'] and not self.here() and ((self.h.monitor or {}).get('activeWorkspace') or {}).get('name') == w['ws']:
            calls.append(f'focus({{ {win} }})')                # (the only window here: else your keys would go nowhere)
        there = {c['address'] for c in self.clients()}
        calls += [f'window.alter_zorder({{ mode = "top", window = "address:{a}" }})' for a in w['under'] if a in there]       # (what lay over it lies over it again)
        return self.do(*calls) if calls else True

    def check(self, w, why, n):
        """is it really where it was? Else once more"""
        now = next((c for c in self.clients() if c['address'] == w['a']), None)
        same = now is None or (geometry(now) == w['at'] and bool(now.get('floating')) == w['floating'] and now['workspace']['name'] == w['ws'])
        if not same and n < 3:
            self.put(w)
            GLib.timeout_add(150, self.check, w, why, n + 1)
            return False
        if now:
            self.do(f'window.set_prop({{ prop = "no_anim", value = "unset", window = "address:{w["a"]}" }})')
        self.h.log('evt', kind='window-back', why=why, exact=same, tries=n + 1, gone=now is None, **({'away_s': round(time.time() - w['since'], 1)} if w.get('since') else {}))
        self.told_back(w['a'], why)
        return False

    def leave(self):
        """you asked her to push it: it stays there (a floating one), and restore() knows where it was"""
        w = self.held
        if not w or not w['floating']:
            return self.back()
        if self.want:
            self._move()
        self.held = None
        if self.timer:
            GLib.source_remove(self.timer); self.timer = 0
        self.do(f'window.set_prop({{ prop = "no_anim", value = "unset", window = "address:{w["a"]}" }})')
        self.keep(w)

    # --- what you asked for ---
    def keep(self, w):
        old = next((k for k in self.kept if k['a'] == w['a']), None)
        if not old:                                            # (how it was before the first of them)
            self.kept.append(w)
        elif w.get('away'):                                    # (pushed or tidied before, now put away: it must come back when she quits)
            old['away'] = True
        self.write()

    def minimize(self, address):
        clients = self.clients()
        c = next((c for c in self.here(clients) if c['address'] == address), None)
        if not c or self.private(c) or c.get('fullscreen') or self.held:
            return False
        self.keep({**self.was(c, clients), 'away': True})
        return self.do(f'window.move({{ workspace = "{AWAY}", follow = false, window = "address:{address}" }})')

    def tidy(self, gap=10):
        """the floating windows side by side: how many she moved, or None when there is nothing to tidy"""
        clients = self.clients(); here = [c for c in self.here(clients) if not c.get('fullscreen')]
        mine = [c for c in here if c.get('floating') and not c.get('pinned') and not self.private(c)]
        if not mine or len(mine) < 2 or len(mine) > 4 or self.held:
            return None
        m = self.h.monitor; sc = m.get('scale') or 1; r = m.get('reserved') or [0, 0, 0, 0]
        x0, y0, w, h = m['x'] + r[0], m['y'] + r[1], round(m['width'] / sc) - r[0] - r[2], round(m['height'] / sc) - r[1] - r[3]
        mine.sort(key=lambda c: c['at'][0] + c['size'][0] / 2)
        each, calls = (w - gap * (len(mine) + 1)) // len(mine), []
        for n, c in enumerate(mine):
            self.keep(self.was(c, clients))
            win = f'window = "address:{c["address"]}"'
            calls += [f'window.resize({{ x = {each}, y = {h - 2 * gap}, {win} }})', f'window.move({{ x = {x0 + gap + n * (each + gap)}, y = {y0 + gap}, {win} }})']
        return len(mine) if self.do(*calls) else None

    def restore(self, away_only=False):
        """what you asked for, undone: how many"""
        todo = [w for w in self.kept if w.get('away') or not away_only]
        n = 0
        for w in reversed(todo):
            n += bool(self.put(w))
        self.kept = [w for w in self.kept if w not in todo]
        self.write()
        return n

    def bring(self, address):
        c = next((c for c in self.clients() if c['address'] == address), None)
        return bool(c and not self.private(c)) and self.do(f'focus({{ window = "address:{address}" }})')
