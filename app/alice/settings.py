"""Settings: app/defaults/settings.toml merged with the user's ~/.config/alice/settings.toml.

The user file starts as a copy of the defaults. Settings added in later versions are written into the
user's file (with their comment, the user's own values and comments untouched), so the file always shows
every setting. Unknown keys and wrongly typed values are reported and ignored, so a typo never stops her
from starting."""
import datetime, os, re, shutil, tomllib

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULTS = os.path.join(ROOT, 'app', 'defaults', 'settings.toml')
CONFIG_DIR = os.path.join(os.environ.get('XDG_CONFIG_HOME') or os.path.expanduser('~/.config'), 'alice')
STATE_DIR = os.path.join(os.environ.get('XDG_STATE_HOME') or os.path.expanduser('~/.local/state'), 'alice')


def user_path():
    return os.environ.get('ALICE_SETTINGS') or os.path.join(CONFIG_DIR, 'settings.toml')


def _merge(base, user, path, errors):
    for k, v in user.items():
        where = f'{path}{k}'
        if k not in base:
            errors.append(f'unknown setting {where}')
        elif isinstance(base[k], dict):
            if isinstance(v, dict):
                _merge(base[k], v, where + '.', errors)
            else:
                errors.append(f'{where} should be a [section]')
        else:
            want = type(base[k])
            if want is float and isinstance(v, int) and not isinstance(v, bool):
                v = float(v)
            elif want is int and isinstance(v, float):
                pass                      # numbers are interchangeable; keep the float
            elif not isinstance(v, want) or (want is int and isinstance(v, bool)):
                errors.append(f'{where} should be {want.__name__}, got {v!r}')
                continue
            base[k] = v


_SECTION = re.compile(r'^\s*\[([A-Za-z0-9_]+)\]')
_KEY = re.compile(r'^\s*([A-Za-z0-9_]+)\s*=')


def _default_lines():
    """{section: [(key, [lines])]} from the defaults file: each key's line plus its continuation
    comment lines (comment-only lines right after it, indented)."""
    out, sec, last = {}, None, None
    for line in open(DEFAULTS).read().splitlines():
        m = _SECTION.match(line)
        if m:
            sec = m.group(1); out.setdefault(sec, []); last = None
            continue
        k = _KEY.match(line)
        if k and sec:
            last = [line]; out[sec].append((k.group(1), last))
        elif last is not None and line.startswith(' ') and line.strip().startswith('#'):
            last.append(line)
        else:
            last = None
    return out


def upgrade(path):
    """Add settings that are new in the defaults to the user's file. Returns the added 'section.key's."""
    try:
        text = open(path).read()
        user = tomllib.loads(text)
    except (OSError, tomllib.TOMLDecodeError):
        return []                                 # broken file: leave it alone (load() reports it)
    lines = text.splitlines()
    added = []
    stamp = f'# added by Alice {datetime.date.today().isoformat()} (new setting)'
    for sec, keys in _default_lines().items():
        have = user.get(sec)
        missing = [(k, ls) for k, ls in keys if not isinstance(have, dict) or k not in have]
        if not missing:
            continue
        new = [stamp] + [l for _k, ls in missing for l in ls]
        if not isinstance(have, dict):            # a whole new section: append it
            lines += ['', f'[{sec}]'] + new
        else:                                     # after the section's last non-blank line
            start = next(i for i, l in enumerate(lines) if (m := _SECTION.match(l)) and m.group(1) == sec)
            end = next((i for i in range(start + 1, len(lines)) if _SECTION.match(lines[i])), len(lines))
            while end > start + 1 and not lines[end - 1].strip():
                end -= 1
            lines[end:end] = new
        added += [f'{sec}.{k}' for k, _ls in missing]
    if added:
        backup = path + '.before-upgrade'
        if not os.path.exists(backup):
            shutil.copyfile(path, backup)
        tmp = path + '.tmp'
        with open(tmp, 'w') as f:
            f.write('\n'.join(lines) + '\n')
        os.replace(tmp, path)
    return added


def load():
    """Returns (settings dict, list of problems). New settings are first added to the user's file
    (see upgrade); what was added is in `load.added` for the caller to log."""
    load.added = []
    with open(DEFAULTS, 'rb') as f:
        s = tomllib.load(f)
    errors = []
    p = user_path()
    if not os.path.exists(p):
        os.makedirs(os.path.dirname(p), mode=0o700, exist_ok=True)
        shutil.copyfile(DEFAULTS, p)
    else:
        load.added = upgrade(p)
    try:
        with open(p, 'rb') as f:
            _merge(s, tomllib.load(f), '', errors)
    except (OSError, tomllib.TOMLDecodeError) as e:
        errors.append(f'{p}: {e} (using defaults)')
    return s, errors


def model_path(s):
    m = os.path.expanduser(s['avatar']['model'])
    return m if os.path.isabs(m) else os.path.join(ROOT, m)
