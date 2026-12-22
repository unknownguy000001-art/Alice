"""Her own sound (Phase 3, round 3.5): a stream under her name in the mixer, played by a small process of its own.

The host side (`Sound`) decides whether she may make a sound now and which file: app/defaults/sounds.json, the files
copied in by tools/import_sounds.py (assets/sounds/) or a private pack ([sound] pack, ~/.config/alice/sounds/<pack>/,
made by tools/make_sound_pack.py), with your per-action choices (sound_choices.toml, your library ~/Music/alice-sounds/),
a slight change of pitch, the volume of the kind and [sound] volume. It never waits: it writes one short line to the player and goes on.

The player is this file run as its own process (`python3 -m alice.sound NAME`), so that nothing about audio can ever
hold up her main loop (GStreamer inside her process deadlocked in a trial). It reads JSON lines on stdin:
    {"play": PATH, "gain": 0.6, "rate": 1.03, "tag": T}     one sound (rate: higher or lower; tag: "stop" stops it; once: not kept in memory)
    {"ring": ID, "play": PATH, "gain": .., "every": 1.6, "times": 40, "after": 1.2}   again and again until stopped (alarms)
    {"stop": ID}  {"keep": SECONDS}  {"open": true}  {"close": true}  {"quit": true}
and mixes what plays into `paplay` (PipeWire's PulseAudio side) in 10 ms pieces, LEAD ahead of the moment they are heard,
so that a sound starts about 30-40 ms after it is asked for and two sounds at once are mixed, not queued. While nothing plays
it writes nothing and sleeps (no CPU); the stream stays open (in the mixer, where you can mute her) until `keep`
seconds after the last sound (0: open while the player runs). It says on stdout: {"stream": "open", "pid": N} | {"stream": "closed"}.

Why paplay and not pw-cat: pw-cat reads its input inside its audio thread, so when her sounds pause that read waits there;
paplay waits outside it, and the server plays silence. Both open a stream that keeps the sound chip awake (measured:
the card's PCM stays RUNNING while it is open), hence `keep` on battery."""
import json, os, random, re, select, subprocess, sys, time, wave

RATE, CHUNK = 48000, 480          # 10 ms
SHORT_S = float(os.environ.get('ALICE_SOUND_SHORT') or 30)   # her stream closes this long after her last sound (tests: shorter)
LEAD = 0.03                       # write this far ahead of what is heard
KINDS = ('picked_up', 'head_pat', 'poke', 'landing', 'landing_hard', 'chime', 'alarm', 'timer', 'break', 'muted', 'unmuted',
         'welcome_back', 'charger')
FALLBACK = {'unmuted': 'chime', 'welcome_back': 'chime', 'timer': 'alarm', 'break': 'alarm'}   # a pack without this kind: that one's files
PACKS_DIR = os.path.join(os.environ.get('XDG_CONFIG_HOME') or os.path.expanduser('~/.config'), 'alice', 'sounds')
CACHE = os.path.join(PACKS_DIR, '_cache')     # library files converted to the player's WAV (48 kHz, 16 bit, mono), once
LIBRARY = os.path.expanduser(os.environ.get('ALICE_SOUND_LIBRARY') or '~/Music/alice-sounds')   # your own sound files (never in the repo)
AUDIO = ('.wav', '.mp3', '.ogg', '.flac', '.opus')
MODES = ('off', 'voice', 'effect', 'both')
COOLDOWN = 1.5                                # seconds before the same action may sound again (pack or your choice may change it)


def packs():
    """[(id, title)]: "default" (the Kenney sounds of assets/sounds/) and every private pack, ~/.config/alice/sounds/<id>/sounds.json."""
    out = [('default', 'Default (Kenney)')]
    try:
        names = sorted(os.listdir(PACKS_DIR))
    except OSError:
        names = []
    for n in names:
        try:
            with open(os.path.join(PACKS_DIR, n, 'sounds.json')) as f:
                out.append((n, json.load(f).get('title') or n))
        except (OSError, ValueError):
            pass
    return out


def pack_file(kind, x):
    """The WAV of one entry of a private pack, in its folder: "file", else made from "src" by tools/make_sound_pack.py."""
    return x.get('file') or f"{kind}-{os.path.splitext(os.path.basename(x['src']))[0]}.wav"
ALARMS = ('alarm', 'timer', 'break')         # these get past Focus and quiet hours (when [timers] sound is on)


