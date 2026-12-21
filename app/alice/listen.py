"""She listens to the music (Phase 3, round 3.6): how loud it is and its beat, from the music app's own stream only.

Run as its own process by the host while an allowed music app plays (`python3 -m alice.listen INDEX`, INDEX: that app's
stream, a sink input of `pactl list sink-inputs`). It reads that one stream through `parec --monitor-stream`: never the
whole output (a voice call), never the microphone, nothing of any other app. In the mixer it shows as a recording,
"Alice (listening)". Nothing is recorded or kept: each 21 ms piece is measured and dropped; what stays are a few numbers
per piece for the last 8 seconds. Twice a second it says on stdout what it hears:
    {"tier": "none" | "calm" | "beat", "level": dBFS, "bass": 0..1, "beat": 0..1, "bpm": N, "gaps": 0..1, "speech": 0..1}

The tier, from `Ear` below (also used by tools/sensetest.py on made-up sounds):
- beat: a steady rhythm (the onsets repeat at one tempo, 60-180 per minute): the full dance
- calm: music without a clear beat (sustained sound, few pauses): she sways or nods
- none: quiet, or not music: speech (a podcast, a video of someone talking) has many short pauses and an uneven
  rhythm of syllables (about 4 a second) and no steady beat. So even the gentle sway needs a music-like signal.
A tier must hold for HOLD_S before she switches to it, so she doesn't flip."""
import collections, json, os, signal, subprocess, sys

import numpy as np

RATE, BLOCK = 24000, 512               # 21.3 ms pieces: 46.9 a second
BLOCK_S = BLOCK / RATE
KEEP_S, EVERY = 8.0, 24                # what is kept (numbers only), and a verdict every 24 pieces (0.5 s)
HOLD_S = 4.0                           # a new tier must hold this long
FIRST_S = 3.0                          # no verdict before this much has been heard
SILENT_DB = -50.0
BEAT_MIN, CALM_MAX_GAPS, SPEECH_MIN = 0.35, 0.10, 0.5


