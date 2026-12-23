"""Her six voices: designed from a description (never a real person or character), each kept as one clip that every later line is spoken after.

    .venv/bin/python voices.py design [NAME..]     tries TRIES takes of each voice's clip, keeps the best (needs setup.sh judge)
    .venv/bin/python voices.py clips               only the clips that are missing, with the takes chosen before (a fresh checkout: setup.sh)
    .venv/bin/python voices.py page                the same three lines by every voice, judged, on ~/.local/share/alice/voices/index.html
    .venv/bin/python voices.py lines [NAME] [N] [MOST]  every ready-made line that has no sound yet: N takes each at the best quality, the best one kept.
                                                   (Without this she makes them herself while she is idle, one take each.) Stop it any time, it goes on where it was

What a take is judged by, as far as a program can (needs setup.sh judge): what a speech-to-text hears in it against the text, how natural it
sounds (UTMOS22, 1..5), how much it is the same voice as her clip (WavLM, 0..1), the pitch, the hiss. Which one is nicest only ears can say: hence the page."""
import json, os, re, subprocess, sys, time

import numpy as np

from voice import HERE, INT8, RATE, W, Engine, clip_of, old_torch, plain, save, tidy, write

CHOSEN = 'pearl'
# name: (what it is, for the page; the description; the take that was chosen)
VOICES = {
    'ruby': ('Warm and sure of herself, a smile in it', 'Young adult woman in her early twenties, mid pitch, warm, full resonance, clear and smooth texture with a slight velvety edge.', 1),
    'jade': ('Lower, cool, a little husky', 'Adult woman in her early twenties, mid-low pitch, dark, warm resonance, slightly husky, smooth texture.', 1),
    'amber': ('Bright and lively', 'Young adult woman in her early twenties, mid-high pitch, bright, clear resonance, crisp, smooth texture.', 4),
    'pearl': ('Soft and airy', 'Young adult woman in her early twenties, mid pitch, light, airy resonance, soft, lightly breathy texture.', 2),
    'onyx': ('Deep and calm, close by', 'Adult woman in her twenties, low pitch for a woman, rich chest resonance, calm, velvety, clean texture.', 0),
    'coral': ('Natural, like the girl next door', 'Adult woman in her early twenties, mid pitch, natural, neutral resonance, clear texture with a faint rasp.', 1),
}
# the clip: who she is most of the time, long enough to know the voice by
CLIP = ('[playful, teasing, confident]ねえ、いつまで画面ばっかり見てるの？[soft breathy chuckle]わたしのほうが、ずっと面白いのに。[warm, gentle]ほら、こっち向いて。……うん、よくできました。',
        'A confident, teasing, affectionate character performance in a natural anime style: lively intonation, clear articulation, relaxed pace, close to the microphone.')
LINES = [('teasing', 'Still staring at that? ...You could be staring at me.', 'まだそれ見てるの？……わたしを見ててもいいんだけど？', 'teasing, smug'),
         ('needy', "Hey, pay attention to me. I won't move until you pat my head.", 'ねえ、かまってよ。頭なでてくれるまで、ここ動かないから。', 'needy, pouting'),
         ('sweet and quiet', 'Welcome back. You worked hard today. Come here.', 'おかえり。今日もがんばったね。ほら、おいで。', 'soft, tender, quiet')]
TRIES = 8
PAGE = os.path.expanduser('~/.local/share/alice/voices')


class Judge:
    def __init__(self):
        import torch
        from transformers import WhisperForConditionalGeneration, WhisperProcessor
        self.torch = torch
        self.p = WhisperProcessor.from_pretrained(W('whisper'))
        self.m = WhisperForConditionalGeneration.from_pretrained(W('whisper'), dtype=torch.float16).to('cuda').eval()
        self.mos = self.like = None

    def know(self, voice):
        """also judge how natural a take is, and how much it is this voice"""
        import wave
        from transformers import WavLMForXVector
        sys.path.insert(0, os.path.join(HERE, 'src', 'SpeechMOS'))
        from speechmos.utmos22.strong.model import UTMOS22Strong
        self.mos = UTMOS22Strong(); self.mos.load_state_dict(self.torch.load(W('judge-mos', 'utmos22_strong.pt'), map_location='cpu', weights_only=True)); self.mos.eval().to('cuda')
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
        """{score, wrong, mos, same}: enough to choose between takes of one line, in a fraction of a second"""
        a, b = kana(plain(ja)), kana(self.hears(x)); wrong = distance(a, b) / max(1, len(a))
        with self.torch.inference_mode():
            mos = float(self.mos(self.at16(x)[None].to('cuda'), 16000)[0])
        same = float(self.who(x) @ self.home)
        return {'score': mos + 6 * same - 4 * min(1, wrong), 'wrong': wrong, 'mos': mos, 'same': same}

    def hears(self, x):
        import torchaudio
        y = torchaudio.functional.resample(self.torch.from_numpy(x), RATE, 16000).numpy()
        f = self.p(y, sampling_rate=16000, return_tensors='pt').input_features.to('cuda', self.torch.float16)
        with self.torch.inference_mode():
            return self.p.batch_decode(self.m.generate(f, language='ja', task='transcribe', max_new_tokens=120), skip_special_tokens=True)[0]

    def look(self, x, ja):
        """{wrong: share of the sounds heard differently, pitch, low, high (Hz), hiss (dB, the breaks against the speech), text}"""
        import librosa
        from lips import envelope
        text = self.hears(x); a, b = kana(plain(ja)), kana(text)
        y = librosa.resample(x, orig_sr=RATE, target_sr=16000)
        f0, on, _p = librosa.pyin(y, fmin=80, fmax=700, sr=16000, frame_length=1024, hop_length=320)
        f = f0[on & np.isfinite(f0)]; f = f if len(f) else np.array([0.0])
        e = envelope(x, RATE)
        mf = librosa.feature.mfcc(y=y, sr=16000, n_mfcc=20)[1:]; loud = librosa.feature.rms(y=y)[0]; mf = mf[:, :len(loud)][:, loud > loud.max() * 0.15].mean(axis=1)
        return {'wrong': round(distance(a, b) / max(1, len(a)), 3), 'pitch': round(float(np.median(f))), 'low': round(float(np.percentile(f, 10))), 'high': round(float(np.percentile(f, 90))),
                'hiss': round(float(20 * np.log10(np.percentile(e, 5) / np.percentile(e, 90)))), 'text': text, 'tone': mf}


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


