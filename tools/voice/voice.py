"""Her voice: Irodori-TTS on the NVIDIA card, a process of its own. app/alice/parts/voice.py starts it and talks to it over a pipe.

JSON lines in ("ja" here: her words with tags inside them, see spoken()):
    {"say": ID, "ja": "...", "how": "teasing, close", "voice": NAME, "dir": FOLDER}   a line to say now: sentence by sentence
    {"make": PATH, "ja": .., "how": .., "voice": NAME}      a ready-made line for later, one at a time, only while there is nothing to say
    {"stop": true}                                          forget what is waiting
JSON lines out:
    {"ready": SECONDS, "vram": MB}    {"part": ID, "n": 0, "last": true, "path": WAV, "seconds": 2.1, "lips": [...], "took": 0.6}
    {"made": PATH}    {"error": "...", "say": ID}
It never plays anything itself, and never writes a line into a log. It ends when its input ends.

By hand:  .venv/bin/python voice.py try "ねえ、こっち見て。" "teasing, smug" out.wav [voice]      with the times and the memory it took"""
import glob, json, os, queue, re, sys, threading, time, wave

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, 'src', 'Irodori-TTS'))
os.environ.setdefault('HF_HOME', os.path.join(HERE, 'weights', 'hf'))
os.environ.setdefault('HF_HUB_OFFLINE', '1')           # everything is on the disk (setup.sh): never a request while she lives
os.environ.setdefault('TOKENIZERS_PARALLELISM', 'false')
W = lambda *p: os.path.join(HERE, 'weights', *p)  # noqa: E731
INT8 = os.path.join('int8', 'int8-weight-only')
RATE = 48000                                           # what her player plays (app/alice/sound.py)
LONG = 30                                              # more characters than this: sentence by sentence, so that she starts within 2 s


def clip_of(voice):
    return os.path.join(HERE, 'voices', f'{voice}.wav')


TAG = re.compile(r'\[([^\[\]]*)\]|<(/?)([^<>/]*)>')
SCOPES = ('soft', 'whisper', 'slow', 'fast', 'emphasis')
SOUND = re.compile(r'pause|hesitation|inhal|exhal|breath\b|breath |sigh|gasp|giggle|chuckle|laugh(?!ing through)|hum\b|smack|yawn|sniff')      # (a sound, not a manner)


# The same line, each voice in her own way: (a tag in it, what she does instead). Her words never change, only how they sound.
WAYS = {
    'pearl': (                                         # playful when she teases, fire when she is bossy, real laughs
        (r'soft breathy (?:giggle|chuckle)', 'amused giggle'), (r'\[amused, (?:smiling|soft|breathy|quiet)\]', '[laughing]'),
        (r'\[(?:calm, )?(?:playfully )?(?:commanding|scolding|stern|firm)(?:, (?:soft|quiet|calm|low|teasing|amused))?\]', '[firm, playful]'),
        (r'\[(teasing|playful|coy|smug|proud|cheerful|playfully smug|pleased)(?:, (?:soft|quiet|breathy|low|calm|amused))?\]', r'[\1, mischievous]')),
    'opal': (                                          # quicker, warmer, a smile in it, lighter pauses
        (r'\[pause\]', '[brief pause]'), (r'\[long pause\]', '[pause]'), (r'\[(?:soft|faint|gentle|quiet) (?:breathy )?(?:sigh|exhale)\]', '[quick inhale]'),
        (r'soft inhale', 'quick inhale'), (r'soft breathy (?:giggle|chuckle)', 'light breathy giggle'), (r'\[calm\b', '[warm'),
        (r'\[(teasing|playful|coy|amused|gentle|warm|tender|sweet|fond|pleased|delighted|cheerful|proud|content)(?:, (?:soft|quiet|breathy|low|calm|hushed|amused))?\]', r'[\1, smiling]'),
        (r', (?:quiet|breathy|low|hushed|calm)\]', ']'), (r'(?<=[\]>])……', ''), (r'……(?=.)', '、')),
}
PACE = {'opal': 0.94}                                  # (1: as long as the model thinks a line takes)


