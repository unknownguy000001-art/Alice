"""Her voice: Irodori-TTS on the NVIDIA card, a process of its own. app/alice/parts/voice.py starts it and talks to it over a pipe.

JSON lines in:
    {"say": ID, "ja": "...", "how": "teasing, smug", "voice": NAME, "dir": FOLDER}    a line to say now: sentence by sentence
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
LONG = 45                                              # more characters than this: sentence by sentence


def clip_of(voice):
    return os.path.join(HERE, 'voices', f'{voice}.wav')


def spoken(ja, how=''):
    """The text as the model wants it: "[soft giggle] teasing, smug" and her words -> "[soft giggle][teasing, smug]..." """
    how = re.sub(r"[^a-zA-Z ,'\-\[\]]", '', how or '')[:120]
    sounds = re.findall(r'\[[^\[\]]+\]', how)
    manner = ', '.join(x.strip() for x in re.sub(r'\[[^\[\]]*\]', ',', how).split(',') if x.strip())
    return ''.join(sounds).lower() + (f'[{manner.lower()}]' if manner else '') + ja.strip()


def sentences(ja):
    """A short line stays whole (it sounds better); a long one in pieces of whole sentences, the first one early."""
    if len(ja) <= LONG:
        return [ja]
    out = []
    for s in re.findall(r'[^。！？!?]+[。！？!?…」]*', ja):
        if out and len(out[-1]) < 12 or out and len(out) > 1 and len(out[-1]) + len(s) <= LONG:
            out[-1] += s
        else:
            out.append(s)
    return out or [ja]


def save(path, x):
    import numpy as np
    tmp = f'{path}.{os.getpid()}.part'
    with wave.open(tmp, 'wb') as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(RATE)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype(np.int16).tobytes())
    os.replace(tmp, path)


class Engine:
    def __init__(self, model=None, codec='codec-fast', precision='bf16'):
        # MF needs 4 steps for a line, INT8 (small to download, and the one that can design a voice) 24
        model = model or ('mf' if glob.glob(W('mf', '.done-*')) else INT8)
        self.model = model
        import torch
        if not hasattr(torch.jit, 'script'):               # (gone from PyTorch 2.16; the codec's package only wants it as a speed hint)
            torch.jit.script = lambda f: f
        from irodori_tts.inference_runtime import InferenceRuntime, RuntimeKey
        self.torch = torch
        self.rt = InferenceRuntime.from_key(RuntimeKey(checkpoint=W(model, 'model.safetensors'), model_device='cuda', model_precision=precision,
                                                       codec_repo=W(codec, 'weights.pth'), codec_device='cuda'))
        import gc
        gc.collect(); torch.cuda.empty_cache(); torch.cuda.reset_peak_memory_stats()     # (loading takes 1.7 GB more than speaking: give it back)

    def vram(self):
        return round(self.torch.cuda.max_memory_reserved() / 2 ** 20)

    def known(self, voice):
        """the voice's clip as the model reads it, worked out once and kept beside it"""
        clip = clip_of(voice); path = clip[:-4] + '.pt'
        if not os.path.exists(path) or os.path.getmtime(path) < os.path.getmtime(clip):
            import numpy as np
            with wave.open(clip) as w:
                x = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
            self.torch.save(self.rt.codec.encode_waveform(self.torch.from_numpy(x)[None, None], RATE).float().cpu()[0], path)
        return path

    def make(self, ja, how='', voice=None, **more):
        """-> the sound: mono, 48 kHz, no silence around it, always as loud as the last one"""
        import numpy as np, torchaudio
        from irodori_tts.inference_runtime import SamplingRequest
        if voice:
            more['ref_latent'] = self.known(voice)
        if not self.rt.is_meanflow:
            more.setdefault('t_schedule_mode', 'nonuniform')          # (24 steps in place of 40)
        r = self.rt.synthesize(SamplingRequest(text=spoken(ja, how), **more))
        x = r.audio.detach().float().cpu()
        if r.sample_rate != RATE:
            x = torchaudio.functional.resample(x, r.sample_rate, RATE)
        return tidy(x.reshape(-1).numpy().astype(np.float32))


def tidy(x):
    import numpy as np
    from lips import envelope
    e = envelope(x, RATE)
    loud = np.flatnonzero(e > max(1e-4, np.percentile(e, 95) * 0.03))
    if not len(loud):
        return x
    n = RATE // 100
    x = x[max(0, loud[0] * n - n * 3):(loud[-1] + 1) * n + n * 12].copy()
    e = envelope(x, RATE); talk = e[e > np.percentile(e, 95) * 0.15]
    x *= min(0.1 / float(np.sqrt(np.mean(talk ** 2))), 0.97 / float(np.abs(x).max() + 1e-9) * 1.4)     # (a few peaks may touch the soft limit)
    x = np.where(np.abs(x) > 0.8, np.sign(x) * (0.8 + 0.18 * np.tanh((np.abs(x) - 0.8) / 0.18)), x)
    f = min(len(x), n * 5)
    x[-f:] *= np.linspace(1, 0, f) ** 2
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
                x = eng.make(m['ja'], m.get('how'), m['voice'])
                with open(m['make'] + '.json.part', 'w') as f:
                    json.dump({'seconds': round(len(x) / RATE, 3), 'lips': lips(m['ja'], x, RATE)}, f)
                os.replace(m['make'] + '.json.part', m['make'] + '.json')
                save(m['make'], x)                     # (last: the sound is there = the line is ready)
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
