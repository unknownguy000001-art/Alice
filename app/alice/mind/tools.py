"""What the model may do: name one of act.js's ACTIONS and MOODS (the page sends them) in a tag before its words, "[climb firefox,
happy] Up I go." It can do what the menus can, nothing else: no shell, no files, no settings. Plain words with a tag, not a JSON call
(2026-12-22): she talks more freely that way, answers sooner, and it takes 600 tokens less.

Names from the model are never trusted: a place is a fixed word or one of your open windows (never a private app's), and
act.js checks everything again and says why it refuses."""

import json, re

SKIP = {'say'}                                # her words are the tool's own `say`
CODE_PICKS = {'clip', 'text', 'line', 'surface'}    # not offered: clips are picked by code; go_to's surface comes from `to`; text and line belong to `say`
WHAT = {
    'rest': 'do nothing for a moment', 'stand': 'stand idle', 'stroll': 'walk a little way', 'gesture': 'look around, stretch',
    'emote': 'do something cute', 'greet': 'wave', 'react': 'react as if poked', 'dance': 'one dance', 'sit': 'sit down where you are',
    'sitfloor': 'sit on the floor', 'dangle': 'sit on the bottom edge of the screen', 'lie': 'lie down on the window you are on',
    'lean': "lean on a window's or the screen's side", 'peek': 'hide behind a side and peek out', 'sleep': 'sit down and sleep', 'wake': 'wake up',
    'holdhand': 'come to the cursor and hold out a hand', 'jump': 'jump to another window in reach', 'climb': 'climb a window and get onto it',
    'climbdown': 'get down a wall', 'hang': 'hang from an edge', 'fly': 'fly around, or to a place', 'visit': 'sit on the window the user is using',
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
    return ', '.join(k + (f' ({WHAT[k]})' if k in WHAT else '') for k in spec['actions'] if k not in SKIP | {'rest', 'react', 'wake', 'climbdown'})


# --- what the model wrote: "[move, face] words", perhaps a last line "[note: ...]" ---
_MOVES = {'wave': 'greet', 'waves': 'greet', 'hide': 'peek', 'walk': 'stroll', 'stretch': 'gesture', 'think': 'gesture', 'look around': 'gesture', 'sit down': 'sit', 'lie down': 'lie', 'lay': 'lie', 'go to': 'go_to', 'climb down': 'climbdown',
          'sit on floor': 'sitfloor', 'sit floor': 'sitfloor', 'hold hand': 'holdhand', 'hold hands': 'holdhand', 'nap': 'sleep', 'hop': 'jump', 'poke': 'react', 'come': 'visit'}
_FACES = {'surprised': 'shy embarrassed flustered shocked confused startled blushing nervous', 'happy': 'excited amused playful smug proud smile smiling cheerful warm teasing curious confident', 'relaxed': 'calm content gentle soft thoughtful serious',
          'angry': 'annoyed irritated pouting grumpy defensive indignant', 'sad': 'worried concerned hurt lonely quiet', 'tired': 'sleepy bored exhausted'}
_FACE = {w: f for f, ws in _FACES.items() for w in ws.split()}
_NOTE = re.compile(r'[\[(]\s*note\s*:\s*([^\])\n]{3,200})[\])]?', re.I)
_TAG = re.compile(r'\s*[\[(<{]([^\])>}\n]{1,80})[\])>}]\s*')


def tag(spec, inner):
    """'climb firefox, happy' -> {'action': 'climb', 'to': 'firefox', 'mood': 'happy'}; None if it is no tag at all"""
    given, known = {}, False
    for part in re.split(r'[,|/;]', inner.lower()):
        part = re.sub(r'^(move|face|mood|action)\s*[:=]\s*', '', part.strip().strip('"\'` '))
        if part in ('', 'none', 'no move', '-', 'nothing'):
            known = known or part != ''
            continue
        if part in spec['moods'] or part == 'neutral' or part in _FACE:
            given.setdefault('mood', _FACE.get(part, part)); known = True; continue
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
        elif more and ('to' in spec['actions'][move] or move in ('go_to', 'visit')):
            given['to'] = more
    return given if known else None


def read(spec, words):
    """what the model wrote -> (its orders as a dict with 'say', the facts it wants to keep)"""
    if got := from_text(words):
        return got, []
    notes = [n.strip() for n in _NOTE.findall(words)]
    words = _NOTE.sub(' ', words)
    given = {}
    m = _TAG.match(words)
    if m and (got := tag(spec, m[1])) is not None:
        given, words = got, words[m.end():]
    return {**given, 'say': words}, notes


def from_text(words):
    """a call written as words, as in older personality files: act(action="dance", say="...") -> its input, or None"""
    m = re.fullmatch(r'\s*`*act\((.*)\)`*\s*', words, re.S)
    got = {k: json.loads(f'"{v}"') if '\n' not in v else v for k, v in re.findall(r'(\w+)\s*=\s*"((?:[^"\\]|\\["\\/bfnrt])*)"', m[1])} if m else None
    return got or None


def as_tags(text):
    """a personality whose examples are calls, act(action="greet", ..., say="Hi"), in the form she answers in now: [greet, happy] Hi"""
    def one(m):
        g = from_text(m[0])
        return f"[{g.get('action', 'none')}, {g.get('mood', 'neutral')}] {g['say']}" if g and g.get('say') else m[0]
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
    words = re.sub(r'\s+([,.!?…])', r'\1', re.sub(r'\s{2,}', ' ', words)).strip()
    return words[1:-1].strip() if len(words) > 2 and words[0] in '"“' and words[-1] in '"”' and not re.search(r'["“”]', words[1:-1]) else words


def orders(spec, given, window, can=None):
    """The model's input as orders for act.js: (say, [(what, options)], problem). window(name) -> the class of an open window
    that may be named, or None. can: the actions that are possible right now (None: all). An option that an action doesn't take
    is left out, not refused: it changes nothing about the move."""
    if not isinstance(given, dict):
        return '', [], 'the input must be an object'
    given = {k: v for k, v in given.items() if v is not None and v != ''}
    say, mood, action = given.pop('say', ''), given.pop('mood', None), given.pop('action', None)
    if not isinstance(say, str):
        return '', [], 'say must be a text'
    say, out = spoken_part(say)[:SAY_MOST], []
    if mood is not None:
        if mood in (*spec['moods'], 'neutral'):  # (a face she doesn't have: no reason to lose her words)
            out.append(('set_mood', {'name': mood}))
    if action is None or action == 'none':
        return say, out, None
    allowed = [k for k in spec['actions'] if k not in SKIP and (can is None or k in can)]
    if action not in allowed:
        return say, [], (f'{action} is not possible right now' if action in spec['actions'] and action not in SKIP else 'there is no such move') + (f"; possible: {', '.join(allowed)}" if allowed else '')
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
                return say, [], f'{k}: no such place or open window; there is {", ".join(fixed[:6])}, or an open window'
            given[k] = cls
        elif k in given:
            given[k] = str(given[k]).lower()
    if action == 'go_to' and 'to' in given:
        given['surface'] = given.pop('to')
    out.append((action, given))
    return say, out, None
