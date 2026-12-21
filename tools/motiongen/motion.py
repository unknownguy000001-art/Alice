"""The maths of tools/motiongen (numpy only): clips between her skeleton and Kimodo's, her feet, and scores.

A clip is the .npz of tools/blender (lib.save): rot_<bone> (n, 4) w x y z, relative to a T-pose, parent to child; hips
(n, 3) in units of the hips' rest height; fps. Y up, facing +Z, her left = +X. Kimodo's SOMA skeleton uses the same axes,
in metres; its neutral pose (all rotations zero) is a T-pose too, so world rotations carry over as they are. (Its
global_rot_offsets only turn joint axes for BVH files: not needed here.)"""
import json, struct
import numpy as np

SIDES = ('left', 'right')
PARENT = {'hips': None, 'spine': 'hips', 'chest': 'spine', 'upperChest': 'chest', 'neck': 'upperChest', 'head': 'neck'}
for _s in SIDES:
    PARENT.update({_s + 'Shoulder': 'upperChest', _s + 'UpperArm': _s + 'Shoulder', _s + 'LowerArm': _s + 'UpperArm', _s + 'Hand': _s + 'LowerArm',
                   _s + 'UpperLeg': 'hips', _s + 'LowerLeg': _s + 'UpperLeg', _s + 'Foot': _s + 'LowerLeg', _s + 'Toes': _s + 'Foot'})
BODY = list(PARENT)
# her bone -> SOMA joint (Neck2 and the ends of hands and feet are filled in by to_soma)
SOMA = {'hips': 'Hips', 'spine': 'Spine1', 'chest': 'Spine2', 'upperChest': 'Chest', 'neck': 'Neck1', 'head': 'Head'}
for _s, _S in (('left', 'Left'), ('right', 'Right')):
    SOMA.update({_s + 'Shoulder': _S + 'Shoulder', _s + 'UpperArm': _S + 'Arm', _s + 'LowerArm': _S + 'ForeArm', _s + 'Hand': _S + 'Hand',
                 _s + 'UpperLeg': _S + 'Leg', _s + 'LowerLeg': _S + 'Shin', _s + 'Foot': _S + 'Foot', _s + 'Toes': _S + 'ToeBase'})


# --- quaternions (w, x, y, z), arrays of any shape ---
def qmul(a, b):
    w1, x1, y1, z1 = np.moveaxis(np.asarray(a, float), -1, 0); w2, x2, y2, z2 = np.moveaxis(np.asarray(b, float), -1, 0)
    return np.stack([w1*w2 - x1*x2 - y1*y2 - z1*z2, w1*x2 + x1*w2 + y1*z2 - z1*y2, w1*y2 - x1*z2 + y1*w2 + z1*x2, w1*z2 + x1*y2 - y1*x2 + z1*w2], -1)


def qinv(a): return a * np.array([1.0, -1, -1, -1])
def qnorm(a): return a / np.linalg.norm(a, axis=-1, keepdims=True)
def qrot(q, v): return qmul(qmul(q, np.concatenate([np.zeros(np.shape(v)[:-1] + (1,)), v], -1)), qinv(q))[..., 1:]
def qyaw(a): a = np.asarray(a, float) / 2; return np.stack([np.cos(a), 0 * a, np.sin(a), 0 * a], -1)
def qangle(a, b): return np.degrees(2 * np.arccos(np.clip(np.abs(np.sum(a * b, -1)), 0, 1)))


def qslerp(a, b, t):
    a, b = np.broadcast_arrays(np.asarray(a, float), np.asarray(b, float))
    t = np.broadcast_to(np.asarray(t, float), a.shape[:-1])[..., None]
    d = np.sum(a * b, -1, keepdims=True); b = np.where(d < 0, -b, b); d = np.clip(np.abs(d), 0, 1)
    th = np.arccos(d); s = np.sin(th); lin = s < 1e-6; s1 = np.where(lin, 1, s)
    return qnorm(np.where(lin, 1 - t, np.sin((1 - t) * th) / s1) * a + np.where(lin, t, np.sin(t * th) / s1) * b)


def qbetween(a, b):
    """The shortest turn from direction a to b."""
    a = a / np.linalg.norm(a, axis=-1, keepdims=True); b = b / np.linalg.norm(b, axis=-1, keepdims=True)
    return qnorm(np.concatenate([1 + np.sum(a * b, -1, keepdims=True), np.cross(a, b)], -1))


def continuous(q):
    q = q.copy()
    for i in range(1, len(q)):
        if np.dot(q[i], q[i - 1]) < 0: q[i] = -q[i]
    return q


