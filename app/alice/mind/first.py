"""She speaks first (step 5, 2026-12-22): when you come back, when it is late, or when she has a thought. [mind] talk_first says how
many times an hour at most (0: never); the lines in her plans (life.py) count too. If you don't answer she waits longer each time.

Never while: a window is fullscreen, quiet hours, a private app is in front, a focus session, you are away, she is hidden, paused or
asleep, you two are talking. The page looks once more (asleep, dragged, you are typing) before anything is sent.

Main loop only; the words come from talk.py in the mind's thread, inside the same limits as an answer."""
import random, time

from gi.repository import GLib

from . import providers

TICK = 15                        # seconds
APART = 600                      # at least so long between two, whatever the slider says (coming back: BACK_APART)
BACK_APART, BACK_S = 300, 300    # ... and you were gone this long
TALKED = 180                     # so long after the last words between you two
LATE_FOR = 50 * 60               # "it is late" may wait this long for a good moment

IN_SHORT = "One short line in your own way, two at most. Nothing you said before, and don't ask what they are doing."
THOUGHTS = ('something you want from them right now', 'a small complaint about them, not a serious one', 'a silly opinion of yours that you will defend', 'something you wonder about', 'how you feel right now and why',
            'something about the time of day or the evening ahead', 'a tease about the app, the window or the song that <situation> names, if there is one', 'a wish for something the two of you could do later', 'a tiny dare for them')


class First:
    def __init__(self, mind):
        self.mind, self.host = mind, mind.host
        self.due, self.asked = None, -1e9        # (kind, not before, not after, what it is about)
        self.times, self.unanswered, self.last = [], 0, []
        self.thought_at = time.monotonic() + random.uniform(300, 900)
        GLib.timeout_add_seconds(TICK, self.tick)

    def most(self):
        try:
            return max(0, min(6, int(self.host.settings.get('mind', {}).get('talk_first', 0))))
        except (TypeError, ValueError):
            return 0

    def why_not(self, kind='thought'):
        """not now, because ... (None: she may)"""
        h, m, now = self.host, self.mind, time.monotonic()
        sense = h.senses.now()
        self.times = [t for t in self.times if now - t < 3600]
        apart = BACK_APART if kind == 'back' else APART * (1 + min(3, self.unanswered))
        return ('switched off' if self.most() <= 0 or m.option('provider') not in providers.NAMES else 'not ready' if not m.spec or not h.page_ready
                else 'hidden' if not h.shown or h.paused else 'fullscreen' if h.big or h.fullscreen else 'quiet hours' if h.senses.is_quiet() else 'focus session' if h.focusing
                else 'private app' if m.in_private() else 'you are away' if (sense.get('away') or {}).get('on') else 'settings open' if h.panel_open
                else 'you two are talking' if m.busy or now - m.talked < (TALKED if kind != 'back' else 20)
                else 'enough for this hour' if len(self.times) >= self.most() else 'too soon' if self.times and now - self.times[-1] < apart else None)

    def spoke(self):
        self.times.append(time.monotonic()); self.unanswered += 1

    def answered(self):
        """you wrote to her"""
        self.unanswered = 0

    # --- what gives her a reason ---
    def happened(self, e):
        now = time.monotonic()
        if e.get('what') == 'away' and e.get('value') is False and e.get('gone_s', 0) >= BACK_S:
            m = round(e['gone_s'] / 60)
            self.due = 'back', now + 1.5, now + 90, f"they have just come back after {f'{m} minutes' if m < 90 else f'{round(m / 60)} hours'}. Greet them"
            GLib.timeout_add(1800, lambda: (self.tick(), False)[1])       # (she waves first: life.js)
        elif e.get('what') == 'time' and e.get('value') == 'night':
            self.due = 'late', now + random.uniform(60, 900), now + LATE_FOR, 'it has got late and they are still at the computer. Say something about that'

    def tick(self):
        now = time.monotonic()
        if self.due and now > self.due[2]:
            self.due = None
        if not self.due and now >= self.thought_at and self.most():
            self.thought_at = now + 3600 / self.most() * random.uniform(0.8, 1.5)
            self.due = 'thought', now, now + 600, None
        if self.due and now >= self.due[1] and now - self.asked > 20:
            why = self.why_not(self.due[0])
            if not why:
                self.asked = now
                self.host.send('chat', first=self.due[0])          # her page answers with her body, if she is free (chat.js) -> ready()
            elif why in ('switched off', 'enough for this hour'):
                self.due = None
        return True

    def ready(self, kind, body):
        due, why = self.due, self.why_not(kind)
        if why or not due or due[0] != kind:
            return
        self.due = None
        self.spoke()
        self.mind.begin(kind, f'Speak first: {due[3] or self.thought()}. {IN_SHORT}', body)

    def thought(self):
        """what is on her mind: something she remembers about you now and then, else something of her own"""
        facts = [f for f in self.mind.store().facts() if time.time() - f[3] > 6 * 3600 and f[0] not in self.last]
        if facts and random.random() < 0.5:
            f = random.choice(facts); self.last = [*self.last, f[0]][-10:]
            return f'you just thought of something you remember about them: "{f[1]}". Tease them with it or ask something about it'
        t = random.choice([t for t in THOUGHTS if t not in self.last]); self.last = [*self.last, t][-10:]
        self.last = self.last if len([x for x in self.last if isinstance(x, str)]) < len(THOUGHTS) - 1 else [x for x in self.last if not isinstance(x, str)]
        return f'say {t}'
