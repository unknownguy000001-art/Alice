"""Her mouth: which shape when, from the Japanese text (its kana) laid over the sound that was made from it.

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


def phrases(ja):
    """[[(shape or '', shut before it, length), ...], ...]: one list for each stretch without a pause"""
    import pyopenjtalk
    text = re.sub(r'\[[^\]]*\]|<[^>]*>', '', ja)
    out, now, before = [], [], ''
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
    """which stretches of sound belong to which phrase: neighbours put together so that the lengths fit best"""
    k = len(ph)
    if len(st) <= k or len(st) > 14:                   # (fewer pauses than commas: one run over all of it)
        return None if len(st) != k else [[s] for s in st]
    want = np.array([sum(m[2] for m in p) for p in ph]); want = want / want.sum()
    best, pick = 1e9, None
    for skip in range(0, min(3, len(st) - k + 1)):     # (a giggle or a breath before the words)
        rest = st[skip:]
        for cut in combinations(range(1, len(rest)), k - 1):
            groups = [rest[a:b] for a, b in zip((0, *cut), (*cut, len(rest)))]
            have = np.array([sum(b - a for a, b in g) for g in groups], float)
            cost = np.abs(have / have.sum() - want).sum() + 0.12 * skip
            if cost < best:
                best, pick = cost, groups
    return pick


def lips(ja, x, rate):
    e = envelope(x, rate)
    st, ph = stretches(e), phrases(ja)
    if not st or not ph:
        return []
    groups = match(ph, st)
    if groups is None:
        ph, groups = [[m for p in ph for m in p]], [st]
    top, keys = np.percentile(e, 95), []
    for p, g in zip(ph, groups):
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
