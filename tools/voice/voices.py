"""Her three voices, Opal, Pearl and Rose: designed here (never a real person or character). Each is about 30 s in several moods, kept as one
clip that every line is spoken after. voices.json is their recipe: what is said, with which seed, after which other clip (docs/voice.md).

    .venv/bin/python voices.py clips [FOLDER]      the clips that are missing, made after the recipe (a fresh checkout: setup.sh)
    .venv/bin/python voices.py lines [NAME] [MOST]      every ready-made line that has no sound yet, at the best quality. (Without this she makes
                                                   them herself while she is idle.) Stop it any time, it goes on where it was"""
import json, os, subprocess, sys, time

import numpy as np

from voice import HERE, RATE, Engine, save, write


def read(path):
    import wave
    with wave.open(path) as w:
        return np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768


def level(x, db=-20):
    n = 960; e = np.sqrt(np.mean(x[:len(x) // n * n].reshape(-1, n) ** 2, 1)); talk = e[e > np.percentile(e, 95) * 0.15]
    return x * (10 ** (db / 20) / np.sqrt(np.mean(talk ** 2)))


def clips(folder=os.path.join(HERE, 'voices')):
    """voices.json, step by step: {text, seed, ref: [steps], after: the step it goes on from, ...}, or {join: [steps]}: one after the other, equally loud"""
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
                parts = [y for j in k['join'] for y in (level(read(at(j))), np.zeros(int(0.35 * RATE), np.float32))]
                x = np.concatenate(parts); x = x / max(1, np.abs(x).max() / 0.98)
            else:
                if 'ref' in k:
                    k['ref_latents'] = [eng.latent(at(j)) for j in k.pop('ref')]
                if 'after' in k:
                    before = k.pop('after'); k.update(continuation_latent=eng.latent(at(before)), original_text=steps[before]['text'])
                x = eng.rt.synthesize(SamplingRequest(num_steps=40, **k)).audio.detach().float().cpu().reshape(-1).numpy()
            save(at(step), x.astype(np.float32))
        os.replace(at('voice'), os.path.join(folder, name + '.wav')); print(name, 'is here', flush=True)


def lines(name='opal', most=9999):
    """the ready-made lines, by this voice; app/alice/parts/voice.py knows them and where each belongs"""
    ask = "import json; from alice.parts import voice; print(json.dumps([v for v in voice.files(%r).values()]))" % name
    todo = json.loads(subprocess.run(['python3', '-c', ask], cwd=os.path.join(HERE, '..', '..', 'app'), capture_output=True, text=True, check=True).stdout)
    todo = [t for t in todo if not os.path.exists(t[2])][:int(most)]
    if not todo:
        print('nothing to make'); return
    os.makedirs(os.path.dirname(todo[0][2]), exist_ok=True); eng, t0 = Engine(codec='codec', steps=40), time.monotonic()
    for i, (aloud, how, path) in enumerate(todo, 1):
        write(path, aloud, eng.make(aloud, how, name)); print(f'{i}/{len(todo)} after {time.monotonic() - t0:.0f} s', flush=True)


if __name__ == '__main__':
    {'clips': lambda: clips(*sys.argv[2:3]), 'lines': lambda: lines(*sys.argv[2:4])}[sys.argv[1]]()
