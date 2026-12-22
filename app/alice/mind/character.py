"""Which personality she has. Your files are private and stay as you wrote them: nothing here changes, copies or prints their text.

    ~/.config/alice/personality.md             yours, used when [mind] personality is ""; its name is the last word of its first heading
    ~/.config/alice/personality-<name>.md      others; [mind] personality = "<name>" (tools/mindalice personality <name>)
    app/defaults/personality.md                the neutral example, if you have none

Each has its own memory: ~/.local/share/alice/memory-<name>.db (store.py)."""
import os, re
from collections import namedtuple

from .. import settings as cfg

DEFAULT = os.path.join(cfg.ROOT, 'app', 'defaults', 'personality.md')
Character = namedtuple('Character', 'key name path')          # key: for files and settings; name: how she is called


def heading(path):
    """the last word of the first heading: '# Personality: Mira' -> 'Mira'"""
    try:
        with open(path, encoding='utf-8') as f:
            text = re.sub(r'<!--.*?-->', '', f.read(20_000), flags=re.S)
    except (OSError, UnicodeDecodeError):
        return ''
    m = re.search(r'^#\s+(.+)$', text, re.M)
    w = re.findall(r'\w+', m[1]) if m else []
    return w[-1] if w else ''


def slug(name):
    return re.sub(r'[^\w-]', '', name.lower())[:40]


def all_of_them():
    """{key: Character}; your personality.md first"""
    got, own = {}, os.path.join(cfg.CONFIG_DIR, 'personality.md')
    named = {}
    try:
        for f in sorted(os.listdir(cfg.CONFIG_DIR)):
            if m := re.fullmatch(r'personality-([\w-]{1,40})\.md', f):
                named[slug(m[1])] = os.path.join(cfg.CONFIG_DIR, f)
    except OSError:
        pass
    if os.path.exists(own):
        n = heading(own) or 'mine'
        key = slug(n) if slug(n) not in named else 'mine'
        got[key] = Character(key, n, own)
    got.update({k: Character(k, heading(p) or k, p) for k, p in named.items()})
    return got or {'example': Character('example', heading(DEFAULT), DEFAULT)}


def current(settings):
    """the one she has now; an unknown name counts as none"""
    there = all_of_them()
    return there.get(slug(str((settings.get('mind') or {}).get('personality', '')))) or next(iter(there.values()))


def text(who):
    """her character for the model, without the <!-- notes --> that are only for you"""
    with open(who.path, encoding='utf-8') as f:
        return re.sub(r'<!--.*?-->\n?', '', f.read(), flags=re.S).strip()