def mat_to_q(m):
    m = np.asarray(m, float); t = lambda i, j: m[..., i, j]  # noqa: E731
    # four candidates, each exact when its own first term is large: take the largest
    c = np.stack([np.stack([1 + t(0,0) + t(1,1) + t(2,2), t(2,1) - t(1,2), t(0,2) - t(2,0), t(1,0) - t(0,1)], -1),
                  np.stack([t(2,1) - t(1,2), 1 + t(0,0) - t(1,1) - t(2,2), t(0,1) + t(1,0), t(0,2) + t(2,0)], -1),
                  np.stack([t(0,2) - t(2,0), t(0,1) + t(1,0), 1 - t(0,0) + t(1,1) - t(2,2), t(1,2) + t(2,1)], -1),
                  np.stack([t(1,0) - t(0,1), t(0,2) + t(2,0), t(1,2) + t(2,1), 1 - t(0,0) - t(1,1) + t(2,2)], -1)], -2)
    k = np.argmax(np.stack([c[..., i, i] for i in range(4)], -1), -1)
    return qnorm(np.take_along_axis(c, k[..., None, None], -2)[..., 0, :])


def q_to_mat(q):
    return np.stack([qrot(q, np.broadcast_to(e, np.shape(q)[:-1] + (3,))) for e in np.eye(3)], -1)


smooth = lambda x: np.clip(x, 0, 1) ** 2 * (3 - 2 * np.clip(x, 0, 1))  # noqa: E731


class Clip:
    def __init__(self, rot, hips, fps=30.0):
        self.rot, self.hips, self.fps = {b: continuous(qnorm(np.asarray(q, float))) for b, q in rot.items()}, np.asarray(hips, float), float(fps)

    @classmethod
    def load(cls, path):
        z = np.load(path, allow_pickle=False)
        return cls({k[4:]: z[k] for k in z.files if k.startswith('rot_')}, z['hips'], z['fps'])

    def save(self, path): np.savez_compressed(path, hips=self.hips, fps=self.fps, **{'rot_' + b: q for b, q in self.rot.items()})

    n = property(lambda self: len(self.hips))
    duration = property(lambda self: (self.n - 1) / self.fps)

    def at(self, t, wrap=False):
        """The poses at these times (seconds); wrap: it is a loop."""
        t = np.atleast_1d(np.asarray(t, float))
        f = np.mod(t, self.duration) * self.fps if wrap else np.clip(t * self.fps, 0, self.n - 1)
        i = np.minimum(f.astype(int), self.n - 2); u = f - i
        return Clip({b: qslerp(q[i], q[i + 1], u) for b, q in self.rot.items()}, self.hips[i] * (1 - u[:, None]) + self.hips[i + 1] * u[:, None], self.fps)

    def world(self):
        """World rotation of every body bone; a bone the clip lacks follows its parent."""
        out, one = {}, np.tile([1.0, 0, 0, 0], (self.n, 1))
        for b in BODY:
            p = out[PARENT[b]] if PARENT[b] else one
            out[b] = qmul(p, self.rot[b]) if b in self.rot else p
        return out

    def turned(self, yaw, move=(0, 0, 0)):
        """Turned about the vertical through the origin, then moved (hips heights)."""
        q = np.broadcast_to(qyaw(yaw), (self.n, 4)); rot = dict(self.rot); rot['hips'] = qmul(q, rot['hips'])
        return Clip(rot, qrot(q, self.hips) + np.asarray(move, float), self.fps)


def join(clips, fade=0.0):
    """Clips one after the other (each already placed in the world), cross-faded over `fade` seconds."""
    a = clips[0]
    for b in clips[1:]:
        k = int(round(fade * a.fps)); one = [1.0, 0, 0, 0]; w = smooth(np.linspace(0, 1, k + 2)[1:-1])
        rot = {}
        for x in set(a.rot) | set(b.rot):
            p = a.rot.get(x, np.tile(one, (a.n, 1))); q = b.rot.get(x, np.tile(one, (b.n, 1)))
            rot[x] = np.concatenate([p[:a.n - k], qslerp(p[a.n - k:], q[:k], w), q[k:]]) if k else np.concatenate([p, q])
        h = np.concatenate([a.hips[:a.n - k], a.hips[a.n - k:] * (1 - w[:, None]) + b.hips[:k] * w[:, None], b.hips[k:]]) if k else np.concatenate([a.hips, b.hips])
        a = Clip(rot, h, a.fps)
    return a


