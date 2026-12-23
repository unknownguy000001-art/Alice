"""How she sounds: her Japanese voice. (parts/__init__.py says how a part works; docs/voice.md is the whole of it.)

Her page says a line (send('voice', {what: 'say', id, ja, how})); here it becomes sound and goes out through her own stream (sound.py: "Alice"
in the mixer), and the page hears when each piece starts, with her lips for it: send('voice', what='start', id, n, last, seconds, lips), or
'silent' when there will be no sound (the subtitle then comes at once). A ready-made line (every {en, ja, aloud, how} in app/defaults/*.json) is
played from a file made ahead of time; any other is made now by tools/voice/voice.py, a process of its own on the NVIDIA card. That one runs
only while it is useful: it ends after QUIET_S without work, unless on mains with her mind on (then she may need it any moment)."""
import glob, hashlib, json, os, sys, time

from gi.repository import Gio, GLib

from .. import settings as cfg

HOME = os.path.join(cfg.ROOT, 'tools', 'voice')
PYTHON = os.path.join(HOME, '.venv', 'bin', 'python')
QUIET_S = 600
TOO_LATE_S = 10              # a line that has waited so long is not said any more
GAP_S = 0.15                 # between two lines, and between the sentences of one
STREAM_S = 0.05              # from "play" to what you hear (her stream is open); STREAM_NEW_S: it has to be opened first
STREAM_NEW_S = 0.2
NEEDS_MB = 3000              # memory that must be free before the voice process starts
VERSION = 4                  # another number: every ready-made line is made again


def ready_made():
    """Every line of ours that she can say, from app/defaults/*.json: {ja: (aloud, how)}. `aloud` is `ja` again with tags inside it, how each phrase
    sounds; only this file and tools/voice/ ever see it, so no tag can reach a subtitle, her lips, her memory or her diary."""
    out = {}

    def walk(x):
        if isinstance(x, dict):
            if isinstance(x.get('ja'), str) and 'en' in x:
                out[x['ja']] = (x.get('aloud') or x['ja'], x.get('how') or '')
            else:
                for v in x.values():
                    walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
    for p in sorted(glob.glob(os.path.join(cfg.ROOT, 'app', 'defaults', '*.json'))):
        try:
            with open(p) as f:
                walk(json.load(f))
        except (OSError, ValueError):
            pass
    return out


def files(name):
    """{ja: (aloud, how, the file of its sound)} for this voice (tools/voice/voices.py makes the same files, choosing from several takes)"""
    folder = os.path.join(cfg.DATA_DIR, 'voice', name)
    return {ja: (aloud, how, os.path.join(folder, hashlib.sha256(json.dumps([VERSION, aloud, how]).encode()).hexdigest()[:20] + '.wav')) for ja, (aloud, how) in ready_made().items()}


NAMES = ('pearl', 'opal', 'rose')            # hers, all three designed here (tools/voice/voices.py)
SAMPLE = 'ねえ、見とれてるでしょ。認めちゃえば？'     # what she says when you give her another voice


def voices():
    """[(name, title)] for the panel"""
    return [(n, n.capitalize()) for n in NAMES if os.path.exists(os.path.join(HOME, 'voices', n + '.wav'))] or [('pearl', 'Pearl (not installed)')]


