"""Her three voices, Pearl, Opal and Rose: designed here (never a real person or character). Each is about 30 s in several moods, kept as one
clip that every line is spoken after. voices.json is their recipe: what is said, with which seed, after which other clip (docs/voice.md).

    .venv/bin/python voices.py clips [FOLDER]      the clips that are missing, made after the recipe (a fresh checkout: setup.sh)
    .venv/bin/python voices.py lines [NAME] [N] [MOST]  every ready-made line that has no sound yet: N takes each at the best quality, the best one kept.
                                                   (Without this she makes them herself while she is idle, one take each.) Stop it any time, it goes on where it was

What a take is judged by, as far as a program can (needs setup.sh judge): what a speech-to-text hears in it against the text, and how
much it is the same voice as her clip (WavLM, 0..1). Which one is nicest only ears can say."""
import json, os, re, subprocess, sys, time

import numpy as np

from voice import HERE, RATE, W, Engine, clip_of, old_torch, plain, save, tidy, write

class Judge:
    def __init__(self):
        import torch
        from transformers import WhisperForConditionalGeneration, WhisperProcessor
        self.torch = torch
        self.p = WhisperProcessor.from_pretrained(W('whisper'))
        self.m = WhisperForConditionalGeneration.from_pretrained(W('whisper'), dtype=torch.float16).to('cuda').eval()
        self.like = None

    def know(self, voice):
        """also judge how much a take is this voice"""
        import wave
        from transformers import WavLMForXVector
        self.like = WavLMForXVector.from_pretrained(W('judge-voice')).eval().to('cuda')
        with wave.open(clip_of(voice)) as w:
            self.home = self.who(np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768)
        return self

    def at16(self, x):
        import torchaudio
        return torchaudio.functional.resample(self.torch.from_numpy(np.asarray(x, np.float32).copy()), RATE, 16000)

    def who(self, x):
        y = self.at16(x)
        with self.torch.inference_mode():
            return self.torch.nn.functional.normalize(self.like(((y - y.mean()) / (y.std() + 1e-7))[None].to('cuda')).embeddings, dim=-1)[0].cpu()

    def quick(self, x, ja):
        """{score, wrong, same}: enough to choose between takes of one line, in a fraction of a second. No judge of "naturalness": the best one
        there is (UTMOS22) calls the two samples the user loves the worst of all and picks the flattest take"""
        a, b = kana(plain(ja)), kana(self.hears(x)); wrong = distance(a, b) / max(1, len(a))
        same = float(self.who(x) @ self.home)
        return {'score': 6 * same - 4 * min(1, wrong), 'wrong': wrong, 'same': same}

    def hears(self, x):
        import torchaudio
        y = torchaudio.functional.resample(self.torch.from_numpy(x), RATE, 16000).numpy()
        f = self.p(y, sampling_rate=16000, return_tensors='pt').input_features.to('cuda', self.torch.float16)
        with self.torch.inference_mode():
            return self.p.batch_decode(self.m.generate(f, language='ja', task='transcribe', max_new_tokens=120), skip_special_tokens=True)[0]


def kana(s):
    import pyopenjtalk
    return re.sub(r'[^ァ-ヴー]', '', pyopenjtalk.g2p(s, kana=True))


def distance(a, b):
    row = list(range(len(b) + 1))
    for i, c in enumerate(a, 1):
        old, row[0] = row[0], i
        for j, d in enumerate(b, 1):
            old, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, old + (c != d))
    return row[-1]


def read(path):
    import wave
    with wave.open(path) as w:
        return np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768