# --- her body ---
class Rig:
    """Where a VRM model's joints are in its T-pose (metres, facing +Z, her left = +X)."""

    def __init__(self, path):
        with open(path, 'rb') as f:
            f.read(12); n, _ = struct.unpack('<II', f.read(8)); g = json.loads(f.read(n))
        ext, nodes = g['extensions'], g['nodes']; v0 = 'VRM' in ext and 'VRMC_vrm' not in ext
        human = {b['bone']: b['node'] for b in ext['VRM']['humanoid']['humanBones']} if v0 else {b: v['node'] for b, v in ext['VRMC_vrm']['humanoid']['humanBones'].items()}
        parent = {c: i for i, x in enumerate(nodes) for c in x.get('children', [])}

        def place(i):
            p = np.zeros(3)
            while i is not None:
                x = nodes[i]; r = x.get('rotation', [0, 0, 0, 1])
                p = qrot(np.array([r[3], *r[:3]], float), p * np.array(x.get('scale', [1, 1, 1]), float)) + np.array(x.get('translation', [0, 0, 0]), float)
                i = parent.get(i)
            return p * np.array([-1, 1, -1]) if v0 else p
        self.pos = {b: place(human[b]) for b in BODY if b in human}
        self.h = self.pos['hips'][1]
        self.leg = float(np.mean([self.pos[s + 'UpperLeg'][1] - self.pos[s + 'Foot'][1] for s in SIDES]))
        self.toes = all(s + 'Toes' in self.pos for s in SIDES)

    def feet(self, clip, world=None):
        """Joint positions of the legs (metres): {left/right + UpperLeg, LowerLeg, Foot, Toes: (n, 3)}, plus hips."""
        w = world or clip.world(); out = {'hips': clip.hips * self.h}
        for s in SIDES:
            for b in ('UpperLeg', 'LowerLeg', 'Foot', 'Toes'):
                p = PARENT[s + b]
                off = self.pos[s + b] - self.pos[p] if s + b in self.pos else np.array([0, -self.pos[p][1] * 0.6, self.h * 0.1])
                out[s + b] = out[p] + qrot(w[p], np.broadcast_to(off, (clip.n, 3)))
        return out

    def walk_speed(self, clip):
        """How fast a walk in place would carry her (m/s): the median backward speed of the lower foot (as motion.js measures it)."""
        f = self.feet(clip); y = np.stack([f[s + 'Foot'][:, 1] for s in SIDES]); z = np.stack([f[s + 'Foot'][:, 2] for s in SIDES])
        low = y.argmin(0); i = np.arange(clip.n - 1); same = low[1:] == low[:-1]
        return float(np.median(np.abs(z[low[1:], i + 1] - z[low[1:], i])[same]) * clip.fps)

    def ik(self, clip, target):
        """Both ankles to target {side: (n, 3)} by turning thighs and shins (knees keep their side); the feet keep their world turn."""
        w = clip.world(); f = self.feet(clip, w); rot = dict(clip.rot)
        for s in SIDES:
            S, E, W = f[s + 'UpperLeg'], f[s + 'LowerLeg'], f[s + 'Foot']; a = np.linalg.norm(E - S, axis=-1); b = np.linalg.norm(W - E, axis=-1)
            D = target[s] - S; d = np.linalg.norm(D, axis=-1); D = D / d[:, None]; d = np.clip(d, abs(a - b) + 1e-4, (a + b) * 0.9995)
            fwd = qrot(w[s + 'UpperLeg'], np.broadcast_to([0, 0, 1.0], S.shape)); bend = E - (S + W) / 2      # knee: where it is, or forward when the leg is straight
            P = bend + fwd * 0.05 * a[:, None]; P = P - np.sum(P * D, -1, keepdims=True) * D; P = P / np.linalg.norm(P, axis=-1, keepdims=True)
            c = np.clip((a * a + d * d - b * b) / (2 * a * d), -1, 1)[:, None]; K = S + a[:, None] * (D * c + P * np.sqrt(1 - c * c)); T = S + D * d[:, None]
            up = qmul(qbetween(E - S, K - S), w[s + 'UpperLeg'])
            lo = qmul(qbetween(qrot(qmul(up, qinv(w[s + 'UpperLeg'])), W - E), T - K), qmul(qmul(up, qinv(w[s + 'UpperLeg'])), w[s + 'LowerLeg']))
            rot[s + 'UpperLeg'] = qmul(qinv(w['hips']), up); rot[s + 'LowerLeg'] = qmul(qinv(up), lo); rot[s + 'Foot'] = qmul(qinv(lo), w[s + 'Foot'])
        return Clip(rot, clip.hips, clip.fps)


# --- between her and Kimodo's SOMA skeleton ---
ANKLE = 0.0619                             # SOMA's ankle joints above the floor (somaskel77_standard_tpose.bvh)


