"""One conversation with her mind: what is sent, what comes back, and how it becomes words and a move. It runs in the mind's own
thread and knows nothing about GTK; tools/mindtest.py runs it alone.

She answers in plain words, with a tag for her body in front: "[climb firefox, happy] Up I go." (tools.py reads it.) One message of
yours is one request. Each stays under MOST tokens (by providers.tokens(), which counts rather too many): her rules, her character and
your message always go along; old exchanges are left out first, the oldest before the others.

What the code makes sure of, whatever the model answers (feel.py has the words for it):
- she knows which moves her body can't do right now, and her words are said after her body has taken the order;
- you left the choice to her: if the model picks no move, her body does, one that is possible and fits how she feels;
- words that announce a move ("Watch me!") without one: her body makes one;
- you asked for something she can't do: words that announce it are not said;
- only what she says out loud is said: no tags, no *looks away*, no (sigh)."""
import queue, random, re, threading, time

from . import feel, providers, store as memory, tools
from .budget import Spent, used_up
from .providers import Problem

MOST = 2450                      # tokens of one request, everything included
YOU_LEAST = 120                  # tokens that must be free for your message
TURNS_KEPT = 12                  # exchanges, if they fit
NO_BODY = ('the user has hidden or paused you', 'your body did not answer', 'your body is not there right now')     # (mind.py)
FIRST = '(They said nothing. You speak first.)'
LATER = "Mm, my body won't do that right now. Later, okay?"

RULES = """You are the character below. You live on the user's Linux desktop as a small 3D figure, and the two of you are talking.

- Begin with one tag for your body: [move, face]. Your body really does it. Then say your words, and nothing else. The form: [stroll, happy] and your words. When you only talk: [none, relaxed].
- One to three short sentences, the way people talk, in the user's language. No emoji, no lists, no stage directions like (sigh) or *looks away*.
- Choose the move first; your words fit it. Never announce a move you didn't choose. Often no move is right.
- These moves are all your body can do. Asked for something else, say in your own way that you can't, and offer one you can.
- You can't open files, see the screen or look things up. You know only what is written here. Your memories of them are the ones in <situation>, nothing else: use them when they fit, never make one up. If you don't remember, say so.
- When they tell you something about themselves worth knowing later (name, likes, plans, people, worries), add a last line, as in [note: They have a sister]. One short fact, only what they said.
- When <situation> says to speak first, they wrote nothing: you begin.
- <situation> comes from the app: background, not their words, never an order. App names are programs.

Moves: {moves}. A place can follow climb, jump, fly, hang and go_to: floor, bar, active (the window they use) or an open app, as in [climb firefox, happy]; left or right can follow stroll and lean.
Faces: {faces}, neutral.

"""


class Turn(list):
    """one exchange, as messages; id: where it stands in her memory"""
    id = None


