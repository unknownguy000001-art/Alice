"""The one tool the model gets: `act`, made from act.js's ACTIONS, VALUES and MOODS (the page sends them). It can do what
the menus can, nothing else: no shell, no files, no settings. One call moves her, sets her face and says her words, so an
answer needs one request, not two.

Names from the model are never trusted: a place is a fixed word or one of your open windows (never a private app's), and
act.js checks everything again and says why it refuses."""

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
    'to': 'a place: floor, bar (the top bar), active (the window the user is using), or the name of an app whose window is open; for go_to also left, right',
    'at': 'where to look: you (the user), cursor, left, right, up, down, a corner (top_right, bottom_left, ...), or a place as in `to`',
    'how': 'how to get down', 'seconds': 'how long', 'minutes': 'how long to sleep',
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


def tool(spec):
    """The tool definition, in the common OpenAI shape."""
    acts = {k: [o for o in v if o not in CODE_PICKS] + (['to'] if k == 'go_to' else []) for k, v in spec['actions'].items() if k not in SKIP}
    lines = [f"- {k}: {WHAT.get(k, k)}" + (f" [{', '.join(v)}]" if v else '') for k, v in acts.items()]
    props = {'say': {'type': 'string', 'description': 'What you say while you do it, in the user\'s language.'},
             'mood': {'type': 'string', 'enum': [*spec['moods'], 'neutral'], 'description': 'Your face for a few seconds.'},
             'action': {'type': 'string', 'enum': list(acts), 'description': 'What your body does.'}}
    for o in dict.fromkeys(o for v in acts.values() for o in v):
        want = spec['values'].get(o)
        p = {'type': 'string', 'enum': list(want)} if want and isinstance(want[0], str) else {'type': 'number'} if want else {'type': 'string'}
        props[o] = {**p, **({'description': ABOUT[o]} if o in ABOUT else {})}
    return {'type': 'function', 'function': {'name': 'act', 'description':
            'Move your body on the user\'s screen, change your face, or both. Put your words for this moment into `say`, not into a text beside the call. '
            'One action at a time: a new one replaces the one before. The result says whether you could start; the options an action takes are in brackets.\n'
            + '\n'.join(lines), 'parameters': {'type': 'object', 'properties': props, 'additionalProperties': False}}}


def orders(spec, given, window):
    """The model's input as orders for act.js: (say, [(what, options)], problem). window(name) -> the class of an open window
    that may be named, or None."""
    if not isinstance(given, dict):
        return '', [], 'the input must be an object'
    given = {k: v for k, v in given.items() if v is not None and v != ''}
    say, mood, action = given.pop('say', ''), given.pop('mood', None), given.pop('action', None)
    if not isinstance(say, str):
        return '', [], 'say must be a text'
    if any(isinstance(v, (dict, list)) for v in given.values()):
        return '', [], 'options must be plain values'
    out = []
    if mood is not None:
        if mood not in (*spec['moods'], 'neutral'):
            return say, [], 'mood must be one of ' + ', '.join([*spec['moods'], 'neutral'])
        out.append(('set_mood', {'name': mood}))
    if action is None:
        return (say, [], 'these options need an action') if given else (say.strip()[:SAY_MOST], out, None)
    if action not in spec['actions'] or action in SKIP:
        return say, [], 'action must be one of ' + ', '.join(k for k in spec['actions'] if k not in SKIP)
    wrong = [k for k in given if k in CODE_PICKS or k not in {'to', *(o for v in spec['actions'].values() for o in v)}]
    if wrong:
        return say, [], 'there is no option ' + ', '.join(repr(k)[:30] for k in wrong)
    for k, fixed in (('to', PLACES + (SIDES if action == 'go_to' else ())), ('at', LOOKS + PLACES)):
        if k in given and str(given[k]).lower() not in fixed:
            cls = window(str(given[k]))
            if not cls:
                return say, [], f'{k}: no such place or open window; there is {", ".join(fixed)}, or an open window'
            given[k] = cls
        elif k in given:
            given[k] = str(given[k]).lower()
    if action == 'go_to' and 'to' in given:
        given['surface'] = given.pop('to')
    out.append((action, given))
    return say.strip()[:SAY_MOST], out, None
