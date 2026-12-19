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


# Defaults that changed: (section, key, old default, new default). A user value still equal to the old
# default (never touched) moves to the new one; a value you chose stays.
CHANGED = [
    ('render', 'fps_idle', 10, 12),             # 2026-12-19: every rate divides 144 (the panel's refresh)
    ('life', 'life_fps', 20, 18),
    ('life', 'cursor_fps', 60, 72),             # 60 always ran at 72 (every 2nd refresh): now says so
    ('life', 'plugged_life_fps', 45, 48),       # likewise 45 ran at 48
    ('life', 'plugged_life_fps_min', 15, 16),
    ('physics', 'throw_scale', 0.8, 1.0),       # a throw leaves at the cursor's real speed
    ('behavior', 'climb_speed', 45, 0),         # 2026-12-20: 0 = the clip's own pace (no slipping on the wall)
]


def _migrate(lines, user, defaults):
    changed = []
    for sec, key, old, new in CHANGED:
        if (user.get(sec) or {}).get(key) != old:
            continue
        start = next((i for i, l in enumerate(lines) if (m := _SECTION.match(l)) and m.group(1) == sec), None)
        if start is None:
            continue
        end = next((i for i in range(start + 1, len(lines)) if _SECTION.match(lines[i])), len(lines))
        new_line = next((ls[0] for k, ls in defaults.get(sec, []) if k == key), f'{key} = {new!r}')
        for i in range(start + 1, end):
            if (m := _KEY.match(lines[i])) and m.group(1) == key:
                lines[i] = new_line
                changed.append(f'{sec}.{key}: {old} -> {new}')
                break
    return changed


def upgrade(path):
    """Add settings that are new in the defaults to the user's file, and move untouched values whose
    default changed (CHANGED). Returns what was added / changed."""
    try:
        text = open(path).read()
        user = tomllib.loads(text)
    except (OSError, tomllib.TOMLDecodeError):
        return []                                 # broken file: leave it alone (load() reports it)
    lines = text.splitlines()
    defaults = _default_lines()
    added = _migrate(lines, user, defaults)
    stamp = f'# added by Alice {datetime.date.today().isoformat()} (new setting)'
    for sec, keys in defaults.items():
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
        user.setdefault(sec, {})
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


def _toml_value(v):
    if isinstance(v, bool):
        return 'true' if v else 'false'
    if isinstance(v, (int, float)):
        return repr(v)
    if isinstance(v, str):
        return '"' + v.replace('\\', '\\\\').replace('"', '\\"') + '"'
    if isinstance(v, list):
        return '[' + ', '.join(_toml_value(x) for x in v) + ']'
    raise TypeError(f'cannot write {v!r}')


def set_value(section, key, value):
    """Change one setting in the user's file, keeping its comment and everything else as written (the
    settings window and the tray write through this; the file stays the source of truth)."""
    path = user_path()
    load()                                         # makes sure the file exists and has every key
    lines = open(path).read().splitlines()
    start = next((i for i, l in enumerate(lines) if (m := _SECTION.match(l)) and m.group(1) == section), None)
    if start is None:
        raise KeyError(section)
    end = next((i for i in range(start + 1, len(lines)) if _SECTION.match(lines[i])), len(lines))
    for i in range(start + 1, end):
        m = _KEY.match(lines[i])
        if m and m.group(1) == key:
            old = lines[i]
            rest = old[m.end():]
            # the value runs to a '#' that is not inside a string
            q, cut = None, len(rest)
            for j, ch in enumerate(rest):
                if q:
                    if ch == '\\':
                        continue
                    if ch == q:
                        q = None
                elif ch in '"\'':
                    q = ch
                elif ch == '#':
                    cut = j
                    break
            comment = rest[cut:]
            new = f'{old[:m.end()]} {_toml_value(value)}'
            if comment:                            # keep the comment in its column
                new = new.ljust(len(old) - len(comment) - 1) + ' ' + comment
            lines[i] = new
            tmp = path + '.tmp'
            with open(tmp, 'w') as f:
                f.write('\n'.join(lines) + '\n')
            os.replace(tmp, path)
            tomllib.loads(open(path).read())       # still valid TOML (raises otherwise)
            return
    raise KeyError(f'{section}.{key}')


def vrm_meta(path):
    """Title, author and licence fields from a .vrm's own metadata (VRM 0.x or 1.0); {} if unreadable."""
    import json, struct
    try:
        with open(path, 'rb') as f:
            head = f.read(20)
            if head[:4] != b'glTF':
                return {}
            j = json.loads(f.read(struct.unpack('<I', head[12:16])[0]))
    except (OSError, ValueError):
        return {}
    ext = j.get('extensions', {})
    if 'VRMC_vrm' in ext:
        m = ext['VRMC_vrm'].get('meta', {})
        return {'title': m.get('name') or '', 'author': ', '.join(m.get('authors') or [])}
    m = ext.get('VRM', {}).get('meta', {})
    return {'title': m.get('title') or '', 'author': m.get('author') or ''}


def models():
    """Every .vrm under models/: [(path relative to the repo, title, author)], sorted by path."""
    base = os.path.join(ROOT, 'models')
    out = []
    for d, _dirs, files in os.walk(base):
        for f in files:
            if f.lower().endswith('.vrm'):
                p = os.path.join(d, f)
                m = vrm_meta(p)
                junk = lambda v: not v or v.strip() in ('0', '-', 'unknown') or len(v.strip()) < 2   # noqa: E731
                title, author = m.get('title') or '', m.get('author') or ''
                out.append((os.path.relpath(p, ROOT), os.path.splitext(f)[0] if junk(title) else title, '' if junk(author) else author))
    return sorted(out)


def model_path(s):
    m = os.path.expanduser(s['avatar']['model'])
    return m if os.path.isabs(m) else os.path.join(ROOT, m)