def free_mb():
    try:
        with open('/proc/meminfo') as f:
            return next(int(x.split()[1]) // 1024 for x in f if x.startswith('MemAvailable'))
    except (OSError, StopIteration):
        return 1 << 20


class Part:
    def __init__(self, host):
        self.host = host
        self.proc = None; self.up = False; self.vram = self.loaded = 0
        self.queue, self.writing = [], False
        self.used = time.monotonic(); self.starts = []
        self.lines = {}                           # ja -> (aloud, how, its file), for the voice she has now
        self.live = {}                            # ja -> the same with tags inside: the last few lines of her mind (aloud())
        self.making = None                        # the ready-made line in the works
        self.line = None                          # the line she says now or next: {id, at, own...}
        self.ends = self.free_at = 0.0            # when the sound that plays now ends; and with the pieces that wait for it
        self.timers = {}                          # those pieces: timer -> its file, if it is to be removed
        self.took = self.said = None
        self.tmp = os.path.join(os.environ.get('XDG_RUNTIME_DIR') or '/tmp', f'alice-voice-{os.getpid()}')
        self.settings()
        GLib.timeout_add_seconds(5, self.tick)

    # --- may she, can she ---
    def installed(self):
        return os.path.exists(PYTHON) and os.path.exists(os.path.join(HOME, 'voices', self.name + '.wav'))

    def on(self):
        """she has a voice now: switched on, installed, not saving the battery"""
        h = self.host.settings
        return h['voice']['on'] and h['life']['power_mode'] != 'saver' and self.installed() and len(self.starts) < 3

    def why_silent(self):
        S, h = self.host.settings['sound'], self.host
        if not self.on():
            return 'no voice'
        if not S['on'] or S['muted']:
            return 'muted'
        return 'quiet hours' if h.senses.is_quiet() and not h.timers.ringing else None

    # --- from her page ---
    def heard(self, m):
        if m.get('what') == 'say' and isinstance(m.get('ja'), str):
            self.say(m.get('id'), m['ja'][:400], str(m.get('how') or ''))
        elif m.get('what') == 'stop':
            self.hush()

    def say(self, id_, ja, how):
        why = self.why_silent()
        if why:
            self.host.send('voice', what='silent', id=id_, why=why); return
        self.used = time.monotonic()
        self.line = {'id': id_, 'at': self.used}
        self.drop()                               # (what still waits for the last sound to end gives way to this one)
        ready = self.lines.get(ja)
        path = ready and ready[2]
        if ready and os.path.exists(path):
            try:
                with open(path + '.json') as f:
                    self.part(id_, 0, True, path, **json.load(f), own=False); return
            except (OSError, ValueError, TypeError):
                pass
        os.makedirs(self.tmp, mode=0o700, exist_ok=True)      # (her own words: in memory only, gone after they are heard)
        words, how = ready[:2] if ready else (self.live.get(ja) or ja, how)
        if not self.send({'say': id_, 'ja': words, 'how': how, 'voice': self.name, 'dir': self.tmp}):
            self.host.send('voice', what='silent', id=id_, why='no voice')

    def aloud(self, ja, tagged):
        """her mind wrote this line with tags inside it: what to say when her page asks for `ja`"""
        self.live.pop(ja, None); self.live[ja] = tagged
        while len(self.live) > 12:
            self.live.pop(next(iter(self.live)))

    def part(self, id_, n, last, path, seconds, lips, own=True):
        """one piece of sound is there: play it now, or when the one before it has ended"""
        wait = self.free_at + GAP_S - time.monotonic()
        if wait > 0:
            def later():
                self.timers.pop(src); self.play(id_, n, last, path, seconds, lips, own)
                return False
            src = GLib.timeout_add(int(wait * 1000), later)
            self.timers[src] = path if own else None
            self.free_at += GAP_S + seconds       # (the next piece waits for this one)
        else:
            self.play(id_, n, last, path, seconds, lips, own)

    def play(self, id_, n, last, path, seconds, lips, own):
        if not self.line or self.line['id'] != id_:
            return self.remove(path) if own else None
        now, sound = time.monotonic(), self.host.sound
        if n == 0:
            self.took = round(now - self.line['at'], 2)
            if self.took > TOO_LATE_S:
                self.remove(path) if own else None
                self.host.send('voice', what='silent', id=id_, why='late'); return
        after = STREAM_S if sound.pid else STREAM_NEW_S
        sound.send({'play': path, 'gain': 0.0 if sound.silent else round(1.3 * float(self.host.settings['voice']['volume']), 3), 'tag': 'her', 'once': own})
        self.used = now; self.ends = now + after + seconds; self.free_at = max(self.free_at, self.ends)
        self.host.send('voice', what='start', id=id_, n=n, last=last, seconds=seconds, lips=lips, after=after)
        self.host.log('evt', kind='voice', took=self.took, n=n, seconds=seconds, ready_made=not own)      # (never the words)
        if own:
            GLib.timeout_add_seconds(2, lambda: (self.remove(path), False)[1])

    def drop(self):
        for t, path in self.timers.items():
            GLib.source_remove(t)
            if path:
                self.remove(path)
        self.timers.clear(); self.free_at = self.ends

    @staticmethod
    def remove(path):
        try:
            os.unlink(path)
        except OSError:
            pass

    def hush(self):
        """silent at once"""
        self.line = None; self.ends = 0.0; self.drop()
        self.host.sound.stop('her')
        if self.up:
            self.send({'stop': True})

    # --- the voice process ---
    def start(self):
        now = time.monotonic()
        if free_mb() < NEEDS_MB:
            return False
        run = Gio.SubprocessLauncher.new(Gio.SubprocessFlags.STDIN_PIPE | Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_SILENCE)
        for k in ('LD_PRELOAD', '__EGL_VENDOR_LIBRARY_FILENAMES', 'VK_DRIVER_FILES', 'VK_ICD_FILENAMES', 'CUDA_VISIBLE_DEVICES'):
            run.unsetenv(k)
        run.set_cwd(HOME)
        try:
            self.proc = run.spawnv(['nice', '-n', '5', PYTHON, os.path.join(HOME, 'voice.py')])
        except GLib.Error as e:
            self.starts.append(now); self.host.log('error', where='voice', msg=e.message); return False
        self.queue, self.writing, self.up, self.used = [], False, False, now
        out = Gio.DataInputStream.new(self.proc.get_stdout_pipe())
        out.read_line_async(GLib.PRIORITY_DEFAULT, None, self._line, self.proc)
        return True

    def quit(self):
        if self.proc:
            self.proc.force_exit()                # (its answer, the end of its pipe, is for a process that is no longer ours)
        self.proc, self.up, self.making = None, False, None

    def _line(self, stream, res, proc):
        try:
            line, _n = stream.read_line_finish_utf8(res)
        except GLib.Error:
            line = None
        if proc is not self.proc:
            return
        if line is None:
            self.starts.append(time.monotonic())  # (it ended by itself: after the third time she stays without)
            self.host.log('error', where='voice', msg='the voice process ended')
            if self.line:
                self.host.send('voice', what='silent', id=self.line['id'], why='no voice')
            self.proc, self.up, self.making = None, False, None; return
        stream.read_line_async(GLib.PRIORITY_DEFAULT, None, self._line, proc)
        try:
            self._said(json.loads(line))
        except Exception:  # noqa: BLE001
            self.host.log.exception(*sys.exc_info())

    def _said(self, m):
        if 'ready' in m:
            self.up, self.loaded, self.vram = True, m['ready'], m['vram']
            self.host.log('evt', kind='voice-ready', seconds=m['ready'], vram=m['vram'])
        elif 'part' in m:
            self.vram = m['vram']
            if self.line and self.line['id'] == m['part']:
                self.part(m['part'], m['n'], m['last'], m['path'], m['seconds'], m['lips'])
            else:
                self.remove(m['path'])
        elif 'error' in m:
            self.host.log('error', where='voice', msg=m['error'])
            if m.get('fatal'):
                self.starts += [time.monotonic()] * 3
            if self.line and m.get('say') == self.line['id']:
                self.host.send('voice', what='silent', id=m['say'], why='no voice')
        if 'made' in m:
            if 'error' in m:
                self.lines = {k: v for k, v in self.lines.items() if v[2] != m['made']}; self.others = [(n, v) for n, v in self.others if v[2] != m['made']]
            self.making = None; self.next_line()

    def send(self, m):
        if not self.proc and not self.start():
            return False
        self.queue.append(json.dumps(m).encode() + b'\n'); self._write()
        return True

    def _write(self):
        if self.writing or not self.queue or not self.proc:
            return
        data, self.queue, self.writing = b''.join(self.queue), [], True

        def done(s, res):
            self.writing = False
            try:
                s.write_bytes_finish(res)
            except GLib.Error:
                return
            self._write()
        self.proc.get_stdin_pipe().write_bytes_async(GLib.Bytes.new(data), GLib.PRIORITY_DEFAULT, None, done)

    # --- ready-made lines ahead of time, and when the process runs ---
    def settings(self):
        name, was = os.path.basename(str(self.host.settings['voice']['name'])), getattr(self, 'name', None)
        if name != was:
            self.name = name
            self.lines = files(name)
            self.others = [(n, v) for n in NAMES if n != name for v in files(n).values()]
            if was and self.on():
                self.host.do('say', ja=SAMPLE, text="You're staring. You can admit it.")
        if self.proc and not self.on():
            self.hush(); self.quit()

    def missing(self):
        if os.environ.get('ALICE_UNIT', 'alice') != 'alice':
            return []                              # (a test copy makes none ahead of time)
        return [v for v in self.lines.values() if not os.path.exists(v[2])]

    def next_line(self):
        if self.making or not self.up or not self.host.on_ac or time.monotonic() - self.used < 3 and self.line:
            return
        todo = [(self.name, v) for v in self.missing()[:1]]
        if not todo and os.environ.get('ALICE_UNIT', 'alice') == 'alice' and os.getloadavg()[0] < 2:      # (her other voices: when there is nothing else to do)
            self.others = [(n, v) for n, v in self.others if not os.path.exists(v[2])]
            todo = [(n, v) for n, v in self.others[:1] if os.path.exists(os.path.join(HOME, 'voices', n + '.wav'))]
        if todo:
            name, (aloud, how, self.making) = todo[0]
            os.makedirs(os.path.dirname(self.making), exist_ok=True)
            self.send({'make': self.making, 'ja': aloud, 'how': how, 'voice': name})

    def tick(self):
        """every 5 s: start the process when it is useful, let it go when it isn't"""
        now, h = time.monotonic(), self.host
        if not self.on():
            return True
        wanted = h.on_ac and (h.settings['mind']['provider'] != 'off' or bool(self.missing()))
        if self.proc:
            if self.up and not wanted and now - self.used > QUIET_S:
                h.log('evt', kind='voice-rests'); self.quit()
            else:
                self.next_line()
        elif wanted and h.page_ready:
            self.start()
        return True

    def status(self):
        left = len(self.missing())
        return {'on': self.on(), 'name': self.name, 'process': 'ready' if self.up else 'loading' if self.proc else 'off', 'load_s': self.loaded, 'vram_mb': self.vram,
                'lines': len(self.lines) - left, 'to_make': left, 'took': self.took}

    def stop(self):
        self.hush()
