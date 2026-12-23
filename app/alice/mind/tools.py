"""What the model may do: name one of act.js's ACTIONS and MOODS (the page sends them) in a tag before its words, "[climb firefox,
smug] ja: ... | en: ... | how: ..." It can do what the menus can, nothing else: no shell, no files, no settings. Plain words with a tag, not a JSON call
(2026-12-22): she talks more freely that way, answers sooner, and it takes 600 tokens less.

Names from the model are never trusted: a place is a fixed word or one of your open windows (never a private app's), and
act.js checks everything again and says why it refuses."""

import json, random, re

SKIP = {'say'}                                # her words are the tool's own `say`
CODE_PICKS = {'clip', 'text', 'line', 'surface'}    # not offered: clips are picked by code; go_to's surface comes from `to`; text and line belong to `say`
WHAT = {
    'rest': 'do nothing for a moment', 'stand': 'stand idle', 'stroll': 'walk a little way', 'gesture': 'look around, stretch',
    'emote': 'do something cute', 'greet': 'wave', 'react': 'react as if poked', 'dance': 'one dance', 'sit': 'sit down where you are',
    'sitfloor': 'sit on the floor', 'dangle': 'sit on the bottom edge of the screen', 'lie': 'lie down on the window you are on',
    'lean': "lean on a window's or the screen's side", 'peek': 'hide behind a side and peek out', 'sleep': 'sit down and sleep', 'wake': 'wake up',
    'holdhand': 'come to the cursor and hold out a hand', 'jump': 'jump to another window in reach', 'climb': 'climb a window and get onto it',
    'climbdown': 'get down a wall', 'hang': 'hang from an edge', 'fly': 'fly around, or to a place', 'visit': 'sit on the window the user is using',
    'bed': 'go to your bed and sleep', 'desk': 'sit at your desk and write your diary', 'sulk': 'sulk on your bed, back turned', 'shelf': 'take a thing from your shelf',
    'close': 'come over to the cursor and stay', 'nudge': 'tap at their window', 'high': 'sit on the highest window', 'wakeup': 'wake up in your bed', 'goodmorning': 'the first minute of the day',
    'open_app': 'open an installed app, or `something` they like', 'media': 'play, pause, next, previous, louder, quieter', 'tidy': 'put their windows side by side',
    'minimize': 'put a window away', 'restore': 'put the windows back', 'bring': 'bring a window to the front', 'shove': 'push a window with your shoulder',
    'workspace': 'go to workspace 1 to 10', 'prank': 'play a prank: carry, push, hide (a window), close, cursor, wifi',
    'go_to': 'go to a place your own way (needs `to`)', 'look': 'look somewhere for a moment, over what you are doing',
}
PLACES, SIDES, LOOKS = ('floor', 'bar', 'active'), ('left', 'right'), ('you', 'cursor', 'left', 'right', 'up', 'down',
    *(f'{y}_{x}' for y in ('top', 'center', 'bottom') for x in ('left', 'center', 'right')))
SAY_MOST = 600


def usable(spec):
    """what the page sent, or None if it is not what we expect"""
    try:
        a, v, m = spec['actions'], spec['values'], spec['moods']
        ok = isinstance(a, dict) and a and all(isinstance(k, str) and all(isinstance(o, str) for o in x) for k, x in a.items())
        return {'actions': a, 'values': v, 'moods': list(m)} if ok and isinstance(v, dict) else None
    except (KeyError, TypeError):
        return None


def moves(spec):
    """her moves as text for the model, a line for her rules"""
    return ', '.join(k + (f' ({WHAT[k]})' if k in WHAT else '') for k in spec['actions'] if k not in SKIP | {'rest', 'react', 'wake', 'climbdown', 'wakeup', 'goodmorning'})


# --- what the model wrote: "[move, face] words", perhaps a last line "[note: ...]" ---
_MOVES = {'wave': 'greet', 'waves': 'greet', 'hide': 'peek', 'walk': 'stroll', 'stretch': 'gesture', 'think': 'gesture', 'look around': 'gesture', 'sit down': 'sit', 'lie down': 'lie', 'lay': 'lie', 'go to': 'go_to', 'climb down': 'climbdown',
          'sit on floor': 'sitfloor', 'sit floor': 'sitfloor', 'hold hand': 'holdhand', 'hold hands': 'holdhand', 'nap': 'sleep', 'hop': 'jump', 'poke': 'react', 'come': 'visit',
          'open': 'open_app', 'launch': 'open_app', 'music': 'media', 'volume': 'media', 'play music': 'media play', 'pause music': 'media pause', 'next song': 'media next', 'skip': 'media next', 'louder': 'media louder', 'quieter': 'media quieter',
          'tidy up': 'tidy', 'hide window': 'prank hide', 'put back': 'restore', 'push': 'shove'}
