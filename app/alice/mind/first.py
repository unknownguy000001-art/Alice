"""She speaks first: when you come back, when it is late, when she has a thought, and when you have ignored her for long. [mind] talk_first says
how many times an hour at most (0: never), together with the lines in her plans (life.py) and her reactions to your screen (screen.py).

Ignored for 20 minutes she wants something: a head pat, attention, or that you take a break. Three times, each with more drama; then she sulks
for a while and forgives you by herself. These lines are ready-made (days.json), so they cost nothing and work without a mind; what her body
does with them is in js/parts/days.js. A pat or a word from you ends it at once. When you leave, it is forgotten: no guilt.

Never while: a window is fullscreen, quiet hours, a private app is in front, a focus session, you are away, she is hidden, paused or
asleep, you two are talking. The page looks once more (asleep, dragged, you are typing) before anything is sent.

Main loop only; the words come from talk.py in the mind's thread, inside the same limits as an answer."""
import random, time

from gi.repository import GLib

from . import providers, ready
from .store import clock

TICK = 15                        # seconds
APART = 0.6                      # of the time that is there for each: so long at least between two (coming back: BACK_APART)
BACK_APART, BACK_S = 300, 300    # ... and you were gone this long
SLEPT = 5 * 3600                 # (as in parts/corner.py)
TALKED = 180                     # so long after the last words between you two
LATE_FOR = 50 * 60               # "it is late" may wait this long for a good moment
IGNORED, STEP, SULKS = 20 * 60, 4 * 60, 7 * 60       # seconds without a word or a touch until she wants something; from one step to the next; how long she sulks
WORKED = 50 * 60                 # so long without a pause: then it is a break that she wants for you
WANTS = {'pat': 'a head pat', 'attention': 'their attention', 'break': 'them to take a break'}

IN_SHORT = "One short line in your own way, two at most. Nothing you said before, and don't ask what they are doing."
THOUGHTS = ('something you want from them right now', 'a small complaint about them, not a serious one', 'a silly opinion of yours that you will defend', 'something you wonder about', 'how you feel right now and why',
            'something about the time of day or the evening ahead', 'a tease about the app, the window or the song that <situation> names, if there is one', 'a wish for something the two of you could do later', 'a tiny dare for them',
            'something from your diary or a running joke in <situation>, if there is one; else a tease')


