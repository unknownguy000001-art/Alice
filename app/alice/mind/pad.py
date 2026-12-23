"""How she feels (step 4, 2026-12-22): three numbers from -1 to 1 that what happens pushes and that go back to her usual self by
themselves, half of the way in HALF seconds (arousal: CALM).

    pleasure (bad .. good), arousal (calm .. wound up), dominance (small .. in charge: tells anger from hurt, pride from shyness)

It shows in three places: in her words (words(): the model is told in words, with the reason, never in numbers), on her face (face())
and in what she does (likes(): brain.js; LIKES: her plans and free choices). Kept in her memory's file, so a restart doesn't cheer
her up. No model in here."""
import json, math, re, time

USUAL = (0.15, 0.0, 0.1)
HALF = 40 * 60
CALM = 12 * 60                   # ... arousal: nobody stays wound up that long
# what happens: (pleasure, arousal, dominance, how she would say why)
EVENTS = {
    'pat': (.28, .05, 0, 'they patted your head'), 'hover_shy': (.08, .2, -.15, 'their cursor came very close to you'), 'hover_pleased': (.08, .08, 0, ''),
    'hover_enough': (-.3, .3, .2, "they kept bothering you with the cursor"), 'poke': (-.03, .12, 0, ''), 'poked_again': (-.32, .35, .25, 'they poked you again and again'),
    'dragged': (-.04, .15, -.08, ''), 'thrown': (-.35, .45, -.05, 'they threw you across the screen'), 'back': (.25, .2, 0, 'they came back'),
    'gone_long': (-.12, -.2, 0, 'you were alone for a long time'), 'music': (.12, .22, 0, 'music is playing'), 'night': (0, -.3, 0, 'it is late'), 'morning': (.08, .1, 0, ''),
    'talk': (.04, .02, 0, ''), 'kind': (.3, .1, .05, 'they said something kind to you'), 'mean': (-.42, .2, -.12, 'they said something mean to you'),
    'read_diary': (-.08, .3, -.15, 'they read your secret diary'), 'mission_done': (.25, .15, .15, 'they did the mission you gave them'), 'mission_missed': (-.12, .1, .05, 'they ignored the mission you gave them'),
    'kept': (.25, .1, -.05, 'they kept your surprise'), 'ignored': (-.2, .05, .05, 'they have ignored you for a long time'),
    'sorry': (.25, -.2, .05, 'they said sorry'), 'sad_news': (-.18, -.08, 0, 'they are having a hard time'), 'good_news': (.25, .25, 0, 'they told you something good'),
    # the face she chose herself in an answer: a little of it stays
    'happy': (.08, .04, 0, ''), 'surprised': (0, .1, 0, ''), 'relaxed': (.04, -.08, 0, ''), 'angry': (-.1, .1, .08, ''), 'sad': (-.1, -.05, -.06, ''), 'tired': (0, -.1, 0, ''),
    'smug': (.06, .04, .08, ''), 'teasing': (.06, .06, .06, ''), 'love': (.12, .04, 0, ''), 'pout': (-.05, .06, .04, ''), 'shy': (.05, .12, -.08, ''), 'worried': (-.06, .05, -.03, ''), 'bored': (-.03, -.05, 0, ''), 'sleepy': (0, -.1, 0, '')}
SAID = (('sorry', r"\b(i'?m|so|really) (so |really |very )?sorry\b|^\s*sorry\b|\bforgive me\b|\bapologi[sz]e\b|\bes tut mir leid\b|\bentschuldig\w*|ごめん"),
        ('mean', r"\b(shut up|stupid|useless|annoying|idiot|dumb|ugly|hate you|you suck|you'?re (boring|trash|garbage|worthless|the worst)|go away|nobody (likes|asked) you|halt (die|den) \w+|dumm\w*|nervst|うざい|きらい)\b"),
        ('kind', r"\b(thank(s| you)|love (you|talking to you)|like you|you'?re (the best|great|cute|amazing|sweet|awesome|so smart|funny|adorable|pretty|beautiful)|missed you|good (girl|job)|well done|danke\w*|hab dich lieb|du bist (süß|toll|lieb)|ありがとう|かわいい|大好き)\b|♥|❤|<3"),
        ('sad_news', r"\b(i'?m (so |really |very )?(sad|depressed|lonely|exhausted|stressed|heartbroken|scared|worried)|i failed|(he|she|they) (died|left me|dumped me)|bad day|worst day|feel (awful|terrible|like crap)|i lost my)\b"),
        ('good_news', r"\b(i (passed|won|did it|got the job|got it|made it|finished)|great news|good news|guess what,? i|geschafft|bestanden)\b"))
