"""Shared parts of the Blender tools (run inside Blender: tools/blender/run <tool> ...).

Everything works on one clip format, `Clip`: rotations of the VRM humanoid bones relative to a T-pose, parent to
child ("normalized", as three-vrm uses them), Y up, facing +Z, her left = +X; the hips' position in units of the
hips' rest height. So a clip doesn't depend on the rig it came from, and edits are the same for every source.

  load(path, ...)   .vrma, .npz (a Clip as plain arrays), or .glb/.gltf/.fbx on a Mixamo or Unreal-style (Quaternius) skeleton -> Clip
  save(clip, path)  -> .vrma, through the VRM add-on's exporter, on a VRM rig; or .npz (for tools/motiongen, outside Blender)
  Rig(model)        a VRM model in Blender (cached as .blend: importing one takes ~20 s, opening it ~1 s)
"""
import hashlib, math, os, sys

import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SAMPLE = os.path.join(ROOT, 'models', 'samples', 'VRM1_Constraint_Twist_Sample.vrm')
CACHE = os.path.join(os.environ.get('XDG_CACHE_HOME', os.path.expanduser('~/.cache')), 'alice', 'blender')

# humanoid bone -> parent (VRM 1.0)
PARENT = {'hips': None, 'spine': 'hips', 'chest': 'spine', 'upperChest': 'chest', 'neck': 'upperChest', 'head': 'neck'}
for _s in ('left', 'right'):
    PARENT.update({_s + 'Shoulder': 'upperChest', _s + 'UpperArm': _s + 'Shoulder', _s + 'LowerArm': _s + 'UpperArm',
                   _s + 'Hand': _s + 'LowerArm', _s + 'UpperLeg': 'hips', _s + 'LowerLeg': _s + 'UpperLeg',
                   _s + 'Foot': _s + 'LowerLeg', _s + 'Toes': _s + 'Foot'})
    for _f, _j in (('Thumb', ('Metacarpal', 'Proximal', 'Distal')), ('Index', ('Proximal', 'Intermediate', 'Distal')),
                   ('Middle', ('Proximal', 'Intermediate', 'Distal')), ('Ring', ('Proximal', 'Intermediate', 'Distal')),
                   ('Little', ('Proximal', 'Intermediate', 'Distal'))):
        _p = _s + 'Hand'
        for _n in _j:
            PARENT[_s + _f + _n] = _p
            _p = _s + _f + _n
BONES = list(PARENT)


def _mixamo():
    m = {'Hips': 'hips', 'Spine': 'spine', 'Spine1': 'chest', 'Spine2': 'upperChest', 'Neck': 'neck', 'Head': 'head'}
    for S, s in (('Left', 'left'), ('Right', 'right')):
        m.update({S + 'Shoulder': s + 'Shoulder', S + 'Arm': s + 'UpperArm', S + 'ForeArm': s + 'LowerArm', S + 'Hand': s + 'Hand',
                  S + 'UpLeg': s + 'UpperLeg', S + 'Leg': s + 'LowerLeg', S + 'Foot': s + 'Foot', S + 'ToeBase': s + 'Toes'})
        for F, f in (('Thumb', 'Thumb'), ('Index', 'Index'), ('Middle', 'Middle'), ('Ring', 'Ring'), ('Pinky', 'Little')):
            js = ('Metacarpal', 'Proximal', 'Distal') if F == 'Thumb' else ('Proximal', 'Intermediate', 'Distal')
            for i, j in enumerate(js):
                m[f'{S}Hand{F}{i + 1}'] = s + f + j
    return {'mixamorig:' + k: v for k, v in m.items()}


