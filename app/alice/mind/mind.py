"""The host's side of her mind: it opens the chat box, keeps the thread that talks to the model, and passes orders to her
body. Everything slow happens in the thread; the main loop only gets short calls (GLib.idle_add).

Never logged: what you write, what she answers, the key, an error's text from outside."""
import os, queue, re, threading, time

from gi.repository import GLib

from .. import settings as cfg
from . import providers, tools
from .budget import Budget
from .talk import Talk

DEFAULT_PERSONALITY = os.path.join(cfg.ROOT, 'app', 'defaults', 'personality.md')
BODY_S = 3                                      # she answers an order at once; a page that doesn't is gone
NAMES = {'claude-sonnet-5-5': 'Claude Sonnet 5.5', 'claude-sonnet-5-6': 'Claude Sonnet 5.6', 'claude-haiku-5-5': 'Claude Haiku 5.5'}


def personality_path():
    own = os.path.join(cfg.CONFIG_DIR, 'personality.md')
    return own if os.path.exists(own) else DEFAULT_PERSONALITY


def personality():
    """her character for the model, without the <!-- notes --> that are only for you"""
    with open(personality_path(), encoding='utf-8') as f:
        return re.sub(r'<!--.*?-->\n?', '', f.read(), flags=re.S).strip()


class Mind:
    def __init__(self, host):
        self.host, self.open, self.rect, self.spec = host, False, None, None
        self.inbox, self.thread, self.talk, self.key = queue.Queue(), None, None, None
        self.orders, self.n, self.busy, self.last_situation = {}, 0, False, ''
        self.budget = Budget(os.path.join(cfg.STATE_DIR, 'mind-requests.json'))

    # --- main loop ---
    def option(self, k):
        return str(self.host.settings.get('mind', {}).get(k, ''))

    def view(self):
        """what the chat box shows about her mind"""
        p, m = self.option('provider'), self.option('model')
        return {'provider': p, 'model': NAMES.get(m, 'unknown model'), 'busy': self.busy, **self.budget.view(p)}

    def show(self, on=True, text=None):
        """'chat' (menu, D-Bus). text: as if typed, with the pretend mind only (tests), so no program can spend your money."""
        if text is not None and self.option('provider') != 'fake':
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
            self.host.update_region()
        elif what == 'did':
            o = self.orders.pop(m.get('id'), None)
            if o:
                o['error'] = m.get('error'); o['done'].set()
        elif what == 'say' and isinstance(m.get('text'), str) and m['text'].strip():
            self.hear(m['text'])
        elif what == 'new':                      # start over: she forgets this conversation
            self.key = None
            self.inbox.put(None)

    def hear(self, text):
        p, model = self.option('provider'), self.option('model')
        if p not in ('fake', 'claude'):
            self.tell('note', 'Her mind is off. Switch it on in Settings > Behaviour > Her mind.'); return
        if model not in providers.MODELS:
            self.tell('note', 'The model in the settings is not one she knows.'); return
        if not self.spec:
            self.tell('note', 'She is still waking up. Try again in a moment.'); return
        self.inbox.put({'text': text, 'provider': p, 'model': model, 'spec': self.spec, 'situation': self.situation()})
        self.busy = True
        self.refresh()
        if not self.thread:
            self.thread = threading.Thread(target=self.work, name='mind', daemon=True); self.thread.start()

    def situation(self):
        """What may be told about the moment (docs/decisions.md): the time, the app you are in (never a private one, never a
        title), how long you were away."""
        now = self.host.senses.now()
        out = [f"It is {time.strftime('%H:%M')} ({now['time']['part']})."] if now.get('time') else []
        app = (now.get('app') or {}).get('name')
        if app and app != 'a private app':
            out.append(f"The user is in the app {re.sub(r'[^\w .+-]', '', app)[:40]}.")
        away = now.get('away') or {}
        if away.get('on') is False and away.get('since') and time.time() - away['since'] < 600:
            out.append('The user has just come back to the computer.')
        return ' '.join(out)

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
            o['error'] = 'your body is not there right now'; o['done'].set()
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
                o['error'] = 'the user has hidden or paused you'; o['done'].set(); return
            self.orders[me] = o
            self.host.send('chat', order={'id': me, 'what': what, 'options': options})
        self.later(order)
        if not o['done'].wait(BODY_S):
            self.later(lambda: self.orders.pop(me, None))
            return 'your body did not answer'
        return o['error']

    def work(self):
        while (m := self.inbox.get()) != 'stop':
            if m is None:
                self.talk, self.key = None, None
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
            self.busy = not self.inbox.empty()
            self.later(self.refresh)

    def answer(self, m):
        who = personality()
        key = (m['provider'], m['model'], who, repr(m['spec']))
        if not self.talk or key != self.key:     # another model or character: the words go along, her thinking can't
            old = self.talk
            provider = providers.Fake(time.sleep) if m['provider'] == 'fake' else providers.Claude(os.path.join(cfg.CONFIG_DIR, 'secrets.env'))
            self.talk = Talk(provider, m['model'], self.budget, m['spec'], who, self.act, self.window,
                             tell=lambda w, t: self.later(self.tell, w, t), log=lambda **kw: self.later(lambda: self.host.log('mind', **kw)))
            if old and old.provider.name == provider.name:
                self.talk.turns = old.turns; self.talk.flat()
            self.key, self.last_situation = key, ''
        said = m['situation'] if m['situation'] != self.last_situation else ''
        self.last_situation = m['situation']
        self.talk.say(m['text'], said, newer=lambda: not self.inbox.empty())
