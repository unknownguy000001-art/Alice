"""Her ready-made lines and surprises, app/defaults/days.json: for when the model is slow, not there or used up. Each line is {ja, en, how},
so the voice has them made ahead of time and they are said at once."""
import json, os, random

from .. import settings as cfg

try:
    with open(os.path.join(cfg.ROOT, 'app', 'defaults', 'days.json'), encoding='utf-8') as _f:
        DAYS = json.load(_f)
except (OSError, ValueError):                    # (a broken file: she only has fewer words)
    DAYS = {}
_said = {}


def one(*path, rand=random):
    """a line from DAYS['lines'], another one than the last times: one('again'), one('wants', 'pat', '1'). None: there is none"""
    x = DAYS.get('lines', {})
    for k in path:
        x = x.get(k, {}) if isinstance(x, dict) else {}
    if not isinstance(x, list) or not x:
        return None
    was = _said.setdefault(path, [])
    i = rand.choice([i for i in range(len(x)) if i not in was] or [i for i in range(len(x)) if i != was[-1]] or [0])
    _said[path] = [*was, i][-max(1, len(x) - 1):]
    return dict(x[i])