def _unreal():
    m = {'pelvis': 'hips', 'spine_01': 'spine', 'spine_02': 'chest', 'spine_03': 'upperChest', 'neck_01': 'neck', 'Head': 'head', 'head': 'head'}
    for S, s in (('l', 'left'), ('r', 'right')):
        m.update({f'clavicle_{S}': s + 'Shoulder', f'upperarm_{S}': s + 'UpperArm', f'lowerarm_{S}': s + 'LowerArm', f'hand_{S}': s + 'Hand',
                  f'thigh_{S}': s + 'UpperLeg', f'calf_{S}': s + 'LowerLeg', f'foot_{S}': s + 'Foot', f'ball_{S}': s + 'Toes'})
        for F, f in (('thumb', 'Thumb'), ('index', 'Index'), ('middle', 'Middle'), ('ring', 'Ring'), ('pinky', 'Little')):
            js = ('Metacarpal', 'Proximal', 'Distal') if F == 'thumb' else ('Proximal', 'Intermediate', 'Distal')
            for i, j in enumerate(js):
                m[f'{F}_0{i + 1}_{S}'] = s + f + j
    return m


def say(*a):
    print('|', *a, flush=True)


def argv():
    return sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []


# --- quaternion arrays (w, x, y, z) ---
def qmul(a, b):
    w1, x1, y1, z1 = np.moveaxis(a, -1, 0); w2, x2, y2, z2 = np.moveaxis(b, -1, 0)
    return np.stack([w1 * w2 - x1 * x2 - y1 * y2 - z1 * z2, w1 * x2 + x1 * w2 + y1 * z2 - z1 * y2,
                     w1 * y2 - x1 * z2 + y1 * w2 + z1 * x2, w1 * z2 + x1 * y2 - y1 * x2 + z1 * w2], -1)


def qinv(a):
    return a * np.array([1.0, -1, -1, -1])


def qnorm(a):
    return a / np.linalg.norm(a, axis=-1, keepdims=True)


def continuous(q):
    """Flip signs so that neighbouring samples never jump to the other hemisphere."""
    q = q.copy()
    for i in range(1, len(q)):
        if np.dot(q[i], q[i - 1]) < 0:
            q[i] = -q[i]
    return q


def qslerp(a, b, t):
    """Slerp arrays a -> b by t (n,) or a number."""
    t = np.broadcast_to(np.asarray(t, float), a.shape[:-1])[..., None]
    d = np.sum(a * b, -1, keepdims=True)
    b = np.where(d < 0, -b, b); d = np.clip(np.abs(d), 0, 1)
    th = np.arccos(d); s = np.sin(th)
    lin = s < 1e-5
    sa = np.where(lin, 1 - t, np.sin((1 - t) * th) / np.where(lin, 1, s))
    sb = np.where(lin, t, np.sin(t * th) / np.where(lin, 1, s))
    return qnorm(sa * a + sb * b)


def qeuler(x, y, z):
    """Degrees, applied X then Y then Z in the parent's frame."""
    q = Matrix.Rotation(math.radians(z), 3, 'Z') @ Matrix.Rotation(math.radians(y), 3, 'Y') @ Matrix.Rotation(math.radians(x), 3, 'X')
    return np.array(q.to_quaternion())


def qangle(a, b):
    return np.degrees(2 * np.arccos(np.clip(np.abs(np.sum(a * b, -1)), 0, 1)))


# Blender (Z up, facing -Y) <-> VRM (Y up, facing +Z)
def _to_vrm(v):
    return np.stack([v[..., 0], v[..., 2], -v[..., 1]], -1)


def _to_bl(v):
    return np.stack([v[..., 0], -v[..., 2], v[..., 1]], -1)


def _q_to_vrm(q):
    return np.concatenate([q[..., :1], _to_vrm(q[..., 1:])], -1)


def _q_to_bl(q):
    return np.concatenate([q[..., :1], _to_bl(q[..., 1:])], -1)