# ---------------------------------------------------------------- the player (its own process) ----------
def load(path, cache={}):
    import numpy as np
    if path not in cache:
        with wave.open(path) as w:
            n, ch, width = w.getnframes(), w.getnchannels(), w.getsampwidth()
            raw = w.readframes(n)
        x = np.frombuffer(raw, np.int16 if width == 2 else np.uint8).astype(np.float32)
        x = x / 32768 if width == 2 else (x - 128) / 128
        if ch > 1:
            x = x.reshape(-1, ch).mean(axis=1)
        cache[path] = x
    return cache[path]


def player(name):
    import numpy as np

    def say(**m):
        try:
            sys.stdout.write(json.dumps(m) + '\n'); sys.stdout.flush()
        except OSError:
            pass
    state = {'proc': None, 'until': 0.0, 'last': 0.0, 'keep': 0.0}
    voices, rings = [], {}

    def open_stream():
        if state['proc'] and state['proc'].poll() is None:
            return True
        try:
            state['proc'] = subprocess.Popen(['paplay', '--raw', '--format=s16le', f'--rate={RATE}', '--channels=2', '--latency-msec=20',
                                              f'--client-name={name}', '--stream-name=Her sounds', '--property=media.role=event',
                                              '--property=application.id=dev.alice.companion', '--property=application.icon_name=face-smile'],
                                             stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError as e:
            say(error=str(e)); return False
        state['until'] = 0.0
        say(stream='open', pid=state['proc'].pid)
        return True

    def close_stream():
        p = state['proc']
        if p:
            try:
                p.stdin.close()
            except OSError:
                pass
            try:
                p.wait(1)
            except subprocess.TimeoutExpired:
                p.kill()
            state['proc'] = None
            say(stream='closed')

    def voice(path, gain, rate, tag=None, once=False):
        try:
            x = load(path, {}) if once else load(path)
        except (OSError, EOFError, wave.Error) as e:
            say(error=f'{os.path.basename(path)}: {e}'); return
        if abs(rate - 1) > 1e-3:
            n = max(1, int(len(x) / rate))
            x = np.interp(np.arange(n) * rate, np.arange(len(x)), x).astype(np.float32)
        voices.append({'x': x * float(gain), 'pos': 0, 'tag': tag})
        state['last'] = time.monotonic()

    def command(m):
        if 'quit' in m:
            close_stream(); sys.exit(0)
        if 'keep' in m:
            state['keep'] = max(0.0, float(m['keep']))
        if m.get('open'):
            open_stream(); state['last'] = time.monotonic()
        if m.get('close'):
            voices.clear(); rings.clear(); close_stream()
        if 'stop' in m:                            # a ring, or the sounds with this tag
            rings.pop(m['stop'], None)
            voices[:] = [v for v in voices if v['tag'] != m['stop']]
        if 'ring' in m:
            rings[m['ring']] = {'path': m['play'], 'gain': m.get('gain', 1), 'every': max(0.3, float(m.get('every', 1.6))),
                                'times': int(m.get('times', 40)), 'next': time.monotonic() + max(0.0, float(m.get('after', 0)))}
        elif 'play' in m:
            voice(m['play'], m.get('gain', 1), m.get('rate', 1), m.get('tag'), m.get('once'))

    buf = b''
    while True:
        now = time.monotonic()
        for rid, r in list(rings.items()):
            if now >= r['next']:
                voice(r['path'], r['gain'], 1, rid)
                r['times'] -= 1; r['next'] = now + r['every']
                if r['times'] <= 0:
                    rings.pop(rid)
        if voices and open_stream():
            if state['until'] < now:                       # (it ran dry: start again from now)
                state['until'] = now
            while state['until'] < now + LEAD and voices:
                mix = np.zeros(CHUNK, np.float32)
                for v in voices:
                    part = v['x'][v['pos']:v['pos'] + CHUNK]
                    mix[:len(part)] += part
                    v['pos'] += CHUNK
                voices[:] = [v for v in voices if v['pos'] < len(v['x'])]
                pcm = (np.tanh(mix * 1.2) / np.tanh(1.2) * 32000).astype(np.int16)    # (soft limit: two at once never clip)
                try:
                    state['proc'].stdin.write(np.repeat(pcm, 2).tobytes()); state['proc'].stdin.flush()
                except (OSError, ValueError):
                    close_stream(); voices.clear(); break
                state['until'] += CHUNK / RATE
            state['last'] = now
        # how long to sleep: until the next piece is due, the next ring, or the moment the stream closes
        waits = []
        if voices:
            waits.append(max(0.0, state['until'] - LEAD + 0.002 - time.monotonic()))
        waits += [max(0.0, r['next'] - now) for r in rings.values()]
        if state['proc'] and not voices and state['keep']:
            left = state['keep'] - (now - state['last'])
            if left <= 0:
                close_stream()
            else:
                waits.append(left)
        try:
            ready, _, _ = select.select([sys.stdin], [], [], min(waits) if waits else None)
        except InterruptedError:
            continue
        if ready:
            d = os.read(sys.stdin.fileno(), 65536)
            if not d:
                close_stream(); return
            buf += d
            while b'\n' in buf:
                line, buf = buf.split(b'\n', 1)
                try:
                    command(json.loads(line))
                except (ValueError, TypeError, KeyError):
                    say(error='bad command')


# ---------------------------------------------------------------- the host side ----------
def choices_path():
    """Your per-action sound choices: sound_choices.toml next to your settings file (a test instance: next to its own)."""
    from alice.settings import user_path
    return os.path.join(os.path.dirname(user_path()), 'sound_choices.toml')


def _toml(v):
    if isinstance(v, bool):
        return 'true' if v else 'false'
    if isinstance(v, (int, float)):
        return repr(round(v, 3) if isinstance(v, float) else v)
    if isinstance(v, (list, tuple)):
        return '[' + ', '.join(_toml(x) for x in v) + ']'
    return json.dumps(str(v), ensure_ascii=False)       # (a JSON string is a TOML basic string)


def tilde(p):
    home = os.path.expanduser('~')
    return ('~' + p[len(home):]) if p.startswith(home + '/') else p


def check_choice(kind, field, v):
    """(value, None) or (None, why not): one field of one action's choice."""
    if kind not in KINDS:
        return None, f'unknown action {kind!r}'
    if field == 'mode':
        return (v, None) if v in MODES else (None, f'mode should be one of {", ".join(MODES)}')
    if field in ('volume', 'chance'):
        return (min(1.0, max(0.0, float(v))), None) if isinstance(v, (int, float)) and not isinstance(v, bool) else (None, f'{field} should be 0..1')
    if field == 'cooldown':
        return (max(0.0, float(v)), None) if isinstance(v, (int, float)) and not isinstance(v, bool) else (None, 'cooldown should be seconds')
    if field in ('voices', 'effects'):
        if isinstance(v, list) and all(isinstance(x, str) for x in v):
            return [tilde(x) for x in v], None
        return None, f'{field} should be a list of files'
    return None, f'unknown field {field!r}'


def read_choices():
    """{pack: {action: {field: value}}} from sound_choices.toml ({} if there is none). OSError, ValueError (broken)."""
    import tomllib
    try:
        with open(choices_path(), 'rb') as f:
            return tomllib.load(f)
    except FileNotFoundError:
        return {}


def write_choices(all_choices):
    """All your choices into sound_choices.toml (OSError if it can't)."""
    path = choices_path()
    out = ['# Her sound per action, as you chose it (the Sound tab, or by hand). Per pack: [<pack>.<action>].',
           '# What you leave out comes from the pack. mode: off, voice, effect or both; volume and chance 0..1;',
           '# cooldown in seconds; voices and effects: files (your library: ~/Music/alice-sounds/). Delete a section: back to the pack.', '']
    for pack, kinds in sorted(all_choices.items()):
        for kind, fields in sorted((kinds or {}).items()):
            if fields:
                out.append(f'[{_toml(pack)}.{_toml(kind)}]')
                out += [f'{k} = {_toml(v)}' for k, v in fields.items()] + ['']
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + '.tmp', 'w') as f:
        f.write('\n'.join(out))
    os.replace(path + '.tmp', path)


