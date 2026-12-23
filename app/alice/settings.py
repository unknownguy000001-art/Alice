"""Settings: app/defaults/settings.toml merged with the user's ~/.config/alice/settings.toml.

The user file starts as a copy of the defaults. Settings added in later versions are written into the
user's file (with their comment, the user's own values and comments untouched), so the file always shows
every setting. Unknown keys and wrongly typed values are reported and ignored, so a typo never stops her
from starting."""
import datetime, json, math, os, re, shutil, struct, tomllib

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULTS = os.path.join(ROOT, 'app', 'defaults', 'settings.toml')
CONFIG_DIR = os.path.join(os.environ.get('XDG_CONFIG_HOME') or os.path.expanduser('~/.config'), 'alice')
DATA_DIR = os.path.join(os.environ.get('XDG_DATA_HOME') or os.path.expanduser('~/.local/share'), 'alice')      # her memory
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
                errors.append(f'{where} should be {want.__name__}' + ('' if k.startswith('private_') else f', got {v!r}'))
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


# Defaults that changed: (section, key, old default, new default[, only while this still stands in its comment]). A user value still equal to the old
# default (never touched) moves to the new one; a value you chose stays.
CHANGED = [
    ('render', 'fps_idle', 10, 12),             # 2026-12-19: every rate divides 144 (the panel's refresh)
    ('life', 'life_fps', 20, 18),
    ('life', 'cursor_fps', 60, 72),             # 60 always ran at 72 (every 2nd refresh): now says so
    ('life', 'plugged_life_fps', 45, 48),       # likewise 45 ran at 48
    ('life', 'plugged_life_fps_min', 15, 16),
    ('life', 'idle_switch_time', 10.0, 28.0),       # 2026-12-23: long, calm ways of standing
    ('life', 'idle_transition_time', 1.0, 1.6),
    ('physics', 'throw_scale', 0.8, 1.0),       # a throw leaves at the cursor's real speed
    ('behavior', 'climb_speed', 45, 0),         # 2026-12-20: 0 = the clip's own pace (no slipping on the wall)
    ('awareness', 'private_titles', ['\\bbank(ing)?\\b', 'paypal', 'private browsing', 'incognito', 'inkognito', 'privater? (modus|tab|fenster)'], ['\\bbank(ing)?\\b', 'paypal', 'private browsing', 'incognito', 'inkognito', 'privater? (modus|tab|fenster)', '\\bbanque\\b', 'navigation privée']),     # 2026-12-20: French
    ('awareness', 'private_titles', ['\\bbank(ing)?\\b', 'paypal', 'private browsing', 'incognito', 'inkognito', 'privater? (modus|tab|fenster)', '\\bbanque\\b', 'navigation privée'],
     ['\\bbank(ing)?\\b', 'paypal', 'private browsing', 'incognito', 'inkognito', 'privater? (modus|tab|fenster)', '\\bbanque\\b', 'navigation privée', '\\w+bank\\b|sparkasse|raiffeisen|revolut|\\bn26\\b|crédit (agricole|mutuel)|kontostand', '\\b(gmail|outlook|proton ?mail|hotmail|yahoo mail|gmx|tuta(nota)?|webmail|inbox|posteingang|boîte de réception)\\b', '\\b(whatsapp|telegram|messenger|discord|slack|google messages|direct messages?|direktnachrichten|messaging)\\b', '\\b(bitwarden|1password|proton pass|lastpass|dashlane)\\b']),     # 2026-12-23: mail, messages, more banks
    ('mind', 'provider', 'off', 'auto', 'who answers: "off", "fake"'),        # 2026-12-23: once; "off" is a choice you may make again
    ('mind', 'talk_first', 2, 8, 'up to 6'),    # ... together with her reactions to your screen
    ('awareness', 'private_apps', ['org\\.keepassxc\\.KeePassXC', 'keepassxc', '(com\\.)?bitwarden.*', '1password', 'proton-?pass', 'enpass', 'org\\.gnome\\.(seahorse|World\\.Secrets).*', 'org\\.kde\\.kwalletmanager.*', '.*pinentry.*', 'gcr-prompter', '.*polkit.*'],
     ['org\\.keepassxc\\.KeePassXC', 'keepassxc', '(com\\.)?bitwarden.*', '1password', 'proton-?pass', 'enpass', 'org\\.gnome\\.(seahorse|World\\.Secrets).*', 'org\\.kde\\.kwalletmanager.*', '.*pinentry.*', 'gcr-prompter', '.*polkit.*', '(.*\\.)?(thunderbird|betterbird|geary|evolution|mailspring|protonmail.*|proton-mail|tutanota.*|kmail2?)', '(.*\\.)?(signal|signal-desktop|telegram.*|whatsapp.*|zapzap|element.*|discord|vesktop|webcord|legcord|slack|fluffychat|fractal|teams-for-linux|session|threema.*|wechat|viber.*)']),
]