class Clip:
    """rot: {bone: (n, 4)}, hips: (n, 3) position / hips rest height, fps, name."""

    def __init__(self, rot, hips, fps, name=''):
        self.rot, self.hips, self.fps, self.name = {k: continuous(v) for k, v in rot.items()}, hips, fps, name

    @property
    def n(self):
        return len(self.hips)

    @property
    def duration(self):
        return (self.n - 1) / self.fps

    def copy(self):
        return Clip({k: v.copy() for k, v in self.rot.items()}, self.hips.copy(), self.fps, self.name)

    def world(self, bone):
        """World rotation (delta from the T-pose) of a bone, (n, 4)."""
        q = None
        while bone:
            if bone in self.rot:
                q = self.rot[bone] if q is None else qmul(self.rot[bone], q)
            bone = PARENT[bone]
        return q

    def at(self, t):
        """A clip with one sample at time t (seconds)."""
        f = np.clip(t * self.fps, 0, self.n - 1); i = int(min(np.floor(f), max(0, self.n - 2))); u = f - i
        j = min(i + 1, self.n - 1)
        return Clip({k: qslerp(v[i:i + 1], v[j:j + 1], u) for k, v in self.rot.items()}, self.hips[i:i + 1] * (1 - u) + self.hips[j:j + 1] * u, self.fps)


# --- reading an animated armature ---
def read(arm, human, f0, f1, fps, name=''):
    """Sample an armature's pose (human: humanoid bone -> its bone name; rest pose = T-pose) into a Clip."""
    W = arm.matrix_world.copy()
    bones = [b for b in BONES if b in human and human[b] in arm.pose.bones]
    Rw = {b: (W @ arm.data.bones[human[b]].matrix_local).to_quaternion() for b in bones}
    _check_tpose(arm, human)
    rest = {b: np.array(Rw[b]) for b in bones}
    h0 = W @ arm.data.bones[human['hips']].head_local
    n = int(round(f1 - f0)) + 1
    D = {b: np.empty((n, 4)) for b in bones}; hips = np.empty((n, 3))
    sc = bpy.context.scene
    for i in range(n):
        sc.frame_set(int(round(f0)) + i)
        for b in bones:
            D[b][i] = (W @ arm.pose.bones[human[b]].matrix).to_quaternion().normalized()
        hips[i] = W @ arm.pose.bones[human['hips']].head
    world = {b: _q_to_vrm(qmul(D[b], np.broadcast_to(qinv(rest[b]), (n, 4)))) for b in bones}
    rot = {}
    for b in bones:
        p = PARENT[b]
        while p and p not in world:
            p = PARENT[p]
        rot[b] = qnorm(qmul(qinv(world[p]), world[b]) if p else world[b])
    off = _to_vrm((hips - np.array(h0)) / h0.z) + np.array([0, 1.0, 0])
    return Clip(rot, off, fps, name)


def _check_tpose(arm, human):
    """Retargeting by rest pose needs a T-pose rest: say so if this rig has none."""
    for s, x in (('left', 1), ('right', -1)):
        a, b = human.get(s + 'UpperArm'), human.get(s + 'Hand')
        if not a or not b:
            continue
        d = (arm.matrix_world @ arm.data.bones[b].head_local - arm.matrix_world @ arm.data.bones[a].head_local).normalized()
        off = math.degrees(math.acos(max(-1, min(1, d.x * x))))
        if off > 12:
            say(f'warning: the rest pose of {arm.name} is not a T-pose ({s} arm {off:.0f} degrees off): the arms will be off by that')


def _map(arm):
    """Which skeleton is this? Humanoid bone -> bone name."""
    names = set(arm.data.bones.keys())
    for table in (_mixamo(), _unreal()):
        m = {v: k for k, v in table.items() if k in names}
        if 'hips' in m and 'leftHand' in m:
            return m
    # (an FBX importer may drop the namespace: "mixamorig:Hips" -> "Hips" or "mixamorigHips")
    for strip in ('mixamorig', ''):
        m = {v: k.replace('mixamorig:', strip) for k, v in _mixamo().items() if k.replace('mixamorig:', strip) in names}
        if 'hips' in m and 'leftHand' in m:
            return m
    raise SystemExit(f'unknown skeleton (bones like {sorted(names)[:8]}): add it to lib._map')


def empty(fps=30):
    bpy.ops.wm.read_homefile(use_empty=True)
    set_fps(fps)


def set_fps(fps):
    r = bpy.context.scene.render
    r.fps, r.fps_base = int(round(fps)), 1.0


