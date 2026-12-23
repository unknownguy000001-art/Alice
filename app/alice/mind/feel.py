"""What her body tells her mind, and what the code makes sure of when the model doesn't: whether you left the choice to her, which
moves fit how she feels now, whether you asked for something she can't do, whether her words announce a move. No model in here.

Here "how she feels" is what her body knows: energy, boredom, night, where she is. Her mood is in pad.py."""
import random, re

from . import tools

# moves you can see, and how to speak of them. (rest, stand, look, wake are not a move when she may do what she likes)
OFFER = {'dance': 'dance', 'fly': 'fly a round', 'climb': 'climb a window', 'jump': 'jump to another window', 'emote': 'do something cute', 'greet': 'wave', 'stroll': 'take a few steps',
         'sit': 'sit down', 'peek': 'hide and peek out', 'lean': 'lean on the side', 'hang': 'hang from an edge'}
FITS = {'sleepy': ('sit', 'lie', 'lean', 'dangle', 'sitfloor', 'sleep'),
        'bored': ('climb', 'jump', 'fly', 'dance', 'hang', 'peek', 'emote'),
        'content': ('dance', 'emote', 'stroll', 'fly', 'climb', 'visit', 'dangle', 'lean', 'peek', 'sit', 'lie')}
REAL = {'stroll', 'gesture', 'emote', 'greet', 'react', 'dance', 'sit', 'sitfloor', 'dangle', 'lie', 'lean', 'peek', 'sleep', 'holdhand', 'jump', 'climb', 'climbdown', 'hang', 'fly', 'visit', 'go_to'}
SAFE = ('emote', 'gesture', 'dance', 'stroll', 'sit')          # possible nearly everywhere
ALREADY = {'sit': {'sit', 'dangle', 'visit'}, 'sit_floor': {'sit', 'sitfloor'}, 'lie': {'lie'}, 'lean': {'lean'}, 'peek': {'peek'}}
_l = tools.line
LINES = {'dance': _l('[playful, soft]ん、じゃあ、[soft inhale]<soft>踊っちゃお。</soft>', 'Then I feel like dancing.', 'playful'), 'emote': _l('[teasing, amused]ねえ、[soft breathy giggle]こんなのどう？', 'How about this!', 'teasing'),
         'gesture': _l('[sleepy, breathy]まずは、んーっと[soft exhale]<soft>伸び。</soft>', 'Just a good stretch first.', 'lazy, content'), 'stroll': _l('[playful, soft]んー、[soft inhale]ちょっと歩きたい気分。', 'I want to walk a little.', 'light'),
         'fly': _l('[playful, soft]ほら、[soft inhale]飛んじゃうよ。', 'Up I go!', 'excited, close'), 'climb': _l('[playful, soft]ねえ、[soft inhale]<soft>あの上に行きたい。</soft>', 'I want to be up there.', 'determined, soft'),
         'jump': _l('[playful, soft]えいっ、[soft inhale]あっちまで。', 'Hop, over there!', 'lively, close'), 'hang': _l('[teasing, amused]ちょっと、[soft breathy chuckle]<soft>ぶら下がってるね。</soft>', "I'm going to hang around. Literally.", 'amused'),
         'peek': _l('[teasing, amused]ねえ、[soft breathy giggle]<whisper>まだ見えてる？</whisper>', 'Can you still see me?', 'whispering, playful'), 'lean': _l('[gentle, breathy]ん、[soft exhale]ここに寄りかかってるね。', "I'll just lean here for a bit.", 'cool, relaxed'),
         'sit': _l('[gentle, breathy]ん、[soft exhale]<soft>ちょっと座るね。</soft>', "I'll sit down for a bit.", 'calm'), 'sitfloor': _l('[gentle, breathy]もう、[soft exhale]ここに座っちゃお。', "I'll sit down here for a bit.", 'calm'),
         'dangle': _l('[gentle, breathy]足、[pause]<soft>ぶらぶらさせたいの。</soft>', 'I want to let my legs dangle.', 'dreamy'), 'lie': _l('[sleepy, breathy]ちょっとだけ、[soft exhale]<soft>ごろん。</soft>', "I'm lying down for a moment.", 'lazy'),
         'visit': _l('[teasing, amused]ほら、[soft inhale]そっちの窓、行くからね。', "I'm coming over to your window.", 'teasing'), 'sleep': _l('[sleepy, breathy]眠い……[soft breathy sigh]<soft>ちょっとだけ寝る。</soft>', "I'm sleepy... just a little nap.", 'sleepy, soft')}          # (neutral: they are said with every personality)
LIKE_THIS = _l('[playful, soft]ん、[soft inhale]<soft>こんな感じ。</soft>', 'Mm, like this.', 'casual')