# Settings that are gone. upgrade() takes them out of your file (after handing their values on), load() ignores them quietly.
RETIRED = {('sound', k) for k in ('picked_up', 'head_pat', 'poke', 'landing', 'chime')}   # 2026-12-21: per-action sound choices


def _retire(lines, user):
    """Hand on the values of RETIRED settings still in the user's file (the old sound switches: a false one becomes
    mode off in sound_choices.toml), then remove their lines. Returns what was removed."""
    gone = {f'{sec}.{key}': user[sec][key] for sec, key in RETIRED if isinstance(user.get(sec), dict) and key in user[sec]}
    if not gone:
        return []
    from . import sound
    try:
        sound.migrate_switches({k.split('.', 1)[1]: v for k, v in gone.items() if k.startswith('sound.')})
    except OSError:
        return []                                 # not handed on: keep the lines for the next start
    sec, skip, keep = None, False, []
    for line in lines:
        if (m := _SECTION.match(line)):
            sec, skip = m.group(1), False
        elif (k := _KEY.match(line)):
            skip = (sec, k.group(1)) in RETIRED
        elif not (line.startswith(' ') and line.strip().startswith('#')):
            skip = False
        if not (sec and skip):
            keep.append(line)
    lines[:] = keep
    return [f'{k}: retired' for k in sorted(gone)]


def _migrate(lines, user, defaults):
    changed = []
    for sec, key, old, new, *only in CHANGED:
        if (user.get(sec) or {}).get(key) != old:
            continue
        start = next((i for i, l in enumerate(lines) if (m := _SECTION.match(l)) and m.group(1) == sec), None)
        if start is None:
            continue
        end = next((i for i in range(start + 1, len(lines)) if _SECTION.match(lines[i])), len(lines))
        new_line = next((ls[0] for k, ls in defaults.get(sec, []) if k == key), f'{key} = {new!r}')
        for i in range(start + 1, end):
            if (m := _KEY.match(lines[i])) and m.group(1) == key:
                if only and only[0] not in lines[i]:       # (moved on before, and this value is your choice)
                    break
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
    added = _retire(lines, user) + _migrate(lines, user, defaults)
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
            user = tomllib.load(f)
        for sec, key in RETIRED:
            if isinstance(user.get(sec), dict):
                user[sec].pop(key, None)
        _merge(s, user, '', errors)
    except (OSError, tomllib.TOMLDecodeError) as e:
        errors.append(f'{p}: {e} (using defaults)')
    load.shared = {(sec, k): s[sec][k] for sec, k in PER_MODEL}
    try:
        for_model(s)
    except (OSError, ValueError) as e:
        errors.append(f'{model_choices_path()}: {e} (using the values of settings.toml)')
    return s, errors


# --- settings kept for each model: model_choices.toml next to settings.toml, whose own values are for models without a choice ---
PER_MODEL = [('life', 'hair_weight'), ('life', 'clothes_weight'), ('life', 'breeze')]


def model_choices_path():
    return os.path.join(os.path.dirname(user_path()), 'model_choices.toml')


def model_choices():
    """{model: {key: number}} ({} if there is none). OSError, ValueError (broken)."""
    try:
        with open(model_choices_path(), 'rb') as f:
            t = tomllib.load(f)
    except FileNotFoundError:
        return {}
    keys = {k for _s, k in PER_MODEL}
    return {m: {k: float(v) for k, v in c.items() if k in keys and isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)}
            for m, c in t.items() if isinstance(c, dict)}


def for_model(s):
    """Put the choices for the model in `s` (avatar.model) into `s`."""
    mine = {}
    try:
        mine = model_choices().get(s['avatar']['model'], {})
    finally:
        for sec, k in PER_MODEL:
            s[sec][k] = mine.get(k, load.shared[(sec, k)])


def _choose_for_model(model, values):
    t = model_choices()                            # (a broken file is not overwritten: ValueError)
    t.setdefault(model, {}).update(values)
    p = model_choices_path()
    with open(p + '.tmp', 'w') as f:
        f.write('# How heavy hair and clothes are and how much breeze there is, for each model (settings panel, Life tab).\n')
        for m, c in sorted(t.items()):
            f.write(f'\n[{_toml_value(m)}]\n' + ''.join(f'{k} = {_toml_value(v)}\n' for k, v in c.items()))
    os.replace(p + '.tmp', p)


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


def defaults():
    with open(DEFAULTS, 'rb') as f:
        return tomllib.load(f)


# lists of regular expressions (app names, page addresses): a broken one is refused
PATTERNS = {('dance', 'apps'), ('hide', 'video_sites'), ('hide', 'always_apps'), ('hide', 'never_apps'), ('hide', 'game_apps'),
            ('awareness', 'private_apps'), ('awareness', 'private_titles')}


