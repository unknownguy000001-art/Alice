"""The host's side of her mind: it opens the chat box, keeps the thread that talks to the model, and passes orders to her
body. Everything slow happens in the thread; the main loop only gets short calls (GLib.idle_add).

Never logged: what you write, what she answers, the keys, an error's text from outside. The test version of round 4.1 also
writes a list of its own (ALICE_MIND_RECORD, a file outside the repo; tools/mindalice sets it): what you typed, what she
did, how long it took."""
import json, os, queue, re, threading, time

from gi.repository import GLib

from .. import settings as cfg
from ..senses import PRIVATE_APP
from . import apps, character, feel, pad, providers, tools
from .budget import Budget
from .first import First
from .life import Life
from .store import Store
from .talk import NO_BODY, Talk

BODY_S = 3                                      # she answers an order at once; a page that doesn't is gone


def situation_text(clock, part, app, back, kind=None, title='', song=''):
    """what may be told about you and the moment (docs/decisions.md)"""
    return ' '.join(x for x in (clock and f'It is {clock} ({part}).', app and f"They are in {app}{f' ({kind})' if kind else ''}{f', its window says "{title}"' if title else ''}.", song and f'Playing: "{song}".', back and 'They have just come back to the computer.') if x)


class Mind:
    def __init__(self, host):
        self.host, self.open, self.rect, self.spec = host, False, None, None
        self.inbox, self.thread, self.talk, self.key = queue.Queue(), None, None, None      # (talk and key belong to the thread)
        self.orders, self.n, self.busy = {}, 0, False
        self.round = 0                           # 'New' starts another one: what still comes from the one before is dropped
        self.budget = Budget(os.path.join(cfg.STATE_DIR, 'mind-requests.json'))
        self.talked = -1e9                       # when you last wrote, or she answered
        self.told = [None, None]                 # the title and the song her last plan heard of
        self.stores = {}                         # her memory, of the personality she has now
        self.mood, self.mood_of, self.shown_mood, self.pokes = pad.Mood(), None, None, []        # how she feels (pad.py)
        self.life = Life(self)                   # her own plans
        self.first_words = First(self)           # when she speaks first
        GLib.timeout_add_seconds(60, self.fades)

    # --- main loop ---
    def option(self, k):
        return str(self.host.settings.get('mind', {}).get(k, ''))

    def who(self):
        """the personality she has now (character.py)"""
        return character.current(self.host.settings)

    def store(self, who=None):
        """her memory: a file for each personality"""
        who = who or self.who()
        if self.stores.get('key') != who.key:
            self.stores = {'key': who.key, 'store': Store(os.path.join(cfg.DATA_DIR, f'memory-{who.key}.db'))}
        return self.stores['store']

    def view(self):
        """what the chat box shows about her mind"""
        p = self.option('provider')
        return {'provider': p, 'busy': self.busy, **self.budget.view(p, providers.FREE.get(p))}

    def show(self, on=True, text=None):
        """'chat' (menu, D-Bus). text: as if typed, with a pretend mind or server only (tests), so no program can talk in your name."""
        if text is not None and self.option('provider') != 'fake' and not providers.test_port():
            text = None
        self.host.send('chat', show=on, view=self.view(), typed=text)

    def heard(self, m):
        """a message from the page (chat.js)"""
        what = m.get('what')
        if what == 'spec':
            self.spec = tools.usable(m)
            self.feels()
        elif what == 'rect':                    # open, moved, or (no rect) closed
            r = m.get('rect')
            was, self.open, self.rect = self.open, bool(r), r
            if was != self.open:
                self.host.log('evt', kind='chat', open=self.open)
                self.host.keyboard()
                if self.open:
                    self.warm()
            self.host.update_region()
        elif what == 'did':
            o = self.orders.pop(m.get('id'), None)
            if o:
                o['error'] = m.get('error'); o['done'].set()
        elif what == 'say' and isinstance(m.get('text'), str) and m['text'].strip():
            self.hear(m['text'], feel.usable(m.get('body'), self.spec['actions']) if self.spec else None)
        elif what == 'typing':                   # (the connection is open when you press Enter)
            self.warm()
        elif what == 'life':                     # her page wants a plan (life.js)
            self.life.want(m)
        elif what == 'first' and self.spec:      # she may speak first: her page says how she is
            self.first_words.ready(m.get('kind'), feel.usable(m.get('body'), self.spec['actions']))
        elif what == 'new':                      # a new conversation; what she remembers stays
            self.round += 1
            self.store().meta('fresh', time.time())
            self.inbox.put(None)
        elif what == 'memory':                   # the list in the chat box: look, change, delete
            self.memory(m)

    # --- her mood ---
    def felt(self, what, much=1.0):
        """something happened to her (pad.EVENTS)"""
        self.feels(send=False)
        if self.option('provider') in providers.NAMES:
            self.mood.feel(what, much); self.feels(keep=True)

    def feels(self, send=True, keep=False):
        """her mood now: to her page (a face, the moves she likes), and into her memory's file, from a thread of its own"""
        who = self.who()
        if self.mood_of != who.key:              # (the start, or another personality: hers goes on where it was)
            self.mood_of = who.key
            self.mood.load(self.store(who).meta('mood'))
        if send and self.option('provider') in providers.NAMES:
            v = self.mood.view()
            if v['mood'] != self.shown_mood:
                self.host.log('mind', event='mood', now=v['mood'])
            self.shown_mood = v['mood']
            self.host.send('feel', **v)
        if keep:
            st, text = Store(self.store(who).path), self.mood.dump()

            def write():
                try:
                    st.meta('mood', text)
                except Exception as e:  # noqa: BLE001 (a full disk, a locked file: the mood is lost at the next start, nothing else)
                    self.later(lambda n=type(e).__name__: self.host.log('error', where='mind', msg=n, at='her mood'))
            threading.Thread(target=write, name='mind-mood', daemon=True).start()

    def fades(self):
        if self.spec and self.mood.kind() != self.shown_mood:
            self.feels()
        return True

    def touched(self, m):
        """what the page reports (host.py): your hand and your cursor on her"""
        k, now = m.get('kind'), time.monotonic()
        if k == 'poke' and not m.get('head') and not m.get('asleep'):
            self.pokes = [t for t in self.pokes if now - t < 20] + [now]
            self.felt('poked_again' if len(self.pokes) >= 3 else 'poke')
        elif k == 'headpat' or k == 'poke' and m.get('head'):
            self.felt('pat')
        elif k == 'hover' and m.get('how') in ('shy', 'pleased', 'enough'):
            self.felt('hover_' + m['how'])
        elif k == 'dragend':
            self.felt('thrown' if abs(m.get('vx') or 0) + abs(m.get('vy') or 0) > 900 else 'dragged')

    def happened(self, e):
        """what she noticed (senses.py)"""
        what, v = e.get('what'), e.get('value')
        self.first_words.happened(e)
        if what == 'away' and v is False and e.get('gone_s', 0) >= 180:
            if e['gone_s'] > 4 * 3600:
                self.felt('gone_long')
            self.felt('back')
        elif what == 'media' and v == 'playing':
            self.felt('music')
        elif what == 'time' and v in ('night', 'morning'):
            self.felt(v)

    def memory(self, m):
        st, i = self.store(), m.get('id')
        if m.get('do') == 'edit' and isinstance(i, int) and isinstance(m.get('text'), str):
            st.edit(i, m['text'])
        elif m.get('do') == 'delete' and isinstance(i, int):
            st.delete(i)
        elif m.get('do') == 'clear':
            st.clear(); self.mood_of = None; self.feels()
        self.host.send('chat', memory={'name': self.who().name, 'facts': [{'id': f[0], 'text': f[1]} for f in st.facts()], 'chats': len(st.chats())})

    def warm(self):
        if self.option('provider') == 'cloudflare' and not providers.test_port():
            threading.Thread(target=providers.Cloudflare.LINE.warm, name='mind-warm', daemon=True).start()

    def hear(self, text, body=None):
        p = self.option('provider')
        if p not in providers.NAMES:
            self.tell('note', 'Her mind is off. Switch it on in Settings > Behaviour > Her mind.'); return
        if not self.spec:
            self.tell('note', 'She is still waking up. Try again in a moment.'); return
        self.feels(send=False)
        self.mood.heard(text); self.feels(keep=True)
        self.first_words.answered()
        self.put(text, body)

    def begin(self, kind, first, body):
        """she speaks first (first.py)"""
        self.host.log('mind', event='speaks first', why=kind)
        self.put('', body, first=first)

    def put(self, text, body, first=''):
        p = self.option('provider')
        self.inbox.put({'text': text, 'first': first, 'provider': p, 'spec': self.spec, 'situation': self.situation(), 'body': body, 'round': self.round, 'at': time.monotonic(),
                        'likes': self.mood.view()['likes'], 'who': self.who(), 'private': self.in_private()})
        self.busy, self.talked = True, time.monotonic()
        self.refresh()
        if not self.thread:
            self.thread = threading.Thread(target=self.work, name='mind', daemon=True); self.thread.start()

    def in_private(self):
        return (self.host.senses.now().get('app') or {}).get('name') == PRIVATE_APP

    def situation(self, plan=False):
        """What may be told about the moment (docs/decisions.md): the time, the app you are in with its window's title, the song that
        plays, whether you have just come back. Never of a private app or title (senses.py), nor of mail and messages (apps.py).
        plan: for a plan of hers a title or a song only the first time."""
        now = self.host.senses.now()
        a, away, media = now.get('app') or {}, now.get('away') or {}, now.get('media') or {}
        show = lambda x: x.show() if x else ''
        app, title, song, known = a.get('name'), show(a.get('title')), '', self.host.senses.app or {}
        cls = known.get('cls') if app else None
        if app == PRIVATE_APP or apps.yours(cls, known.get('title')) or apps.yours(app):
            app = cls = None; title = ''
        app, title = re.sub(r'[^\w .+-]', '', app or '')[:40], apps.plain(title)
        if title.lower() in (app.lower(), (cls or '').lower()):
            title = ''
        if media.get('status') == 'playing' and media.get('app') != PRIVATE_APP and not apps.yours(media.get('app'), show(media.get('title'))):
            song = apps.plain(show(media.get('title')))
        if song and (song in title or title and title in song):          # (a video in the window you look at)
            title = ''
        if plan:
            new = [title, song]
            title, song = [x if x != y else '' for x, y in zip(new, self.told)]
            self.told = new
        back = away.get('on') is False and away.get('since') and time.time() - away['since'] < 600
        return self.mood.words() + ' ' + situation_text(now.get('time') and time.strftime('%H:%M'), (now.get('time') or {}).get('part'), app, back, apps.kind(cls) or apps.kind(app), title, song)

    def window(self, name):
        """the class of an open window she may name, or None"""
        n = name.strip().lower()
        for w in (getattr(self.host, 'last_world', None) or {}).get('windows', []) if n else ():
            cls = w.get('cls') or ''
            if n in (cls.lower(), self.host.senses.name(cls).lower()) and not self.host.senses.private(cls) and not self.host.senses.hides(w.get('id')):
                return cls
        return None

    def tell(self, who, text):
        """text: a line of hers, {en, ja, how}, or a note of the app's own"""
        said = {'text': text['en'], 'ja': text['ja'], 'how': text['how']} if isinstance(text, dict) else {'text': text}
        self.host.send('chat', said={'who': who, **said}, view=self.view())

    def refresh(self):
        if self.spec and self.mood_of != self.who().key:       # another personality: her own mood
            self.feels()
        self.host.send('chat', view=self.view())

    def page_gone(self):
        """her page crashed or is hidden: no box, no order of hers can be answered"""
        self.open, self.rect = False, None
        for o in list(self.orders.values()):
            o['error'] = NO_BODY[2]; o['done'].set()
        self.orders.clear()

    def stop(self):
        self.page_gone()
        self.inbox.put('stop')                   # (a daemon thread: a request under way does not hold up the end)

    # --- the thread ---
    def later(self, fn, *args):
        GLib.idle_add(lambda: (fn(*args), False)[1])

    def act(self, what, options):
        self.n += 1
        o = {'done': threading.Event(), 'error': None}
        me = self.n

        def order():
            if not self.host.page_ready or not self.host.shown or self.host.paused:
                o['error'] = NO_BODY[0]; o['done'].set(); return
            self.orders[me] = o
            self.host.send('chat', order={'id': me, 'what': what, 'options': options})
        self.later(order)
        if not o['done'].wait(BODY_S):
            self.later(lambda: self.orders.pop(me, None))
            return NO_BODY[1]
        return o['error']

    def work(self):
        while (m := self.inbox.get()) != 'stop':
            if m is None:
                self.talk = None
                continue
            try:
                self.answer(m)
            except Exception as e:  # noqa: BLE001 (its text may hold what you wrote: only where it happened)
                tb = e.__traceback__
                while tb.tb_next:
                    tb = tb.tb_next
                self.talk = None
                at = f'{os.path.basename(tb.tb_frame.f_code.co_filename)}:{tb.tb_lineno}'
                self.later(lambda n=type(e).__name__, at=at: self.host.log('error', where='mind', msg=n, at=at))
                self.later(self.tell, 'note', 'Something went wrong in her mind (see ./alice log).')
            self.busy, self.talked = not self.inbox.empty(), time.monotonic()
            self.later(self.refresh)
            self.later(self.life.talked)

    def answer(self, m):
        who = m['who']
        text = character.text(who)
        key = (m['provider'], who, text, repr(m['spec']))
        if not self.talk or key != self.key:     # another mind or character: with her own memory of what you two said
            self.talk = Talk(providers.make(m['provider'], cfg.CONFIG_DIR, time.sleep), self.budget, m['spec'], text, self.act, self.window,
                             tell=self.said, log=lambda **kw: self.later(lambda: self.host.log('mind', **kw)), name=who.name, store=Store(self.store(who).path))
            self.key = key
        self.now, self.first, self.talk.likes = m, None, m['likes']
        self.talk.say(m['text'], m['situation'], m['body'], newer=lambda: not self.inbox.empty(), private=m['private'], first=m['first'])
        self.write_down(m)
        face = next((o.get('name') for o in self.talk.report['orders'] if o.get('what') == 'set_mood' and 'refused' not in o), None)
        if face:
            self.later(self.felt, face)

    def said(self, who, text):
        if self.first is None and who == 'she':
            self.first = time.monotonic()
        self.later(lambda m=self.now: m['round'] == self.round and self.tell(who, text))

    def write_down(self, m):
        """the test version's list: one line per message of yours"""
        path = os.environ.get('ALICE_MIND_RECORD')
        if not path:
            return
        since = lambda t: None if t is None else round(t - m['at'], 2)
        row = {'time': time.strftime('%Y-%m-%d %H:%M:%S'), 'you': m['text'] or '(she spoke first)', **self.talk.report, 'first_word_s': since(self.first), 'total_s': since(time.monotonic())}
        try:
            with open(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600), 'a', encoding='utf-8') as f:
                f.write(json.dumps(row, ensure_ascii=False) + '\n')
        except OSError as e:
            self.later(lambda n=type(e).__name__: self.host.log('error', where='mind', msg=n, at='the list of the test version'))