class Soma:
    """names, parents and neutral joints (J, 3) of a SOMA skeleton."""

    def __init__(self, names, parents, neutral, rig):
        self.names, self.parents, self.neutral, self.rig = list(names), list(parents), np.asarray(neutral, float), rig
        self.ix = {n: i for i, n in enumerate(self.names)}
        T = self.neutral - self.neutral[self.parents.index(-1)]
        ankle = T[self.ix['LeftFoot'], 1]; self.legs = T[self.ix['LeftLeg'], 1] - ankle
        self.k = rig.leg / self.legs                          # her metres per SOMA metre: by leg length, so strides fit her legs
        self.h = ANKLE - ankle                                # its root height, standing in a T-pose with the soles on the floor

    def fk(self, world, root):
        """Joint positions from world rotations (n, J, 4) and the root's position."""
        p = np.zeros(world.shape[:-1] + (3,))
        for j, a in enumerate(self.parents):
            p[:, j] = root if a < 0 else p[:, a] + qrot(world[:, a], np.broadcast_to(self.neutral[j] - self.neutral[a], (len(world), 3)))
        return p

    def to(self, clip):
        """Her poses -> (world rotations (n, J, 4), root (n, 3) metres), on SOMA's body."""
        w = clip.world(); q = np.zeros((clip.n, len(self.names), 4)); done = {S: b for b, S in SOMA.items()}
        for j, n in enumerate(self.names):
            if n in done: q[:, j] = w[done[n]]
            elif n == 'Neck2': q[:, j] = qslerp(w['neck'], w['head'], 0.5)
            else: q[:, j] = q[:, self.parents[j]]      # stiff with its parent
        off = (clip.hips - [0, 1, 0]) * self.rig.h / self.k
        return q, off + [0, self.h, 0]

    def back(self, world, root):
        """SOMA motion -> a clip on her (body bones only)."""
        w = {b: world[:, self.ix[S]] for b, S in SOMA.items()}
        rot = {b: qmul(qinv(w[PARENT[b]]), w[b]) if PARENT[b] else w[b] for b in BODY}
        return Clip(rot, (np.asarray(root, float) - [0, self.h, 0]) * self.k / self.rig.h + [0, 1, 0], 30)


# --- finishing a take on her ---
def runs(mask):
    """[(start, end)] of the True stretches (end included)."""
    m = np.concatenate([[False], mask, [False]]).astype(int); d = np.diff(m)
    return list(zip(np.where(d == 1)[0], np.where(d == -1)[0] - 1))


def pin_ends(clip, first, last, frames=8):
    """Make the first and last pose exactly these (one-frame clips), spreading the small difference over `frames`; fingers go from
    the first pose's to the last one's (Kimodo has none)."""
    n = clip.n; i = np.arange(n); a = 1 - smooth(i / frames); b = 1 - smooth((n - 1 - i) / frames); one = np.tile([1.0, 0, 0, 0], (n, 1)); rot = {}
    for x in set(clip.rot) | set(first.rot) | set(last.rot):
        p, q = first.rot.get(x, one[:1])[0], last.rot.get(x, one[:1])[0]
        if x not in clip.rot: rot[x] = qslerp(np.tile(p, (n, 1)), np.tile(q, (n, 1)), smooth(i / (n - 1))); continue
        c = clip.rot[x]; da, db = qmul(p, qinv(c[0])), qmul(q, qinv(c[-1]))
        rot[x] = qmul(qslerp(one, np.tile(db * np.sign(db[0] or 1), (n, 1)), b), qmul(qslerp(one, np.tile(da * np.sign(da[0] or 1), (n, 1)), a), c))
    return Clip(rot, clip.hips + (first.hips[0] - clip.hips[0]) * a[:, None] + (last.hips[0] - clip.hips[-1]) * b[:, None], clip.fps)


