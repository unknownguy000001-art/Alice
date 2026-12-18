"""Settings: app/defaults/settings.toml merged with the user's ~/.config/alice/settings.toml.

The user file starts as a copy of the defaults. Unknown keys and wrongly typed values are reported
and ignored, so a typo never stops her from starting."""
import os, shutil, tomllib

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


def load():
    """Returns (settings dict, list of problems)."""
    with open(DEFAULTS, 'rb') as f:
        s = tomllib.load(f)
    errors = []
    p = user_path()
    if not os.path.exists(p):
        os.makedirs(os.path.dirname(p), mode=0o700, exist_ok=True)
        shutil.copyfile(DEFAULTS, p)
    try:
        with open(p, 'rb') as f:
            _merge(s, tomllib.load(f), '', errors)
    except (OSError, tomllib.TOMLDecodeError) as e:
        errors.append(f'{p}: {e} (using defaults)')
    return s, errors


def model_path(s):
    m = os.path.expanduser(s['avatar']['model'])
    return m if os.path.isabs(m) else os.path.join(ROOT, m)