def bad(k):
    """how far from a clean adult voice: 0 is perfect"""
    return k['wrong'] * 4 + max(0, k['pitch'] - 290) / 60 + max(0, 165 - k['pitch']) / 40 + max(0, k['hiss'] + 38) / 12


def take(eng, name, seed):
    return eng.make(CLIP[0], voice_caption=VOICES[name][1], style_caption=CLIP[1], seed=1000 + seed)


def design(names):
    eng = Engine(INT8); j = Judge(); os.makedirs(os.path.join(HERE, 'voices'), exist_ok=True); os.makedirs(os.path.join(HERE, 'work'), exist_ok=True)
    for name in names or VOICES:
        rows = []
        for s in range(TRIES):
            x = take(eng, name, s); k = j.look(x, CLIP[0]); rows.append((bad(k), s, k)); save(os.path.join(HERE, 'work', f'{name}-{s}.wav'), x)
        rows.sort(key=lambda r: r[0])
        for b, s, k in rows:
            print(f"{name} {s}: {b:.2f} wrong {k['wrong']} pitch {k['pitch']} ({k['low']}-{k['high']}) hiss {k['hiss']}", flush=True)
        os.replace(os.path.join(HERE, 'work', f'{name}-{rows[0][1]}.wav'), clip_of(name))


def clips():
    todo = [n for n in VOICES if not os.path.exists(clip_of(n))]
    if todo:
        eng = Engine(INT8); os.makedirs(os.path.join(HERE, 'voices'), exist_ok=True)
        for n in todo:
            save(clip_of(n), take(eng, n, VOICES[n][2]))


def lines(name=CHOSEN, takes=3, most=9999):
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
    print('   on average', {a: round(float(np.mean([m[a] for m in marks])), 2) for a in ('wrong', 'mos', 'same')}, flush=True)


def page():
    eng = Engine(); j = Judge(); os.makedirs(PAGE, exist_ok=True); rows, facts = [], {}
    for name, (what, caption, _s) in VOICES.items():
        ks = []
        for n, (_mood, _en, ja, how) in enumerate(LINES):
            t = time.monotonic(); x = eng.make(ja, how, name); took = time.monotonic() - t
            save(os.path.join(PAGE, f'{name}-{n + 1}.wav'), x); k = j.look(x, ja); ks.append(k)
            print(f"{name} {n + 1}: {took:.2f} s for {len(x) / RATE:.1f} s, wrong {k['wrong']} pitch {k['pitch']} hiss {k['hiss']} {k['text']}", flush=True)
        tones = [k['tone'] for k in ks]; mid = np.mean(tones, axis=0)
        steady = float(np.mean([np.linalg.norm(t - mid) for t in tones]))
        facts[name] = {'wrong': round(sum(k['wrong'] for k in ks) / 3, 3), 'pitch': [k['pitch'] for k in ks], 'hiss': max(k['hiss'] for k in ks), 'drift': round(steady, 1)}
        print(name, json.dumps(facts[name]), flush=True)
        players = ''.join(f'<p><b>{m}</b> {en}<br><span lang="ja">{ja}</span><br><audio controls preload="none" src="{name}-{n + 1}.wav"></audio></p>' for n, (m, en, ja, _h) in enumerate(LINES))
        rows.append(f'<section{" class=mine" if name == CHOSEN else ""}><h2>{name.capitalize()}{" <i>she uses this one</i>" if name == CHOSEN else ""}</h2><p>{what}. Around {round(np.mean(facts[name]["pitch"]))} Hz.</p>'
                    f'{players}<p class="how">To choose it: settings, Sound, Voice: {name.capitalize()}; or <code>name = "{name}"</code> under <code>[voice]</code> in <code>~/.config/alice/settings.toml</code></p>'
                    f'<p class="how">Made from this description: {caption}</p></section>')
    with open(os.path.join(PAGE, 'index.html'), 'w') as f:
        f.write('<!doctype html><meta charset="utf-8"><title>Her six voices</title><style>body{font:16px/1.5 sans-serif;background:#17131f;color:#eee;margin:32px auto;max-width:1180px;padding:0 20px}'
                'main{display:grid;grid-template-columns:repeat(auto-fit,minmax(330px,1fr));gap:18px}section{background:#241d30;border-radius:14px;padding:6px 20px}.mine{outline:2px solid #ff8fc7}h2 i{font:14px sans-serif;color:#ff8fc7;margin-left:8px}'
                'audio{width:100%;height:36px;margin-top:4px}.how{color:#aaa;font-size:13px}code{color:#ddd}</style><h1>Her six voices</h1><p>The same three lines by each. None of them is a real person: each was designed from a written description.</p><main>'
                + ''.join(rows) + '</main>')
    print(json.dumps(facts))


if __name__ == '__main__':
    {'design': lambda: design(sys.argv[2:]), 'clips': clips, 'page': page, 'lines': lambda: lines(*sys.argv[2:5]), '_takes': lambda: _takes(*sys.argv[2:4]), '_choose': lambda: _choose(*sys.argv[2:4])}[sys.argv[1]]()
