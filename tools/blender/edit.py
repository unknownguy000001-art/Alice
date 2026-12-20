"""Edit a clip (.vrma, or one clip of a .glb/.fbx) and write it as .vrma.

    tools/blender/run edit IN [--clip NAME] --out OUT.vrma [edits, applied in this order]

  --trim A:B           keep seconds A to B (either may be empty)
  --append "FILE[@A:B]" put another clip (or seconds A to B of it) after this one, from where her hips are, cross-faded
                       over --blend seconds (default 0.2). Repeatable.
  --repeat N           play it N times in a row (a loop made longer)
  --find-loop MIN:MAX  first look for the best loop: the start and end (MIN to MAX seconds apart) whose pose and speed
                       match best, and trim to them
  --mirror             swap left and right
  --speed F            play F times as fast
  --rotate "BONE=x,y,z[@A:B]"   turn a bone by these degrees (her frame: x = bend forward, y = turn to her left,
                       z = tilt to her right), all along or only from A to B seconds (eased over 0.15 s). Repeatable.
  --toward "BONE=F[@A:B]"       move a bone toward the T-pose/neutral by F (0..1), e.g. calm a busy head. Repeatable.
  --copy "BONE,BONE=FILE"       take these bones from another clip (looped to this one's length)
  --hips x,y,z         shift the hips (fractions of the hips' height)
  --in-place           remove the hips' travel sideways and forward (x/z)
  --loop S             make the end run into the start over the last S seconds, so it repeats without a jump
  --smooth S           average the motion over S seconds (jittery captures)
  --narrow D           bring her feet closer together: both legs turned inward by D degrees (feet stay flat)
  --info               print what is in it (length, loop gap, hips travel, how much each limb moves)

    tools/blender/run edit --batch recipes.json [--only NAME,NAME]      many edits in one go, see recipes.json: a list of
                       {"out": FILE, "in": FILE, "args": [edits...]}; FILEs relative to the repo. Missing inputs are skipped."""
import argparse, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np  # noqa: E402
import lib  # noqa: E402
from lib import Clip, qmul, qinv, qnorm, qslerp, qangle, qeuler, continuous  # noqa: E402

KEY = ['hips', 'spine', 'chest', 'head', 'leftUpperArm', 'rightUpperArm', 'leftLowerArm', 'rightLowerArm', 'leftUpperLeg',
       'rightUpperLeg', 'leftLowerLeg', 'rightLowerLeg']


def span(s, end):
    a, _, b = s.partition(':')
    return (float(a) if a else 0.0), (float(b) if b else end)


def trim(c, a, b):
    """[a, b] seconds, resampled so it starts exactly at a."""
    n = max(2, int(round((b - a) * c.fps)) + 1)
    f = np.clip(np.linspace(a, b, n) * c.fps, 0, c.n - 1)
    return sample(c, f)


def sample(c, f):
    i = np.minimum(np.floor(f).astype(int), max(0, c.n - 2)); j = np.minimum(i + 1, c.n - 1); u = f - i
    return Clip({k: qslerp(v[i], v[j], u) for k, v in c.rot.items()}, c.hips[i] * (1 - u[:, None]) + c.hips[j] * u[:, None], c.fps, c.name)


def append(c, o, secs):
    """o after c, overlapping by `secs`; o's hips start (sideways and forward) where c's are."""
    k = max(1, min(int(round(secs * c.fps)), c.n - 1, o.n - 1))
    o = o.copy()
    if o.fps != c.fps:
        o = sample(o, np.linspace(0, o.n - 1, int(round(o.duration * c.fps)) + 1)); o.fps = c.fps
    o.hips = o.hips + (c.hips[-1] - o.hips[0]) * np.array([1.0, 0, 1])
    x = np.linspace(0, 1, k + 1)[1:]; w = x * x * (3 - 2 * x)
    one = np.array([[1.0, 0, 0, 0]])
    rot = {}
    for b in set(c.rot) | set(o.rot):
        p = c.rot.get(b, np.repeat(one, c.n, 0)); q = o.rot.get(b, np.repeat(one, o.n, 0))
        rot[b] = np.concatenate([p[:-k], qslerp(p[-k:], q[:k], w), q[k:]])
    h = np.concatenate([c.hips[:-k], c.hips[-k:] * (1 - w[:, None]) + o.hips[:k] * w[:, None], o.hips[k:]])
    return Clip(rot, h, c.fps, c.name)


def repeat(c, n):
    step = (c.hips[-1] - c.hips[0]) * np.array([1.0, 0, 1])
    hips = [c.hips] + [c.hips[1:] + step * i for i in range(1, n)]
    return Clip({b: np.concatenate([q] + [q[1:]] * (n - 1)) for b, q in c.rot.items()}, np.concatenate(hips), c.fps, c.name)