def plant(clip, rig, contact):
    """Keep planted feet where they are (contact {side: (n,) bool}): the ball of the foot stays on one spot through each contact, and
    the correction eases over the swing between. Contacts that touch the clip's ends keep the end pose's spot. Returns (clip, corrections in metres)."""
    f = rig.feet(clip); target, size = {}, []
    for s in SIDES:
        ball, n = f[s + 'Toes'], clip.n; know = {0: np.zeros(3), n - 1: np.zeros(3)}
        for a, b in runs(contact[s]):
            if b - a < 2: continue
            spot = ball[0] if a == 0 else ball[-1] if b == n - 1 else np.median(ball[a:b + 1], 0)
            if a == 0 and b == n - 1: continue                              # never lifted: nothing to pin it to
            if a and b < n - 1: spot = np.array([spot[0], rig.pos[s + 'Toes'][1] if rig.toes else spot[1], spot[2]])       # on the floor
            for i in range(a, b + 1): know[i] = spot - ball[i]
        ks = np.array(sorted(know)); d = np.zeros((n, 3))
        for i in range(n):
            j = np.searchsorted(ks, i)
            if ks[min(j, len(ks) - 1)] == i: d[i] = know[i]
            else: u = smooth((i - ks[j - 1]) / (ks[j] - ks[j - 1])); d[i] = know[ks[j - 1]] * (1 - u) + know[ks[j]] * u
        target[s] = f[s + 'Foot'] + d; size.append(np.linalg.norm(d, axis=-1).max())
    return rig.ik(give(clip, rig, target), target), max(size)


def give(clip, rig, target, reach=0.985):
    """Lower her hips, smoothly, where a foot's target is further than a nearly straight leg reaches: otherwise the knee locks and snaps.
    The first and last frame stay."""
    n = clip.n; hips = clip.hips.copy(); i = np.arange(n); ends = smooth(i / 6) * smooth((n - 1 - i) / 6); k = np.exp(-0.5 * (np.arange(-6, 7) / 2.5) ** 2); k /= k.sum()
    for _ in range(4):
        f = rig.feet(Clip(clip.rot, hips, clip.fps)); need = np.zeros(n)
        for s in SIDES:
            L = reach * sum(np.linalg.norm(rig.pos[s + a] - rig.pos[s + b]) for a, b in (('UpperLeg', 'LowerLeg'), ('LowerLeg', 'Foot')))
            D = f[s + 'UpperLeg'] - target[s]; flat = np.sum(D[:, [0, 2]] ** 2, -1); need = np.maximum(need, D[:, 1] - np.sqrt(np.maximum(L * L - flat, (0.5 * L) ** 2)))
        if need.max() < 5e-4: break
        wide = np.array([need[max(0, j - 3):j + 4].max() for j in i])               # reach the lowest point in time, then ease
        hips[:, 1] -= np.convolve(np.pad(wide, 6, mode='edge'), k, mode='valid') * ends / rig.h
    return Clip(clip.rot, hips, clip.fps)


def snap(clip):
    """The fastest turn of an arm or leg bone from one frame to the next (degrees): her walk has 11."""
    return max(float(qangle(q[1:], q[:-1]).max()) for b, q in clip.rot.items() if b in BODY and ('Leg' in b or 'Arm' in b))


def contacts_by_motion(clip, rig, height=0.02, speed=0.25):
    """Which feet are down, judged on her: the ball low and slow (metres above its lowest, metres a second)."""
    f = rig.feet(clip); out = {}
    for s in SIDES:
        p = f[s + 'Toes']; v = np.linalg.norm(np.gradient(p[:, [0, 2]], axis=0), axis=-1) * clip.fps
        out[s] = (p[:, 1] < p[:, 1].min() + height) & (v < speed)
    return out


def slide(clip, rig, contact):
    """How far planted feet slide, in all (metres), and the fastest (m/s)."""
    f = rig.feet(clip); total, top = 0.0, 0.0
    for s in SIDES:
        v = np.linalg.norm(np.diff(f[s + 'Toes'][:, [0, 2]], axis=0), axis=-1); on = contact[s][1:] & contact[s][:-1]
        total += float(v[on].sum()); top = max(top, float(v[on].max() * clip.fps) if on.any() else 0)
    return total, top


def jerk(clip, rig):
    """Roughness: the 95th percentile of the bones' angular acceleration (degrees/s^2, mean over the big bones)."""
    w = clip.world(); r = []
    for b in ('hips', 'upperChest', 'head', 'leftUpperArm', 'rightUpperArm', 'leftLowerArm', 'rightLowerArm', 'leftUpperLeg', 'rightUpperLeg', 'leftLowerLeg', 'rightLowerLeg'):
        q = w[b]; d = qmul(q[1:], qinv(q[:-1])); d = d * np.sign(d[:, :1] + 1e-12); v = 2 * d[:, 1:] * clip.fps
        r.append(np.percentile(np.linalg.norm(np.diff(v, axis=0), axis=-1) * clip.fps, 95))
    return float(np.degrees(np.mean(r)))


def heading(clip):
    """Which way her hips face (radians, unwrapped)."""
    v = qrot(clip.rot['hips'], np.broadcast_to([0, 0, 1.0], (clip.n, 3))); return np.unwrap(np.arctan2(v[:, 0], v[:, 2]))