def coerce(section, key, value, base=None):
    """`value` as the type this setting has in the defaults; raises KeyError / ValueError with a reason to show."""
    base = base or defaults()
    if key not in base.get(section, {}) or isinstance(base[section][key], dict):
        raise KeyError(f'{section}.{key}')
    want = base[section][key]
    if isinstance(want, bool):
        if not isinstance(value, bool):
            raise ValueError('must be on or off')
        return value
    if isinstance(want, (int, float)):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise ValueError('must be a number')
        if isinstance(want, int):                  # (a whole number stays one; a fraction you want is kept)
            return int(value) if float(value).is_integer() else round(value, 4)
        return round(float(value), 4)
    if isinstance(want, list):
        if not isinstance(value, list) or not all(isinstance(x, str) for x in value):
            raise ValueError('must be a list of words')
        out = list(dict.fromkeys(x.strip() for x in value if x.strip()))
        if (section, key) in PATTERNS:
            for x in out:
                try:
                    re.compile(x)
                except re.error as e:
                    raise ValueError(f'"{x}" is not a valid pattern ({e})') from None
        return out
    if not isinstance(value, str) or any(ord(c) < 32 for c in value):
        raise ValueError('must be a text')
    return value


def _put(lines, section, key, value):
    """Change one setting in `lines` (in place), keeping its comment; its value may run over several lines."""
    start = next((i for i, l in enumerate(lines) if (m := _SECTION.match(l)) and m.group(1) == section), None)
    if start is None:
        raise KeyError(section)
    end = next((i for i in range(start + 1, len(lines)) if _SECTION.match(lines[i])), len(lines))
    for i in range(start + 1, end):
        m = _KEY.match(lines[i])
        if not m or m.group(1) != key:
            continue
        last = i                                   # (a list written over several lines: up to its last one)
        while last + 1 < end:
            try:
                tomllib.loads('\n'.join(lines[i:last + 1]))
                break
            except tomllib.TOMLDecodeError:
                last += 1
        old, comment = lines[i], ''
        if last == i:
            # the value runs to a '#' that is not inside a string
            rest, q, j = old[m.end():], None, 0
            while j < len(rest):
                ch = rest[j]
                if q:
                    if ch == '\\' and q == '"':
                        j += 1                     # (an escaped character)
                    elif ch == q:
                        q = None
                elif ch in '"\'':
                    q = ch
                elif ch == '#':
                    comment = rest[j:]
                    break
                j += 1
        new = f'{old[:m.end()]} {_toml_value(value)}'
        if comment:                                # keep the comment in its column
            new = new.ljust(len(old) - len(comment) - 1) + ' ' + comment
        lines[i:last + 1] = [new]
        return
    raise KeyError(f'{section}.{key}')


def set_values(changes, model=None):
    """Change settings in the user's file, [(section, key, value)], keeping comments and everything else as written
    (the panel and the tray write through this; the file stays the source of truth). All or nothing: the new text is
    read back before it replaces the file. Returns the values as written.
    PER_MODEL settings go to model_choices.toml, for `model` (else the one in the file)."""
    base = defaults()
    done = changes = [(s, k, coerce(s, k, v, base)) for s, k, v in changes]
    path = user_path()
    now, _errors = load()                          # makes sure the file exists and has every key
    own = {k: float(v) for s, k, v in changes if (s, k) in PER_MODEL}
    if own:
        _choose_for_model(model or now['avatar']['model'], own)
        changes = [c for c in changes if c[:2] not in PER_MODEL]
        if not changes:
            return done
    with open(path) as f:
        lines = f.read().splitlines()
    for s, k, v in changes:
        _put(lines, s, k, v)
    text = '\n'.join(lines) + '\n'
    back = tomllib.loads(text)                     # still valid TOML, and it says what it should
    for s, k, v in changes:
        if back[s][k] != v:
            raise ValueError(f'{s}.{k} could not be written')
    tmp = path + '.tmp'
    with open(tmp, 'w') as f:
        f.write(text)
    os.replace(tmp, path)
    return done


def set_value(section, key, value):
    set_values([(section, key, value)])


def vrm_json(path):
    """(the JSON part of a .vrm, where its binary part starts in the file); raises OSError / ValueError."""
    with open(path, 'rb') as f:
        head = f.read(20)
        if len(head) < 20 or head[:4] != b'glTF':
            raise ValueError('not a .vrm (glTF binary) file')
        total, n = struct.unpack('<II', head[8:16])
        if os.path.getsize(path) < total:
            raise ValueError('the file is cut off (a download that stopped?)')
        try:
            return json.loads(f.read(n)), 20 + n + 8
        except ValueError:
            raise ValueError('the file is damaged') from None


def vrm_meta(path):
    """Title, author and licence fields from a .vrm's own metadata (VRM 0.x or 1.0); {} if unreadable."""
    try:
        j, _bin = vrm_json(path)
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
