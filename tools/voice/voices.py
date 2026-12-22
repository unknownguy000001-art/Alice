"""Her six voices: designed from a description (never a real person or character), each kept as one clip that every later line is spoken after.

    .venv/bin/python voices.py design [NAME..]     tries TRIES takes of each voice's clip, keeps the best (needs setup.sh judge)
    .venv/bin/python voices.py clips               only the clips that are missing, with the takes chosen before (a fresh checkout: setup.sh)
    .venv/bin/python voices.py page                the same three lines by every voice, judged, on ~/.local/share/alice/voices/index.html

What a take is judged by, as far as a program can: what a speech-to-text hears in it against the text, the pitch, how
much hiss there is, and how alike the voice is from line to line. Which one is nicest only ears can say: hence the page."""
import json, os, re, sys, time

import numpy as np

from voice import HERE, RATE, W, Engine, clip_of, save

CHOSEN = 'ruby'
# name: (what it is, for the page; the description; the take that was chosen)
VOICES = {
    'ruby': ('Warm and sure of herself, a smile in it', 'Young adult woman in her early twenties, mid pitch, warm, full resonance, clear and smooth texture with a slight velvety edge.', 0),
    'jade': ('Lower, cool, a little husky', 'Adult woman in her early twenties, mid-low pitch, dark, warm resonance, slightly husky, smooth texture.', 0),
    'amber': ('Bright and lively', 'Young adult woman in her early twenties, mid-high pitch, bright, clear resonance, crisp, smooth texture.', 0),
    'pearl': ('Soft and airy', 'Young adult woman in her early twenties, mid pitch, light, airy resonance, soft, lightly breathy texture.', 0),
    'onyx': ('Deep and calm, close by', 'Adult woman in her twenties, low pitch for a woman, rich chest resonance, calm, velvety, clean texture.', 0),
    'coral': ('Natural, like the girl next door', 'Adult woman in her early twenties, mid pitch, natural, neutral resonance, clear texture with a faint rasp.', 0),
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

    def hears(self, x):
        import torchaudio
        y = torchaudio.functional.resample(self.torch.from_numpy(x), RATE, 16000).numpy()
        f = self.p(y, sampling_rate=16000, return_tensors='pt').input_features.to('cuda', self.torch.float16)
        with self.torch.inference_mode():
            return self.p.batch_decode(self.m.generate(f, language='ja', task='transcribe', max_new_tokens=120), skip_special_tokens=True)[0]

    def look(self, x, ja):
        """{wrong: share of the sounds heard differently, pitch, low, high (Hz), hiss (dB, the breaks against the speech), text}"""
        import librosa, pyopenjtalk
        from lips import envelope
        kana = lambda s: re.sub(r'[^ァ-ヴー]', '', pyopenjtalk.g2p(re.sub(r'\[[^\]]*\]|<[^>]*>', '', s), kana=True))  # noqa: E731
        text = self.hears(x); a, b = kana(ja), kana(text)
        y = librosa.resample(x, orig_sr=RATE, target_sr=16000)
        f0, on, _p = librosa.pyin(y, fmin=80, fmax=700, sr=16000, frame_length=1024, hop_length=320)
        f = f0[on & np.isfinite(f0)]; f = f if len(f) else np.array([0.0])
        e = envelope(x, RATE)
        mf = librosa.feature.mfcc(y=y, sr=16000, n_mfcc=20)[1:]; loud = librosa.feature.rms(y=y)[0]; mf = mf[:, :len(loud)][:, loud > loud.max() * 0.15].mean(axis=1)
        return {'wrong': round(distance(a, b) / max(1, len(a)), 3), 'pitch': round(float(np.median(f))), 'low': round(float(np.percentile(f, 10))), 'high': round(float(np.percentile(f, 90))),
                'hiss': round(float(20 * np.log10(np.percentile(e, 5) / np.percentile(e, 90)))), 'text': text, 'tone': mf}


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
    eng = Engine('int8/int8-weight-only'); j = Judge(); os.makedirs(os.path.join(HERE, 'voices'), exist_ok=True); os.makedirs(os.path.join(HERE, 'work'), exist_ok=True)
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
        eng = Engine('int8/int8-weight-only'); os.makedirs(os.path.join(HERE, 'voices'), exist_ok=True)
        for n in todo:
            save(clip_of(n), take(eng, n, VOICES[n][2]))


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
    {'design': lambda: design(sys.argv[2:]), 'clips': clips, 'page': page}[sys.argv[1]]()