def level(x, db=-20):
    n = 960; e = np.sqrt(np.mean(x[:len(x) // n * n].reshape(-1, n) ** 2, 1)); talk = e[e > np.percentile(e, 95) * 0.15]
    return x * (10 ** (db / 20) / np.sqrt(np.mean(talk ** 2)))


def air(x):
    """A clip whose sound ends at 11 kHz makes every line after it dull, because the model copies the recording too. So the part above its end is filled from the
    octave below, and the consonants come up a little. Only the model ever hears this: what she says comes out clean"""
    N, H = 2048, 512; win = np.hanning(N + 1)[:-1]; hz = np.fft.rfftfreq(N, 1 / RATE); rng = np.random.default_rng(1)
    x = np.pad(x, (N, N)); S = np.fft.rfft(np.lib.stride_tricks.sliding_window_view(x, N)[::H] * win, axis=1)
    m = 20 * np.log10(np.sqrt((np.abs(S) ** 2).mean(0)) + 1e-9); mid = m[(hz > 6000) & (hz < 9000)].mean()
    cut = hz[np.where((m > mid - 25) & (hz < 16000))[0].max()]; c = int(np.searchsorted(hz, cut - 300)); w = len(hz) - c
    S *= 10 ** (5 * np.clip((hz - 4500) / 2500, 0, 1) / 20)
    up = np.concatenate([np.abs(S[:, c - 160:c])] * (w // 160 + 1), 1)[:, :w] * 10 ** (-(1 + 5 * np.arange(w) / w * (24000 - cut) / 6000) / 20)
    fade = np.minimum(1, np.arange(w) / 12); S[:, c:] = S[:, c:] * (1 - fade) + up * fade * np.exp(2j * np.pi * rng.random((len(S), w)))
    y = np.zeros(len(x) + N); s = np.zeros(len(x) + N)
    for i, q in enumerate(np.fft.irfft(S, N, axis=1) * win):
        y[i * H:i * H + N] += q; s[i * H:i * H + N] += win ** 2
    return (y / np.maximum(s, 0.1))[N:len(x) - N].astype(np.float32)


def clips(folder=os.path.join(HERE, 'voices')):
    """voices.json, step by step: {text, seed, ref: [steps], after: the step it goes on from, ...}, or {join: [steps], air} one after the other, equally loud"""
    with open(os.path.join(HERE, 'voices.json')) as f:
        todo = {n: steps for n, steps in json.load(f).items() if not os.path.exists(os.path.join(folder, n + '.wav'))}
    if not todo:
        return
    from irodori_tts.inference_runtime import SamplingRequest
    eng = Engine(codec='codec', steps=40); work = os.path.join(HERE, 'work'); os.makedirs(work, exist_ok=True); os.makedirs(folder, exist_ok=True)
    for name, steps in todo.items():
        at = lambda step: os.path.join(work, f'{name}-{step}.wav')
        for step, k in steps.items():
            k = dict(k)
            if 'join' in k:
                parts = [y for j in k['join'] for y in (level(air(read(at(j))) if k.get('air') else read(at(j))), np.zeros(int(0.3 * RATE), np.float32))]
                x = np.concatenate(parts); x = x / max(1, np.abs(x).max() / 0.98)
            else:
                if 'ref' in k:
                    k['ref_latents'] = [eng.latent(at(j)) for j in k.pop('ref')]
                if 'after' in k:
                    before = k.pop('after'); k.update(continuation_latent=eng.latent(at(before)), original_text=steps[before]['text'])
                x = eng.rt.synthesize(SamplingRequest(num_steps=40, **k)).audio.detach().float().cpu().reshape(-1).numpy()
            save(at(step), x.astype(np.float32))
        os.replace(at('voice'), os.path.join(folder, name + '.wav')); print(name, 'is here', flush=True)


def lines(name='pearl', takes=3, most=9999):
    """the ready-made lines, by this voice, chosen from several takes; app/alice/parts/voice.py knows them and where each belongs"""
    ask = "import json; from alice.parts import voice; print(json.dumps([v for v in voice.files(%r).values()]))" % name
    todo = json.loads(subprocess.run(['python3', '-c', ask], cwd=os.path.join(HERE, '..', '..', 'app'), capture_output=True, text=True, check=True).stdout)
    todo = [t for t in todo if not os.path.exists(t[2])][:int(most)]
    if not todo:
        print('nothing to make'); return
    takes, t0 = int(takes), time.monotonic(); os.makedirs(os.path.dirname(todo[0][2]), exist_ok=True)
    # The card is too small for the model, its clear decoder and the judges at once: so 40 lines are spoken by one process with the fast decoder; the
    # next one judges them, and only the best take goes through the slow, clear decoder
    for n in range(0, len(todo), 40):
        some = json.dumps(todo[n:n + 40])
        for step in ('takes', 'choose'):
            subprocess.run([sys.executable, os.path.abspath(__file__), '_' + step, name, str(takes)], input=some, text=True, check=True)
        print(f'{min(n + 40, len(todo))}/{len(todo)} after {time.monotonic() - t0:.0f} s', flush=True)


def _takes(name, takes):
    import torch
    eng = Engine(steps=40)
    for aloud, how, path in json.load(sys.stdin):
        for s in range(int(takes)):
            if not os.path.exists(f'{path}.take{s}'):
                x = eng.make(aloud, how, name, seed=100 + s); torch.save({'z': eng.last.float().cpu(), 'length': eng.length}, f'{path}.take{s}.pt'); save(f'{path}.take{s}', x)


def clear(codec, take):
    """a take once more, through the clear decoder"""
    import torch, torchaudio
    d = torch.load(take + '.pt')
    x = codec.decode_latent(d['z'].to('cuda', next(codec.model.parameters()).dtype)).detach().float().cpu().reshape(1, -1); rate = codec.decode_sample_rate
    x = x[:, :int(d['length'] * rate)]
    return tidy((torchaudio.functional.resample(x, rate, RATE) if rate != RATE else x).reshape(-1).numpy())


def _choose(name, takes):
    import torch, wave
    old_torch()
    from irodori_tts.codec import DACVAECodec
    j = Judge().know(name); marks = []
    codec = DACVAECodec.load(repo_id=W('codec', 'weights.pth'), device='cuda', dtype=torch.bfloat16) if os.path.exists(W('codec', 'weights.pth')) else None
    for aloud, how, path in json.load(sys.stdin):
        rows = []
        for s in range(int(takes)):
            with wave.open(f'{path}.take{s}') as w:
                x = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
            rows.append((j.quick(x, aloud), x, f'{path}.take{s}'))
        k, x, take = max(rows, key=lambda r: r[0]['score']); write(path, aloud, clear(codec, take) if codec else x); marks.append(k)
        for s in range(int(takes)):
            os.unlink(f'{path}.take{s}'); os.unlink(f'{path}.take{s}.pt')
        if k['wrong'] > 0.25:
            print(f"   not well understood ({k['wrong']:.2f}): {plain(aloud)}", flush=True)
    print('   on average', {a: round(float(np.mean([m[a] for m in marks])), 2) for a in ('wrong', 'same')}, flush=True)


if __name__ == '__main__':
    {'clips': lambda: clips(*sys.argv[2:3]), 'lines': lambda: lines(*sys.argv[2:5]), '_takes': lambda: _takes(*sys.argv[2:4]), '_choose': lambda: _choose(*sys.argv[2:4])}[sys.argv[1]]()