class Ear:
    def __init__(self, tier='none'):
        n = int(KEEP_S / BLOCK_S)
        self.rms = collections.deque(maxlen=n)
        self.flux = collections.deque(maxlen=n)
        self.bass = collections.deque(maxlen=n)
        self.prev = None
        self.win = np.hanning(BLOCK).astype(np.float32)
        f = np.fft.rfftfreq(BLOCK, 1 / RATE)
        self.low = (f >= 30) & (f < 180)
        self.mid = (f >= 30) & (f < 6000)
        self.n = 0
        # tier: what she was doing (re-attached to a new stream of the same app: she goes on, no pause)
        self.tier, self.want, self.want_n = tier, tier, 0
        self.first = tier == 'none'                 # the first switch, out of silence, takes half as long
        self.last = {}

    def feed(self, x):
        """One piece (float32, BLOCK samples, -1..1). Returns a verdict every EVERY pieces, else None."""
        r = float(np.sqrt(np.mean(x * x)) + 1e-9)
        mag = np.abs(np.fft.rfft(x * self.win))
        lm = np.log1p(mag * 10)
        if self.prev is not None:
            d = np.maximum(0, lm - self.prev)
            fl = float(d[self.mid].sum() + 2 * d[self.low].sum())      # onsets; a kick drum counts more
        else:
            fl = 0.0
        self.prev = lm
        tot = float(mag[self.mid].sum()) + 1e-9
        self.rms.append(r); self.flux.append(fl); self.bass.append(float(mag[self.low].sum()) / tot)
        self.n += 1
        if self.n % EVERY:
            return None
        return self.verdict()

    def features(self):
        rms = np.array(self.rms)
        top = float(np.percentile(rms, 90))
        level = 20 * np.log10(top + 1e-9)
        recent = rms[-int(6 / BLOCK_S):]
        gaps = float(np.mean(recent < 0.12 * top)) if top > 0 else 1.0
        # the rhythm: how well the onsets repeat at one tempo (autocorrelation of the onset strength, 0.33-1 s), times how
        # spiky they are (drum hits are; the slow wobble of a held note, vibrato, is smooth and would look like a tempo too)
        o = np.array(self.flux)[-int(6 / BLOCK_S):]
        o = o - np.convolve(o, np.ones(12) / 12, mode='same')
        o = np.maximum(o, 0)
        beat, bpm = 0.0, 0
        if len(o) > 120 and o.std() > 1e-6:
            z = (o - o.mean()) / (o.std() + 1e-9)
            ac = np.correlate(z, z, mode='full')[len(z) - 1:] / len(z)
            lo, hi = int(0.33 / BLOCK_S), int(1.0 / BLOCK_S)
            lag = lo + int(np.argmax(ac[lo:hi + 1]))
            spiky = min(1.0, float(np.mean(z ** 4)) / 15)
            beat = float(max(0.0, min(1.0, ac[lag] * spiky)))
            bpm = round(60 / (lag * BLOCK_S))
        # speech: many short pauses, and its loudness goes up and down with the syllables (3-7 a second)
        env = np.log(recent + 1e-6)
        speech = 0.0
        if len(env) > 100:
            sp = np.abs(np.fft.rfft(env - env.mean())) ** 2
            fq = np.fft.rfftfreq(len(env), BLOCK_S)
            band, all_ = sp[(fq >= 3) & (fq <= 7)].sum(), sp[(fq >= 0.5) & (fq <= 12)].sum() + 1e-9
            speech = float(min(1.0, (band / all_) * 0.3 + gaps * 2.5))
        return {'level': round(level, 1), 'bass': round(float(np.mean(list(self.bass)[-140:])), 2), 'beat': round(beat, 2), 'bpm': bpm,
                'gaps': round(gaps, 2), 'speech': round(speech, 2)}

    def verdict(self):
        f = self.features()
        if self.n * BLOCK_S < FIRST_S:
            now = self.tier
        elif f['level'] < SILENT_DB:
            now = 'none'
        elif f['beat'] >= BEAT_MIN and f['speech'] < SPEECH_MIN:
            now = 'beat'
        elif f['speech'] >= SPEECH_MIN or f['gaps'] > CALM_MAX_GAPS:
            now = 'none'
        else:
            now = 'calm'
        if now == self.want:
            self.want_n += 1
        else:
            self.want, self.want_n = now, 1
        if self.want != self.tier and self.want_n * EVERY * BLOCK_S >= (HOLD_S / 2 if self.first else HOLD_S):
            self.tier, self.first = self.want, False
        elif self.n * BLOCK_S >= FIRST_S and self.want == self.tier:
            self.first = False if self.tier != 'none' else self.first
        self.last = {'tier': self.tier, **f}
        return self.last


def main(index, name='Alice (listening)', tier='none'):
    """Listen to sink input INDEX until it ends or the host stops us."""
    signal.signal(signal.SIGTERM, lambda *_a: sys.exit(0))
    fake = os.environ.get('ALICE_EAR_FILE')     # tests (tools/sensetest.py): made-up sound from this file, in real time, not the stream
    if fake and os.path.isfile(fake):
        return listen_file(fake, Ear(tier))
    p = subprocess.Popen(['parec', f'--monitor-stream={index}', '--raw', '--format=s16le', f'--rate={RATE}', '--channels=1', '--latency-msec=50',
                          f'--client-name={name}', '--stream-name=Loudness and beat (nothing is recorded)', '--property=media.role=music'],
                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    ear, size = Ear(tier), BLOCK * 2
    try:
        while True:
            data = p.stdout.read(size)
            if len(data) < size:
                break                                     # the stream is gone (paused for good, closed)
            v = ear.feed(np.frombuffer(data, np.int16).astype(np.float32) / 32768)
            if v:
                sys.stdout.write(json.dumps(v) + '\n'); sys.stdout.flush()
    except (OSError, ValueError, KeyboardInterrupt):
        pass
    finally:
        p.kill()


def listen_file(path, ear):
    """the same as main, from a file of raw s16le mono at RATE (tests), in real time and over and over"""
    import time
    data, size, t0, k = open(path, 'rb').read(), BLOCK * 2, time.monotonic(), 0
    pos = 0
    while True:
        if pos + size > len(data):
            pos = 0
        v = ear.feed(np.frombuffer(data[pos:pos + size], np.int16).astype(np.float32) / 32768)
        pos += size; k += 1
        if v:
            sys.stdout.write(json.dumps(v) + '\n'); sys.stdout.flush()
        time.sleep(max(0.0, t0 + k * BLOCK_S - time.monotonic()))


if __name__ == '__main__':
    main(*sys.argv[1:4])
