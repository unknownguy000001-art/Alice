"""Her own place on the desktop (bed, desk, lamp, shelf) and her day. (parts/__init__.py says how a part works; docs/corner.md.)

The page (js/parts/corner.js) draws it and says where clicks are for it (the things on her shelf). Here: what is on the shelf.
add(item, why) puts something on it: corner.add('crane', 'You laughed at my joke today.'). item: one of ITEMS (furniture.js draws them)."""
import datetime, json, os, time

from .. import settings as cfg

ITEMS = ('crane', 'cactus', 'cassette', 'cup', 'stars', 'cat', 'polaroid', 'moon', 'bell', 'plant', 'book', 'gift')
ROOMS = {'code': ('code', 'terminal', 'github', 'error', 'office', 'homework', 'ai_chat', 'monitor', 'update', 'art', 'recording', 'reading'), 'music': ('music',), 'game': ('game',)}
GREETS = 100                                 # seconds: her first minute; until it is over nothing else of hers begins (mind/first.py: why_not)
SLEPT = 5 * 3600                             # you were gone this long: a new day (the first minute, js/wants.js)
MOST = 12                                    # that many are on the shelf; the oldest goes into the box under it (kept in the file)


class Part:
    def __init__(self, host):
        self.host, self.file, self.where = host, os.path.join(cfg.DATA_DIR, 'shelf.json'), []
        self.items, self.broken = self.load(), False
        self.day_file, self.space, self.told, self.new, self.day_no, self.greets, self.test = os.path.join(cfg.DATA_DIR, 'day.json'), None, None, True, 0, -1e9, {}
        from gi.repository import GLib
        GLib.timeout_add_seconds(60, self.seen)

    def load(self):
        try:
            with open(self.file, encoding='utf-8') as f:
                got = json.load(f)
            return [x for x in got if isinstance(x, dict) and x.get('item') and x.get('id')]
        except FileNotFoundError:
            return self.first()
        except (OSError, ValueError):         # damaged: put aside, never written over
            try:
                os.replace(self.file, self.file + '.damaged')
            except OSError:
                pass
            return self.first()

    def first(self):
        try:
            with open(os.path.join(cfg.ROOT, 'app/defaults/corner.json'), encoding='utf-8') as f:
                start = json.load(f)['start']
        except (OSError, ValueError, KeyError):
            start = []
        today = datetime.date.today().isoformat()
        return [{'id': n + 1, 'item': x['item'], 'why': x['why'], 'date': today} for n, x in enumerate(start)]

    def save(self):
        os.makedirs(os.path.dirname(self.file), exist_ok=True)
        tmp = self.file + '.new'
        with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w', encoding='utf-8') as f:
            json.dump(self.items, f, ensure_ascii=False, indent=1)
        os.replace(tmp, self.file)

    def add(self, item, why):
        """something new for her shelf; its id"""
        x = {'id': max((i['id'] for i in self.items), default=0) + 1, 'item': item if item in ITEMS else 'gift', 'why': str(why)[:200], 'date': datetime.date.today().isoformat()}
        self.items.append(x)
        self.save()
        self.send(fresh=True)
        return x['id']

    def remove(self, id_):
        self.items = [i for i in self.items if i['id'] != id_]
        self.save()
        self.send()

    def send(self, fresh=False):
        self.host.send('corner', what='items', fresh=fresh, items=[{**i, 'date': self.day(i.get('date', ''))} for i in self.items[-MOST:]])

    @staticmethod
    def day(d):
        try:
            return datetime.date.fromisoformat(d).strftime('%-d %B %Y')
        except ValueError:
            return ''

    # --- the page ---
    def heard(self, msg):
        if msg.get('what') == 'rects':
            self.where = [r for r in msg.get('rects', []) if isinstance(r, dict)][:MOST]
            self.host.update_region()
        elif msg.get('what') == 'greeted':       # good morning is said: a breath, then today's surprise (parts/days.py)
            self.greets = time.monotonic() + 5

    @property
    def greeting(self):
        return time.monotonic() < self.greets

    def page(self):
        self.send()
        self.told = None
        self.sense({})
        if self.new:
            self.new = False
            gone = self.gone()
            if gone and gone >= SLEPT:
                self.day_no += 1; self.greets = time.monotonic() + GREETS
                self.host.send('day', what='login', n=self.day_no)
            self.seen()

    # --- her day (js/wants.js) ---
    def gone(self):
        """seconds since you were last here with her running; None: never before"""
        try:
            with open(self.day_file, encoding='utf-8') as f:
                d = json.load(f)
            self.day_no = int(d.get('n', 0))
            return max(0, time.time() - float(d['seen']))
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return None

    def seen(self):
        """once a minute while you are here: only the time and how many mornings there were"""
        gone = self.host.senses.gone
        if not self.new and not (gone and gone['on']):
            try:
                os.makedirs(os.path.dirname(self.day_file), mode=0o700, exist_ok=True)
                with open(self.day_file + '.new', 'w', encoding='utf-8') as f:
                    json.dump({'seen': round(time.time()), 'n': self.day_no}, f)
                os.replace(self.day_file + '.new', self.day_file)
            except OSError:
                pass
        return True

    def room(self):
        """what kind of place this workspace is now; a private window is only 'private'"""
        s = self.host.senses
        w = s.known.get(s.active)
        if not w or not s.S['apps']:
            return 'empty'
        if s.private(*w):
            return 'private'
        return next((r for r, kinds in ROOMS.items() if s.screen.kind in kinds), 'browse')

    def sense(self, e):
        if e.get('what') == 'away' and e.get('value') is False and e.get('gone_s', 0) >= SLEPT:
            self.greets = time.monotonic() + GREETS
        room = self.test.get('room') or self.room()
        if room != self.told:
            self.told = room
            self.host.send('day', room=room)
        if e.get('what') == 'workspace':
            was, self.space = self.space, str(e.get('value'))
            if was and was != self.space:        # to a higher number: the old one goes out to the left, and she comes from there
                up = int(self.space) > int(was) if was.isdigit() and self.space.isdigit() else True
                self.host.send('day', what='moved', room=room, dir='left' if up else 'right')

    def rects(self):
        return self.where

    def order(self, what, o):
        if what == 'shelf_add':               # tests and scripts: Do "shelf_add item=crane why='...'"
            self.add(o.get('item', 'gift'), o.get('why', ''))
            return True
        if what == 'test_day':                # films: Do "test_day hour=8 room=music moved=left back=1800 login=1"
            if o.get('hour'):
                self.test['hour'] = float(o['hour'])
            if o.get('room'):
                self.test['room'] = o['room']
            m = {'test': True, 'room': self.test.get('room') or self.room(), **({'hour': self.test['hour']} if 'hour' in self.test else {})}
            if o.get('moved') in ('left', 'right'):
                m.update(what='moved', dir=o['moved'])
            if o.get('back'):
                m.update(back=float(o['back']))
            if o.get('login'):
                m.update(what='login', n=int(o['login'])); self.greets = time.monotonic() + GREETS
            self.told = m['room']
            self.host.send('day', **m)
            return True
        return False

    def status(self):
        return {'things': len(self.items)}