# "it's up to you", in the languages people are likely to use here. Wide on purpose: a wrong hit only means that she moves
_FREE = re.compile('|'.join((
    r"\bwhat ?ever\b(?! (happen|reason))", r"\banything (you|u|ya)\b", r"\b(as|what|how) (you|u|ya) (want|like|feel|please|wish|prefer|fancy)", r"\bup to (you|u)\b", r"\byour (own )?(choice|call|pick|turn|decision)\b",
    r"\byou('?re free| (can |may |get to |should )?(just )?(choose|decide|pick))\b", r"\bsurprise me\b", r"\bfeel free\b", r"\bdo your (own )?thing\b", r"\b(just )?be yourself\b", r"\byou do you\b", r"\bfree ?style\b", r"\bgo wild\b",
    r"\bfollow your (heart|mood)", r"\bsomething random\b", r"\bdo (some|any)thing\b", r"\bdo (smth|sth)\b", r"\bshow me (something|what you)", r"\bentertain me\b", r"\bany ?move\b", r"\bin the mood for\b", r"\bno rules\b",
    r"\bwas (immer )?(du|dir) (willst|magst|möchtest|gefällt|lust)", r"\bworauf du\b", r"\bwonach dir\b", r"\bwie du (willst|magst|möchtest)", r"\bdeine (wahl|entscheidung)\b", r"\büberrasch", r"\bdu (entscheidest|wählst|darfst)", r"\bsuch dir\b",
    r"\bmach (doch |einfach |mal )*(irgend)?(was|etwas)\b", r"\bentscheide? (du|selbst)", r"\begal was\b",
    r"\bce que tu (veux|voudras|aimes)", r"\bce qui te (plaît|plait|chante)", r"\bcomme tu (le )?(veux|voudras|sens)", r"\bà toi de\b", r"\bsurprends", r"\bfais (quelque chose|un truc)", r"\btu (choisis|décides)", r"\bn'importe quoi\b",
    r"\blo que (tú )?(quieras|desees|te )", r"\bcomo quieras\b", r"\btú (eliges|decides)", r"\bsorpréndeme", r"\bsorprendeme", r"\bhaz algo\b", r"\belige tú\b",
    r"\b(quello|quel|ciò) che (vuoi|ti)", r"\bcome vuoi\b", r"\b(scegli|decidi) tu\b", r"\bsorprendimi", r"\bfai qualcosa\b",
    r"\bo que (você )?(quiser|quiseres)", r"\bcomo quiser", r"\bvocê (escolhe|decide)", r"\bsurpreend", r"\bfaz (algo|alguma coisa)",
    r"\bwat je (maar )?(wil|leuk)", r"\bzoals je wil", r"\bjij (mag|kiest|beslist)", r"\bverras me\b", r"\bdoe (maar )?iets\b", r"\bco (tylko )?chcesz\b", r"\bjak chcesz\b", r"\bzaskocz mnie\b", r"\bzrób coś\b",
    r"\bne istersen\b", r"\bistediğini\b", r"что (хочешь|угодно)", r"как хочешь", r"удиви меня", r"сделай что", r"на твой выбор", r"好きな(こと|よう)", r"好きに", r"(なん|何)でも", r"(任|まか)せ", r"自由に", r"したいこと", r"やりたい",
    r"随便", r"隨便", r"随你", r"你(想做|决定|決定)", r"마음대로", r"하고 싶은", r"ما تريد", r"ما تشائ", r"على راحتك", r"كما تشائ", r"اللي تبين", r"فاجئيني")), re.I)

# what people like to ask for and her body has no move for
_STUNT = re.compile(r"(back|front|side)[ -]?flips?\b|\bflips?\b|\bsomersaults?\b|\bcart ?wheels?\b|\b(hand|head) ?stands?\b|\bthe splits\b|\bmoon ?walk\w*|\bpush[ -]?ups?\b|\bsit[ -]ups?\b|\bpull[ -]ups?\b|\bpirouettes?\b|\bbreak ?dance\w*|"
                    r"\bjuggl\w+|\byoga\b|\brückwärtssalto\b|\bsalto\w*|\bpurzelbaum\b|\bein rad\b|\bliegestütze?\b|\bspagat\b|\bpoirier\b|\bvoltereta\b|\bbarrel rolls?\b|\bskateboard\w*", re.I)
_CLAIM = re.compile(r"\bwatch (me|this|closely)\b|\bhere i go\b|\bcheck this out\b|\blook at me go\b|\bchallenge accepted\b|\bta-?da+\b|\bhere (it|we) (comes|go)\b|\bi'?m (dancing|climbing|flying|jumping|waving)\b|"
                    r"\b(schau|guck|pass)( mal| gut)? (zu|her|auf)\b|\bregarde[- ]moi\b|\bmira esto\b|\bguarda(mi)? (qui|questo)\b|見てて", re.I)
