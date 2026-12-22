"""The host's side of her mind: it opens the chat box, keeps the thread that talks to the model, and passes orders to her
body. Everything slow happens in the thread; the main loop only gets short calls (GLib.idle_add).

Never logged: what you write, what she answers, the keys, an error's text from outside. The test version of round 4.1 also
writes a list of its own (ALICE_MIND_RECORD, a file outside the repo; tools/mindalice sets it): what you typed, what she
did, how long it took."""
import json, os, queue, re, threading, time

from gi.repository import GLib

from .. import settings as cfg
from . import apps, character, feel, providers, tools
from .budget import Budget
from .life import Life
from .store import Store
from .talk import NO_BODY, Talk

BODY_S = 3                                      # she answers an order at once; a page that doesn't is gone


def situation_text(clock, part, app, back, kind=None):
    """what may be told about you and the moment (docs/decisions.md)"""
    return ' '.join(x for x in (clock and f'It is {clock} ({part}).', app and f"They are in {app}{f' ({kind})' if kind else ''}.", back and 'They have just come back to the computer.') if x)


class Mind:
    def __init__(self, host):
        self.host, self.open, self.rect, self.spec = host, False, None, None
        self.inbox, self.thread, self.talk, self.key = queue.Queue(), None, None, None      # (talk and key belong to the thread)
        self.orders, self.n, self.busy = {}, 0, False
        self.round = 0                           # 'New' starts another one: what still comes from the one before is dropped
        self.budget = Budget(os.path.join(cfg.STATE_DIR, 'mind-requests.json'))
        self.talked = -1e9                       # when you last wrote, or she answered
        self.stores = {}                         # her memory, of the personality she has now
        self.life = Life(self)                   # her own plans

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
        elif what == 'new':                      # a new conversation; what she remembers stays
            self.round += 1
            self.store().meta('fresh', time.time())
            self.inbox.put(None)
        elif what == 'memory':                   # the list in the chat box: look, change, delete
            self.memory(m)

    def memory(self, m):
        st, i = self.store(), m.get('id')
        if m.get('do') == 'edit' and isinstance(i, int) and isinstance(m.get('text'), str):
            st.edit(i, m['text'])
        elif m.get('do') == 'delete' and isinstance(i, int):
            st.delete(i)
        elif m.get('do') == 'clear':
            st.clear()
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
        self.inbox.put({'text': text, 'provider': p, 'spec': self.spec, 'situation': self.situation(), 'body': body, 'round': self.round, 'at': time.monotonic(),
                        'who': self.who(), 'private': self.in_private()})
        self.busy, self.talked = True, time.monotonic()
        self.refresh()
        if not self.thread:
            self.thread = threading.Thread(target=self.work, name='mind', daemon=True); self.thread.start()

    def in_private(self):
        return (self.host.senses.now().get('app') or {}).get('name') == 'a private app'

    def situation(self):
        """What may be told about the moment (docs/decisions.md): the time, the app you are in (never a private one, never a
        title), whether you have just come back."""
        now = self.host.senses.now()
        app, away = (now.get('app') or {}).get('name'), now.get('away') or {}
        app = None if app == 'a private app' else re.sub(r'[^\w .+-]', '', app or '')[:40]
        cls = (self.host.senses.app or {}).get('cls') if app else None
        back = away.get('on') is False and away.get('since') and time.time() - away['since'] < 600
        return situation_text(now.get('time') and time.strftime('%H:%M'), (now.get('time') or {}).get('part'), app, back, apps.kind(cls) or apps.kind(app))

    def window(self, name):
        """the class of an open window she may name, or None"""
        n = name.strip().lower()
        for w in (getattr(self.host, 'last_world', None) or {}).get('windows', []) if n else ():
            cls = w.get('cls') or ''
            if n in (cls.lower(), self.host.senses.name(cls).lower()) and not self.host.senses.private(cls) and not self.host.senses.hides(w.get('id')):
                return cls
        return None

    def tell(self, who, text):
        self.host.send('chat', said={'who': who, 'text': text}, view=self.view())

    def refresh(self):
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
        self.now, self.first = m, None
        self.talk.say(m['text'], m['situation'], m['body'], newer=lambda: not self.inbox.empty(), private=m['private'])
        self.write_down(m)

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
        row = {'time': time.strftime('%Y-%m-%d %H:%M:%S'), 'you': m['text'], **self.talk.report, 'first_word_s': since(self.first), 'total_s': since(time.monotonic())}
        try:
            with open(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600), 'a', encoding='utf-8') as f:
                f.write(json.dumps(row, ensure_ascii=False) + '\n')
        except OSError as e:
            self.later(lambda n=type(e).__name__: self.host.log('error', where='mind', msg=n, at='the list of the test version'))