# The old [sound] switches (until 2026-12-21) and the actions each one silenced.
SWITCHES = {'picked_up': ('picked_up',), 'head_pat': ('head_pat',), 'poke': ('poke',), 'landing': ('landing', 'landing_hard'),
            'chime': ('chime', 'charger')}


def migrate_switches(old):
    """old: {switch: value} from a settings file that still has them. A false one: its actions off in every pack."""
    off = [k for sw, v in old.items() if v is False for k in SWITCHES.get(sw, ())]
    if not off:
        return []
    try:
        all_choices = read_choices()
    except ValueError as e:
        raise OSError(f'sound_choices.toml is broken: {e}')
    for pack, _title in packs():
        for k in off:
            all_choices.setdefault(pack, {}).setdefault(k, {})['mode'] = 'off'
    write_choices(all_choices)
    return off


def amitaro_labels(path):
    """{file name: what it says} from an Amitaro voice list (voice_list_*.txt: "  text<TAB>file.wav")."""
    out = {}
    try:
        with open(path, encoding='utf-8', errors='replace') as f:
            for line in f:
                text, tab, name = line.strip().rpartition('\t')
                if tab and name.lower().endswith('.wav'):
                    out[name.strip()] = text.strip('\u3000 ')
    except OSError:
        pass
    return out