_NAMES = {'dance': r'\bdanc\w+|\btanz\w*|\bdans\w*', 'jump': r'\bjump\w*|\bhop\b|\bspring\w*', 'climb': r'\bclimb\w*|\bkletter\w*', 'fly': r'\bfl(y|ies|ying)\b|\bflieg\w*', 'sit': r'\bsit(ting)?\b|\bsetz\w*', 'lie': r'\b(lie|lying) down\b',
          'sleep': r'\bsleep\b|\bnap\b|\bschlaf\w*', 'stroll': r'\bwalk\w*|\bstroll\w*', 'lean': r'\blean(ing)?\b', 'peek': r'\bpeek\w*|\bhide\b', 'hang': r'\bhang(ing)? (from|off|on)\b', 'greet': r'\bwav(e|ing)\b|\bwink\w*',
          'visit': r'\b(your|this) window\b', 'gesture': r'\bstretch\w*', 'dangle': r'\bdangl\w+', 'holdhand': r'\bhold (my|your) hand\b'}


NOT = re.compile(r"\b(don'?t|not|no|without|except|but|nicht|kein\w*|ohne|außer)\b", re.I)


# they are worn out or sad: a small model would tease on
_WORN = re.compile(r"\b(i'?m|i am|im|feel(ing)?|so|really|too|dead) (\w+ ){0,2}(tired|exhausted|sad|down|sick|lonely|stressed|burned out|burnt out|depressed|awful|terrible|overwhelmed)\b|\b(bad|awful|terrible|horrible|rough|long|worst) day\b|\bcan'?t (sleep|do this|anymore)\b|"
                   r"\bi (failed|messed up|cried|give up)\b|\bheadache\b|\b(bin|so) (\w+ )?(müde|traurig|kaputt|fertig|krank)\b|疲れた|つかれた|しんどい|つらい|悲しい", re.I)


# they ask about the days before: left alone, a small model teases instead ("Did you already forget?")
YESTERDAY = re.compile(r"\b(what|which|do you|did (we|i)|remember|tell me)\b.*\b(yesterday|last night|the other day)\b|\b(yesterday|last night)\b.*\?|\b(was|weißt du|erinnerst)\b.*\bgestern\b|\bhier\b.*\?|昨日.*[?？]|きのう.*[?？]", re.I)


def worn(you):
    return bool(_WORN.search(you)) and not re.search(r"\bnot (\w+ )?(tired|sad|sick)|\b(tired|sick) of\b", you, re.I)


def left_to_her(you):
    return bool(_FREE.search(you))


def stunt(you):
    """what you asked for that she has no move for, in your words, or None"""
    m = _STUNT.search(you)
    return m and m[0].lower()


def announces(words):
    """do her words say that she is doing a move right now?"""
    return bool(_CLAIM.search(words))


def named(words):
    """the moves a text speaks of (English and a little more)"""
    return [k for k, p in _NAMES.items() if re.search(p, words, re.I)]


def usable(m, actions):
    """what the page says about her body (chat.js), or None if it is not what we expect"""
    try:
        words = lambda x: [a for a in x if a in actions]
        return {'can': words(m['can']), 'own': [a for a in words(m['own']) if a in REAL], 'why': {k: str(v)[:80] for k, v in m['why'].items() if k in actions},
                'energy': min(1.0, max(0.0, float(m['energy']))), 'boredom': min(1.0, max(0.0, float(m['boredom']))), 'night': bool(m['night']),
                'pose': str(m['pose'])[:12], 'on': str(m['on'])[:12], 'asleep': bool(m['asleep'])}
    except (KeyError, TypeError, ValueError, AttributeError):
        return None


def mood(b):
    if b['energy'] < 0.25 or (b['night'] and b['energy'] < 0.6):
        return 'sleepy'
    return 'bored' if b['boredom'] > 0.45 else 'content'


def words(b):
    """her body in a sentence, for the model"""
    pose = 'asleep, you just woke her' if b['asleep'] else {'sit': 'sitting', 'sit_floor': 'sitting', 'lie': 'lying', 'lean': 'leaning on a side', 'peek': 'hiding', 'dance': 'dancing'}.get(b['pose'], 'standing')
    on = {'floor': 'at the bottom of the screen', 'window': 'on top of a window', 'bar': 'up at the bar'}.get(b['on'], 'in the air')
    feel = {'sleepy': 'sleepy', 'bored': 'a bit bored, you want to do something', 'content': 'awake'}[mood(b)]
    return f"You are {'waking up' if b['asleep'] else pose} {on}. You are {feel}."


def fitting(b, lately=(), rand=random, likes={}):
    """The moves she may choose from when you leave it to her: possible now, fitting how she feels, not what she is doing already,
    nor what she chose last. Best first; never empty as long as she can do anything at all."""
    now = {'sleep'} if b['asleep'] else ALREADY.get(b['pose'], set())
    fits = [a for a in FITS[mood(b)] if a in b['own'] and a not in now and not (a == 'sleep' and b['energy'] >= 0.25)]
    fresh = [a for a in fits if a not in lately] or fits
    rand.shuffle(fresh)
    if likes and mood(b) != 'sleepy':          # her mood: what she likes now first, what she doesn't last
        more = [a for a in likes if likes[a] > 1 and a in b['own'] and a not in now and a not in lately and a not in fresh]
        fresh = sorted([*fresh, *more], key=lambda a: -likes.get(a, 1))
    return fresh[:6] or [a for a in SAFE if a in b['own'] and a not in now] or [a for a in b['own'] if a not in now]
