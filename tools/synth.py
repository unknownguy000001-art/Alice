"""Made-up sounds for the tests of her ear (app/alice/listen.py): nothing real is recorded or played.

    beat(seconds, bpm)     drums: a kick on every beat, a hi-hat between, a bass line and chords
    calm(seconds)          sustained chords that change every 3-4 s, soft vibrato, no drums (a calm piano/pad piece)
    speech(seconds)        a voice-like sound: syllables (a glottal buzz through changing formants), 3-6 a second,
                           pauses between words and phrases, a wandering pitch: like a podcast
    soft_beat(seconds)     calm chords with a quiet, steady kick (lo-fi)
All at 24 kHz, float32, -1..1, seeded (the same every time)."""
import numpy as np

RATE = 24000


def _t(seconds):
    return np.arange(int(seconds * RATE)) / RATE


def beat(seconds=20, bpm=120, seed=1):
    rng = np.random.default_rng(seed)
    t, x = _t(seconds), np.zeros(int(seconds * RATE), np.float32)
    period = 60 / bpm
    for k in range(int(seconds / period)):
        i = int(k * period * RATE)
        n = min(len(x) - i, int(0.25 * RATE))
        tt = np.arange(n) / RATE
        x[i:i + n] += 0.8 * np.sin(2 * np.pi * (50 + 80 * np.exp(-tt * 30)) * tt) * np.exp(-tt * 12)      # kick
        j = int((k + 0.5) * period * RATE)
        m = min(len(x) - j, int(0.05 * RATE))
        if m > 0:
            x[j:j + m] += 0.15 * rng.standard_normal(m) * np.exp(-np.arange(m) / RATE * 60)              # hi-hat
    notes = [55, 55, 65.4, 49]
    bass = np.array([notes[int(tt / (period * 4)) % 4] for tt in t[::240]]).repeat(240)[:len(t)]
    x += 0.25 * np.sin(2 * np.pi * bass * t)
    x += 0.08 * sum(np.sin(2 * np.pi * f * t) for f in (220, 277, 330))
    return (x / np.abs(x).max() * 0.7).astype(np.float32)


def calm(seconds=20, seed=2):
    rng = np.random.default_rng(seed)
    t, x = _t(seconds), np.zeros(int(seconds * RATE), np.float32)
    chords = [(220, 277, 330), (196, 247, 294), (175, 220, 262), (196, 247, 330)]
    start = 0.0
    while start < seconds:
        d = rng.uniform(3, 4)
        a, b = int(start * RATE), min(len(t), int((start + d + 1.0) * RATE))
        tt = t[a:b] - start
        env = np.minimum(1, tt / 0.8) * np.exp(-np.maximum(0, tt - d) * 3)
        c = chords[int(start / 3.5) % len(chords)]
        x[a:b] += env * sum(np.sin(2 * np.pi * f * tt * (1 + 0.003 * np.sin(2 * np.pi * 5 * tt))) for f in c) * 0.2
        start += d
    return (x / np.abs(x).max() * 0.5).astype(np.float32)


def speech(seconds=20, seed=3):
    rng = np.random.default_rng(seed)
    x = np.zeros(int(seconds * RATE), np.float32)
    pos, pitch = 0.2, 130.0
    while pos < seconds - 0.5:
        for _w in range(rng.integers(1, 4)):                  # a word: 1-3 syllables
            d = rng.uniform(0.12, 0.28)
            a, n = int(pos * RATE), int(d * RATE)
            if a + n >= len(x):
                break
            tt = np.arange(n) / RATE
            pitch = float(np.clip(pitch + rng.normal(0, 12), 90, 220))
            f0 = pitch * (1 + 0.1 * np.sin(np.pi * tt / d))
            buzz = np.sign(np.sin(2 * np.pi * np.cumsum(f0) / RATE)) * 0.3
            s = np.zeros(n)
            for fm, bw in ((rng.uniform(300, 800), 80), (rng.uniform(900, 2200), 120), (2600, 200)):        # formants
                s += np.sin(2 * np.pi * fm * tt) * buzz * np.exp(-bw * 0.001)
            s += 0.05 * rng.standard_normal(n) * (rng.random() < 0.3)                                          # a consonant
            x[a:a + n] += (s * np.sin(np.pi * tt / d) ** 0.7).astype(np.float32)
            pos += d + rng.uniform(0.02, 0.08)
        pos += rng.uniform(0.08, 0.25) if rng.random() < 0.7 else rng.uniform(0.35, 0.8)      # between words, phrases
    return (x / np.abs(x).max() * 0.6).astype(np.float32)


def soft_beat(seconds=20, bpm=85):
    return (0.75 * calm(seconds) + 0.3 * beat(seconds, bpm)).astype(np.float32)