def her_way(ja, voice):
    for tag, instead in WAYS.get(voice, ()):
        ja = re.sub(tag, instead, ja)
    return ja


def spoken(ja, how=''):
    """Her words as the model wants them. Tags inside them stay ("[gentle, relieved]おかえり。[soft inhale]今日もがんばったね。[pause]<soft>ほら、おいで。</soft>"):
    only what is broken is put right. Words without any get their manner in front: "[soft giggle] teasing, smug" -> "[soft giggle][teasing, smug]..." """
    out, open_, last = [], [], None
    for bit in re.split(r'(\[[^\[\]]*\]|<[^<>]*>)', ja.strip()):
        m = TAG.fullmatch(bit)
        if not m:
            bit = re.sub(r'[\[\]<>]', '', bit)
            out.append(bit); last = None if bit.strip() else last
        elif m[1] is not None:
            tag = re.sub(r"[^a-z ,'\-]", '', m[1].lower()).strip(' ,')[:60]
            if tag and not (last and bool(SOUND.search(last)) == bool(SOUND.search(tag))):       # (never two sounds or two manners in a row)
                out.append(f'[{tag}]'); last = tag
        elif m[3] in SCOPES and not m[2] and m[3] not in open_:
            out.append(bit); open_.append(m[3])
        elif m[2] and open_ and open_[-1] == m[3]:
            out.append(bit); open_.pop()
    text = ''.join(out) + ''.join(f'</{x}>' for x in reversed(open_))
    if not any(TAG.fullmatch(x) for x in out):
        how = re.sub(r"[^a-zA-Z ,'\-\[\]]", '', how or '')[:120]
        sounds = re.findall(r'\[[^\[\]]+\]', how)
        manner = ', '.join([x.strip() for x in re.sub(r'\[[^\[\]]*\]', ',', how).split(',') if x.strip()][:3])
        text = ''.join(sounds).lower() + (f'[{manner.lower()}]' if manner else '') + text
    return text


def plain(ja):
    """only the words"""
    return TAG.sub('', ja)


def sentences(ja):
    """A short line stays whole (it sounds better); a long one in pieces of whole sentences, the first one early. Each piece opens and closes its own
    <soft>.. and starts with the manner the last one had."""
    if len(plain(ja)) <= LONG:
        return [ja]
    pieces, now, open_, manner = [], '', [], ''
    for bit in re.split(r'(\[[^\[\]]*\]|<[^<>]*>|(?<=[。！？!?」])(?=[^。！？!?」]))', ja):
        m = TAG.fullmatch(bit)
        if bit == '' or m is None and re.search(r'[。！？!?」]$', plain(now)) and plain(bit).strip():
            words = len(plain(now))
            if words >= 8 and (not pieces or words + len(bit) > LONG):
                pieces.append(now + ''.join(f'</{x}>' for x in reversed(open_)))
                now = manner + ''.join(f'<{x}>' for x in open_)
        if m and m[1] is not None and not SOUND.search(m[1]):
            manner = bit
        elif m and m[3]:
            open_ = open_[:-1] if m[2] else [*open_, m[3]]
        now += bit
    if plain(now).strip():
        pieces.append(now)
    elif pieces:
        pieces[-1] += now
    return pieces or [ja]


def save(path, x):
    import numpy as np
    tmp = f'{path}.{os.getpid()}.part'
    with wave.open(tmp, 'wb') as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(RATE)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype(np.int16).tobytes())
    os.replace(tmp, path)


def write(path, ja, x):
    """a ready-made line's two files: PATH.json with her lips, and last PATH itself (the sound is there = the line is ready)"""
    from lips import lips
    with open(path + '.json.part', 'w') as f:
        json.dump({'seconds': round(len(x) / RATE, 3), 'lips': lips(ja, x, RATE)}, f)
    os.replace(path + '.json.part', path + '.json')
    save(path, x)


