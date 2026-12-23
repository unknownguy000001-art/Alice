"""What she remembers (step 3, 2026-12-22): one SQLite file for each personality, ~/.local/share/alice/memory-<name>.db, readable by
you only. No model and no network in here, only the standard library.

    facts   short things about you: "They like tea", with your own words they came from
    chats   what you two said, message by message
    diary   one entry a day, in her words (diary.py); "you" in it is you
    jokes   what has become a joke between you two, and how often it came up
    given   the surprises you have had (parts/days.py), so that none comes twice
    meta    small values: her mood (pad.py), when you started a new conversation, what happened today (diary.py)

find() looks for what fits your message: by its words (rare ones count more), how recent it is and how important. Only what is in
here counts as a memory: a fact is kept only if it shares words with what you wrote (from_you), so the model can't make one up.
What is deleted is overwritten in the file (secure_delete), with the messages it came from.

Her day ends at 5 in the morning. ALICE_DAY_SHIFT=1 pretends that it is tomorrow (tests).

From a terminal: tools/mindalice memory (list, edit, delete, clear)."""
import math, os, re, sqlite3, time
from contextlib import closing

from .tools import bare

FACTS, CHATS = 6, 2              # how many go along with a message at most
DAY = 86400
NIGHT = 5 * 3600                 # her day ends this long after midnight
DIARY_MOST, JOKES_MOST = 1200, 12


def clock():
    """now, in seconds; all that she remembers goes by this"""
    try:
        return time.time() + DAY * float(os.environ.get('ALICE_DAY_SHIFT') or 0)
    except ValueError:
        return time.time()


def day_of(t=None):
    """the day a moment belongs to, '2026-12-23': at 3 in the morning it is still the evening before"""
    return time.strftime('%Y-%m-%d', time.localtime((clock() if t is None else t) - NIGHT))


def days_ago(day, today=None):
    d = lambda x: time.mktime(time.strptime(x, '%Y-%m-%d'))
    return round((d(today or day_of()) - d(day)) / DAY)


STOP = set('''a an the and or but if so to of in on at by for with from as is are was were be been am do does did have has had i im me my mine you your yours u ur we us our they them their theirs he she it its his her this that these those
 not no yes yeah ok okay just really very much many some any all what which who whom when where why how can could would should will shall may might must there here then than too also about into out up down over again more most
 get got go going gonna want like know think say said tell told thing things one now today lol hey hi hello user ich du er sie es wir ihr der die das ein eine und oder aber nicht ist sind war mit für auf den dem zu im in mein dein'''.split())
_WEIGHTY = re.compile(r"\b(name|called|birthday|born|allerg\w*|married|wife|husband|mother|father|mom|dad|sister|brother|daughter|son|dog|cat|died|sick|exam|job|live|lives|study|studies|always|never|remember)\b", re.I)
_PASSING = re.compile(r"\b(today|tonight|right now|currently|tired|hungry|bored|this (morning|evening|afternoon))\b", re.I)
SECRET = re.compile(r"pass ?w(or)?d|passwort|passphrase|\bpin\b|api[ _-]?key|secret key|token|credit card|\biban\b|\b\d{12,19}\b|\b(sk|ghp|pk)[-_]\w{10,}", re.I)
# what you say about yourself plainly: kept in your own words when the model forgets to
_PLAIN = re.compile(r"\b(my name(?:'s| is)|call me|i(?:'m| am) called|i live in|i(?:'m| am) from|i work (?:as|at|in)|i(?:'m| am) (?:a |an )?(?:student|studying)|i study|my birthday|i(?:'m| am) allergic|my favou?rite|i (?:really )?(?:love|hate|like|prefer)|(?:please )?remember(?: that| this)?\b|don'?t forget|"
                    r"ich hei(?:ß|ss)e|mein name|ich wohne|ich mag|ich liebe|ich hasse|merk dir|je m'appelle|me llamo)\b", re.I)


def stems(text):
    """its words, small ones and endings dropped; Chinese and Japanese in pairs of characters"""
    out = set()
    for w in re.findall(r"[^\W_]+", re.sub(r"['’]\w{1,2}\b", '', text.lower())):
        if re.search(r'[\u3040-\u30ff\u4e00-\u9fff]', w):
            out.update(w[i:i + 2] for i in range(max(1, len(w) - 1))); continue
        if w in STOP or (len(w) < 3 and not w.isdigit()):
            continue
        for end, new in (('ies', 'y'), ('ing', ''), ('ed', ''), ('es', ''), ('s', ''), ('e', '')):
            if w.endswith(end) and len(w) - len(end) >= 3:
                w = w[:-len(end)] + new; break
        out.add(w)
    return out


