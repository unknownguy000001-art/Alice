"""Her reactions to what she notices: app/defaults/reactions.toml, with the user's ~/.config/alice/reactions.toml over
it. Checked here, so that a typo is a line in her log and that reaction is skipped; the page (web/js/react.js) gets the
list ready to use."""
import json, os, tomllib

from . import settings as cfg

DEFAULTS = os.path.join(cfg.ROOT, 'app', 'defaults', 'reactions.toml')
EVENTS = {'app', 'opened', 'closed', 'workspace', 'switching', 'long', 'away', 'charger', 'battery', 'heat', 'time', 'media', 'song', 'notification',
          'muted', 'volume'}
MOODS = {'happy', 'smug', 'teasing', 'pout', 'angry', 'shy', 'love', 'surprised', 'shocked', 'worried', 'sad', 'crying', 'bored', 'sleepy', 'relaxed', 'tired'}
ACTIONS = {'gesture': 'gesture', 'emote': 'emote', 'greet': 'greet', 'react': 'poke', 'dance': 'dance'}     # clip action: its state
LOOKS = {'window', 'notification', 'you', 'cursor', 'left', 'right', 'up', 'down'}
NUMBERS = {'mood_seconds': (0.5, 60), 'mood_level': (0, 1), 'look_seconds': (0.5, 30), 'cooldown': (0, 86400), 'keep': (0, 86400), 'then_after': (0.5, 30)}
SOUNDS = {'chime', 'poke', 'head_pat', 'picked_up', 'landing', 'muted', 'unmuted', 'welcome_back', 'charger'}
FIELDS = {'on', 'value', 'at_least', 'mood', 'clip', 'then', 'look', 'line', 'sound', 'urgent', 'off', *NUMBERS}
TEMPLATE = '''# Your changes to her reactions. What each field means, and every reaction there is:
#   {defaults}
# A [name] from there changes only the fields given here; off = true switches it off; a new name adds a reaction.
# Examples (take away the # to use one):

# [window_opened]
# off = true              # she doesn't look at new windows

# [late]
# line = ""               # she yawns at 22:00, but says nothing

# [back_quickly]          # a new one: a smile when you are back after a short while
# on = "away"
# value = false
# at_least = {{ gone_s = 60 }}
# mood = "happy"
# cooldown = 300
'''


def user_path():
    return os.path.join(os.path.dirname(cfg.user_path()), 'reactions.toml')


def make_user_file():
    """Your own file, with how it works and a few examples (once; never overwritten)."""
    p = user_path()
    if not os.path.exists(p):
        os.makedirs(os.path.dirname(p), mode=0o700, exist_ok=True)
        with open(p, 'w') as f:
            f.write(TEMPLATE.format(defaults=DEFAULTS))
    return p


def _lines():
    with open(os.path.join(cfg.ROOT, 'app', 'defaults', 'messages.json')) as f:
        m = json.load(f)
    return {k for lang in ('en', 'ja') for k in m.get(lang, {})} & set(m.get('en', {})) & set(m.get('ja', {}))


def check(name, r, clips, lines):
    """The reaction as the page uses it, or why not (a text)."""
    if not isinstance(r, dict):
        return f'[{name}] should be a section'
    odd = set(r) - FIELDS
    if odd:
        return f'[{name}]: unknown field {sorted(odd)[0]!r}'
    if r.get('on') not in EVENTS:
        return f'[{name}]: on = {r.get("on")!r} is not something she notices ({", ".join(sorted(EVENTS))})'
    out = {'name': name, 'on': r['on'], 'urgent': bool(r.get('urgent', False)), 'cooldown': 60, 'keep': 0}
    if 'value' in r:
        out['value'] = r['value']
    if 'at_least' in r:
        a = r['at_least']
        if not isinstance(a, dict) or not all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in a.values()):
            return f'[{name}]: at_least should look like {{ gone_s = 300 }}'
        out['at_least'] = a
    for k, (lo, hi) in NUMBERS.items():
        if k in r:
            v = r[k]
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not lo <= v <= hi:
                return f'[{name}]: {k} should be a number from {lo} to {hi}'
            out[k] = v
    if 'mood' in r:
        if r['mood'] not in MOODS:
            return f'[{name}]: mood {r["mood"]!r} is not one of {", ".join(sorted(MOODS))}'
        out['mood'] = r['mood']
    for field in ('clip', 'then'):
        if r.get(field):
            action, _, label = (x.strip() for x in str(r[field]).partition(':'))
            if action not in ACTIONS:
                return f'[{name}]: {field} should start with one of {", ".join(ACTIONS)}'
            have = dict(clips(ACTIONS[action]))
            if label and label not in have:
                return f'[{name}]: there is no clip "{label}" for {action}'
            out[field] = [action, label] if not label or have[label] else None       # (its file is not there: no clip)
            if label and not have[label]:
                out['missing'] = label
    if r.get('sound'):
        if r['sound'] not in SOUNDS:
            return f'[{name}]: sound should be one of {", ".join(sorted(SOUNDS))}'
        out['sound'] = r['sound']
    if r.get('look'):
        if r['look'] not in LOOKS:
            return f'[{name}]: look should be one of {", ".join(sorted(LOOKS))}'
        out['look'] = r['look']
    if r.get('line'):
        if r['line'] not in lines:
            return f'[{name}]: there is no line "{r["line"]}" (English and Japanese) in messages.json'
        out['line'] = r['line']
    return out


def load(clips):
    """([reactions], [problems]). clips(state) -> [(label, is its file there)]."""
    problems, merged = [], {}
    for path in (DEFAULTS, user_path()):
        if not os.path.exists(path):
            continue
        try:
            with open(path, 'rb') as f:
                data = tomllib.load(f)
        except (OSError, tomllib.TOMLDecodeError) as e:
            problems.append(f'{path}: {e}')
            continue
        for name, r in data.items():
            if isinstance(r, dict) and isinstance(merged.get(name), dict):
                merged[name] = {**merged[name], **r}
            else:
                merged[name] = r
    lines, out = _lines(), []
    for name, r in merged.items():
        if isinstance(r, dict) and r.get('off'):
            continue
        got = check(name, r, clips, lines)
        if isinstance(got, str):
            problems.append(got)
        else:
            out.append(got)
    return out, problems
