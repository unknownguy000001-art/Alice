"""Her own place on the desktop (bed, desk, lamp, shelf) and her day. (parts/__init__.py says how a part works; docs/corner.md.)

The page (js/parts/corner.js) draws it and says where clicks are for it (the things on her shelf). Here: what is on the shelf.
add(item, why) puts something on it: corner.add('crane', 'You laughed at my joke today.'). item: one of ITEMS (furniture.js draws them)."""
import datetime, json, os

from .. import settings as cfg

ITEMS = ('crane', 'cactus', 'cassette', 'cup', 'stars', 'cat', 'polaroid', 'moon', 'bell', 'plant', 'book', 'gift')
MOST = 12                                    # that many are on the shelf; the oldest goes into the box under it (kept in the file)


class Part:
    def __init__(self, host):
        self.host, self.file, self.where = host, os.path.join(cfg.DATA_DIR, 'shelf.json'), []
        self.items, self.broken = self.load(), False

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

    def page(self):
        self.send()

    def rects(self):
        return self.where

    def order(self, what, o):
        if what == 'shelf_add':               # tests and scripts: Do "shelf_add item=crane why='...'"
            self.add(o.get('item', 'gift'), o.get('why', ''))
            return True
        return False

    def status(self):
        return {'things': len(self.items)}