VOICE_HINT = re.compile(r'voice|lines|セリフ|ボイス|台詞|声', re.I)   # a folder of voices (else: effects), for the picker's filter


def library(root=LIBRARY):
    """Your sound library: [{path, name, label, folder}] of every sound file under ~/Music/alice-sounds/ (.wav .mp3 .ogg ...),
    labelled with what it says from an Amitaro voice list when the folder has one (else the file's name). Only read."""
    files, labels = [], {}
    for d, dirs, names in os.walk(root):
        dirs[:] = sorted(x for x in dirs if not x.startswith('.'))
        for n in sorted(names):
            if n.startswith('voice_list') and n.endswith('.txt'):
                labels.update(amitaro_labels(os.path.join(d, n)))
            elif n.lower().endswith(AUDIO):
                files.append((d, n))
    voiced = lambda d, n: bool(labels.get(n)) or bool(VOICE_HINT.search(os.path.relpath(d, root)))   # noqa: E731
    return [{'path': os.path.join(d, n), 'name': n, 'label': labels.get(n) or os.path.splitext(n)[0].strip('「」'),
             'folder': os.path.relpath(d, root), 'voice': voiced(d, n)} for d, n in files]


class Sound:
    """In her host process. host: settings, log, senses (is_quiet), on_ac, focus_strength() -> the strength now.

    Each action (a kind: picked_up, poke, ...) has a choice: mode (off, voice, effect, both), volume (0..1, under [sound]
    volume), chance (0..1, one roll per action), cooldown (seconds) and its voice files and effect files. The pack gives
    the defaults (its sounds.json: the files, voice or not, and "actions": {kind: {mode, volume, chance, cooldown}});
    your choices override them per pack, in sound_choices.toml (choose(), reset()). A voice never plays over another
    voice still playing (it is skipped; an alarm's voice stops the old one instead); a chance that says no plays nothing.
    Files from your library are converted once, in the background (ffmpeg), into CACHE; until then they are left out."""

    def __init__(self, host, root, name):
        from gi.repository import GLib
        self.GLib = GLib
        self.h, self.root, self.name = host, root, name
        self.proc = self.out = None
        self.queue, self.writing = [], False
        self.pid = None                   # paplay's process: her stream in `pactl list sink-inputs`
        self.files = {}                   # kind -> [entry] of the pack's files that are there
        self.meta = {}                    # pack file path -> its entry (gain, pitch_vary)
        self.pack, self.pack_actions = 'default', {}
        self.choices, self.all_choices = {}, {}
        self.last, self.voice_until, self.durs = {}, 0.0, {}
        self.ready_at, self.converting, self.conv_queue, self.conv_proc, self.failed = {}, {}, [], None, set()
        self.preview_n = 0
        self.lib = None                   # your library, once the Sound tab asked for it
        self.started = []                 # when the player was started lately (it must not restart in a loop)
        self.prep, self.prep_id = [], 0   # files still to make ready (prepare())
        # A test instance (its own settings file, ALICE_SETTINGS) plays every sound at volume 0: tests never make noise.
        # The stream is the same, so the mixer's mute and volume can be tested. ALICE_SOUND=1: heard after all.
        self.silent = bool(os.environ.get('ALICE_SETTINGS')) and os.environ.get('ALICE_SOUND') != '1'
        self.load_list()

    def load_list(self):
        """[sound] pack: "default" is app/defaults/sounds.json (Kenney, assets/sounds/); any other is a private pack,
        ~/.config/alice/sounds/<pack>/sounds.json (never in the repo). Then your choices for that pack."""
        self.files, self.meta, self.pack_actions = {}, {}, {}
        pack = str(self.h.settings['sound'].get('pack') or 'default')
        if pack != 'default':
            try:
                with open(os.path.join(PACKS_DIR, pack, 'sounds.json')) as f:
                    spec = json.load(f)
                for kind, xs in spec['sounds'].items():
                    for x in xs:
                        p = os.path.join(PACKS_DIR, pack, pack_file(kind, x))
                        if os.path.isfile(p):
                            self.files.setdefault(kind, []).append(self._entry(p, x))
                self.pack_actions = {k: v for k, v in (spec.get('actions') or {}).items() if isinstance(v, dict)}
            except (OSError, ValueError, KeyError, TypeError) as e:
                self.h.log('error', where='sound', msg=f'pack {pack}: {e}: the default sounds instead')
                self.files, self.pack_actions, pack = {}, {}, 'default'
        if pack == 'default':
            try:
                with open(os.path.join(self.root, 'app', 'defaults', 'sounds.json')) as f:
                    spec = json.load(f)
            except (OSError, ValueError) as e:
                self.h.log('error', where='sound', msg=f'sounds.json: {e}'); spec = {'packs': {}, 'sounds': {}}
            for kind, xs in spec['sounds'].items():
                for x in xs:
                    p = os.path.join(self.root, 'assets', 'sounds', x['pack'], os.path.splitext(x['file'])[0] + '.wav')
                    if spec['packs'].get(x['pack'], {}).get('confirmed') and os.path.isfile(p):
                        self.files.setdefault(kind, []).append(self._entry(p, x))
            self.pack_actions = {k: v for k, v in (spec.get('actions') or {}).items() if isinstance(v, dict)}
        self.pack = pack
        self.meta = {e['path']: e for es in self.files.values() for e in es}
        missing = sorted(set(KINDS) - set(self.files) - {k for k in FALLBACK if FALLBACK[k] in self.files})
        self.h.log('evt', kind='sounds', pack=pack, kinds=len(self.files), **({'missing': missing} if missing else {}))
        self.load_choices()

    @staticmethod
    def _entry(path, x):
        vary = x.get('pitch_vary')
        return {'path': path, 'gain': float(x.get('gain', 1)), 'vary': None if vary is None else float(vary),
                'voice': bool(x.get('voice')), 'say': x.get('say', '')}

    # --- the choice per action: the pack's, then yours ---
    def defaults(self, kind):
        """The pack's choice for one action: {mode, volume, chance, cooldown, voices, effects}."""
        es = self.files.get(kind) or self.files.get(FALLBACK.get(kind), [])
        voices, effects = [e['path'] for e in es if e['voice']], [e['path'] for e in es if not e['voice']]
        a = {'mode': 'both' if voices and effects and kind in ALARMS else 'voice' if voices else 'effect' if effects else 'off',
             'volume': 1.0, 'chance': 1.0, 'cooldown': 0.0 if kind in ALARMS else COOLDOWN, 'voices': voices, 'effects': effects}
        for k, v in self.pack_actions.get(kind, {}).items():
            v, why = check_choice(kind, k, v)
            if why is None:
                a[k] = v
        return a

    def action(self, kind):
        a = self.defaults(kind)
        a.update(self.choices.get(kind, {}))
        return a

    def actions(self):
        """For the Sound tab: {kind: {pack: the pack's choice, mine: what you changed, now: what plays}}."""
        return {k: {'pack': self.defaults(k), 'mine': dict(self.choices.get(k, {})), 'now': self.action(k)} for k in KINDS}

    def labels(self, paths):
        """{path: what it says, else its name} for the Sound tab's chips."""
        lib = {tilde(f['path']): f['label'] for f in self.lib or ()}
        out = {}
        for p in paths:
            e = self.meta.get(os.path.expanduser(p)) or {}
            out[p] = e.get('say') or lib.get(tilde(p)) or os.path.splitext(os.path.basename(p))[0].strip('「」')
        return out

    def pack_sources(self):
        """Library files the current pack was made from (its sounds.json "src"), as ~/..."""
        try:
            with open(os.path.join(PACKS_DIR, self.pack, 'sounds.json')) as f:
                spec = json.load(f)
            return sorted({tilde(os.path.expanduser(x['src'])) for xs in spec['sounds'].values() for x in xs if x.get('src')})
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return []

    def scan_library(self):
        """Your library for the Sound tab's picker (read again each time the panel asks), paths as ~/..."""
        self.lib = library()
        return [{**f, 'path': tilde(f['path'])} for f in self.lib]

    def load_choices(self):
        try:
            self.all_choices = read_choices()
        except (OSError, ValueError) as e:
            self.h.log('error', where='sound', msg=f'sound_choices.toml: {e}: the pack\'s choices instead'); self.all_choices = {}
        self.choices = {}
        for kind, fields in (self.all_choices.get(self.pack) or {}).items():
            for k, v in (fields.items() if isinstance(fields, dict) else ()):
                v, why = check_choice(kind, k, v)
                if why:
                    self.h.log('error', where='sound', msg=f'sound_choices.toml [{self.pack}.{kind}] {k}: {why}')
                else:
                    self.choices.setdefault(kind, {})[k] = v
        self.prepare()

    def prepare(self):
        """Every file the pack or your choices name (your choices for the other packs too), made ready now in the
        background: a few header checks per idle moment, conversions one ffmpeg at a time. So none is still being
        converted the first time it is needed. Called at start, and whenever the pack or a choice changes."""
        want = [p for kind in KINDS for a in (self.action(kind),) for p in a['voices'] + a['effects']]
        for kinds in (self.all_choices or {}).values():
            for fields in (kinds.values() if isinstance(kinds, dict) else ()):
                for k in ('voices', 'effects'):
                    v = fields.get(k) if isinstance(fields, dict) else None
                    want += [x for x in v if isinstance(x, str)] if isinstance(v, list) else []
        self.prep = list(dict.fromkeys(os.path.expanduser(p) for p in want))
        if self.prep and not self.prep_id:
            self.prep_id = self.GLib.idle_add(self._prep_some)

    def _prep_some(self):
        some, self.prep = self.prep[:8], self.prep[8:]
        for p in some:
            self.ready(p)
        if self.prep:
            return True
        self.prep_id = 0
        return False

    def busy(self):
        """How many files are still being made ready (0: all done)."""
        return len(self.prep) + len(self.conv_queue) + (1 if self.conv_proc else 0)

    def choose(self, kind, **fields):
        """Your choice for one action of the current pack (any of mode, volume, chance, cooldown, voices, effects). None or why not."""
        mine = {}
        for k, v in fields.items():
            v, why = check_choice(kind, k, v)
            if why:
                return why
            mine[k] = v
        self.all_choices.setdefault(self.pack, {}).setdefault(kind, {}).update(mine)
        return self.save_choices()

    def reset(self, kind=None):
        """Back to the pack's choice: one action, or every action of the current pack."""
        mine = self.all_choices.get(self.pack) or {}
        if kind is None:
            mine.clear()
        else:
            mine.pop(kind, None)
        if not mine:
            self.all_choices.pop(self.pack, None)
        return self.save_choices()

    def save_choices(self):
        try:
            write_choices(self.all_choices)
        except OSError as e:
            self.h.log('error', where='sound', msg=f'sound_choices.toml: {e}'); return str(e)
        self.load_choices()
        return None

    # --- files: the pack's as they are, yours converted once ---
    @staticmethod
    def cache_name(src):
        import hashlib
        st = os.stat(src)
        return os.path.join(CACHE, hashlib.sha1(f'{os.path.abspath(src)}|{st.st_size}|{st.st_mtime_ns}'.encode()).hexdigest()[:20] + '.wav')

    def ready(self, path, then=None):
        """The player's WAV for this file, or None while it is converted (then(wav or None) when it is done)."""
        src = os.path.expanduser(path)
        wav = self.ready_at.get(src)
        if wav and os.path.isfile(wav):
            return wav
        if not os.path.isfile(src) or src in self.failed:
            return None
        if src.lower().endswith('.wav'):
            try:
                with wave.open(src) as w:
                    if w.getframerate() == RATE and w.getsampwidth() == 2:
                        self.ready_at[src] = src; return src
            except (OSError, EOFError, wave.Error):
                pass
        try:
            out = self.cache_name(src)
        except OSError:
            return None
        if os.path.isfile(out):
            self.ready_at[src] = out; return out
        new = src not in self.converting
        self.converting.setdefault(src, [])
        if then:
            self.converting[src].append(then)
        if new:
            self.conv_queue.append(src)
            self._convert_next()
        return None

    def _convert_next(self):
        """One ffmpeg at a time, never waited for: her main loop goes on."""
        from gi.repository import Gio
        GLib = self.GLib
        if self.conv_proc or not self.conv_queue:
            return
        src = self.conv_queue.pop(0)
        try:
            out = self.cache_name(src)
        except OSError:
            for f in self.converting.pop(src, []):
                f(None)
            return self._convert_next()
        part = out[:-4] + '.part.wav'

        def finish(ok, msg=''):
            if ok:
                os.replace(part, out); self.ready_at[src] = out
            else:
                self.failed.add(src)                         # (not again until her next start)
                self.h.log('error', where='sound', msg=f'convert {os.path.basename(src)}: {msg or "ffmpeg failed"}')
                try:
                    os.remove(part)
                except OSError:
                    pass
            self.conv_proc = None
            for f in self.converting.pop(src, []):
                f(out if ok else None)
            self._convert_next()
        try:
            os.makedirs(CACHE, exist_ok=True)
            self.conv_proc = Gio.Subprocess.new(['nice', '-n', '10', 'ffmpeg', '-v', 'error', '-nostdin', '-y', '-i', src,
                                                 '-ac', '1', '-ar', str(RATE), '-sample_fmt', 's16', part],
                                                Gio.SubprocessFlags.STDOUT_SILENCE | Gio.SubprocessFlags.STDERR_SILENCE)
        except (OSError, GLib.Error) as e:
            finish(False, getattr(e, 'message', str(e))); return

        def done(p, res):
            try:
                ok = p.wait_check_finish(res)
            except GLib.Error:
                ok = False
            finish(ok)
        self.conv_proc.wait_check_async(None, done)

    def _dur(self, wav):
        if wav not in self.durs:
            try:
                with wave.open(wav) as w:
                    self.durs[wav] = w.getnframes() / float(w.getframerate())
            except (OSError, EOFError, wave.Error):
                self.durs[wav] = 0.0
        return self.durs[wav]

    def _pick(self, paths):
        ok = [(os.path.expanduser(p), w) for p, w in ((p, self.ready(p)) for p in paths) if w]
        return random.choice(ok) if ok else None

    def _send_file(self, src, wav, vol, voice, rate=None):
        e = self.meta.get(src, {})
        if rate is None:
            vary = e.get('vary')
            if vary is None:
                vary = 0.0 if voice else float(self.h.settings['sound']['pitch_vary'])
            rate = 1 + random.uniform(-vary, vary)
        m = {'play': wav, 'gain': round(e.get('gain', 1.0) * vol, 3), 'rate': round(rate, 3)}
        if voice:
            m['tag'] = 'voice'
            self.voice_until = time.monotonic() + self._dur(wav) / m['rate']
        self.send(m)
        return self._dur(wav) / m['rate']

    # --- may she, and what ---
    def why_not(self, kind):
        """None if she may make this sound now, else why not."""
        S = self.h.settings['sound']
        if kind in ALARMS:
            return None if self.h.settings['timers']['sound'] else 'alarms are silent'
        if not S['on']:
            return 'sounds off'
        if S['muted']:
            return 'muted'
        if self.h.strength() == 'focus':
            return 'focus'
        if self.h.senses.is_quiet():
            return 'quiet hours'
        return None

    def play(self, kind):
        """One action's sound: its voice and/or effect, by its choice. None, or why not."""
        why = self.why_not(kind)
        if why:
            return why
        voice = self.h.parts and self.h.parts.get('voice')
        if voice and voice.on():
            return 'she speaks'                              # (her voice replaces the pops and chimes: parts/voice.py)
        a = self.action(kind)
        if a['mode'] == 'off':
            return 'off'
        now = time.monotonic()
        if now - self.last.get(kind, -1e9) < a['cooldown']:
            return 'cooldown'
        if random.random() >= a['chance']:
            return 'chance'                                  # (nothing at all: no chime instead)
        return self._out(kind, a, now)

    def test(self, kind):
        """The Sound tab's Test: this action as chosen now, always heard (not its chance, not its cooldown), also in Focus
        and quiet hours, never while she is muted. None, or why not."""
        if self.h.settings['sound']['muted']:
            return 'muted'
        a = self.action(kind)
        if a['mode'] == 'off':
            return 'off'
        if kind in ALARMS:
            return None if self.ring('test', kind, times=1, check=False) else 'no file'
        return self._out(kind, a, time.monotonic())

    def _out(self, kind, a, now):
        vol, played, why = a['volume'] * self.volume(kind), False, 'no file'
        if a['mode'] in ('voice', 'both'):
            f = self._pick(a['voices'])
            if f and now < self.voice_until:
                why = 'voice busy'                           # never over a voice still playing
            elif f:
                self._send_file(*f, vol, True); played = True
        if a['mode'] in ('effect', 'both'):
            f = self._pick(a['effects'])
            if f:
                self._send_file(*f, vol, False); played = True
        if played:
            self.last[kind] = now
        return None if played else why

    def volume(self, kind):
        return 0.0 if self.silent else float(self.h.settings['timers']['volume'] if kind in ALARMS else self.h.settings['sound']['volume'])

    def ring(self, rid, kind, every=1.6, times=40, check=True):
        """An alarm: her voice once (it stops any voice still playing), then its effect again and again until stop(rid),
        starting when the voice has ended. False when it can't (silent, off, or no file)."""
        if check and self.why_not(kind):
            return False
        a = self.action(kind)
        if a['mode'] == 'off':
            return False
        vol, after, sounded = a['volume'] * self.volume(kind), 0.0, False
        if a['mode'] in ('voice', 'both'):
            f = self._pick(a['voices'])
            if f:
                if self.proc:
                    self.send({'stop': 'voice'})
                after, sounded = self._send_file(*f, vol, True, rate=1.0) + 0.3, True
        if a['mode'] in ('effect', 'both'):
            f = self._pick(a['effects'])
            if f:
                e = self.meta.get(f[0], {})
                self.send({'ring': rid, 'play': f[1], 'gain': round(e.get('gain', 1.0) * vol, 3), 'every': every, 'times': times,
                           'after': round(after, 2)})
                sounded = True
        return sounded

    def preview(self, path):
        """Play one file through her stream (the Sound tab's preview; D-Bus "preview_sound PATH"): stops the last preview
        first; also in Focus and quiet hours, never while she is muted. "stop" (or nothing): stop it. None, or why not."""
        if self.proc:
            self.send({'stop': 'preview'})
        self.preview_n += 1
        if not path or path == 'stop':
            return None
        if self.h.settings['sound']['muted']:
            return 'muted'
        path = os.path.expanduser(path)
        if not os.path.isfile(path):
            return 'no such file'
        n = self.preview_n

        def go(wav):
            if wav and n == self.preview_n and not self.h.settings['sound']['muted']:
                e = self.meta.get(path, {})
                vol = 0.0 if self.silent else float(self.h.settings['sound']['volume'])
                self.send({'play': wav, 'gain': round(e.get('gain', 1.0) * vol, 3), 'rate': 1, 'tag': 'preview'})
        wav = self.ready(path, go)
        if wav:
            go(wav)
        return None

    def stop(self, rid):
        if self.proc:
            self.send({'stop': rid})

    def keep_open(self):
        """Seconds her stream stays open after the last sound (0: as long as the player runs)."""
        how = self.h.settings['sound']['keep_open']
        return 0 if how == 'always' or (how == 'mains' and self.h.on_ac) else SHORT_S

    def configure(self):
        """New settings, or the charger went in or out."""
        S = self.h.settings['sound']
        if not S['on'] and not self.h.settings['timers']['sound']:
            self.close(); return
        if self.proc:
            self.send({'keep': self.keep_open()})
            if S['muted'] or not S['on']:
                self.send({'close': True})
            elif self.keep_open() == 0:
                self.send({'open': True})           # in the mixer at once, where you can mute her
        elif S['on'] and not S['muted'] and self.keep_open() == 0 and self.files:
            self.start()
            self.send({'open': True})

    # --- the player process ---
    def start(self):
        from gi.repository import Gio, GLib
        now = time.monotonic()
        self.started = [t for t in self.started if now - t < 60] + [now]
        if len(self.started) > 3:
            self.h.log('error', where='sound', msg='the player keeps stopping: no sounds until her next start'); return False
        run = Gio.SubprocessLauncher.new(Gio.SubprocessFlags.STDIN_PIPE | Gio.SubprocessFlags.STDOUT_PIPE)
        run.unsetenv('LD_PRELOAD')
        run.set_cwd(os.path.join(self.root, 'app'))
        try:
            self.proc = run.spawnv([sys.executable, '-m', 'alice.sound', self.name])
        except GLib.Error as e:
            self.h.log('error', where='sound', msg=e.message); return False
        self.queue, self.writing = [json.dumps({'keep': self.keep_open()}).encode() + b'\n'], False
        self.out = Gio.DataInputStream.new(self.proc.get_stdout_pipe())
        self.out.read_line_async(GLib.PRIORITY_DEFAULT, None, self._line, self.proc)
        self._write()
        return True

    def _line(self, stream, res, proc):
        try:
            line, _n = stream.read_line_finish_utf8(res)
        except self.GLib.Error:
            line = None
        if line is None:                                   # the player ended
            if proc is self.proc:
                self.proc, self.pid = None, None
                self.h.on_stream(None)
            return
        try:
            m = json.loads(line)
        except ValueError:
            m = {}
        if m.get('stream') == 'open':
            self.pid = m.get('pid')
            self.h.on_stream(self.pid)
        elif m.get('stream') == 'closed':
            self.pid = None
            self.h.on_stream(None)
        elif m.get('error'):
            self.h.log('error', where='sound', msg=m['error'])
        stream.read_line_async(self.GLib.PRIORITY_DEFAULT, None, self._line, proc)

    def send(self, m):
        if not self.proc and not self.start():
            return
        self.queue.append(json.dumps(m).encode() + b'\n')
        self._write()

    def _write(self):
        """One write at a time (a Gio stream allows only one), never waited for."""
        if self.writing or not self.queue or not self.proc:
            return
        data, self.queue = b''.join(self.queue), []
        self.writing = True
        pipe, GLib = self.proc.get_stdin_pipe(), self.GLib

        def done(s, res):
            self.writing = False
            try:
                s.write_bytes_finish(res)
            except GLib.Error:
                return                                     # (the player has gone: _line notices)
            self._write()
        pipe.write_bytes_async(GLib.Bytes.new(data), GLib.PRIORITY_DEFAULT, None, done)

    def close(self):
        if self.proc:
            self.proc.force_exit()
            self.proc, self.pid = None, None


if __name__ == '__main__':
    player(sys.argv[1] if len(sys.argv) > 1 else 'Alice')
