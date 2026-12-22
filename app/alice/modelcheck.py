"""The model check on the Models tab: what a .vrm brings along, green / yellow / red, one plain sentence for each problem.

Reads only the JSON part of the file. What a hanging part is, is decided by the names in app/defaults/springs.json, the same rules
as in app/web/js/springs.js (tools/springtest.py checks that both count the same)."""
import json, os, re

from . import settings as cfg

FACES = {'joy': 'happy', 'happy': 'happy', 'angry': 'angry', 'sorrow': 'sad', 'sad': 'sad', 'fun': 'relaxed', 'relaxed': 'relaxed'}
MOUTH = {'a': 'a', 'aa': 'a', 'i': 'i', 'ih': 'i', 'u': 'u', 'ou': 'u', 'e': 'e', 'ee': 'e', 'o': 'o', 'oh': 'o'}
TRIS = (100_000, 200_000)                          # more than that: yellow, red
RANK = {'green': 0, 'yellow': 1, 'red': 2}
_rules = None


def rules():
    global _rules
    if _rules is None:
        with open(os.path.join(cfg.ROOT, 'app', 'defaults', 'springs.json')) as f:
            r = json.load(f)
        _rules = {**r, 'never': re.compile(r['never']), 'kinds': [(k, re.compile(x)) for k, x in r['kinds']], 'noise': re.compile(r['noise'])}
    return _rules


def words(name):
    return re.sub(r'[\W\d_]+', ' ', re.sub(r'([a-z])([A-Z])', r'\1 \2', name or '')).lower().strip()


def kind_of(name):
    """a kind of springs.json, 'other' (it is something, but nothing we know), or None (the name says nothing)"""
    r, w = rules(), words(name)
    if r['never'].search(w):
        return 'other'
    for k, x in r['kinds']:
        if x.search(w):
            return k
    return 'other' if any(len(x) > 2 and not r['noise'].search(x) for x in w.split(' ')) else None


def names_path(model):
    """the list of one model's joints whose names say nothing (tools/hairjoints.py)"""
    return os.path.join(cfg.ROOT, 'app', 'defaults', 'springs', os.path.splitext(os.path.basename(model))[0] + '.json')


def own_names(model):
    """{joint: its kind} from that list; {} if there is none"""
    try:
        with open(names_path(model)) as f:
            return {n: k for k, ns in json.load(f)['joints'].items() for n in ns}
    except FileNotFoundError:
        return {}


def spring_groups(j):
    """{spring bone: its group's name} (the last group that has it)"""
    return _groups(j)[0]


def _groups(j):
    ext, nodes = j.get('extensions', {}), j.get('nodes', [])
    group = {}
    if 'VRMC_vrm' in ext:
        sb = ext.get('VRMC_springBone') or {}
        for s in sb.get('springs', []):
            for x in s.get('joints', [])[:-1]:     # (the last one is only the end of the one before)
                group[x['node']] = s.get('name', '')
        colliders = len(sb.get('colliders', []))
    else:
        sa = ext.get('VRM', {}).get('secondaryAnimation') or {}
        for g in sa.get('boneGroups', []):
            todo = [b for b in g.get('bones', []) if 0 <= b < len(nodes)]
            while todo:
                b = todo.pop()
                group[b] = g.get('comment', '')
                todo += nodes[b].get('children', [])
        colliders = sum(len(g.get('colliders', [])) for g in sa.get('colliderGroups', []))
    return group, colliders


def springs(j, own=None):
    """({kind: how many spring bones}, how many colliders). own: own_names() of the model"""
    nodes = j.get('nodes', [])
    parent = {c: i for i, n in enumerate(nodes) for c in n.get('children', [])}
    group, colliders = _groups(j)
    kinds, own = {}, own or {}

    def kind(b):
        if b not in kinds:
            p = parent.get(b)
            kinds[b] = own.get(nodes[b].get('name')) or kind_of(nodes[b].get('name')) or (kind(p) if p in group else kind_of(group[b])) or 'other'
        return kinds[b]
    count = {}
    for b in group:
        count[kind(b)] = count.get(kind(b), 0) + 1
    return count, colliders


def expressions(j):
    """the presets that move something"""
    ext = j.get('extensions', {})
    if 'VRMC_vrm' in ext:
        ps = (ext['VRMC_vrm'].get('expressions') or {}).get('preset') or {}
        return {k.lower() for k, v in ps.items() if any(v.get(b) for b in ('morphTargetBinds', 'materialColorBinds', 'textureTransformBinds'))}
    gs = (ext.get('VRM', {}).get('blendShapeMaster') or {}).get('blendShapeGroups') or []
    return {(g.get('presetName') or '').lower() for g in gs if g.get('binds') or g.get('materialValues')}


def check(j, tris, own=None):
    """{'level': the worst one, 'rows': [{what, value, level, text}]}; text only where something is missing"""
    ex, (kinds, colliders) = expressions(j), springs(j, own)
    R, rows = rules(), []

    def row(what, value, level='green', text=''):
        rows.append({'what': what, 'value': value, 'level': level, **({'text': text} if text else {})})
    faces, mouth = {FACES[x] for x in ex if x in FACES}, {MOUTH[x] for x in ex if x in MOUTH}
    if len(faces) == 4:
        row('Face expressions', '4 of 4')
    elif faces:
        row('Face expressions', f'{len(faces)} of 4', 'yellow', f"She can't look {' or '.join(sorted({'happy', 'angry', 'sad', 'relaxed'} - faces))}.")
    else:
        row('Face expressions', 'none', 'red', 'Her face never changes.')
    if 'blink' in ex or {'blink_l', 'blink_r'} <= ex or {'blinkleft', 'blinkright'} <= ex:
        row('Blinking', 'yes')
    else:
        row('Blinking', 'no', 'red', "She can't blink.")
    if len(mouth) == 5:
        row('Mouth shapes', '5 of 5')
    elif mouth:
        row('Mouth shapes', f'{len(mouth)} of 5', 'yellow', 'Her mouth will only partly fit what she says.')
    else:
        row('Mouth shapes', 'none', 'red', "Her mouth won't move when she talks.")
    hair, clothes = (sum(kinds.get(k, 0) for k in R[x]) for x in ('hair_weight', 'clothes_weight'))
    other = kinds.get('other', 0)
    unknown = f' {other} hanging parts have names that don’t say what they are, so they move as the model was made.' if other else ''
    if not kinds:
        row('Hair springs', '0', 'red', 'Her hair is stiff: the model has nothing that swings.')
        row('Clothes springs', '0', 'red', 'Her clothes are stiff too.')
    else:
        row('Hair springs', str(hair), *(('green',) if hair else ('yellow', f'No swinging hair found by name, so “Hair weight” does nothing.{unknown}')))
        row('Clothes springs', str(clothes), *(('green',) if clothes else ('yellow', f"No swinging clothes found by name, so “Clothes weight” does nothing.{'' if not hair else unknown}")))
    if colliders or not kinds:
        row('Colliders', str(colliders))
    else:
        row('Colliders', '0', 'yellow', 'The model has none of its own: Alice’s own for legs and trunk are used, so hair may still go through her arms or head.')
    level = 'green' if tris <= TRIS[0] else 'yellow' if tris <= TRIS[1] else 'red'
    row('Triangles', f'{tris:,}', level, {'green': '', 'yellow': 'A detailed model: she needs more of the graphics chip.', 'red': 'A very heavy model: she may be slow and warm up the laptop.'}[level])
    return {'level': max((r['level'] for r in rows), key=RANK.get), 'rows': rows, 'springs': kinds}
