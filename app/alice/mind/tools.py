"""The one tool the model gets: `act`, made from act.js's ACTIONS, VALUES and MOODS (the page sends them). It can do what
the menus can, nothing else: no shell, no files, no settings. One call moves her, sets her face and says her words, so an
answer needs one request, not two.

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
ABOUT = {
    'to': 'floor, bar (top bar), active (the window they use) or an open app; go_to also left, right',
    'at': 'you (the user), cursor, left, right, up, down, a corner (top_right, ...) or a place as in `to`',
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


def tool(spec, can=None, must=False):
    """The tool definition, in the common OpenAI shape. can: only these actions (what her body can do right now; None: all of
    them, empty: words and a face only). must: she has to pick one. The action comes first, so that her words follow it."""
    acts = {k: [o for o in v if o not in CODE_PICKS] + (['to'] if k == 'go_to' else []) for k, v in spec['actions'].items() if k not in SKIP and (can is None or k in can)}
    lines = [f"- {k}: {WHAT.get(k, k)}" + (f" [{', '.join(v)}]" if v else '') for k, v in acts.items()]
    props = {'action': {'type': 'string', 'enum': list(acts), 'description': 'What your body really does now.' + ('' if must else ' Leave it out if you only talk.')}} if acts else {}
    props['mood'] = {'type': 'string', 'enum': [*spec['moods'], 'neutral'], 'description': 'Your face.'}
    for o in dict.fromkeys(o for v in acts.values() for o in v):
        want = spec['values'].get(o)
        p = {'type': 'string', 'enum': list(want)} if want and isinstance(want[0], str) else {'type': 'number'} if want else {'type': 'string'}
        props[o] = {**p, **({'description': ABOUT[o]} if o in ABOUT else {})}
    props['say'] = {'type': 'string', 'description': 'What you say, fitting the action you picked.' if acts else 'What you say.'}
    return {'type': 'function', 'function': {'name': 'act', 'description':
            ('Answer: words, a face, and one action of your body. Your actions right now, with their options in brackets:\n' + '\n'.join(lines)) if acts else 'Answer: words and a face. You make no move this time.',
            'parameters': {'type': 'object', 'properties': props, 'required': ['action', 'say'] if must and acts else ['say'], 'additionalProperties': False}}}


def from_text(words):
    """a call that a small model wrote as words, like the examples show it: act(action="dance", say="...") -> its input, or None"""
    m = re.fullmatch(r'\s*`*act\((.*)\)`*\s*', words, re.S)
    got = {k: json.loads(f'"{v}"') if '\n' not in v else v for k, v in re.findall(r'(\w+)\s*=\s*"((?:[^"\\]|\\["\\/bfnrt])*)"', m[1])} if m else None
    return got or None


def spoken_part(words):
    """her words without *stage directions*: a move is made, not told"""
    return re.sub(r'\s{2,}', ' ', re.sub(r'\*[^*\n]{1,80}\*', ' ', words)).strip()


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