def use_action(arm, action):
    ad = arm.animation_data or arm.animation_data_create()
    for t in ad.nla_tracks:
        t.mute = True
    ad.action = action
    if action and len(action.slots):
        ad.action_slot = action.slots[0]


def actions(path):
    """Import a .glb/.gltf/.fbx into an empty scene: (armature, {clip name: action})."""
    empty()
    if path.lower().endswith('.fbx'):
        (bpy.ops.wm.fbx_import if hasattr(bpy.ops.wm, 'fbx_import') else bpy.ops.import_scene.fbx)(filepath=path)
    else:
        bpy.ops.import_scene.gltf(filepath=path)
    arms = [o for o in bpy.data.objects if o.type == 'ARMATURE']
    if not arms:
        raise SystemExit(f'no skeleton in {path}')
    for o in bpy.data.objects:
        if o.type == 'MESH':
            o.hide_viewport = True
    return arms[0], {a.name: a for a in bpy.data.actions}


def load(path, clip=None, rig=None):
    """Load a clip from a file (clip: its name, in a file with several)."""
    path = os.path.abspath(path)
    if path.lower().endswith('.npz'):                       # rot_<bone> (n, 4), hips (n, 3), fps: see save()
        z = np.load(path, allow_pickle=False)
        return Clip({k[4:]: z[k].astype(float) for k in z.files if k.startswith('rot_')}, z['hips'].astype(float), float(z['fps']),
                    os.path.splitext(os.path.basename(path))[0])
    if path.lower().endswith('.vrma'):
        r = rig or Rig(SAMPLE)
        return r.read_vrma(path)
    arm, acts = actions(path)
    if clip is None:
        if len(acts) > 1:
            raise SystemExit(f'{os.path.basename(path)} has {len(acts)} clips: name one (--clip), or list them with --list')
        clip = next(iter(acts))
    a = acts.get(clip) or next((v for k, v in acts.items() if k.lower() == clip.lower()), None)
    if not a:
        raise SystemExit(f'no clip "{clip}" in {os.path.basename(path)} (--list shows them)')
    use_action(arm, a)
    f0, f1 = a.frame_range
    return read(arm, _map(arm), f0, f1, bpy.context.scene.render.fps, clip)