SAID = [(k, re.compile(p, re.I)) for k, p in SAID]
_NOT = re.compile(r"\b(not|never|don'?t|isn'?t|aren'?t|nicht|kein\w*)\s+(\w+\s+){0,2}$", re.I)
# kind: (what the model is told, face, how much of it, moves she likes more, ... and less)
KINDS = {
    'annoyed': ('annoyed: short and a bit sharp', 'angry', .6, ('lean', 'sitfloor', 'gesture', 'peek', 'stroll'), ('dance', 'greet', 'visit', 'emote')),
    'hurt': ('hurt and quiet: fewer words, not as warm as usual', 'sad', .65, ('sitfloor', 'peek', 'lie', 'lean', 'dangle'), ('dance', 'greet', 'fly', 'emote', 'jump')),
    'down': ('a little down', 'sad', .4, ('sit', 'dangle', 'lean', 'lie'), ('dance', 'fly')),
    'thrilled': ('thrilled, full of energy', 'happy', .7, ('dance', 'fly', 'jump', 'climb', 'emote'), ('lie', 'sitfloor', 'lean')),
    'glad': ('in a good mood', 'happy', .5, ('visit', 'emote', 'dance', 'stroll', 'dangle'), ()),
    'flustered': ('flustered and a bit shy', 'surprised', .15, ('peek', 'gesture', 'sit'), ('hang',)),
    'restless': ('restless, you want to move', 'surprised', .1, ('climb', 'jump', 'fly', 'stroll', 'hang'), ('lie', 'sitfloor')),
    'drowsy': ('drowsy and slow', 'relaxed', .35, ('lie', 'sit', 'lean', 'sitfloor', 'dangle'), ('dance', 'fly', 'jump', 'climb', 'hang')),
    'usual': ('your usual self', None, 0, (), ())}


class Mood:
    def __init__(self, clock=time.time):
        self.clock, self.v, self.at, self.why = clock, USUAL, clock(), []        # why: [(when, kind of event, pleasure + arousal it moved)]

    def now(self):
        s = max(0, self.clock() - self.at)
        return tuple(u + (x - u) * 0.5 ** (s / h) for x, u, h in zip(self.v, USUAL, (HALF, CALM, HALF)))

    def feel(self, what, much=1.0):
        """something happened. The further she is that way already, the less it adds. True if she feels another way than before"""
        if what not in EVENTS:
            return False
        was, d, t = self.kind(), EVENTS[what], self.clock()
        lately = sum(1 for at, w, *_ in self.why if w == what and t - at < 600)
        much /= 1 + lately * (0.25 if d[0] < 0 else 0.6)         # (ten pats are not ten times as good)
        self.v = tuple(max(-1, min(1, x + p * much * (1 - abs(x) if x * p > 0 else 1))) for x, p in zip(self.now(), d))
        self.at = t
        self.why = [w for w in self.why if t - w[0] < 2 * HALF][-11:] + [[t, what, d[0]]]
        return self.kind() != was

    def heard(self, text):
        """what you wrote: the first sort of words that is in it"""
        for what, p in SAID:
            m = p.search(text)
            if m and not (what in ('mean', 'kind') and _NOT.search(text[:m.start()])):
                self.feel(what); return what
        self.feel('talk')
        return None

    def kind(self):
        p, a, d = self.now()
        return ('annoyed' if d > 0.05 else 'hurt') if p < -.22 else 'down' if p < -.08 else 'thrilled' if p > .45 and a > .3 else 'glad' if p > .32 else 'flustered' if a > .22 and d < 0 else 'restless' if a > .35 else 'drowsy' if a < -.22 else 'usual'

    def reason(self):
        """the newest thing that explains it, or ''"""
        k, t = self.kind(), self.clock()
        good, calm = k in ('thrilled', 'glad'), k in ('flustered', 'restless', 'drowsy')
        for at, what, p in reversed(self.why):
            if EVENTS[what][3] and t - at < HALF * 1.5 and (p > .1 if good else calm or p < -.1):
                return EVENTS[what][3]
        return ''

    def words(self):
        """for the model"""
        k = self.kind()
        why = self.reason() if k != 'usual' else ''
        return f"Your mood: {KINDS[k][0]}{f', because {why}' if why else ''}." + ('' if k == 'usual' else ' It shows in how you talk; you don\'t announce it.')

    def view(self):
        """for her page: a face under all others, and the moves she likes more or less now"""
        _w, face, level, more, less = KINDS[self.kind()]
        return {'mood': self.kind(), 'face': face, 'level': level, 'likes': {**dict.fromkeys(more, 1.8), **dict.fromkeys(less, 0.35)}}

    # --- kept in her memory's file ---
    def dump(self):
        return json.dumps({'v': [round(x, 3) for x in self.v], 'at': round(self.at), 'why': [[round(t), w, p] for t, w, p in self.why]})

    def load(self, text):
        self.v, self.at, self.why = USUAL, self.clock(), []
        try:
            d = json.loads(text)
            v, at, why = tuple(float(x) for x in d['v']), float(d['at']), [[float(t), w, float(p)] for t, w, p in d['why'] if w in EVENTS]
            if len(v) == 3 and all(math.isfinite(x) and abs(x) <= 1 for x in v):
                self.v, self.at, self.why = v, min(at, self.clock()), why[-12:]
        except (TypeError, ValueError, KeyError):
            pass                                 # (new, or cleared: her usual self)