_HAND = {'open_app': 'app', 'media': 'press', 'workspace': 'number', 'prank': 'which'}         # (their one option, written after the name)
# faces: the names every part may use (docs/architecture.md), other words for them, and the nearest one if act.js does not have it (yet)
FACES = ('happy', 'smug', 'teasing', 'pout', 'angry', 'shy', 'love', 'surprised', 'shocked', 'worried', 'sad', 'crying', 'bored', 'sleepy', 'relaxed', 'neutral')
_ALSO = {'happy': 'excited playful smile smiling cheerful warm proud delighted', 'teasing': 'amused mischievous grin grinning wink curious', 'smug': 'confident cocky bossy smirk', 'pout': 'pouting sulky sulking grumpy annoyed irritated jealous', 'angry': 'mad defensive indignant furious',
         'shy': 'embarrassed flustered blushing blush nervous', 'love': 'loving affectionate adoring tender', 'shocked': 'startled', 'surprised': 'confused', 'worried': 'concerned anxious', 'sad': 'hurt lonely', 'sleepy': 'tired exhausted drowsy', 'bored': 'unimpressed',
         'relaxed': 'calm content gentle soft thoughtful serious quiet cool sweet'}
_FACE = {w: f for f, ws in _ALSO.items() for w in ws.split()}
_NEAR = {'smug': 'happy', 'teasing': 'happy', 'love': 'happy', 'pout': 'angry', 'shy': 'surprised', 'shocked': 'surprised', 'worried': 'sad', 'crying': 'sad', 'bored': 'tired', 'sleepy': 'tired'}
_NOTE = re.compile(r'[\[(]\s*note\s*:\s*([^\])\n]{3,200})[\])]?', re.I)
_TAG = re.compile(r'\s*[\[(<{]([^\])>}\n]{1,80})[\])>}]\s*')


def face(spec, word):
    """a word for a face -> one she has, or None if it is no face at all"""
    has = lambda w: w in spec['moods'] or w == 'neutral'
    if has(word):
        return word
    w = _FACE.get(word, word)
    return None if w not in FACES else w if has(w) else _NEAR[w] if has(_NEAR.get(w)) else 'neutral'


def tag(spec, inner):
    """'climb firefox, happy' -> {'action': 'climb', 'to': 'firefox', 'mood': 'happy'}; None if it is no tag at all"""
    given, known = {}, False
    for part in re.split(r'[,|/;]', inner.lower()):
        part = re.sub(r'^(move|face|mood|action)\s*[:=]\s*', '', part.strip().strip('"\'` '))
        if part in ('', 'none', 'no move', '-', 'nothing'):
            known = known or part != ''
            continue
        if f := face(spec, part):
            given.setdefault('mood', f); given.setdefault('face', part); known = True; continue
        for a, b in sorted(_MOVES.items(), key=lambda x: -len(x[0])):
            if part == a or part.startswith(a + ' '):
                part = b + part[len(a):]; break
        move, _, more = part.partition(' ')
        if move not in spec['actions'] or move in SKIP or 'action' in given:
            continue
        known, given['action'] = True, move
        more = re.sub(r'^(to|on|at|the|onto|up|over)\s+(?=\S)', '', more.strip())
        if more and move in ('stroll', 'lean', 'peek') and more in SIDES:
            given['dir'] = more
        elif more and move == 'look':
            given['at'] = more
        elif more and move in _HAND:
            given[_HAND[move]] = {'up': 'louder', 'down': 'quieter', 'stop': 'pause'}.get(more, more)
        elif more and ('to' in spec['actions'][move] or move in ('go_to', 'visit')):
            given['to'] = more
    return given if known else None


def is_ja(text):
    return bool(re.search(r'[\u3040-\u30ff\u3400-\u9fff]', text))