def mirror(c):
    flip = np.array([1.0, 1, -1, -1])                      # reflected across her middle (x = 0)
    other = lambda b: b.replace('left', 'right') if b.startswith('left') else b.replace('right', 'left') if b.startswith('right') else b  # noqa: E731
    return Clip({other(b): v * flip for b, v in c.rot.items()}, c.hips * np.array([-1.0, 1, 1]), c.fps, c.name)


def ramp(n, fps, at):
    """1 inside A:B (eased over 0.15 s at both ends), or all along."""
    if not at:
        return np.ones(n)
    t = np.arange(n) / fps; a, b = span(at, t[-1]); e = 0.15
    s = lambda x: np.clip(x, 0, 1) ** 2 * (3 - 2 * np.clip(x, 0, 1))  # noqa: E731
    return (s((t - a) / e + 1) if a > 0 else 1) * (s((b - t) / e + 1) if b < t[-1] else np.ones(n))


def parse(s, what):
    name, _, v = s.partition('=')
    v, _, at = v.partition('@')
    if name not in lib.PARENT:
        raise SystemExit(f'{what}: no bone "{name}" (humanoid names: {", ".join(b for b in lib.BONES if "Thumb" not in b and "Index" not in b and "Middle" not in b and "Ring" not in b and "Little" not in b)}, and fingers)')
    return name, v, at


def gap(c, i, j, hips=True):
    """How different two frames are: degrees over the key bones, plus the hips (1% of the hips' height = 1 degree)."""
    d = [float(qangle(c.rot[b][i], c.rot[b][j])) for b in KEY if b in c.rot]
    return float(np.mean(d)) + (100 * abs(c.hips[i][1] - c.hips[j][1]) if hips else 0)


def find_loop(c, lo, hi):
    w = max(1, int(round(0.1 * c.fps)))                      # compare speeds over 0.1 s as well
    best = None
    for i in range(0, c.n - int(lo * c.fps), 2):
        for j in range(i + int(lo * c.fps), min(c.n - w, i + int(hi * c.fps) + 1), 2):
            s = gap(c, i, j) + gap(c, min(i + w, c.n - 1), min(j + w, c.n - 1))
            if best is None or s < best[0]:
                best = (s, i, j)
    if not best:
        raise SystemExit('find-loop: the clip is shorter than MIN')
    return best


def loop(c, secs):
    """Spread the difference between the end and the start over the last `secs` seconds."""
    n = c.n; k = max(2, min(n - 1, int(round(secs * c.fps))))
    w = np.zeros(n); x = np.linspace(0, 1, k + 1); w[n - k - 1:] = x * x * (3 - 2 * x)
    one = np.array([1.0, 0, 0, 0])
    rot = {}
    for b, q in c.rot.items():
        d = qmul(q[0], qinv(q[-1]))                          # what turns the last pose into the first
        if d[0] < 0:
            d = -d
        rot[b] = qnorm(qmul(qslerp(np.broadcast_to(one, q.shape), np.broadcast_to(d, q.shape), w), q))
    hips = c.hips + (c.hips[0] - c.hips[-1]) * w[:, None]
    return Clip(rot, hips, c.fps, c.name)


def smooth(c, secs):
    k = max(1, int(round(secs * c.fps / 2)))
    if k < 1:
        return c
    ker = np.hanning(2 * k + 3)[1:-1]; ker /= ker.sum()
    f = lambda v: np.stack([np.convolve(np.pad(v[:, i], k, mode='edge'), ker, mode='valid') for i in range(v.shape[1])], -1)  # noqa: E731
    return Clip({b: qnorm(f(continuous(v))) for b, v in c.rot.items()}, f(c.hips), c.fps, c.name)


def info(c):
    lib.say(f'{c.name}: {c.duration:.2f} s, {c.n} frames at {c.fps:.0f}/s, {len(c.rot)} bones')
    tr = c.hips.max(0) - c.hips.min(0)
    lib.say(f'  hips (x hips height): start {np.round(c.hips[0], 2)}, end {np.round(c.hips[-1], 2)}, range {np.round(tr, 2)}')
    lib.say(f'  loop gap, start against end: {gap(c, 0, -1, False):.1f} degrees (pose), hips {100 * (c.hips[-1][1] - c.hips[0][1]):+.0f}% of their height')
    for b in KEY:
        if b in c.rot:
            lib.say(f'  {b:14s} turns up to {float(qangle(c.rot[b], np.broadcast_to(c.rot[b][0], c.rot[b].shape)).max()):5.1f} degrees from its first frame')