def old_torch():
    import torch
    if not hasattr(torch.jit, 'script'):                   # (gone from PyTorch 2.16; the codec's package only wants it as a speed hint)
        torch.jit.script = lambda f: f


class Engine:
    """The full model (the faster MF one can't be guided and sounds flatter). 16 steps: a line starts within 2 s; 40 for lines made ahead of time (4 s a
    line). docs/voice.md: what each costs"""
    def __init__(self, model=None, codec='codec-fast', precision='bf16', steps=16, codec_precision='fp32'):
        self.model = model = model or INT8
        self.steps = steps
        import torch
        old_torch()
        from irodori_tts import inference_runtime
        from irodori_tts.inference_runtime import InferenceRuntime, RuntimeKey
        self.torch = torch
        load = inference_runtime.load_checkpoint

        def unpacked(path):
            """The INT8 file is small to download but slow to run (no graph replay): back to half precision while it loads, 10 times faster"""
            c = load(path); half = torch.bfloat16
            return c._replace(state={k: (t.dequantize() if hasattr(t, 'dequantize') and type(t) is not torch.Tensor else t).to(half) if t.is_floating_point() else t for k, t in c.state.items()})
        inference_runtime.load_checkpoint = unpacked if precision == 'bf16' else load
        self.rt = InferenceRuntime.from_key(RuntimeKey(checkpoint=W(model, 'model.safetensors'), model_device='cuda', model_precision=precision,
                                                       codec_repo=W(codec, 'weights.pth'), codec_device='cuda', codec_precision=codec_precision))
        decode = self.rt._decode

        def remember(plan, latents):
            self.last = latents                            # (voices.py: the best take once more, through the clear decoder)
            return decode(plan, latents)
        self.rt._decode = remember
        import gc
        gc.collect(); torch.cuda.empty_cache(); torch.cuda.reset_peak_memory_stats()     # (loading takes 1.7 GB more than speaking: give it back)

    def vram(self):
        return round(self.torch.cuda.max_memory_reserved() / 2 ** 20)

    def latent(self, clip):
        """a clip as the model reads it, worked out once and kept beside it"""
        path = clip[:-4] + '.pt'
        if not os.path.exists(path) or os.path.getmtime(path) < os.path.getmtime(clip):
            import numpy as np
            with wave.open(clip) as w:
                x = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
            pieces, s = [], RATE
            while len(x) > 12 * s:                         # (a long clip at once needs more memory than the card has beside the model: cut at a pause)
                quiet = [float(np.abs(x[i:i + s // 4]).mean()) for i in range(7 * s, 12 * s, s // 20)]
                cut = 7 * s + int(np.argmin(quiet)) * (s // 20) + s // 8
                pieces.append(x[:cut]); x = x[cut:]
            z = [self.rt.codec.encode_waveform(self.torch.from_numpy(p.copy())[None, None], RATE).float().cpu()[0] for p in (*pieces, x)]
            self.torch.save(self.torch.cat(z), path)
        return path

    def known(self, voice):
        """the voice's clip, and NAME-more.wav if it has one: more of her moods"""
        return [self.latent(c) for c in (clip_of(voice), clip_of(f'{voice}-more')) if os.path.exists(c)]

    def make(self, ja, how='', voice=None, raw=False, **more):
        """-> the sound: mono, 48 kHz, no silence around it, always as loud as the last one. raw: the tags just as they are (to try things).
        Only her words with their tags and her clip, like the samples on the model's card: no Style caption (docs/voice.md)"""
        import numpy as np, torchaudio
        from irodori_tts.inference_runtime import SamplingRequest
        if voice and 'ref_latents' not in more:
            more['ref_latents'] = self.known(voice)
        if not self.rt.is_meanflow:
            more.setdefault('num_steps', self.steps)
        more.setdefault('duration_scale', PACE.get(voice, 1.0))
        r = self.rt.synthesize(SamplingRequest(text=ja if raw else her_way(spoken(ja, how), voice), **more))
        x = r.audio.detach().float().cpu(); self.length = x.shape[-1] / r.sample_rate
        if r.sample_rate != RATE:
            x = torchaudio.functional.resample(x, r.sample_rate, RATE)
        return tidy(x.reshape(-1).numpy().astype(np.float32))


def tidy(x):
    """no silence around it (every breath stays) and equally loud by one plain gain: no limiter, nothing in the sound itself is touched"""
    import numpy as np
    from lips import envelope
    e = envelope(x, RATE)
    loud = np.flatnonzero(e > max(5e-5, np.percentile(e, 95) * 0.006))
    if not len(loud):
        return x
    n = RATE // 100; first, last = max(0, loud[0] * n - n * 4), min(len(x), (loud[-1] + 1) * n + n * 20)
    x = x[first:last].copy(); talk = e[e > np.percentile(e, 95) * 0.15]
    x *= min(0.1 / float(np.sqrt(np.mean(talk ** 2))), 0.98 / float(np.abs(x).max() + 1e-9))
    x[:n] *= np.linspace(0, 1, n)[:len(x)]; x[-n * 4:] *= np.linspace(1, 0, n * 4)[-len(x):]
    return x.astype(np.float32)


def serve():
    out, real = threading.Lock(), os.fdopen(os.dup(1), 'w')
    os.dup2(2, 1)                                      # (what the libraries print is no message of ours)

    def tell(**m):
        with out:
            real.write(json.dumps(m) + '\n'); real.flush()
    say, make, wake = queue.Queue(), queue.Queue(), threading.Semaphore(0)
    newest = [None]

    def read():
        for line in sys.stdin:
            try:
                m = json.loads(line)
            except ValueError:
                continue
            if 'stop' in m:
                newest[0] = None; continue
            if 'say' in m:
                newest[0] = m['say']; say.put(m)
            elif 'make' in m:
                make.put(m)
            wake.release()
        os._exit(0)
    threading.Thread(target=read, daemon=True).start()
    from lips import lips
    t0 = time.monotonic()
    try:
        eng = Engine()
        lips('はい。', eng.make('はい。'), RATE)         # (the kana reader and the card's first run)
    except Exception as e:  # noqa: BLE001 (no card, no weights, no memory: she goes on without a voice)
        tell(error=f'{type(e).__name__}: {e}'[:300], fatal=True); os._exit(3)
    tell(ready=round(time.monotonic() - t0, 1), vram=eng.vram())
    while True:
        wake.acquire()
        now = not say.empty()
        m = say.get() if now else make.get()
        if now and m['say'] != newest[0]:
            continue                                   # a newer line, or stop
        try:
            if now:
                parts = sentences(m['ja'])
                for n, s in enumerate(parts):
                    if m['say'] != newest[0]:
                        break
                    t = time.monotonic()
                    x = eng.make(s, m.get('how'), m['voice'])
                    path = os.path.join(m['dir'], f"{m['say']}-{n}.wav")
                    save(path, x)
                    tell(part=m['say'], n=n, last=n == len(parts) - 1, path=path, seconds=round(len(x) / RATE, 3), lips=lips(s, x, RATE), took=round(time.monotonic() - t, 2), vram=eng.vram())
            else:
                x = eng.make(m['ja'], m.get('how'), m['voice'], num_steps=40)
                write(m['make'], m['ja'], x)
                tell(made=m['make'])
        except Exception as e:  # noqa: BLE001
            tell(error=type(e).__name__, **({'say': m['say']} if now else {'made': m['make']}))      # (its words could hold hers)


if __name__ == '__main__':
    if sys.argv[1:2] == ['try']:
        from lips import lips
        ja, how, path = sys.argv[2:5]; t = time.monotonic()
        eng = Engine(); print(f'{eng.model} loaded in {time.monotonic() - t:.1f} s')
        for _ in range(3):
            t = time.monotonic(); x = eng.make(ja, how, sys.argv[5] if len(sys.argv) > 5 else None)
            print(f'{time.monotonic() - t:.2f} s for {len(x) / RATE:.1f} s of sound, {eng.vram()} MB')
        save(path, x); print(lips(ja, x, RATE))
    else:
        serve()