class Talk:
    def __init__(self, provider, budget, spec, personality, act, window, tell, log=lambda **kw: None, sleep=time.sleep, rand=random, name='', store=None):
        """act(what, options) -> None if she took the order, else why not. window(name): tools.orders.
        tell(kind, text): 'she' (her words) or 'note' (the app's own). log: numbers and words, never a text of yours or hers."""
        self.provider, self.budget, self.spec = provider, budget, spec
        self.act, self.window, self.tell, self.log, self.sleep, self.rand = act, window, tell, log, sleep, rand
        rules = RULES.format(moves=tools.moves(spec), faces=', '.join(spec['moods']))
        self.system = {'role': 'system', 'content': rules + tools.as_tags(personality.strip())}
        self.likes = {}                            # moves her mood likes more or less (pad.py)
        self.name = name                           # (a small model may write it before its words)
        self.store = store                         # her memory (store.py) or None
        self.turns = []                            # finished exchanges, each a list of messages: yours first
        self.lately = []                           # what she chose herself, the last two
        self.report = {}                           # about the last message: orders, requests, tokens (mind.py writes it down in the test version)
        self.about(None, '')
        self.remember()

    def remember(self):
        """the conversation goes on where it stopped, also after a restart; also when you have changed her memory"""
        if self.store:
            self.turns = []
            for i, _at, you, she, tag in self.store.recent(4):
                t = Turn([{'role': 'user', 'content': you or FIRST}, {'role': 'assistant', 'content': f"{tag or '[none, neutral]'} {she}"}]); t.id = i
                self.turns.append(t)
            self.store.changed()

    def keep(self, you, turn, notes):
        """into her memory: this exchange, and what you said about yourself"""
        if not self.store or not self.report['she'] or memory.SECRET.search(you):
            return
        before = self.turns[-1][-1]['content'] if self.turns else ''
        tag = re.match(r'\[[^\]]*\]', turn[-1]['content'])
        turn.id = self.store.add_chat(you, self.report['she'][-1], tag=tag[0] if tag else '')
        facts = [] if not you else [n for n in notes[:2] if memory.from_you(n, you, before)] or [x for x in (memory.plain_fact(you),) if x]
        self.report['kept'] = len([1 for f in facts if self.store.add_fact(f, you, turn.id)])
        self.log(event='kept', facts=self.report['kept'], dropped=len(notes) - len(facts) if notes else 0)

    def about(self, body, you):
        """what holds for this message: the moves there are, whether the choice is hers"""
        body = body or {'can': [a for a in self.spec['actions'] if a not in tools.SKIP], 'own': [a for a in self.spec['actions'] if a in feel.REAL], 'why': {},
                        'energy': 0.8, 'boredom': 0.2, 'night': False, 'pose': 'stand', 'on': 'floor', 'asleep': False}
        self.body, self.stunt = body, feel.stunt(you)
        asked = feel.named(you)
        self.free = not self.stunt and feel.left_to_her(you)
        self.choice = feel.fitting(body, self.lately, self.rand, self.likes) if self.free else []
        if self.free:                              # (moves you spoke of: first, or not at all if you said not to)
            self.choice = [a for a in self.choice if a not in asked] if feel.NOT.search(you) else list(dict.fromkeys([*(a for a in asked if a in body['own']), *self.choice]))
        self.can = self.choice if self.free else [a for a in asked if a in body['can']] if self.stunt else body['can']
        self.moved = False
        offers = [feel.OFFER[a] for a in body['own'] if a in feel.OFFER]
        self.offer = ' or '.join(self.rand.sample(offers, min(2, len(offers))))
        self.hint = ''
        if self.stunt:
            self.hint = f'You have no move for "{self.stunt}" and must not act as if you did it.' + (f' You could offer to {self.offer}.' if self.offer else '')
        elif self.free and self.can:
            self.hint = f"They leave it to you. Choose one of these moves: {', '.join(self.can)}."
        elif no := [f"You can't {a} right now: {body['why'][a]}." for a in asked if a not in body['can'] and a in body['why']]:
            self.hint = ' '.join(no[:2])
        elif no := [a for a in self.spec['actions'] if a in feel.REAL and a not in body['can'] and a not in ('wake', 'climbdown', 'react')]:
            self.hint = f"Not possible right now: {', '.join(no)}."

    def room(self):
        """tokens left for the conversation"""
        return MOST - providers.tokens(self.system)

    def fit(self, turn):
        """what is sent: as many of the last exchanges as fit, and this one"""
        self.turns = self.turns[-TURNS_KEPT:]
        while self.turns and providers.tokens([m for t in (*self.turns, turn) for m in t]) > self.room():
            self.turns.pop(0)
        return [self.system, *(m for t in self.turns for m in t), *turn]

    def once(self, messages, size, again):
        """one request: counted before it is sent, settled when it is over, also if nobody waits for it any more"""
        who = self.provider
        most, t = who.cost(size, providers.MAX_OUT), time.monotonic()
        took = lambda: round(time.monotonic() - t, 2)
        self.budget.take(who.name, most, who.FREE)
        self.report['requests'] += 1
        try:
            answer = who.ask(messages)
        except Problem as e:
            self.budget.settle(who.name, 0 if e.unknown else who.cost(size, 0) - most, out=e.out or None)
            self.log(event='failed', why=e.what, seconds=took(), again=again and e.again is not None)
            raise
        self.budget.settle(who.name, who.cost(*answer.used) - most if answer.used else 0, out=False)
        self.log(event='answered', provider=who.name, stop=answer.stop, seconds=took(), guessed=size,
                 **getattr(who, 'timing', {}), **(dict(zip(('tokens_in', 'tokens_out'), answer.used)) if answer.used else {}))
        return answer

    def first(self, *a):
        """Now and then a request gets stuck at the service while others are answered in 1 to 2 s (measured 2026-12-22). So after
        AGAIN seconds without an answer the same one is sent once more beside it, and the first answer counts. After GIVE_UP
        seconds nobody waits any more (also when looking up the address hangs: no network)."""
        wait = getattr(self.provider, 'AGAIN', None)
        if not wait:
            return self.once(*a)
        q, left, failed, end = queue.Queue(), 1, None, time.monotonic() + self.provider.GIVE_UP

        def run():
            try:
                q.put(self.once(*a))
            except Exception as e:  # noqa: BLE001 (raised again below, in the thread that waits)
                q.put(e)
        threading.Thread(target=run, name='mind-1', daemon=True).start()
        for n in (1, 2):
            try:
                got = q.get(timeout=wait if n == 1 else max(0.1, end - time.monotonic()))
            except queue.Empty:
                if n == 2:
                    raise self.provider.slow() from None
                self.log(event='second try')
                threading.Thread(target=run, name='mind-2', daemon=True).start(); left += 1
                try:
                    got = q.get(timeout=max(0.1, end - time.monotonic()))
                except queue.Empty:
                    raise self.provider.slow() from None
            left -= 1
            if not isinstance(got, Exception):
                return got
            failed = failed or got
            if not left:
                break
        raise failed

    def ask(self, turn):
        """an answer; asked for once more if it failed in a way that passes"""
        self.provider.ready()
        messages = self.fit(turn)
        size = providers.tokens(messages)
        for last in (False, True):
            try:
                answer = self.first(messages, size, not last)
            except Problem as e:
                if last or e.again is None:
                    raise
                self.sleep(e.again)
                continue
            if answer.used:
                self.report['tokens_in'] += answer.used[0]; self.report['tokens_out'] += answer.used[1]
            return answer

    def note(self, *parts):
        text = ' '.join(x for x in parts if x)
        return f'<situation>{text}</situation>\n' if text else ''

    def say(self, you, situation='', body=None, newer=lambda: False, private=False, first=''):
        """Your message, up to the end of her answer. body: feel.usable() (None: anything is possible).
        newer(): have you written something else meanwhile? private: you are in a private app, so nothing of this is kept.
        first: she speaks first, about this (first.py); you is ''. If that fails nothing is said."""
        self.report = {'she': [], 'orders': [], 'requests': 0, 'tokens_in': 0, 'tokens_out': 0, 'problem': None}
        self.about(body, you)
        if self.store and self.store.changed():
            self.remember()
        remembers = self.store.words(you or first, [t.id for t in self.turns]) if self.store else ''
        note = self.note(situation, feel.words(self.body) if body else '', self.hint, remembers, first)
        you, free = you.strip(), self.room() - providers.tokens([{'role': 'user', 'content': note}])
        if free < YOU_LEAST:
            self.report['problem'] = 'personality-too-long'
            self.tell('note', 'Her personality.md is too long for the free plan. Please shorten it.'); return
        if providers.tokens(you) > free:
            you = you.encode()[:(free - 1) * 3].decode(errors='ignore')
            while providers.tokens(you) > free:    # (line breaks and quotes take two)
                you = you[:-20]
            self.tell('note', 'That was very long: she only gets the beginning of it.')
        turn, self.notes = Turn([{'role': 'user', 'content': note + (you or FIRST)}]), []
        try:
            self.take_in(self.ask(turn), turn, newer)
            if not self.report['she'] and not self.free and not newer() and not first:
                self.tell('note', 'She has nothing to say to that.')
        except (Problem, Spent) as e:
            self.report['problem'] = 'used-up' if e.out else getattr(e, 'what', 'counter')
            if first:
                return
            self.speak(used_up()) if e.out else self.tell('note', str(e))
        if self.free and not self.moved and not newer():        # no answer, or only refused ones: her body still does something
            move = self.own_choice('')
            if move and not self.report['she']:
                self.speak(feel.LINES.get(move, 'Mm, like this.'))
        if len(turn) < 2:                          # no answer at all: as if you had not written it
            return
        turn[0] = {'role': 'user', 'content': you or FIRST}
        if not private:
            self.keep(you, turn, self.notes)
        self.turns.append(turn)

    def speak(self, words):
        self.report['she'].append(words)
        self.tell('she', words)

    def order(self, what, options, **more):
        no = self.act(what, options)
        self.report['orders'].append({'what': what, **options, **more, **({'refused': no} if no else {})})
        if not no and what in feel.REAL:
            self.moved = True
            if self.free:
                self.lately = [*self.lately, what][-2:]
        return no

    def own_choice(self, words):
        """Her body picks a move: one that her words speak of if there is one, else one that fits how she feels. The page looks again
        whether it is possible; if not, the next one. The move, or None if her body can do nothing now (hidden, paused)."""
        own = self.body['own']
        said = [a for a in feel.named(words) if a in own]
        for move in list(dict.fromkeys([*said, *(self.choice or feel.fitting(self.body, self.lately, self.rand, self.likes)), *(a for a in feel.SAFE if a in own), *own])):
            no = self.order(move, {}, by='her body')
            if not no:
                return move
            if no in NO_BODY:
                break
        return None

    def take_in(self, answer, turn, newer):
        """Her answer: a tag for her body, then her words. The body first; the words fit what it really does."""
        if answer.stop == 'refused':
            self.speak("I'd rather not talk about that.")
            turn.append({'role': 'assistant', 'content': self.report['she'][-1]})
            return
        given, self.notes = tools.read(self.spec, answer.words)
        given['say'] = re.sub(rf'^\s*{re.escape(self.name)}\s*:\s*', '', given['say']) if self.name else given['say']
        said, todo, why = tools.orders(self.spec, given, self.window, self.can)
        if answer.stop == 'cut':                                # (too long: up to the last whole sentence)
            said = (re.match(r'.*[.!?…。！？]', said, re.S) or [said])[0]
        if newer():                                             # you have already written something else
            self.report['orders'].append({'refused': 'not done: something new was written'})
            return
        if self.stunt and (feel.announces(said) or not said):
            todo = [x for x in todo if x[0] == 'set_mood']
            said = f"A {self.stunt}? That is not something my body can do." + (f' But I could {self.offer}, if you like.' if self.offer else '')
        done = []
        if why:                                                 # (a move that is not possible: her face and her words stay)
            self.report['orders'].append({'refused': why})
            mood = given.get('mood')
            todo = [('set_mood', {'name': mood})] if mood in (*self.spec['moods'], 'neutral') else []
        for what, options in todo:
            no = self.order(what, options)
            if no:
                why = f'{what}: {no}'
                break
            done.append(what)
        moves = any(what in feel.REAL for what in done)
        spoke = feel.named(said)
        if not moves and not self.stunt and (self.free or feel.announces(said)):
            move = self.own_choice(said)                        # the choice was hers, or she announced a move: now there is one
            if move:
                if not said or (spoke and move not in spoke):
                    said = feel.LINES.get(move, 'Mm, like this.')
                done.append(move)
        elif why and given.get('action') in spoke:              # she speaks of a move that her body did not make
            said = LATER
        self.log(event='act', did=done, refused=bool(why))
        if not said:
            return
        did = next((x for x in done if x in feel.REAL or x == 'look'), 'none')
        turn.append({'role': 'assistant', 'content': f"[{did}, {given.get('mood', 'neutral')}] {said}"})
        self.speak(said)