def parser():
    ap = argparse.ArgumentParser(prog='tools/blender/run edit', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('file', nargs='?'); ap.add_argument('--clip'); ap.add_argument('--out')
    ap.add_argument('--trim'); ap.add_argument('--append', action='append', default=[]); ap.add_argument('--blend', type=float, default=0.2)
    ap.add_argument('--repeat', type=int); ap.add_argument('--find-loop'); ap.add_argument('--mirror', action='store_true')
    ap.add_argument('--speed', type=float); ap.add_argument('--rotate', action='append', default=[])
    ap.add_argument('--toward', action='append', default=[]); ap.add_argument('--copy', action='append', default=[])
    ap.add_argument('--hips'); ap.add_argument('--in-place', action='store_true'); ap.add_argument('--narrow', type=float)
    ap.add_argument('--loop', type=float); ap.add_argument('--smooth', type=float); ap.add_argument('--info', action='store_true')
    ap.add_argument('--batch'); ap.add_argument('--only', default='')
    return ap


def edit(a):
    """One edit (parsed arguments) -> clip."""
    c = lib.load(a.file, a.clip)
    others = {f: lib.load(f) for f in {s.split('=', 1)[1] for s in a.copy} | {s.split('@')[0] for s in a.append}}
    if a.trim:
        c = trim(c, *span(a.trim, c.duration))
    for s in a.append:
        f, _, at = s.partition('@'); o = others[f]
        c = append(c, trim(o, *span(at, o.duration)) if at else o, a.blend)
    if a.repeat:
        c = repeat(c, a.repeat)
    if a.find_loop:
        s, i, j = find_loop(c, *span(a.find_loop, c.duration))
        lib.say(f'loop: {i / c.fps:.2f} to {j / c.fps:.2f} s ({(j - i) / c.fps:.2f} s), difference {s / 2:.1f} degrees')
        c = sample(c, np.arange(i, j + 1, dtype=float))
    if a.mirror:
        c = mirror(c)
    if a.speed:
        c = sample(c, np.linspace(0, c.n - 1, max(2, int(round((c.n - 1) / a.speed)) + 1)))
    for s in a.copy:
        names, f = s.split('=', 1); o = others[f]
        for b in names.split(','):
            b = b.strip(); parse(b + '=', '--copy')
            if b in o.rot:
                c.rot[b] = continuous(o.rot[b][np.arange(c.n) % max(1, o.n - 1)])
    for s in a.toward:
        b, v, at = parse(s, '--toward')
        if b in c.rot:
            c.rot[b] = continuous(qslerp(c.rot[b], np.broadcast_to([1.0, 0, 0, 0], c.rot[b].shape), float(v) * ramp(c.n, c.fps, at)))
    rot = list(a.rotate)
    if a.narrow:
        for side, s in (('left', -1), ('right', 1)):           # (her left is +x: turning about z by minus brings it in)
            rot.append(f'{side}UpperLeg=0,0,{s * a.narrow}')
            c.rot[side + 'Foot'] = continuous(qmul(c.rot[side + 'Foot'], np.tile(qeuler(0, 0, -s * a.narrow), (c.n, 1))))
    for s in rot:
        b, v, at = parse(s, '--rotate'); q = qeuler(*[float(x) for x in v.split(',')])
        have = c.rot.get(b, np.tile([1.0, 0, 0, 0], (c.n, 1)))
        c.rot[b] = continuous(qmul(qslerp(np.tile([1.0, 0, 0, 0], (c.n, 1)), np.tile(q, (c.n, 1)), ramp(c.n, c.fps, at)), have))
    if a.hips:
        c.hips = c.hips + np.array([float(x) for x in a.hips.split(',')])
    if a.in_place:
        c.hips = c.hips * np.array([0.0, 1, 0])
    if a.smooth:
        c = smooth(c, a.smooth)
    if a.loop:
        before = gap(c, 0, -1); c = loop(c, a.loop)
        lib.say(f'loop gap {before:.1f} -> {gap(c, 0, -1):.1f} degrees')
    return c


def batch(path, only):
    os.chdir(lib.ROOT)
    only = {x.strip() for x in only.split(',') if x.strip()}
    todo, done = [], 0
    for r in json.load(open(path)):
        name = os.path.splitext(os.path.basename(r['out']))[0]
        if only and name not in only:
            continue
        a = parser().parse_args([r['in'], '--out', r['out']] + [str(x) for x in r.get('args', [])])
        need = [a.file] + [s.split('@')[0] for s in a.append] + [s.split('=', 1)[1] for s in a.copy]
        miss = [f for f in need if not os.path.isfile(f)]
        if miss:
            lib.say(f'skipped {name}: no {", ".join(miss)}')
            continue
        todo.append(a)
    for a in todo:
        c = edit(a); c.name = os.path.splitext(os.path.basename(a.out))[0]
        lib.save(c, a.out); done += 1
        lib.say(f'{a.out} ({c.duration:.2f} s)')
    lib.say(f'{done} edited clips')


def main():
    ap = parser(); a = ap.parse_args(lib.argv())
    if a.batch:
        return batch(os.path.abspath(a.batch), a.only)
    if not a.file or not (a.out or a.info):
        ap.error('a clip and --out (or --info) are needed')
    c = edit(a)
    if a.info:
        info(c)
    if a.out:
        lib.save(c, a.out)
        lib.say(f'{a.out} ({c.duration:.2f} s)')


main()