class First:
    def __init__(self, mind):
        self.mind, self.host = mind, mind.host
        self.due, self.asked = None, -1e9        # (kind, not before, not after, what it is about)
        self.times, self.last = [], []
        self.thought_at = time.monotonic() + random.uniform(300, 700)
        self.near = self.here = time.monotonic()                # when you last spoke to her or touched her; since when you have been here
        self.want, self.sulks, self.patient, self.wanted = None, 0, 1, ''       # {kind, step, at}; until when; how much longer she waits next time; the last kind
        GLib.timeout_add_seconds(TICK, self.tick)

    def most(self):
        try:
            return max(0, min(12, int(self.host.settings.get('mind', {}).get('talk_first', 0))))
        except (TypeError, ValueError):
            return 0

    def why_not(self, kind='thought'):
        """not now, because ... (None: she may). kind: 'remark' (after a reaction to your screen), 'want' and 'surprise' (ready-made: no mind needed),
        'back', 'late', 'thought'"""
        h, m, now = self.host, self.mind, time.monotonic()
        sense = h.senses.now()
        self.times = [t for t in self.times if now - t < 3600]
        most, own = self.most(), kind in ('want', 'surprise')
        apart = 0 if own or kind == 'remark' else BACK_APART if kind == 'back' else APART * 3600 / max(1, most)
        return ('switched off' if most <= 0 or not own and m.option('provider') not in providers.NAMES else 'not ready' if not m.spec or not h.page_ready
                else 'hidden' if not h.shown or h.paused else 'she is saying good morning' if (p := getattr(h, 'parts', None)) and (c := p.get('corner')) and c.greeting else 'fullscreen' if h.big or h.fullscreen else 'quiet hours' if h.senses.is_quiet() else 'focus session' if h.focusing
                else 'private app' if m.in_private() else 'you are away' if (sense.get('away') or {}).get('on') else 'settings open' if h.panel_open
                else 'you two are talking' if m.busy or now - m.talked < (TALKED if kind not in ('back', 'remark') else 20)
                else 'enough for this hour' if kind not in ('remark', 'surprise') and len(self.times) >= most + (2 if kind == 'want' else 0)       # (a bit more if you ignore her)
                else 'too soon' if self.times and now - self.times[-1] < apart else None)

    def spoke(self):
        self.times.append(time.monotonic())

    # --- you and she ---
    def answered(self):
        """you wrote to her"""
        self.touched('word')

    def touched(self, how):
        """your hand on her, or a word: what she wanted most"""
        was = self.want or self.sulks
        self.near, self.want, self.sulks, self.patient = time.monotonic(), None, 0, 1
        if was:
            self.host.log('mind', event='not ignored any more', by=how)
            line = ready.one('wants', 'made_up') if how != 'word' else None      # (to a word her mind answers)
            self.host.send('days', what='made_up', line=line)

    def words(self):
        """for the model, when you write to her after all"""
        minutes = round((time.monotonic() - self.near) / 60)
        if self.sulks:
            return f'They ignored you for {minutes} minutes, so you were sulking. Now they talk to you at last: sulk one moment longer, then give in.'
        return f"You have been asking for {WANTS[self.want['kind']]} and they did not react until now." if self.want else ''

    def greets(self, e):
        """you are back: will she greet you with words of her own? (one greeting: then none of the ready-made ones)"""
        return BACK_S <= e.get('gone_s', 0) < SLEPT and not self.why_not('back')

    def happened(self, e):
        now = time.monotonic()
        if e.get('what') == 'away':
            if self.want or self.sulks:          # (you left or came back: nothing is held against you)
                self.host.send('days', what='made_up', line=None)
            self.want, self.sulks, self.near, self.here = None, 0, now, now
        if e.get('what') == 'away' and e.get('value') is False and BACK_S <= e.get('gone_s', 0) < SLEPT:          # (longer: a new day, her body wakes up and greets you with a line of ours, js/wants.js)
            m = round(e['gone_s'] / 60)
            self.due = 'back', now + 1.5, now + 90, f"they have just come back after {f'{m} minutes' if m < 90 else f'{round(m / 60)} hours'}. Greet them"
            GLib.timeout_add(1800, lambda: (self.tick(), False)[1])       # (she waves first: life.js)
        elif e.get('what') == 'time' and e.get('value') == 'night':
            self.due = 'late', now + random.uniform(60, 900), now + LATE_FOR, 'it has got late and they are still at the computer. Say something about that'

    # --- every TICK seconds ---
    def tick(self):
        now = time.monotonic()
        if self.due and now > self.due[2]:
            self.due = None
        if self.wants(now):
            return True
        if not self.due and now >= self.thought_at and self.most():
            self.thought_at = now + 3600 / self.most() * random.uniform(0.9, 1.6)
            self.due = 'thought', now, now + 600, None
        if self.due and now >= self.due[1] and now - self.asked > 20:
            why = self.why_not(self.due[0])
            if not why:
                self.asked = now
                self.host.send('chat', first=self.due[0])          # her page answers with her body, if she is free (chat.js) -> ready()
            elif why in ('switched off', 'enough for this hour'):
                self.due = None
        return True

    def wants(self, now):
        """ignored for long: the next step, if it is time. True while she wants something or sulks (then she has no other thoughts)"""
        if self.sulks:
            if now > self.sulks:                 # (she forgives you by herself, and waits longer the next time)
                self.sulks, self.near, self.patient = 0, now, min(3, self.patient + 1)
                self.show('over', 0)
            return bool(self.sulks)
        if now - self.near < IGNORED * self.patient and not self.want:
            return False
        if self.want and now - self.want['at'] < STEP or now - self.asked < 20 or self.why_not('want'):
            return bool(self.want)
        kind = self.want['kind'] if self.want else 'break' if now - self.here > WORKED and self.wanted != 'break' else 'pat' if self.wanted == 'attention' else 'attention' if self.wanted == 'pat' else random.choice(('pat', 'attention'))
        self.asked = now
        self.show(kind, self.want['step'] + 1 if self.want else 1)
        return True

    def show(self, kind, step):
        """to her page: she says it when she is free, and tells us (wanted)"""
        line = ready.one('wants', 'over') if kind == 'over' else ready.one('wants', 'sulk') if step > 3 else ready.one('wants', kind, str(step))
        self.host.send('days', what='want', kind=kind, step=step, line=line, seconds=SULKS)

    def shown(self, kind, step):
        now = time.monotonic()
        self.host.log('mind', event='wants', what=kind, step=step)
        self.spoke()
        if kind not in WANTS or not isinstance(step, int):
            return
        self.wanted = kind
        if step > 3:
            self.want, self.sulks = None, now + SULKS
            self.mind.felt('ignored')
        else:
            self.want = {'kind': kind, 'step': step, 'at': now}

    def ready(self, kind, body):
        due, why = self.due, self.why_not(kind)
        if why or not due or due[0] != kind:
            return
        self.due = None
        self.spoke()
        self.mind.begin(kind, f'Speak first: {due[3] or self.thought()}. {IN_SHORT}', body)

    def thought(self):
        """what is on her mind: something she remembers about you now and then, else something of her own"""
        facts = [f for f in self.mind.store().facts() if clock() - f[3] > 6 * 3600 and f[0] not in self.last]
        if facts and random.random() < 0.4:
            f = random.choice(facts); self.last = [*self.last, f[0]][-10:]
            return f'you just thought of something you remember about them: "{f[1]}". Tease them with it or ask something about it'
        t = random.choice([t for t in THOUGHTS if t not in self.last]); self.last = [*self.last, t][-10:]
        self.last = self.last if len([x for x in self.last if isinstance(x, str)]) < len(THOUGHTS) - 1 else [x for x in self.last if not isinstance(x, str)]
        return f'say {t}'