_FIELD = re.compile(r'(?:^|(?<=[|\n]))[ \t]*[-*"]*(ja|jp|japanese|en|eng|english|how|voice)\**[ \t]*[:：]\**[ \t]*', re.I)
LINES_MOST = 3                                # she is asked for one or two


# How her voice does a phrase, written inside the Japanese (the user's choice, by ear, 2026-12-23). Said to the model in talk.py, life.py and parts/days.py
VOICE = """ja carries tags for your voice, only these. Always one manner at the start, the one that fits: [teasing, amused] [calm, playfully scolding] [pouting, breathy] [shy, hesitant] [gentle, breathy] [sulky, quiet] [sleepy, breathy] [flustered, breathy] [playful, soft]. One sound between two phrases, never two together: [soft inhale] [soft exhale] [soft breathy sigh] [soft breathy giggle] [soft breathy chuckle] [pause]. Around the last phrase, every second time: <soft>..</soft>, rarely <whisper>..</whisper>. None in en or how."""
_ALOUD = re.compile(r"\[(?! *(?:none|note|move|face)\b) *[A-Za-z][A-Za-z ,'-]{1,50}\]|</?(?:soft|whisper|slow|fast|emphasis)>", re.I)
_MARK = re.compile('[\ue000-\uf8ff]')           # (a tag's place while the rest is cleaned)
_STUMP = re.compile(r"[\[<]/?[A-Za-z ,'-]*|(?:(?<![A-Za-z])[A-Za-z][A-Za-z ,'-]*)?[\]>]")        # (what is left of a broken one)


def bare(text):
    """a text for people: no tag of her voice, no bracket of a broken one"""
    return re.sub(r'\s{2,}', ' ', re.sub(r'[\[\]<>]', '', _ALOUD.sub(' ', text.replace('<3', '♥')))).strip()


def aloud(raw):
    """Japanese with tags -> (without any, with the good ones or None)"""
    tags = []

    def mark(m):
        tags.append(re.sub(r'\[ +', '[', m[0].lower())); return chr(0xe000 + len(tags) - 1)
    text = spoken_part(_STUMP.sub('', _SQUARE.sub('', _ALOUD.sub(mark, _MARK.sub('', raw)[:2000]))))
    text = re.sub(r'(?<=[^\x00-\x7f])\s+|\s+(?=[^\x00-\x7f])', '', text).strip()          # (no spaces in Japanese)
    ja = _MARK.sub('', text).strip()
    if not tags or not ja:
        return ja, None
    out, was, last = '', None, False                # was: the <tag> that is open; last: a [tag] stands right before
    for c in text:
        t = tags[ord(c) - 0xe000] if _MARK.match(c) else None
        if t is None:
            out += c; last = False
        elif t[0] == '[':
            out += '' if last else t; last = True
        elif t[1] == '/':
            if was == t[2:]:
                out += t; was = None
        elif not was:
            out += t; was = t[1:]
    return ja, out + (f'</{was}' if was else '')


_MANNER = {m: f for f, ms in {'[teasing, amused]': 'teasing smug happy', '[calm, playfully scolding]': 'angry', '[pouting, breathy]': 'pout bored crying', '[shy, hesitant]': 'shy', '[gentle, breathy]': 'love relaxed sad worried neutral',
                                      '[flustered, breathy]': 'surprised shocked', '[sleepy, breathy]': 'sleepy'}.items() for m in ms.split()}


def in_voice(said, face, rand=random):
    """The small model gives the sounds but forgets how a line begins (0 of 11, 2026-12-23): then the manner comes from the face she makes with it,
    and every second time the end is softer. The line, with `aloud`."""
    if not said or not said.get('ja'):
        return said
    text = said.get('aloud') or said['ja']
    first = re.match(r'(?:<\w+>)?(\[[^\]]+\])?', text)[1]
    if '<' not in text and (cut := re.match(r'(.+\[[^\]]+\])([^\[]+)$', text)) and rand.random() < 0.5:
        text = f'{cut[1]}<soft>{cut[2]}</soft>'
    if not first:
        text = _MANNER.get(face if face in _MANNER else _FACE.get(face, face), '[gentle, breathy]') + text
    return {**said, 'aloud': text}