# --- a VRM model in Blender ---
class Rig:
    """Opens a VRM model (from the cache when it is there) as the current scene. meshes=False: only its skeleton
    (converting and editing: posing the meshes on every frame is most of the work)."""

    def __init__(self, model=SAMPLE, meshes=False):
        model = os.path.abspath(model)
        st = os.stat(model)
        key = hashlib.sha1(f'{model}:{st.st_size}:{st.st_mtime_ns}:{bpy.app.version_string}'.encode()).hexdigest()[:12]
        self.blend = os.path.join(CACHE, f'{os.path.splitext(os.path.basename(model))[0]}-{key}.blend')
        self.model = model
        if not os.path.exists(self.blend):
            empty()
            bpy.ops.import_scene.vrm(filepath=model)
            os.makedirs(CACHE, exist_ok=True)
            bpy.ops.file.pack_all()
            bpy.ops.wm.save_as_mainfile(filepath=self.blend, compress=True)
        if not meshes:
            bones = self.blend[:-len('.blend')] + '-bones.blend'
            if not os.path.exists(bones):
                bpy.ops.wm.open_mainfile(filepath=self.blend)
                for o in [o for o in bpy.data.objects if o.type != 'ARMATURE']:
                    bpy.data.objects.remove(o)
                bpy.ops.outliner.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
                bpy.ops.wm.save_as_mainfile(filepath=bones, compress=True)
            self.blend = bones
        self.open()

    def open(self):
        bpy.ops.wm.open_mainfile(filepath=self.blend)
        self.arm = next(o for o in bpy.data.objects if o.type == 'ARMATURE')
        bpy.context.view_layer.objects.active = self.arm
        ext = self.arm.data.vrm_addon_extension
        hb = ext.vrm1.humanoid.human_bones
        self.human = {k.value: v.node.bone_name for k, v in hb.human_bone_name_to_human_bone().items() if v.node.bone_name}
        if 'hips' not in self.human:                            # a VRM 0.x model: its own table, VRM 1.0 names
            fix = {'ThumbProximal': 'ThumbMetacarpal', 'ThumbIntermediate': 'ThumbProximal'}
            for b in ext.vrm0.humanoid.human_bones:
                n = b.bone
                for a, c in fix.items():
                    if n.endswith(a):
                        n = n[:-len(a)] + c
                        break
                if b.node.bone_name:
                    self.human[n] = b.node.bone_name

    def read_vrma(self, path):
        set_fps(30)
        self.clear()
        bpy.ops.import_scene.vrma(filepath=path, armature_object_name=self.arm.name)
        a = self.arm.animation_data.action
        f0, f1 = a.frame_range
        c = read(self.arm, self.human, f0, f1, 30, os.path.splitext(os.path.basename(path))[0])
        self.clear()
        return c

    def clear(self):
        if self.arm.animation_data:
            self.arm.animation_data_clear()
        for p in self.arm.pose.bones:
            p.matrix_basis = Matrix()

    def apply(self, clip):
        """Key a clip onto the model (frames 0..n-1 at the clip's rate)."""
        self.clear()
        arm, human = self.arm, self.human
        act = bpy.data.actions.new(clip.name or 'clip')
        use_action(arm, act)
        set_fps(clip.fps)
        n = clip.n; frames = np.arange(n, dtype=float)
        W = arm.matrix_world.to_quaternion()

        def key(bone, prop, values):
            pb = arm.pose.bones[bone]
            if prop == 'rotation_quaternion':
                pb.rotation_mode = 'QUATERNION'
            path = pb.path_from_id(prop)
            for i in range(values.shape[1]):
                fc = act.fcurve_ensure_for_datablock(arm, path, index=i, group_name=bone)
                fc.keyframe_points.clear(); fc.keyframe_points.add(n)
                co = np.empty(n * 2); co[0::2] = frames; co[1::2] = values[:, i]
                fc.keyframe_points.foreach_set('co', co)
                fc.keyframe_points.foreach_set('interpolation', np.ones(n, dtype=np.int32))        # linear
                fc.update()

        # a humanoid bone this model lacks (upperChest, chest) passes its rotation on to its children
        carried = {}
        for b in BONES:
            q = clip.rot.get(b)
            p = PARENT[b]
            if p in carried:
                q = qmul(carried[p], q) if q is not None else carried[p]
            if b not in human or human[b] not in arm.pose.bones:
                if q is not None:
                    carried[b] = q
                continue
            if q is None:
                continue
            rest = np.array((W @ arm.data.bones[human[b]].matrix_local.to_quaternion()).normalized())
            basis = qmul(qmul(np.broadcast_to(qinv(rest), q.shape), _q_to_bl(q)), np.broadcast_to(rest, q.shape))
            key(human[b], 'rotation_quaternion', continuous(qnorm(basis)))
        hb = arm.data.bones[human['hips']]
        h = (arm.matrix_world @ hb.head_local).z
        d = _to_bl(clip.hips - np.array([0, 1.0, 0])) * h          # world offset from the rest position
        R = np.array((arm.matrix_world @ hb.matrix_local).to_3x3().normalized())
        key(human['hips'], 'location', d @ R)                        # (row vectors: d @ R = R^-1 d)
        sc = bpy.context.scene
        sc.frame_start, sc.frame_end = 0, n - 1
        sc.frame_set(0)
        return act


def save(clip, path, rig=None):
    """Write a clip as .vrma (on the sample rig unless given another), or as .npz (plain arrays)."""
    if path.lower().endswith('.npz'):
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        np.savez_compressed(path, hips=clip.hips, fps=clip.fps, **{'rot_' + b: q for b, q in clip.rot.items()})
        return
    r = rig or Rig(SAMPLE)
    r.apply(clip)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    res = bpy.ops.export_scene.vrma(filepath=os.path.abspath(path), armature_object_name=r.arm.name)
    if 'FINISHED' not in res or not os.path.exists(path):
        raise SystemExit(f'the VRM add-on did not write {path}')
    r.clear()