def ago(t, now=None):
    s = max(0, (now or clock()) - t)
    return 'just now' if s < 600 else f'{round(s / 60)} minutes ago' if s < 5400 else f'{round(s / 3600)} hours ago' if s < 20 * 3600 else 'yesterday' if s < 1.6 * DAY else f'{round(s / DAY)} days ago' if s < 60 * DAY else f'{round(s / 30 / DAY)} months ago'


def plain_fact(you):
    """a fact in your own words, if you said something plainly about yourself; else None"""
    for part in re.split(r'(?<=[.!?\n])\s+', you.strip()):
        if _PLAIN.search(part) and not part.rstrip().endswith('?') and len(part) <= 200 and stems(part):
            return f'They said: "{part.strip()}"'
    return None


def from_you(fact, you, before=''):
    """does this fact come from what you wrote? before: her words just before, which count if you said yes to them"""
    yes = re.match(r"\s*(yes|yeah|yep|yup|sure|right|exactly|correct|true|ja|genau|oui|sí|si|はい|うん)\b", you, re.I)
    return bool(stems(fact) & (stems(you) | (stems(before) if yes else set())))


class Store:
    def __init__(self, path):
        self.path, self.mine = path, None

    def _db(self):
        if not os.path.exists(self.path):
            os.makedirs(os.path.dirname(self.path), mode=0o700, exist_ok=True)
            os.close(os.open(self.path, os.O_CREAT | os.O_WRONLY, 0o600))
        db = sqlite3.connect(self.path, timeout=5)
        db.execute('PRAGMA secure_delete=ON')
        db.executescript('''CREATE TABLE IF NOT EXISTS facts (id INTEGER PRIMARY KEY AUTOINCREMENT, text TEXT NOT NULL, said TEXT NOT NULL DEFAULT '', at REAL NOT NULL, importance INTEGER NOT NULL DEFAULT 2, chat INTEGER);
            CREATE TABLE IF NOT EXISTS chats (id INTEGER PRIMARY KEY AUTOINCREMENT, at REAL NOT NULL, you TEXT NOT NULL, she TEXT NOT NULL, tag TEXT NOT NULL DEFAULT '');
            CREATE TABLE IF NOT EXISTS diary (id INTEGER PRIMARY KEY AUTOINCREMENT, day TEXT NOT NULL UNIQUE, text TEXT NOT NULL, at REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS jokes (id INTEGER PRIMARY KEY AUTOINCREMENT, text TEXT NOT NULL, used INTEGER NOT NULL DEFAULT 1, at REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS given (id INTEGER PRIMARY KEY AUTOINCREMENT, day TEXT NOT NULL, kind TEXT NOT NULL, name TEXT NOT NULL, about TEXT NOT NULL, at REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT NOT NULL);
            INSERT OR IGNORE INTO meta VALUES ('born', strftime('%s', 'now') || abs(random() % 100000));''')
        return db

    def _do(self, fn):
        with closing(self._db()) as db:
            with db:
                got = fn(db)
        return got

    def _get(self, sql, *a):
        if not os.path.exists(self.path):
            return []
        with closing(self._db()) as db:
            return db.execute(sql, a).fetchall()

    def changed(self):
        """have you changed something, or begun a new conversation, since this was last asked? (Another Store may have done it: the
        chat box, a terminal.)"""
        now = self._get("SELECT k, v FROM meta WHERE k IN ('born', 'edits', 'fresh') ORDER BY k")
        was, self.mine = self.mine, now
        return was != now

    def _edited(self):
        self._do(lambda db: db.execute("INSERT INTO meta VALUES ('edits', '1') ON CONFLICT(k) DO UPDATE SET v = v + 1"))

    # --- keep ---
    def add_chat(self, you, she, at=None, tag=''):
        return self._do(lambda db: db.execute('INSERT INTO chats (at, you, she, tag) VALUES (?, ?, ?, ?)', (at or clock(), you, she, tag)).lastrowid)

    def add_fact(self, text, said='', chat=None, at=None):
        """a new fact, or a newer wording of one that is there already; its id, or None if it is not kept"""
        text = re.sub(r'\s+', ' ', text).strip()[:200]
        s = stems(text)
        if not s or SECRET.search(text):
            return None
        weight = 3 if _WEIGHTY.search(text) else 1 if _PASSING.search(text) else 2
        for i, old in self._get('SELECT id, text FROM facts'):
            o = stems(old)
            if len(s & o) >= 0.75 * len(s | o):
                self._do(lambda db: db.execute('UPDATE facts SET text=?, said=?, at=?, importance=max(importance, ?), chat=? WHERE id=?', (text, said, at or clock(), weight, chat, i))); return i
        return self._do(lambda db: db.execute('INSERT INTO facts (text, said, at, importance, chat) VALUES (?, ?, ?, ?, ?)', (text, said, at or clock(), weight, chat)).lastrowid)

    def meta(self, k, v=None):
        if v is not None:
            self._do(lambda db: db.execute('INSERT INTO meta VALUES (?, ?) ON CONFLICT(k) DO UPDATE SET v=excluded.v', (k, str(v)))); return v
        got = self._get('SELECT v FROM meta WHERE k=?', k)
        return got[0][0] if got else None

    def metas(self, begins):
        return [k for k, in self._get('SELECT k FROM meta WHERE k LIKE ? ORDER BY k', begins + '%')]

    def drop_meta(self, *keys):
        self._do(lambda db: db.executemany('DELETE FROM meta WHERE k=?', [(k,) for k in keys]))

    # --- her days (diary.py, parts/days.py) ---
    def diary(self, n=1000):
        """[(id, day, text)], the newest first"""
        return self._get("SELECT id, day, text FROM diary WHERE text != '' ORDER BY day DESC LIMIT ?", n)

    def write_diary(self, day, text):
        text = re.sub(r'[ \t]+', ' ', text).strip()[:DIARY_MOST]
        text = ' '.join(x for x in re.split(r'(?<=[.!?])\s+', text) if not SECRET.search(x))
        self._do(lambda db: db.execute('INSERT INTO diary (day, text, at) VALUES (?, ?, ?) ON CONFLICT(day) DO UPDATE SET text=excluded.text, at=excluded.at', (day, text, clock())))

    def edit_diary(self, i, text):
        self._do(lambda db: db.execute('UPDATE diary SET text=? WHERE id=?', (text.strip()[:DIARY_MOST], i)))
        self._shrink()

    def delete_diary(self, i):
        self._do(lambda db: db.execute('DELETE FROM diary WHERE id=?', (i,)))
        self._shrink()

    def jokes(self, n=JOKES_MOST):
        """[(id, text, used)], those that live most first"""
        return self._get('SELECT id, text, used FROM jokes ORDER BY used * 5 + id DESC LIMIT ?', n)

    def add_joke(self, text):
        text, s = re.sub(r'\s+', ' ', text).strip()[:140], stems(text)
        if len(s) < 2 or SECRET.search(text):
            return False
        for i, old, _n in self.jokes(200):
            o = stems(old)
            if len(s & o) >= 0.5 * min(len(s), len(o)):
                self._do(lambda db: db.execute('UPDATE jokes SET used=used+1, at=? WHERE id=?', (clock(), i))); return False
        self._do(lambda db: db.execute('INSERT INTO jokes (text, at) VALUES (?, ?)', (text, clock())))
        return True

    def joked(self, said):
        """one of them came up again?"""
        s = stems(said)
        for i, text, _n in self.jokes():
            t = stems(text)
            if len(s & t) >= 2 or len(t) <= 2 and any(len(w) > 5 for w in s & t):       # (a short one: by its one odd word)
                self._do(lambda db: db.execute('UPDATE jokes SET used=used+1, at=? WHERE id=?', (clock(), i)))

    def delete_joke(self, i):
        self._do(lambda db: db.execute('DELETE FROM jokes WHERE id=?', (i,)))
        self._shrink()

    def given(self):
        """the surprises so far: [(day, kind, name, about)], the newest first"""
        return self._get('SELECT day, kind, name, about FROM given ORDER BY id DESC')

    def give(self, kind, name, about, day=None):
        self._do(lambda db: db.execute('INSERT INTO given (day, kind, name, about, at) VALUES (?, ?, ?, ?, ?)', (day or day_of(), kind, name, about[:200], clock())))

    def past(self, long=420):
        """yesterday and the day before, your jokes, today's surprise: as text for the model, '' if there is nothing"""
        when = lambda n: {0: 'today', 1: 'yesterday'}.get(n, f'{n} days ago')
        cut = lambda t: t if len(t) <= long else t[:long].rsplit(' ', 1)[0] + ' ...'
        out = [f'You wrote about {when(days_ago(d))}: "{cut(t)}"' for _i, d, t in self.diary(2) if days_ago(d) < 15]
        out = ['From your diary ("you" in it is them): ' + ' '.join(out)] if out else []
        if not any(days_ago(d) == 1 for _i, d, _t in self.diary(2)):       # (not written yet, or it failed: what they said then)
            said = [y for _i, at, y, _s in self.chats(40) if y and days_ago(day_of(at)) == 1][-5:]
            out += ['Yesterday they told you: ' + ' / '.join(f'"{bare(y)[:100]}"' for y in said) + '.'] if said else []
        if j := self.jokes(5):
            out.append('Running jokes between you two: ' + '; '.join(t.rstrip('.') for _i, t, _n in j) + '.')
        g = [(k, a, days_ago(d)) for d, k, _n, a in self.given()[:2] if days_ago(d) in (0, 1)]
        out += [f'{when(n).capitalize()} you gave them a surprise, a {k}: {a.rstrip(".")}.' for k, a, n in g]
        return ' '.join(out)

    # --- find ---
    def recent(self, n, within=3 * DAY):
        """the last exchanges of the conversation that is going on: [(id, at, you, she, tag)], oldest first"""
        since = max(clock() - within, float(self.meta('fresh') or 0))
        return self._get('SELECT id, at, you, she, tag FROM chats WHERE at > ? ORDER BY id DESC LIMIT ?', since, n)[::-1]

    def find(self, text, skip=(), now=None):
        """(facts, chats) that fit this text: [(id, text, at)], [(id, you, at)]. skip: ids of chats that go along anyway."""
        now, want = now or clock(), stems(text)
        facts = [(i, t, at, w, stems(t + ' ' + said)) for i, t, said, at, w in self._get('SELECT id, text, said, at, importance FROM facts')]
        chats = [(i, y, at, 1, stems(y)) for i, at, y in self._get("SELECT id, at, you FROM chats WHERE you != '' ORDER BY id DESC LIMIT 3000") if i not in skip]
        count = {}
        for row in (*facts, *chats):
            for s in row[4]:
                count[s] = count.get(s, 0) + 1
        total = len(facts) + len(chats) + 1

        def score(row, half):
            hit = sum(math.log(1 + total / count[s]) for s in want & row[4]) / (1 + 0.15 * len(row[4]))
            return hit, 2 * hit + 0.5 ** ((now - row[2]) / DAY / half) + 0.6 * row[3]
        best = sorted(((*score(r, 60), r) for r in facts), key=lambda x: -x[1])
        old = sorted(((*score(r, 14), r) for r in chats), key=lambda x: -x[1])
        return [r[:3] for _h, _s, r in best[:FACTS]], [r[:3] for h, _s, r in old if h > 0.5 and len(r[1]) > 12][:CHATS]

    def words(self, text, skip=()):
        """what she remembers about this, as text for the model ('' if nothing)"""
        facts, chats = self.find(text, skip)
        out = 'You remember about them: ' + ' '.join(f"{t.rstrip('.')} ({ago(at)})." for _i, t, at in facts) if facts else ''
        if chats:
            out += (' ' if out else 'You remember: ') + ' '.join(f'{ago(at).capitalize()} they wrote: "{y[:140]}".' for _i, y, at in chats)
        return out + ' You remember nothing else about them.' if out else 'You remember nothing about them yet.'

    # --- yours: look, change, delete ---
    def facts(self):
        return self._get('SELECT id, text, said, at, importance FROM facts ORDER BY id')

    def chats(self, n=1000000):
        return self._get('SELECT id, at, you, she FROM chats ORDER BY id DESC LIMIT ?', n)[::-1]

    def edit(self, i, text):
        """your wording replaces hers; the old one is gone, with the messages it came from"""
        text = re.sub(r'\s+', ' ', text).strip()[:200]
        if not text or not self._get('SELECT 1 FROM facts WHERE id=?', i):
            return False
        self._forget_source(i, only_its_own=True)
        self._do(lambda db: db.execute("UPDATE facts SET text=?, said='', chat=NULL, importance=3, at=? WHERE id=?", (text, clock(), i)))
        self._shrink()
        return True

    def _forget_source(self, i, only_its_own=False):
        """the messages a fact came from, and others that say the same, or it would come back from them"""
        text, said, chat = self._get('SELECT text, said, chat FROM facts WHERE id=?', i)[0]
        s = stems(text)
        gone = [c for c, _at, y, she in self.chats() if c == chat or (y and y == said) or (s and not only_its_own and s <= stems(y + ' ' + she))]
        self._do(lambda db: db.executemany('DELETE FROM chats WHERE id=?', [(c,) for c in gone]))
        if s and not only_its_own:                 # (nor from her diary, a joke, or a surprise that was about it)
            for i, _d, t in self.diary():
                keep = [x for x in re.split(r'(?<=[.!?])\s+', t) if not s <= stems(x)]
                if len(' '.join(keep)) < len(t):
                    self._do(lambda db: db.execute('UPDATE diary SET text=? WHERE id=?', (' '.join(keep), i)))
            for i, t, _n in self.jokes(1000):
                if s <= stems(t):
                    self._do(lambda db: db.execute('DELETE FROM jokes WHERE id=?', (i,)))
            self._do(lambda db: db.executemany("UPDATE given SET about='(something they had you forget)' WHERE id=?", [(i,) for i, a in db.execute('SELECT id, about FROM given').fetchall() if s <= stems(a)]))
            self._do(lambda db: db.execute("DELETE FROM meta WHERE k='days_ready'"))
        return len(gone)

    def delete(self, i):
        """a fact: how many messages went with it, or None if there is no such fact"""
        if not self._get('SELECT 1 FROM facts WHERE id=?', i):
            return None
        n = self._forget_source(i)
        self._do(lambda db: db.execute('DELETE FROM facts WHERE id=?', (i,)))
        self._shrink()
        return n

    def delete_chat(self, i):
        n = self._do(lambda db: db.execute('DELETE FROM chats WHERE id=?', (i,)).rowcount)
        self._do(lambda db: db.execute("UPDATE facts SET said='' WHERE chat=?", (i,)))
        self._shrink()
        return bool(n)

    def clear(self):
        """everything, her mood too"""
        for t in (self.path, self.path + '-journal'):
            if os.path.exists(t):
                size = os.path.getsize(t)
                with open(t, 'r+b') as f:
                    f.write(b'\0' * size); f.flush(); os.fsync(f.fileno())
                os.remove(t)

    def _shrink(self):
        self._edited()
        with closing(self._db()) as db:
            db.execute('VACUUM')


