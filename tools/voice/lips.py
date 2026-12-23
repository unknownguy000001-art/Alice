"""Her mouth: which shape when, from the Japanese text (its kana; the tags inside it say where she breathes or giggles) laid over the sound.

lips(ja, x, rate) -> [[t, shape, open], ...]: from t seconds on her mouth goes to that shape (aa, ih, ou, ee, oh), that far open (0..1);
[t, '', 0] closes it. The text says the shapes and their order, the sound says when: its pauses are matched to the text's pauses, in
between the shapes are spread by how long each usually takes, and how far she opens comes from how loud it is there."""
import re
from itertools import combinations

import numpy as np

SHAPE = {'a': 'aa', 'i': 'ih', 'u': 'ou', 'e': 'ee', 'o': 'oh'}
OPEN = {'aa': 1.0, 'ih': 0.55, 'ou': 0.6, 'ee': 0.75, 'oh': 0.85}
SHUT = {'m', 'b', 'p', 'my', 'by', 'py'}          # the lips touch before these
STEP = 0.01


# a sound without words: (how her mouth looks, how far open, how long it takes, in kana)
SOUNDS = ((r'giggle|chuckle|laugh', 'ih', 0.5, 5), (r'inha|breath|gasp|intake', 'aa', 0.22, 2.5), (r'sigh|exha', 'oh', 0.3, 4), (r'yawn', 'aa', 0.9, 8), (r'hum\\b|smack|sniff', '', 0, 3))


def phrases(ja):
    """[[(shape or '', shut before it, length), ...], ...]: one list for each stretch without a pause; a breath or a giggle is a list of one: ('~', shape, open, length)"""
    out = []
    for i, bit in enumerate(re.split(r'\[([^\[\]]*)\]', ja)):
        if i % 2 == 0:
            out += words(re.sub(r'<[^>]*>', '', bit))
        else:
            out += [[('~', shape, wide, long)] for pat, shape, wide, long in SOUNDS if re.search(pat, bit) and 'through' not in bit][:1]
    return out


def words(text):
    import pyopenjtalk
    out, now, before = [], [], ''
    if not re.search(r'[ぁ-んァ-ヶ一-龠々ーａ-ｚＡ-Ｚa-zA-Z0-9０-９]', text):
        return out
    for p in pyopenjtalk.g2p(re.sub(r'[…・~〜～♪♡「」]+', '、', text), kana=False).split():
        if p == 'pau':
            if now:
                out.append(now); now = []
            before = ''
        elif p.lower() in SHAPE:
            quiet = p.isupper()                        # (a vowel that is only breathed: su in desu)
            now.append((SHAPE[p.lower()], before in SHUT, 0.6 if quiet else 1.0)); before = ''
        elif p in ('N', 'cl'):
            now.append(('', False, 0.7)); before = ''
        else:
            before = p
    if now:
        out.append(now)
    return out


def envelope(x, rate):
    n = int(rate * STEP)
    e = np.sqrt(np.mean(x[:len(x) // n * n].reshape(-1, n) ** 2, axis=1) + 1e-12)
    return np.convolve(e, np.ones(3) / 3, 'same')


def stretches(e):
    """[(from, to)] in steps: where there is voice; gaps shorter than 90 ms are part of a word"""
    top = np.percentile(e, 95)
    on, out = e > top * 0.09, []
    for i in np.flatnonzero(on):
        if out and i - out[-1][1] <= 9:
            out[-1][1] = i + 1
        else:
            out.append([i, i + 1])
    return [s for s in out if s[1] - s[0] >= 5]


def match(ph, st):
    """Which stretches of sound belong to which phrase, in order, so that the lengths fit best: [[stretch..] or [] for each phrase]. Every phrase with
    words gets at least one; a breath may be too quiet to be there, and a stretch at the start may belong to nothing."""
    long = [p[0][3] if p[0][0] == '~' else sum(m[2] for m in p) for p in ph]
    spoken = [i for i, p in enumerate(ph) if p[0][0] != '~']
    if not spoken or len(st) < len(spoken):
        return None
    pace = sum(b - a for a, b in st) / sum(long)
    INF = 1e9; n, k = len(st), len(ph)
    best = [[(INF, None)] * (n + 1) for _ in range(k + 1)]
    for i in range(min(3, n) + 1):
        best[0][i] = (0.6 * sum(b - a for a, b in st[:i]) / pace, None)
    for j in range(1, k + 1):
        quiet = ph[j - 1][0][0] == '~'
        for i in range(n + 1):
            for h in range(i + 1):
                if h == i and not quiet or best[j - 1][h][0] >= INF:
                    continue
                have = sum(b - a for a, b in st[h:i]) / pace
                cost = best[j - 1][h][0] + (0.5 * long[j - 1] if h == i else abs(have - long[j - 1]) + 0.15 * (i - h - 1))
                if cost < best[j][i][0]:
                    best[j][i] = (cost, h)
    if best[k][n][0] >= INF:
        return None
    groups, i = [], n
    for j in range(k, 0, -1):
        h = best[j][i][1]; groups.append(st[h:i]); i = h
    return groups[::-1]


def lips(ja, x, rate):
    e = envelope(x, rate)
    st, ph = stretches(e), phrases(ja)
    if not st or not any(p[0][0] != '~' for p in ph):
        return []
    groups = match(ph, st)
    if groups is None:                                 # (fewer pauses than commas: one run over all of it)
        ph, groups = [[m for p in ph if p[0][0] != '~' for m in p]], [st]
    top, keys = np.percentile(e, 95), []
    for p, g in zip(ph, groups):
        if not g:
            continue
        if p[0][0] == '~':                             # a giggle bounces with its sound, a breath only parts her lips
            _s, shape, wide, _l = p[0]
            for a, b in g:
                for i in range(a, b, 6):
                    keys.append([i * STEP, shape, wide * float(np.clip(0.4 + 0.8 * e[i:i + 6].max() / top, 0, 1))])
                keys.append([b * STEP, '', 0])
            continue
        steps = [i for a, b in g for i in range(a, b)]                 # the time with voice, without the gaps
        length = sum(m[2] for m in p)
        at = 0.0
        for shape, shut, long in p:
            a = steps[min(len(steps) - 1, int(at / length * len(steps)))]
            at += long
            b = steps[min(len(steps) - 1, int(at / length * len(steps)))]
            if not shape:
                keys.append([a * STEP, '', 0]); continue
            loud = float(np.clip(e[a:max(b, a + 1)].max() / top, 0, 1)) ** 0.6
            if shut:
                keys.append([max(0, a * STEP - 0.05), '', 0])
            keys.append([a * STEP, shape, OPEN[shape] * (0.35 + 0.65 * loud) * (0.4 if long < 1 else 1)])
        for (_a, b), (c, _d) in zip(g, g[1:]):
            keys.append([b * STEP, '', 0]); del c
        keys.append([g[-1][1] * STEP, '', 0])
    keys.sort(key=lambda k: k[0])
    return [[round(float(t), 3), s, round(float(v), 2)] for t, s, v in keys]
