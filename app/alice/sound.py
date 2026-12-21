"""Her own sound (Phase 3, round 3.5): a stream under her name in the mixer, played by a small process of its own.

The host side (`Sound`) decides whether she may make a sound now and which file: app/defaults/sounds.json, the files
copied in by tools/import_sounds.py (assets/sounds/) or a private pack ([sound] pack, ~/.config/alice/sounds/<pack>/,
made by tools/make_sound_pack.py), a slight change of pitch, the volume of the kind and [sound]
volume. It never waits: it writes one short line to the player and goes on.

The player is this file run as its own process (`python3 -m alice.sound NAME`), so that nothing about audio can ever
hold up her main loop (GStreamer inside her process deadlocked in a trial). It reads JSON lines on stdin:
    {"play": PATH, "gain": 0.6, "rate": 1.03}        one sound (rate: higher or lower)
    {"ring": ID, "play": PATH, "gain": .., "every": 1.6, "times": 40}   again and again until stopped (alarms)
    {"stop": ID}  {"keep": SECONDS}  {"open": true}  {"close": true}  {"quit": true}
and mixes what plays into `paplay` (PipeWire's PulseAudio side) in 10 ms pieces, LEAD ahead of the moment they are heard,
so that a sound starts about 30-40 ms after it is asked for and two sounds at once are mixed, not queued. While nothing plays
it writes nothing and sleeps (no CPU); the stream stays open (in the mixer, where you can mute her) until `keep`
seconds after the last sound (0: open while the player runs). It says on stdout: {"stream": "open", "pid": N} | {"stream": "closed"}.

Why paplay and not pw-cat: pw-cat reads its input inside its audio thread, so when her sounds pause that read waits there;
paplay waits outside it, and the server plays silence. Both open a stream that keeps the sound chip awake (measured:
the card's PCM stays RUNNING while it is open), hence `keep` on battery."""
import json, os, random, select, subprocess, sys, time, wave

RATE, CHUNK = 48000, 480          # 10 ms
SHORT_S = float(os.environ.get('ALICE_SOUND_SHORT') or 30)   # her stream closes this long after her last sound (tests: shorter)
LEAD = 0.03                       # write this far ahead of what is heard
KINDS = ('picked_up', 'head_pat', 'poke', 'landing', 'landing_hard', 'chime', 'alarm', 'timer', 'break', 'muted', 'unmuted')
FALLBACK = {'unmuted': 'chime'}               # a pack without this kind plays that one instead
PACKS_DIR = os.path.join(os.environ.get('XDG_CONFIG_HOME') or os.path.expanduser('~/.config'), 'alice', 'sounds')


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

    def voice(path, gain, rate, tag=None):
        try:
            x = load(path)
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
        if 'stop' in m:
            rings.pop(m['stop'], None)
            voices[:] = [v for v in voices if v['tag'] != m['stop']]
        if 'ring' in m:
            rings[m['ring']] = {'path': m['play'], 'gain': m.get('gain', 1), 'every': max(0.3, float(m.get('every', 1.6))),
                                'times': int(m.get('times', 40)), 'next': time.monotonic()}
        elif 'play' in m:
            voice(m['play'], m.get('gain', 1), m.get('rate', 1))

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
class Sound:
    """In her host process. host: settings, log, senses (is_quiet), on_ac, focus_strength() -> the strength now."""

    def __init__(self, host, root, name):
        from gi.repository import GLib
        self.GLib = GLib
        self.h, self.root, self.name = host, root, name
        self.proc = self.out = None
        self.queue, self.writing = [], False
        self.pid = None                   # paplay's process: her stream in `pactl list sink-inputs`
        self.files = {}                   # kind -> [(path, gain)] of the files that are there
        self.started = []                 # when the player was started lately (it must not restart in a loop)
        # A test instance (its own settings file, ALICE_SETTINGS) plays every sound at volume 0: tests never make noise.
        # The stream is the same, so the mixer's mute and volume can be tested. ALICE_SOUND=1: heard after all.
        self.silent = bool(os.environ.get('ALICE_SETTINGS')) and os.environ.get('ALICE_SOUND') != '1'
        self.load_list()

    def load_list(self):
        """[sound] pack: "default" is app/defaults/sounds.json (Kenney, assets/sounds/); any other is a private pack,
        ~/.config/alice/sounds/<pack>/sounds.json (never in the repo). Each file: path, gain, pitch_vary (None: [sound]
        pitch_vary), chance (0..1: how often it plays), voice (a voice is tried first; when its chance says no, a chime of the same kind)."""
        self.files = {}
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
            except (OSError, ValueError, KeyError, TypeError) as e:
                self.h.log('error', where='sound', msg=f'pack {pack}: {e}: the default sounds instead')
                self.files, pack = {}, 'default'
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
        missing = sorted(set(KINDS) - set(self.files))
        self.h.log('evt', kind='sounds', pack=pack, kinds=len(self.files), **({'missing': missing} if missing else {}))

    @staticmethod
    def _entry(path, x):
        vary = x.get('pitch_vary')
        return {'path': path, 'gain': float(x.get('gain', 1)), 'vary': None if vary is None else float(vary),
                'chance': float(x.get('chance', 1)), 'voice': bool(x.get('voice'))}

    def pick(self, kind):
        """One file of this kind, or None (its chance said no)."""
        es = self.files.get(kind) or self.files.get(FALLBACK.get(kind), [])
        voices, chimes = [e for e in es if e['voice']], [e for e in es if not e['voice']]
        if voices:
            e = random.choice(voices)
            if random.random() < e['chance']:
                return e
        if chimes:
            e = random.choice(chimes)
            return e if random.random() < e['chance'] else None
        return None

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
        if not S.get(kind if kind != 'landing_hard' else 'landing', True):
            return 'this kind is off'
        if self.h.strength() == 'focus':
            return 'focus'
        if self.h.senses.is_quiet():
            return 'quiet hours'
        return None

    def play(self, kind):
        why = self.why_not(kind)
        if why or not (self.files.get(kind) or self.files.get(FALLBACK.get(kind))):
            return why or 'no file'
        e = self.pick(kind)
        if not e:
            return 'chance'
        vary = float(self.h.settings['sound']['pitch_vary']) if e['vary'] is None else e['vary']
        self.send({'play': e['path'], 'gain': round(e['gain'] * self.volume(kind), 3), 'rate': round(1 + random.uniform(-vary, vary), 3)})
        return None

    def volume(self, kind):
        return 0.0 if self.silent else float(self.h.settings['timers']['volume'] if kind in ALARMS else self.h.settings['sound']['volume'])

    def ring(self, rid, kind, every=1.6, times=40):
        """An alarm: again and again until stop(rid). False when it can't (silent, or no file)."""
        files = self.files.get(kind) or self.files.get('alarm')
        if self.why_not(kind) or not files:
            return False
        chimes = [e for e in files if not e['voice']]
        voices = [e for e in files if e['voice']]
        if voices:                                          # her voice once ("time's up"), the chime after it
            v = random.choice(voices)
            self.send({'play': v['path'], 'gain': round(v['gain'] * self.volume(kind), 3), 'rate': 1})
        if chimes:
            self.send({'ring': rid, 'play': chimes[0]['path'], 'gain': round(chimes[0]['gain'] * self.volume(kind), 3), 'every': every, 'times': times})
        return True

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