def terminal(a, store, name):
    """tools/mindalice memory ..."""
    what, rest = (a or ['list'])[0], a[1:]
    day = lambda t: time.strftime('%Y-%m-%d %H:%M', time.localtime(t))
    if what == 'list':
        f, c = store.facts(), store.chats()
        print(f'{name}: {len(f)} facts, {len(c)} exchanges   ({store.path})')
        for i, text, _said, at, w in f:
            print(f"  {i:4}  {text}   ({day(at)}{', important' if w > 2 else ''})")
        if c:
            print('Exchanges' + (':' if 'all' in rest else ', the last 10 (memory list all: every one):'))
        for i, at, you, she in c if 'all' in rest else c[-10:]:
            print(f"  c{i:<4} {day(at)}  {'you: ' + you if you else '(she began)'}  | she: {she}")
        return 0
    if what == 'edit' and len(rest) >= 2 and rest[0].isdigit():
        ok = store.edit(int(rest[0]), ' '.join(rest[1:]))
        print('Changed.' if ok else 'There is no such fact.'); return 0 if ok else 1
    if what == 'delete' and rest and all(re.fullmatch(r'c?\d+', x) for x in rest):
        for x in rest:
            if x[0] == 'c':
                print(f'{x}: ' + ('deleted.' if store.delete_chat(int(x[1:])) else 'there is no such exchange.'))
            else:
                n = store.delete(int(x))
                print(f'{x}: ' + ('there is no such fact.' if n is None else f'deleted, with {n} exchange(s) it came from.'))
    elif what == 'clear' and rest == ['yes']:
        store.clear(); print(f'Everything {name} remembered is deleted.')
    elif what == 'clear':
        print(f'This deletes everything {name} remembers. If you are sure: tools/mindalice memory clear yes'); return 1
    else:
        print('memory list [all] | edit NUMBER new text | delete NUMBER... (c12: an exchange) | clear'); return 1
    if os.path.exists(os.environ.get('ALICE_MIND_RECORD', '')):
        print("The test version's own list may still hold these messages: tools/mindalice forget deletes it.")
    return 0