def line(ja='', en='', how=''):
    """one line of hers, whatever the model mixed up or left out: {en, ja, how} (docs/architecture.md), or None if nothing is left. ja is plain, for
    everything that is read or kept; if it came with tags for her voice, `aloud` is the same words with them (only parts/voice.py reads it)."""
    (ja, tagged), en, how = aloud(ja), bare(spoken_part(en)), re.sub(r'[\[\]<>]', '', how)
    if ja and not is_ja(ja):                  # (English under the wrong name)
        ja, en = '', en or ja
    if en and is_ja(en) and not re.search(r'[A-Za-z]{2}', en):
        ja, en = ja or en, ''
    how = re.sub(r'\s+', ' ', how).strip(' |."')[:100]
    return {'en': en[:SAY_MOST], 'ja': ja[:SAY_MOST // 2], 'how': how, **({'aloud': tagged} if tagged and ja and len(ja) <= SAY_MOST // 2 else {})} if ja or en else None


def lines(text, last=True):
    """Her words -> [{en, ja, how}]: "ja: ... | en: ... | how: ..." and what small models make of it. last=False: more is still coming, so
    only the lines that are certainly whole."""
    out, now, ends = [], {}, False
    marks = list(_FIELD.finditer(text))
    before = text[:marks[0].start()] if marks else text if last else ''
    if before.strip(' \n|"-*'):                # (words without a name: Japanese or English)
        now['ja' if is_ja(before) else 'en'] = ' '.join(before.replace('|', ' ').split())
    for i, m in enumerate(marks):
        k = {'j': 'ja', 'e': 'en', 'h': 'how', 'v': 'how'}[m[1][0].lower()]
        v = text[m.end():marks[i + 1].start() if i + 1 < len(marks) else len(text)]
        if k in now or (k == 'ja' and now.get('how')):
            out.append(now); now = {}
        ends = '\n' in v
        now[k] = ' '.join((v if last or i + 1 < len(marks) else v.partition('\n')[0]).replace('|', ' ').split())
    if now and (last or (ends and {'ja', 'en', 'how'} <= set(now))):
        out.append(now)
    return [x for x in (line(**n) for n in out) if x][:LINES_MOST]


def read(spec, words, last=True):
    """what the model wrote (so far) -> (its orders as a dict, her lines, the facts it wants to keep)"""
    if got := from_text(words):
        said = lines(str(got.pop('say', '')))
        return got, said, []
    notes = [bare(n) for n in _NOTE.findall(words)]
    words = _NOTE.sub('\n', words)
    given = {}
    m = _TAG.match(words)
    if m and (got := tag(spec, m[1])) is not None:
        given, words = got, words[m.end():]
    return given, lines(words, last), notes


def from_text(words):
    """a call written as words, as in older personality files: act(action="dance", say="...") -> its input, or None"""
    m = re.fullmatch(r'\s*`*act\((.*)\)`*\s*', words, re.S)
    got = {k: json.loads(f'"{v}"') if '\n' not in v else v for k, v in re.findall(r'(\w+)\s*=\s*"((?:[^"\\]|\\["\\/bfnrt])*)"', m[1])} if m else None
    return got or None


def as_tags(text):
    """a personality whose examples are calls, act(action="greet", ..., say="Hi"), in the form she answers in now: [greet, happy] en: Hi"""
    def one(m):
        g = from_text(m[0])
        return f"[{g.get('action', 'none')}, {g.get('mood', 'neutral')}] en: {g['say']}" if g and g.get('say') else m[0]
    return re.sub(r'act\(.*\)', one, text)


# stage directions: how they begin, in the languages people are likely to use here. "(not that I care)" is something she says; "(sighs)" is not
_STAGE = re.compile(r"(?:(?:she|her|his|my|i|softly|quietly|slowly|gently|suddenly|slightly|nervously|awkwardly|still|then|a|an|the|long|short|small|little|soft|quiet|deep|awkward)\s+)*(?:(?:"
    r"sigh|look|glanc|smil|grin|laugh|giggl|chuckl|blush|paus|nod|shrug|wav|lean|cross|roll|tilt|shak|whisper|mutter|mumbl|cough|gasp|yawn|stretch|sniff|pout|frown|wink|turn|star(?=[ei])|gaz|huff|scoff|smirk|groan|hum|blink|twirl|walk|step|sit|"
    r"jump|hid|peek|point|adjust|avert|fold|tap|rais|lower|fidget|facepalm|snort|stutter|narrow|crouch|danc|climb|reach|pok|cling|hug|squint|swallow|exhal|inhal|breath|"
    r"seufz|lächel|kicher|gähn|soupir|suspir|sospir|sonr[íi]|sourit|rougi)(?:en|e|s|es|ed|d|t|ing|[dgmnpt]ing|[dgmnpt]ed|end|a|o)?\b(?!\s+(?:out|like)\b)|"
    r"(?:bites?|biting|clears|hops|hopping|flies|flying|stands|standing|silence|silent|beat|eyes?|cheeks?|voice|quiet|flustered|embarrassed|lacht|schaut|blickt|nickt|zuckt|rit|ríe)\b|ため息|笑|照|溜息|叹气|脸红)", re.I)
_EMPH = re.compile(r'\*{1,3}(?=\S)([^*\n]{1,160}?)(?<=\S)\*{1,3}')
_UNDER = re.compile(r'(?<!\w)_([^_\n]{1,120})_(?!\w)')
_PAREN = re.compile(r'[(（]([^()（）\n]{1,120})[)）]')
_SQUARE = re.compile(r'[\[【{<][^\]】}>\n]{0,160}[\]】}>]')


def spoken_part(words):
    """only what she says out loud: no tags, no *looks away*, no (sigh). One emphasised word (*really*) keeps the word."""
    stage = lambda t: bool(_STAGE.match(t.strip()))
    words = _SQUARE.sub(' ', words)
    star = lambda m: ' ' if stage(m[1]) or len(m[1].split()) > 3 else m[1]
    words = _UNDER.sub(star, _EMPH.sub(star, words))
    words = _PAREN.sub(lambda m: ' ' if stage(m[1]) else m[0], words)
    words = re.sub(r'(?<=\S)\*+|\*+(?=\S)', '', words)
    words = re.sub(r'[\[【{][^\]】}]{0,40}$', '', words)               # (a tag that was cut off)
    words = re.sub(r'\s+([,!?…]|\.(?!\.))', r'\1', re.sub(r'\s{2,}', ' ', words)).strip()
    return words[1:-1].strip() if len(words) > 2 and words[0] in '"“' and words[-1] in '"”' and not re.search(r'["“”]', words[1:-1]) else words


def orders(spec, given, window, can=None):
    """The model's tag as orders for act.js: ([(what, options)], problem). window(name) -> the class of an open window
    that may be named, or None. can: the actions that are possible right now (None: all). An option that an action doesn't take
    is left out, not refused: it changes nothing about the move."""
    if not isinstance(given, dict):
        return [], 'the input must be an object'
    given = {k: v for k, v in given.items() if v is not None and v != ''}
    mood, action, out = given.pop('mood', None), given.pop('action', None), []
    if mood is not None:
        if mood in (*spec['moods'], 'neutral'):  # (a face she doesn't have: no reason to lose her words)
            out.append(('set_mood', {'name': mood}))
    if action is None or action == 'none':
        return out, None
    allowed = [k for k in spec['actions'] if k not in SKIP and (can is None or k in can)]
    if action not in allowed:
        return [], (f'{action} is not possible right now' if action in spec['actions'] and action not in SKIP else 'there is no such move') + (f"; possible: {', '.join(allowed)}" if allowed else '')
    if action == 'visit' and str(given.get('to', 'active')).lower() != 'active' and 'go_to' in allowed:
        action = 'go_to'                         # (visit is always the window in use; another place is a go_to)
    takes = {o for o in spec['actions'][action] if o not in CODE_PICKS} | ({'to'} if action == 'go_to' else set())
    given = {k: v for k, v in given.items() if k in takes and not isinstance(v, (dict, list))}
    for k, fixed in (('to', PLACES + (SIDES if action == 'go_to' else ())), ('at', LOOKS + PLACES)):
        if k in given and str(given[k]).lower() not in fixed:
            cls = window(str(given[k]))
            if not cls and k == 'at':            # (looking nowhere in particular: at you)
                given[k] = 'you'; continue
            if not cls:
                return [], f'{k}: no such place or open window; there is {", ".join(fixed[:6])}, or an open window'
            given[k] = cls
        elif k in given:
            given[k] = str(given[k]).lower()
    if action == 'go_to' and 'to' in given:
        given['surface'] = given.pop('to')
    out.append((action, given))
    return out, None
