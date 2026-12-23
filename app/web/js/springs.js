// Hair, skirt, sleeves, ribbons, ears, tails and accessories, with weight: her spring bones, stepped here instead of by three-vrm.
//
// - Fixed steps of 1/72 s, the leftover time carried over; between two frames the bones they hang from are interpolated, and between two
//   steps the picture is. So they move the same at 16 and at 144 frames per second. (three-vrm's own update does one step a frame,
//   with the drag per step.) The arithmetic of a step is three-vrm's (Verlet, the model's own colliders, centers and limits).
// - A part whose name says what it is (springs.json) gets weight (TUNE): accelerations in m/s², so it does the same on every model.
//   Everything else keeps the model's own numbers.
// - Gravity pulls all the time, but the part of it that would bend the shape the model was made in (her rest pose) is taken off, in the
//   bone's own frame: standing, her hairstyle and skirt are as they were made; as soon as something tilts, it hangs down.
// - Her body: besides the model's own colliders, one capsule per leg part and two for the trunk, measured from her mesh. No tail is
//   pushed further out than it is in the rest pose.
import * as THREE from 'three';
import { Shell } from './shell.js';

export const STEP = 1 / 72;
const MOST = 18;                       // steps in one frame at most (a frame of 0.25 s); the rest of the time is dropped
// spring: pull back to its shape at the root of a chain, and at its tip (m/s²). weight: gravity (m/s²). damp: damping ratio at the
// root and at the tip (1: never swings past). air: how much of the breeze it feels.
const TUNE = {
  long: { spring: [10, 5], weight: 13, damp: [0.82, 0.74], air: 1 },          // hair from LONG[1] on; between the two: a mix
  short: { spring: [30, 24], weight: 3, damp: [0.62, 0.55], air: 0.5 },       // bangs, short hair
  skirt: { spring: [17, 9], weight: 9, damp: [0.6, 0.5], air: 0.6 },
  sleeve: { spring: [17, 11], weight: 9, damp: [0.6, 0.5], air: 0.5 },
  ribbon: { spring: [13, 7], weight: 7, damp: [0.5, 0.42], air: 1 },
  accessory: { spring: [16, 10], weight: 9, damp: [0.5, 0.45], air: 0.3 },
  ear: { spring: [38, 26], weight: 2, damp: [0.7, 0.6], air: 0.3 },
  tail: { spring: [16, 8], weight: 6, damp: [0.55, 0.45], air: 0.5 },
};
const LONG = [0.14, 0.42];             // chain length in her heights / 1.5 m: short hair up to here, long hair from here on
const GRIP = 0.012;                      // m/s
const FREE = [0.18, 0.32];              // hair of this length starts to hang by its own weight, from here on all of it does
// WITH_HER: how much of the damping is against her own way across the screen, not against the air: less trailing on a steady walk
// Up and down: she falls faster than anything they feel (21 m/s²), and what falls with her is not left behind. [how much of it carries
// them along, how much of the damping is against it]: hair lifts a little when she falls (not straight up, like horns), a skirt only flares.
// SINKS: how much of her hips' drop as she lands carries short hair along (long: WHIP.drop), else her side locks stay up in the air.
const SINKS = 0.75;
const FALLS = { clothes: [0.7, 0.86], hair: [0.74, 0.6] };
// what the air is like: spring, gravity and damping times this, and WITH_HER. 0: standing, sitting, ... 1: flying (thicker air: it trails
// and doesn't whirl). 2: floating on her back (it all hangs). 3: held (she is swung about: it hangs and swings, it doesn't fly out).
const LEVEL = [[1, 1, 1, 0.5], [1, 1, 1.4, 0.5], [0.5, 2, 1.4, 0.5], [1, 1.7, 0.9, 0.8]];
// A long chain is a whip: every bone is dragged along by the one above it, so a quick turn, or her hips dropping as she lands, runs down it
// and throws a hem of 1 m up to her waist. So, the longer a skirt or a strand (from, all of it: heights / 1.5 m; a short one keeps all its
// movement), the more of her turn and of that drop carries it along, the more it is damped (and a skirt weighs), and its bones go no further
// than `most` degrees from where they hang (held: a bit more). The limit only while she is upright: seated or lying, cloth lies on things.
const WHIP = { skirt: { from: 0.36, all: 0.7, turn: 0.8, drop: 0.8, damp: 1.5, weight: 1.5, most: 40, held: 48 },
  hair: { from: 0.4, all: 0.75, turn: 0.85, drop: 0.8, damp: 1.25, weight: 1, most: 42, held: 55, falls: 0.8 } };          // falls: see FALLS
// Curled up in the air (her knees at her chest: the float) a skirt that only hangs leaves her hips bare. There it lies as if tucked in: from her
// waist round her seat and along her thighs (that much of them), and what is longer hangs down from there. from, all: how far her thighs are bent
// up, degrees; pull: m/s², against `weight` of its gravity, so it still gives and swings; close: how far off her skin (share of her height).
// Seated on an edge or the floor the same, however little her thighs are bent, its front pressed that much (press) into her lap: the hem lies on it.
// The way round her seat is longer than straight down: a short skirt gives lengthwise, up to `give` times, until it reaches `past` of her thighs.
const TUCK = { from: 30, all: 55, pull: 70, weight: 0.4, along: 0.8, close: 0.012, give: 1.75, past: 0.4, press: 0.4 };
// A short cape round an upper arm is made for arms held out: a ring of strands that opens like a bell. Over a raised arm springs turn it inside
// out, so it is led: from the way her arm points and what is up. Arm down: as it was made. Arm up: what is on top lies on the arm (`lies`: how
// far off it still opens, degrees), what is beside and below it hangs down (`hangs`: at most, as a slope), the whole stays closer to the arm the
// steeper it goes up (`close`). It follows a little late (`quick`: rad/s, `damp`), never further off than `most` degrees.
const CAPE = { lies: 3, hangs: 0.75, close: 0.8, quick: 20, damp: 0.75, most: 20, from: -0.85, all: -0.25 };
const BREEZE = 0.42;                   // m/s² at its strongest, slider at 1
const DOWN = new THREE.Vector3(0, -1, 0);

// --- what a part is ---
export function words(name) {
  return (name || '').replace(/([a-z])([A-Z])/g, '$1 $2').replace(/[^\p{L}]+/gu, ' ').toLowerCase().trim();
}
export function compile(rules) {
  return { never: new RegExp(rules.never, 'u'), kinds: rules.kinds.map(([k, re]) => [k, new RegExp(re, 'u')]), noise: new RegExp(rules.noise, 'u') };
}
// a kind, 'other' (it is something, but nothing we know: leave it), or null (the name says nothing)
export function kindOf(name, R) {
  const w = words(name);
  if (R.never.test(w)) return 'other';
  for (const [k, re] of R.kinds) if (re.test(w)) return k;
  return w.split(' ').some((x) => x.length > 2 && !R.noise.test(x)) ? 'other' : null;
}

const mix = (a, b, t) => a + (b - a) * t, clamp = (v, a, b) => Math.max(a, Math.min(b, v)), smooth = (t) => t * t * (3 - 2 * t);
const _v = new THREE.Vector3(), _w = new THREE.Vector3(), _q = new THREE.Quaternion(), _s = new THREE.Vector3();

// --- her body: capsules from her mesh (rest pose) ---
// [{ node, a, b (in the node's space), r }]: thighs and shins by their bones, the trunk from hips to chest and to the neck.
function bodyCapsules(vrm, height) {
  const raw = (b) => vrm.humanoid.getRawBoneNode(b), at = (n) => n.getWorldPosition(new THREE.Vector3());
  const parts = [];
  for (const [bone, from, to, lo, hi, trunk] of [['leftUpperLeg', 'leftUpperLeg', 'leftLowerLeg', 0.025, 0.06], ['rightUpperLeg', 'rightUpperLeg', 'rightLowerLeg', 0.025, 0.06],
    ['leftLowerLeg', 'leftLowerLeg', 'leftFoot', 0.018, 0.045], ['rightLowerLeg', 'rightLowerLeg', 'rightFoot', 0.018, 0.045],
    ['hips', 'hips', 'spine', 0.04, 0.075, true], ['chest', 'spine', 'neck', 0.035, 0.07, true]]) {
    const n = raw(bone) || (bone === 'chest' && raw('spine')), a = raw(from), b = raw(to);
    if (n && a && b) parts.push({ bone, node: n, A: at(a), B: at(b), lo: lo * height, hi: hi * height, trunk, d: [] });
  }
  // which part of her a bone belongs to: its nearest humanoid bone above it (none, if a spring bone is in between)
  const human = new Map();
  for (const b of Object.keys(vrm.humanoid.humanBones)) { const n = raw(b); if (n) human.set(n, b); }
  const springs = new Set([...(vrm.springBoneManager?.joints ?? [])].map((j) => j.bone));
  const partOf = (n) => {
    for (let x = n; x; x = x.parent) { if (springs.has(x)) return null; const b = human.get(x); if (b) return parts.find((p) => p.bone === b || (p.bone === 'chest' && (b === 'upperChest' || b === 'spine'))) || null; }
    return null;
  };
  vrm.scene.traverse((o) => {
    if (!o.isSkinnedMesh) return;
    const pos = o.geometry.attributes.position, si = o.geometry.attributes.skinIndex, sw = o.geometry.attributes.skinWeight;
    const of = o.skeleton.bones.map(partOf);
    for (let i = 0; i < pos.count; i += 3) {
      if (sw.getX(i) < 0.6) continue;
      const p = of[si.getX(i)]; if (!p) continue;
      o.localToWorld(_v.fromBufferAttribute(pos, i));
      const ab = _w.subVectors(p.B, p.A), t = clamp(_v.clone().sub(p.A).dot(ab) / ab.lengthSq(), 0, 1);
      const c = _w.multiplyScalar(t).add(p.A);
      p.d.push(p.trunk ? Math.abs(_v.z - c.z) : Math.hypot(_v.x - c.x, _v.z - c.z));
    }
  });
  return parts.map((p) => {
    p.d.sort((a, b) => a - b);
    const r = p.d.length > 20 ? clamp(p.d[Math.floor(p.d.length * 0.5)], p.lo, p.hi) : (p.lo + p.hi) / 2;
    return { node: p.node, a: p.node.worldToLocal(p.A.clone()), b: p.node.worldToLocal(p.B.clone()), r };
  });
}

// --- quaternions in flat arrays ---
function rot(out, qx, qy, qz, qw, x, y, z) {
  const tx = 2 * (qy * z - qz * y), ty = 2 * (qz * x - qx * z), tz = 2 * (qx * y - qy * x);
  out[0] = x + qw * tx + qy * tz - qz * ty; out[1] = y + qw * ty + qz * tx - qx * tz; out[2] = z + qw * tz + qx * ty - qy * tx;
}
function mul(o, i, ax, ay, az, aw, bx, by, bz, bw) {
  o[i] = ax * bw + aw * bx + ay * bz - az * by; o[i + 1] = ay * bw + aw * by + az * bx - ax * bz;
  o[i + 2] = az * bw + aw * bz + ax * by - ay * bx; o[i + 3] = aw * bw - ax * bx - ay * by - az * bz;
}
const T3 = new Float64Array(3), Q4 = new Float64Array(4), QI = new Float64Array(4);

export class Springs {
  // rules: springs.json. height: hers, in metres (rest pose; the model must be in it now)
  // names: this model's own list (app/defaults/springs/<model>.json): Map(joint -> its kind), for joints whose names say nothing
  constructor(vrm, rules, height, names = new Map()) {
    this.vrm = vrm; this.height = height; this.R = compile(rules); this.rules = rules;
    this.mgr = vrm.springBoneManager; this.names = names;
    this.weights = { hair: 1, clothes: 1, breeze: 1 }; this.level = 0; this.wind = 0; this.windTo = 0; this.vx = this.vy = this.vz = 0;
    this.acc = 0; this.t = 0; this.cx = this.cy = this.cz = 0; this.lx = this.ly = this.lz = 0; this.fresh = true;
    this.list = []; this.fore = [0, 0, 1];
    this.shell = null;
    if (!this.mgr) { this.shell = new Shell(vrm, height); return; }
    this.mgr.update = () => {};        // (vrm.update() no longer moves them)
    vrm.scene.updateWorldMatrix(true, true);
    // two joints for one bone (a bone group whose roots hang on each other): the last one is the one that shows
    const depth = (n) => { let d = 0; for (let x = n; x; x = x.parent) d++; return d; };
    const byBone = new Map(); for (const j of this.mgr.joints) byBone.set(j.bone, j);
    const joints = [...byBone.values()].map((j) => ({ j, d: depth(j.bone) })).sort((a, b) => a.d - b.d).map((x) => x.j);
    this.nodes = []; this.nodeAt = new Map();                       // what they hang from, and what carries colliders
    const index = new Map(joints.map((j, i) => [j.bone, i]));
    this.bodyParts = joints.length ? bodyCapsules(vrm, height) : [];
    for (const j of joints) {
      let p = j.bone.parent, pre = null;
      while (p && !index.has(p) && hangsOnSpring(p, index)) p = p.parent;           // a plain bone between two spring bones
      const parent = p && index.has(p) ? index.get(p) : -1;
      if (parent >= 0 && p !== j.bone.parent) { pre = new THREE.Matrix4().copy(p.matrixWorld).invert().multiply(j.bone.parent.matrixWorld); }
      const o = { j, parent, anchor: parent < 0 ? this.anchor(j.bone.parent) : -1, center: j.center ? this.anchor(j.center) : -1,
        q0: j._initialLocalRotation.clone(), own0: j._initialLocalRotation.clone(), p0: new THREE.Vector3().setFromMatrixPosition(j._initialLocalMatrix), axis: j._boneAxis.clone(),
        len: j._initialLocalChildPosition.length() * j.bone.scale.x, scale: j.bone.scale.x, kids: 0, down: 0, below: 0 };
      if (pre) { pre.decompose(_v, _q, _s); o.p0.applyMatrix4(pre); o.q0.premultiply(_q); o.preQ = _q.clone(); o.len *= _s.x; }
      // which way is down for it in the rest pose, without the part along the bone
      j.bone.getWorldQuaternion(_q); o.restDown = DOWN.clone().applyQuaternion(_q.invert());
      o.along = o.restDown.dot(o.axis); o.perp = o.restDown.clone().addScaledVector(o.axis, -o.along);
      o.own = { stiff: j.settings.stiffness, grav: j.settings.gravityPower, dir: j.settings.gravityDir, drag: j.settings.dragForce, hit: j.settings.hitRadius };
      this.list.push(o);
    }
    this.sort();
    // (long parts that nobody knows, wings for example, stand off her: not her outside)
    this.shell = new Shell(vrm, height, new Map(this.list.map((o) => [o.j.bone, o.kind === 'other' && o.total > 0.12 * height ? 'loose' : o.kind])));
    this.shell.thigh = this.bodyParts[0]?.r ?? 0;
    this.build();
    this.tune();
    this.reset();
  }

  anchor(n) {
    if (!this.nodeAt.has(n)) { this.nodeAt.set(n, this.nodes.length); this.nodes.push(n); }
    return this.nodeAt.get(n);
  }

  // kinds, chains, colliders
  sort() {
    const L = this.list, R = this.R;
    for (const o of L) {
      const name = o.j.bone.userData.name ?? o.j.bone.name, k = this.names.get(name) ?? kindOf(name, R);
      o.kind = k ?? (o.parent >= 0 ? L[o.parent].kind : kindOf(this.mgr.groupNames?.get(o.j.bone), R)) ?? 'other';
      const up = o.parent >= 0 && L[o.parent].kind === o.kind ? L[o.parent] : null;
      o.up = up; o.down = (up ? up.down : 0) + o.len; o.n = up ? up.n + 1 : 0; o.below = 0; o.more = 0;
    }
    for (let i = L.length - 1; i >= 0; i--) { const o = L[i], u = o.up; if (u) { u.below = Math.max(u.below, o.below + o.len); u.more = Math.max(u.more, o.more + 1); } }
    for (const o of L) { o.total = o.down + o.below; o.t = o.n + o.more ? o.n / (o.n + o.more) : 0; o.tuned = o.kind !== 'other'; o.falls = this.rules.hair_weight.includes(o.kind) ? FALLS.hair : FALLS.clothes; }
  }

  build() {
    const n = this.list.length, F = (k) => new Float64Array(n * k), N = this.nodes;
    this.cur = F(3); this.prv = F(3); this.wq = F(4); this.wp = F(3); this.ws = F(1); this.b0 = F(4); this.b1 = F(4); this.give = F(1).fill(1); this.given = false;
    this.lo = F(3); this.g = F(3); this.keep = F(1); this.air = F(1); this.with = F(1);
    const cols = new Map();
    this.cols = this.list.map((o) => {
      const mine = [];
      for (const group of o.j.colliderGroups) for (const c of group.colliders) {
        if (!cols.has(c)) {
          const s = c.shape, type = s.type === 'ledge' ? 3 : s.type === 'sphere' ? 0 : s.type === 'capsule' ? 1 : 2;
          cols.set(c, type > 1 ? { type, c } : { type, c, inside: !!s.inside, node: this.anchor(c.parent), scaled: 1, r: s.radius,
            a: s.offset.clone().applyMatrix4(c.matrix), b: (type ? s.tail : s.offset).clone().applyMatrix4(c.matrix), A: new Float64Array(3), B: new Float64Array(3) });
        }
        mine.push({ col: cols.get(c), r: cols.get(c).r });
      }
      // long hair lies on her back, her clothes and her skirt (shell.js); no deeper in than it was made
      if (o.kind === 'hair' && this.shell.ok && o.total > FREE[0] * this.height / 1.5) {
        o.j.bone.updateWorldMatrix(true, false); const tail = o.j.bone.localToWorld(o.j._initialLocalChildPosition.clone());
        for (const p of this.shell.parts) mine.push({ col: this.shellCol(p, cols), r: 0, slack: Math.max(0, this.shell.inside(p, tail) + o.own.hit) });
      }
      // her own body: only for what can reach it
      const reach = o.tuned && (o.kind === 'skirt' || (o.total > 0.13 * this.height && o.kind !== 'sleeve' && o.kind !== 'ear'));
      if (reach) for (const p of this.bodyParts) {
        const col = p.col ??= { type: 1, body: true, inside: false, node: this.anchor(p.node), r: p.r, a: p.a, b: p.b, A: new Float64Array(3), B: new Float64Array(3) };
        cols.set(p, col);
        o.j.bone.updateWorldMatrix(true, false);
        const tail = o.j.bone.localToWorld(o.j._initialLocalChildPosition.clone());
        const d = segDist(tail, p.node.localToWorld(p.a.clone()), p.node.localToWorld(p.b.clone()));
        const r = Math.min(p.r, d - o.own.hit - 0.002);
        if (r > 0.01) mine.push({ col, r });
      }
      // her forearms and hands push her skirt and the sleeves aside
      if (o.kind === 'skirt' || o.kind === 'sleeve') for (const p of this.armParts ??= armCapsules(vrmOf(this), this.height)) {
        const col = p.col ??= { type: 1, arm: true, inside: false, node: this.anchor(p.node), r: p.r, a: p.a, b: p.b, A: new Float64Array(3), B: new Float64Array(3) };
        cols.set(p, col); o.j.bone.updateWorldMatrix(true, false);
        const r = Math.min(p.r, segDist(o.j.bone.localToWorld(o.j._initialLocalChildPosition.clone()), p.node.localToWorld(p.a.clone()), p.node.localToWorld(p.b.clone())) - o.own.hit - 0.002);
        if (r > 0.004) mine.push({ col, r });
      }
      return mine;
    });
    this.tucking(); this.capes();
    this.hipNode = this.shell.ok ? this.anchor(this.shell.lower.node) : -1;
    this.all = [...cols.values()];
    // where the bones point as she was made, seen from her hips; and how far behind the line from her hips to her neck a strand hangs
    this.neckNode = this.shell.ok ? this.anchor(vrmOf(this).humanoid.getNormalizedBoneNode('neck') || vrmOf(this).humanoid.getNormalizedBoneNode('head')) : -1; this.face = vrmOf(this).meta?.metaVersion === '0' ? -1 : 1;
    if (this.shell.ok) { const hip = this.shell.lower.node; hip.updateWorldMatrix(true, false); hip.getWorldQuaternion(_q).invert();
      for (const o of this.list) { const b = o.j.bone; b.updateWorldMatrix(true, false); o.made = b.localToWorld(o.j._initialLocalChildPosition.clone()).sub(_v.setFromMatrixPosition(b.matrixWorld)).normalize().applyQuaternion(_q).toArray(); }
      const N0 = this.nodes[this.neckNode], H0 = _v.setFromMatrixPosition(hip.matrixWorld).clone(), K0 = N0.getWorldPosition(new THREE.Vector3()), F = new THREE.Vector3(0, 0, this.face).applyQuaternion(_q.invert());
      for (const o of this.list) if (o.kind === 'hair') { const p = o.j.bone.localToWorld(o.j._initialLocalChildPosition.clone()), u = clamp((p.y - H0.y) / (K0.y - H0.y), 0, 1); o.back = p.sub(H0).dot(F) - K0.clone().sub(H0).dot(F) * u; } }
    this.n0 = new Float64Array(N.length * 8); this.n1 = new Float64Array(N.length * 8); this.nn = new Float64Array(N.length * 8); this.np = new Float64Array(N.length * 8);
    // everything above the nodes, from the top down: their world matrices are needed before the steps
    const above = new Set(); for (const x of N) for (let p = x; p; p = p.parent) above.add(p);
    this.above = [...above].map((x) => { let d = 0; for (let p = x; p; p = p.parent) d++; return [d, x]; }).sort((a, b) => a[0] - b[0]).map((x) => x[1]);
  }

  // TUCK: where a strand of her skirt lies in her rest pose, against the middle of her hip joints (x: to her left, y: up, z: to the front)
  tucking() {
    const raw = (b) => vrmOf(this).humanoid.getRawBoneNode(b), at = (n) => n.getWorldPosition(new THREE.Vector3()), hip = raw('hips'), legs = ['left', 'right'].map((s) => raw(s + 'UpperLeg')), knee = raw('leftLowerLeg');
    this.tuck = null; this.tucked = 0; this.afloat = false; if (!hip || !legs[0] || !legs[1] || !knee || !this.list.some((o) => o.kind === 'skirt')) return;
    const H = this.height, [l, r] = legs.map(at), mid = l.clone().add(r).multiplyScalar(0.5), half = Math.abs(l.x - r.x) / 2, low = this.shell.lower;
    // how far behind the joints her seat is at its fullest: her skin, a little below them
    let seat = 0; if (this.shell.ok) for (const y of [0, 0.02, 0.04]) for (const a of [-0.6, -0.4, 0, 0.4, 0.6]) seat = Math.max(seat, this.shell.radius(low, mid.y - y * H, Math.PI + a, low.b) * Math.cos(a) - this.shell.mid(low, mid.y - y * H) + mid.z);
    seat = clamp(seat || 0.07 * H, 0.05 * H, 0.1 * H);
    // how thick her thighs are, front to back, and how wide both together: with what she wears on them (shorts)
    let thick = this.bodyParts[0]?.r ?? 0.045 * H, side = half + thick; if (this.shell.ok) for (const y of [0.05, 0.08, 0.11]) { const Y = mid.y - y * H, off = this.shell.mid(low, Y) - mid.z;
      for (const a of [-0.6, -0.4, 0.4, 0.6]) thick = Math.max(thick, this.shell.radius(low, Y, Math.PI + a, low.b) * Math.cos(a) - off); for (const a of [-1.57, 1.57]) side = Math.max(side, this.shell.radius(low, Y, a, low.b)); }
    thick = Math.min(thick, 0.075 * H); side = Math.min(side, half + 0.08 * H);
    const rest = (n) => n.getWorldQuaternion(new THREE.Quaternion()).invert(), hipQ = rest(hip);
    this.tuck = { hip: this.anchor(hip), hipQ, mid: hip.worldToLocal(mid.clone()), legs: legs.map((n) => ({ node: this.anchor(n), q: rest(n), W: new THREE.Quaternion() })), W: new THREE.Quaternion(), M: new THREE.Vector3(), T: l.distanceTo(at(knee)), thick: thick + TUCK.close * H, bend: 0 };
    const wide = side + TUCK.close * H, back = seat + TUCK.close * H, tops = new Map();
    for (const o of this.list) {
      o.lies = null; if (o.kind !== 'skirt') continue;
      let top = o; while (top.up) top = top.up;
      // round her it lies on an oval, a little square, where it is as she was made: front, side or back
      if (!tops.has(top)) { const a = at(top.j.bone).sub(mid), l = Math.hypot(a.x, a.z) || 1, c = a.x / l, s = a.z / l, r = (Math.abs(c / wide) ** 3 + Math.abs(s / (s < 0 ? back : this.tuck.thick)) ** 3) ** (-1 / 3); tops.set(top, { x0: a.x, y0: a.y, z0: a.z, x: c * r, z: s * r, left: smooth(clamp(c * r / half * 0.5 + 0.5, 0, 1)), long: 0 }); }
      o.lies = tops.get(top).y0 < 0.18 * H ? tops.get(top) : null;                       // (not a cape or a coat's collar)
    }
    // how long the cloth on each strand is (the bones may go on past the hem)
    const of = new Map(this.list.filter((o) => o.lies).map((o) => [o.j.bone, o.lies]));
    vrmOf(this).scene.traverse((m) => {
      if (!m.isSkinnedMesh) return; const pos = m.geometry.attributes.position, si = m.geometry.attributes.skinIndex, sw = m.geometry.attributes.skinWeight, by = m.skeleton.bones.map((b) => of.get(b));
      for (let i = 0; i < pos.count; i++) { const L = by[si.getX(i)]; if (!L || sw.getX(i) < 0.4) continue; m.localToWorld(_v.fromBufferAttribute(pos, i)).sub(mid); L.long = Math.max(L.long, Math.hypot(_v.x - L.x0, _v.y - L.y0, _v.z - L.z0)); }
    });
    for (const o of this.list) if (o.preQ && o.parent >= 0) this.list[o.parent].firm = true;               // (a plain bone hangs between it and the next: it can't give)
  }
  // CAPE: the strands that hang from an upper arm: which way that arm points and where round it each of them is, in the frame it hangs from
  capes() {
    const raw = (b) => vrmOf(this).humanoid.getRawBoneNode(b), at = (n) => n.getWorldPosition(new THREE.Vector3());
    for (const side of ['left', 'right']) {
      const u = raw(side + 'UpperArm'), l = raw(side + 'LowerArm'); if (!u || !l) continue;
      const arm = at(l).sub(at(u)).normalize();
      for (const o of this.list) {
        if (o.kind !== 'skirt') continue; let n = o.j.bone.parent; while (n && n !== u && n !== l) n = n.parent; if (n !== u) continue;
        if (o.parent >= 0) { o.cape = { on: true }; continue; }                                       // (its further bones: straight on)
        const q = o.j.bone.parent.getWorldQuaternion(new THREE.Quaternion()).invert(), d = o.axis.clone().applyQuaternion(o.q0), a = arm.clone().applyQuaternion(q), out = d.clone().addScaledVector(a, -d.dot(a));
        o.cape = { a, out: out.clone().normalize(), open: Math.atan2(out.length(), d.dot(a)) };
      }
    }
  }
  // which way such a strand points now (T3), her arm's frame being q
  led(o, qx, qy, qz, qw) {
    const { a, out, open } = o.cape; rot(T3, qx, qy, qz, qw, a.x, a.y, a.z); const ax = T3[0], ay = T3[1], az = T3[2]; rot(T3, qx, qy, qz, qw, out.x, out.y, out.z); const ox = T3[0], oy = T3[1], oz = T3[2];
    const flat = Math.sqrt(Math.max(0, 1 - ay * ay)), up = smooth(clamp((ay - CAPE.from) / (CAPE.all - CAPE.from), 0, 1)), top = flat > 0.05 ? clamp(oy / flat, -1, 1) : 0;       // (top: 1 on her arm, 0 beside it, -1 under it)
    const lies = up * smooth(clamp(top * 1.4 + 0.15, 0, 1)), wide = Math.tan(mix(open, CAPE.lies / 57.3, lies) * (1 - CAPE.close * Math.max(0, ay))), hang = CAPE.hangs * up * flat * (1 - lies);
    const x = ax + ox * wide + ax * ay * hang, y = ay + oy * wide + (ay * ay - 1) * hang, z = az + oz * wide + az * ay * hang, l = 1 / Math.hypot(x, y, z);
    T3[0] = x * l; T3[1] = y * l; T3[2] = z * l;
  }
  // how far her thighs are bent up (n: the nodes), radians
  bent(n) {
    const T = this.tuck, turn = (k, q, out) => out.set(n[k * 8 + 3], n[k * 8 + 4], n[k * 8 + 5], n[k * 8 + 6]).multiply(q); turn(T.hip, T.hipQ, T.W);
    const a = T.hip * 8, s = n[a + 7]; T.M.copy(T.mid).multiplyScalar(s).applyQuaternion(_q.set(n[a + 3], n[a + 4], n[a + 5], n[a + 6])); T.M.x += n[a]; T.M.y += n[a + 1]; T.M.z += n[a + 2];
    let sum = 0; for (const l of T.legs) { turn(l.node, l.q, l.W); _v.set(0, -1, 0).applyQuaternion(_q.copy(T.W).invert().multiply(l.W)); l.bend = Math.max(0, Math.atan2(_v.z, -_v.y)); sum += l.bend / 2; }
    return sum;
  }
  // how many times its length a strand gives then
  gives(L) {
    const T = this.tuck; if (L.z > 0 || !L.long) return 1;
    const bend = T.legs[0].bend * L.left + T.legs[1].bend * (1 - L.left), down = L.y0 > 0 ? Math.hypot(L.y0, L.z0 - L.z) : L.y0;
    return clamp((down - L.z * bend + TUCK.past * T.T) / L.long, 1, TUCK.give);
  }
  // where a point s down a strand lies then (world), and how much of that holds for it (0: past her thighs, it hangs)
  lying(o, s, out) {
    const T = this.tuck, L = o.lies; let holds = 0; out.set(0, 0, 0);
    T.legs.forEach((l, i) => {
      const share = i ? 1 - L.left : L.left; if (share <= 0) return;
      const down = L.y0 > 0 ? Math.hypot(L.y0, L.z0 - L.z) : L.y0, fold = L.z > 0 ? Math.min(L.z * Math.tan(Math.min(l.bend, 2.4) / 2), 0.9 * Math.max(0, down)) : 0, arc = Math.max(0, -L.z) * l.bend, past = s - down - arc + 2 * fold;
      if (s < down - fold) { const f = s / down; _w.set(mix(L.x0, L.x, f), L.y0 * (1 - f), mix(L.z0, L.z, f)).applyQuaternion(T.W); } else {
        const z = Math.sign(L.z) * mix(Math.abs(L.z), Math.min(Math.abs(L.z), T.thick * (this.seated && L.z > 0 ? 1 - TUCK.press * clamp(past / (0.5 * T.T), 0, 1) : 1)), clamp(past / (0.3 * T.T), 0, 1));
        _w.set(0, -Math.max(0, past), z).applyQuaternion(past >= 0 ? l.W : _q.slerpQuaternions(T.W, l.W, arc > 0 ? clamp((s - down) / arc, 0, 1) : 1)).add(_v.set(L.x, 0, 0).applyQuaternion(T.W));
      }
      out.addScaledVector(_w, share); holds += share * (1 - smooth(clamp((past / T.T - TUCK.along) / 0.2 + 0.5, 0, 1)));
    });
    out.add(T.M); return holds;
  }

  // a part of her shell as something to lie on: its place is that of its bone, the measuring is done in her rest pose
  shellCol(p, cols) {
    if (!cols.has(p)) { const q = new THREE.Quaternion(), t = new THREE.Vector3(), s = new THREE.Vector3(); p.rest.decompose(t, q, s); cols.set(p, { type: 5, part: p, node: this.anchor(p.node), q, t, s: s.x }); }
    return cols.get(p);
  }

  // hair, clothes: 0 (the model's own numbers) .. 1 (TUNE) .. 2 (heavy). breeze: 0 .. 2.
  set({ hair, clothes, breeze }) {
    const w = this.weights;
    if (w.hair === hair && w.clothes === clothes && w.breeze === breeze) return;
    this.weights = { hair, clothes, breeze }; this.tune();
  }
  // see LEVEL
  setLevel(level) { if (level !== this.level) { this.level = level; this.tune(); } }

  tune() {
    const h = STEP, HT = this.height / 1.5, W = this.weights, lvl = this.level;
    this.whip = this.list.map((o) => { const W1 = WHIP[o.kind]; return W1 && o.made ? smooth(clamp((o.total / HT - W1.from) / (W1.all - W1.from), 0, 1)) * Math.min(1, this.rules.hair_weight.includes(o.kind) ? W.hair : W.clothes) : 0; });
    this.whips = this.whip.some((x) => x > 0); this.fall = this.list.map((o, i) => mix(o.falls[0], WHIP[o.kind]?.falls ?? o.falls[0], this.whip[i]));
    this.list.forEach((o, i) => {
      const whip = this.whip[i], W1 = WHIP[o.kind], s = o.own, a = o.axis, ownS = s.stiff * h, ownG = s.grav * h;
      let S = ownS, G = ownG, P = 0, keep = 1 - s.drag, air = 0, dir = s.dir;
      const w = !o.tuned ? 0 : this.rules.hair_weight.includes(o.kind) ? W.hair : W.clothes;
      if (w > 0) {
        const lng = smooth(clamp((o.total / HT - LONG[0]) / (LONG[1] - LONG[0]), 0, 1));
        const pick = (f) => (o.kind === 'hair' ? mix(f(TUNE.short), f(TUNE.long), lng) : f(TUNE[o.kind]));
        const heavy = Math.max(1, w);
        // a chain of many short bones bends at each of them: every one a little stiffer, so that the whole bends as much
        const hangs = o.kind === 'hair' ? smooth(clamp((o.total / HT - FREE[0]) / (FREE[1] - FREE[0]), 0, 1)) : 0;
        const many = clamp((o.n + o.more + 1) / 4, 1, 2.5);
        let acc = mix(pick((t) => t.spring[0]), pick((t) => t.spring[1]), o.t) * HT * (o.n ? many : 1) * clamp(Math.sqrt(s.stiff / 0.7), 0.6, 1.5) / Math.sqrt(heavy);
        let g = pick((t) => t.weight) * HT * heavy;
        if (o.along < 0) g = Math.min(g, acc * 0.5 / -o.along);                       // it stands up (ears, a cowlick): it must not fall over
        acc *= LEVEL[lvl][0]; g *= LEVEL[lvl][1];
        if (whip) g *= 1 + (W1.weight - 1) * whip;
        const zeta = mix(pick((t) => t.damp[0]), pick((t) => t.damp[1]), o.t) * LEVEL[lvl][2] * (whip ? 1 + (W1.damp - 1) * whip : 1);
        const om = Math.sqrt(Math.max(2, acc + g * Math.max(0, o.along)) / Math.max(o.len, 0.015));
        const k = Math.min(1, w), kp = Math.exp(-2 * zeta * om * h);
        S = mix(ownS, acc * h * h, k); G = mix(ownG, Math.max(ownG, g * h * h), k); P = G * k;
        // long hair hangs, whatever shape it was made in; a curl or a flick at its end (a bone that doesn't point down) keeps its shape
        if (hangs) P *= 1 - hangs * smooth(clamp((o.along - 0.1) / 0.4, 0, 1));
        keep = Math.exp(mix(Math.log(Math.max(0.02, 1 - s.drag)), Math.log(Math.max(0.02, kp)), k)); dir = DOWN; air = pick((t) => t.air) * k * h * h * BREEZE;
      }
      this.lo[i * 3] = a.x * S - o.perp.x * P; this.lo[i * 3 + 1] = a.y * S - o.perp.y * P; this.lo[i * 3 + 2] = a.z * S - o.perp.z * P;
      this.g[i * 3] = dir.x * G; this.g[i * 3 + 1] = dir.y * G; this.g[i * 3 + 2] = dir.z * G;
      this.keep[i] = keep; this.air[i] = air; this.with[i] = Math.min(1, w);
    });
  }

  readNodes(out) {
    for (const n of this.above) { if (n.matrixAutoUpdate) n.updateMatrix(); n.updateWorldMatrix(false, false); }
    this.nodes.forEach((n, i) => { n.matrixWorld.decompose(_v, _q, _s); const k = i * 8; out[k] = _v.x; out[k + 1] = _v.y; out[k + 2] = _v.z; out[k + 3] = _q.x; out[k + 4] = _q.y; out[k + 5] = _q.z; out[k + 6] = _q.w; out[k + 7] = _s.x; });
    for (const c of this.all) if (c.type === 2) c.c.updateWorldMatrix(true, false);
  }

  // back to the rest shape, still
  reset() {
    if (!this.mgr) return;
    this.mgr.reset(); this.fresh = true; this.acc = 0;
    this.fromJoints();
  }
  // back to the rest shape, and then as it hangs after a while in the pose she is in now: all at once, before anybody sees her
  settle(secs = 2) {
    this.reset(); if (!this.list.length) return;
    this.readNodes(this.n1); if (this.shell.ok) { this.shell.update(); this.armsNear = armsNear(this); }
    for (const a of [this.n0, this.nn, this.np]) a.set(this.n1);
    this.tucked = this.tuck && (this.afloat || this.seated) ? 1 : 0; this.fresh = false; this.vx = this.vy = this.vz = 0; this.sink = 0; this.capped = this.upright !== false && (this.level === 0 || this.level === 3) ? 1 : 0; this.wind = this.windTo = 0; this.lx = this.cx; this.ly = this.cy; this.lz = this.cz;
    for (let s = Math.round(secs / STEP); s > 0; s--) { this.between(1); if (this.whips) this.along(); this.step(); }
    this.prv.set(this.cur); this.b0.set(this.b1); this.show(1);
  }
  fromJoints() {
    this.list.forEach((o, i) => {
      const j = o.j, k = i * 3;
      const put = (a, v) => { _v.copy(v); if (j.center) _v.applyMatrix4(j.center.matrixWorld); a[k] = _v.x; a[k + 1] = _v.y; a[k + 2] = _v.z; };
      put(this.cur, j._currentTail); put(this.prv, j._prevTail);
      const q = j.bone.quaternion, m = i * 4; for (const b of [this.b0, this.b1]) { b[m] = q.x; b[m + 1] = q.y; b[m + 2] = q.z; b[m + 3] = q.w; }
    });
    this.fresh = true;
  }

  // One frame, after her pose and her place are set. move: how far she went since the last frame (metres), felt: how much of it
  // they feel (0..1; the rest carries them along), jump: a change of place that is no movement.
  update(dt, move, felt, jump, calm) {
    if (!this.list.length || dt <= 0) return;
    this.readNodes(this.n1);
    if (this.shell.ok) { this.shell.update(); this.armsNear = armsNear(this); }
    if (this.fresh) { this.n0.set(this.n1); this.nn.set(this.n1); this.fresh = false; }
    const cur = this.cur, prv = this.prv, n = this.list.length;
    if (jump) {
      for (let i = 0; i < n; i++) if (this.list[i].center < 0) { cur[i * 3] += move.x; cur[i * 3 + 1] += move.y; cur[i * 3 + 2] += move.z; prv[i * 3] += move.x; prv[i * 3 + 1] += move.y; prv[i * 3 + 2] += move.z; }
      for (const a of [this.n0, this.nn]) for (let k = 0; k < a.length; k += 8) { a[k] += move.x; a[k + 1] += move.y; a[k + 2] += move.z; }
    }
    const c = jump ? 0 : 1 - felt, c0x = this.cx, c0y = this.cy, c0z = this.cz, c1x = c0x + move.x * c, c1y = c0y + move.y * c, c1z = c0z + move.z * c;
    const before = this.acc; this.acc += dt;
    const go = jump ? 0 : felt * STEP / dt; this.vx = move.x * go * LEVEL[this.level][3]; this.vy = move.y * go; this.vz = move.z * go * LEVEL[this.level][3];
    // her hips against her place (she crouches as she lands), a step
    const hy = this.hipNode * 8 + 1; this.sink = this.hipNode >= 0 && !jump ? (this.n1[hy] - this.n0[hy] - move.y) * STEP / dt : 0; if (Math.abs(this.sink) > 0.05) this.sink = 0;
    this.capped = clamp((this.capped ?? 1) + (this.upright !== false && (this.level === 0 || this.level === 3) ? dt : -dt) / 0.35, 0, 1);
    this.tucked = this.tuck ? clamp(this.tucked + (this.afloat || this.seated ? dt : -dt) / 0.35, 0, 1) : 0;
    let steps = Math.floor(this.acc / STEP + 1e-6);
    this.windTo = calm ? this.weights.breeze : 0;
    if (steps > MOST) { steps = MOST; this.acc = MOST * STEP + (this.acc % STEP); }
    for (let s = 1; s <= steps; s++) {
      const f = Math.min(1, (s * STEP - before) / dt);
      this.t += STEP; this.wind += (this.windTo - this.wind) * STEP * 1.2;
      const x = mix(c0x, c1x, f), y = mix(c0y, c1y, f), z = mix(c0z, c1z, f), dx = x - this.lx, dy = y - this.ly, dz = z - this.lz;
      this.lx = x; this.ly = y; this.lz = z;
      if (dx || dy || dz) for (let i = 0; i < n; i++) if (this.list[i].center < 0) { cur[i * 3] += dx; cur[i * 3 + 1] += dy; cur[i * 3 + 2] += dz; prv[i * 3] += dx; prv[i * 3 + 1] += dy; prv[i * 3 + 2] += dz; }
      this.between(f); if (this.whips) this.along(); this.step();
    }
    this.acc = Math.max(0, this.acc - steps * STEP);
    this.cx = c1x; this.cy = c1y; this.cz = c1z;
    this.n0.set(this.n1);
    this.show(clamp(this.acc / STEP, 0, 1));
  }

  // the nodes f of the way from the last frame to this one; the colliders on them
  between(f) {
    const a = this.n0, b = this.n1, o = this.nn; this.np.set(o);
    for (let k = 0; k < o.length; k += 8) {
      o[k] = a[k] + (b[k] - a[k]) * f; o[k + 1] = a[k + 1] + (b[k + 1] - a[k + 1]) * f; o[k + 2] = a[k + 2] + (b[k + 2] - a[k + 2]) * f;
      const g = a[k + 3] * b[k + 3] + a[k + 4] * b[k + 4] + a[k + 5] * b[k + 5] + a[k + 6] * b[k + 6] < 0 ? -f : f, e = 1 - f;
      let x = a[k + 3] * e + b[k + 3] * g, y = a[k + 4] * e + b[k + 4] * g, z = a[k + 5] * e + b[k + 5] * g, w = a[k + 6] * e + b[k + 6] * g;
      const l = 1 / Math.sqrt(x * x + y * y + z * z + w * w);
      o[k + 3] = x * l; o[k + 4] = y * l; o[k + 5] = z * l; o[k + 6] = w * l; o[k + 7] = b[k + 7];
    }
    for (const c of this.all) {
      if (c.type > 1) continue;
      const k = c.node * 8, s = o[k + 7];
      rot(T3, o[k + 3], o[k + 4], o[k + 5], o[k + 6], c.a.x * s, c.a.y * s, c.a.z * s); c.A[0] = T3[0] + o[k]; c.A[1] = T3[1] + o[k + 1]; c.A[2] = T3[2] + o[k + 2];
      if (c.type) { rot(T3, o[k + 3], o[k + 4], o[k + 5], o[k + 6], c.b.x * s, c.b.y * s, c.b.z * s); c.B[0] = T3[0] + o[k]; c.B[1] = T3[1] + o[k + 1]; c.B[2] = T3[2] + o[k + 2]; }
    }
  }

  // which way her hips face (from their left-right axis: bowing doesn't change it); null: she lies on her side
  heading(n) { const a = this.hipNode * 8; rot(T3, n[a + 3], n[a + 4], n[a + 5], n[a + 6], 1, 0, 0); return Math.hypot(T3[0], T3[2]) < 0.5 ? null : Math.atan2(-T3[2], T3[0]); }
  // a long strand that hangs behind her stays there: it doesn't slide over her shoulder and across her chest when she bows or lands.
  // How far forward of the line from her hips to her neck (below her hips: straight down) a point is, on the way she faces
  ahead(x, y, z) {
    const n = this.nn, a = this.hipNode * 8, b = this.neckNode * 8, s = Math.sin(this.head) * this.face, c = Math.cos(this.head) * this.face, F = this.fore;
    const dx = n[b] - n[a], dy = n[b + 1] - n[a + 1], dz = n[b + 2] - n[a + 2], l = Math.hypot(dx, dy, dz) || 1, t = ((x - n[a]) * dx + (y - n[a + 1]) * dy + (z - n[a + 2]) * dz) / l, u = clamp(t / l, 0, 1);
    // which way her front faces there: bowed, more and more to the floor, so the hair lies along her back; below her hips it hangs straight down
    const e = (dx * s + dz * c) / l * smooth(clamp(t / (0.25 * l), 0, 1)), h = 1 / Math.sqrt(Math.max(0.05, 1 - e * e)); F[0] = (s - e * dx / l) * h; F[1] = -e * dy / l * h; F[2] = (c - e * dz / l) * h;
    if (dy < -0.3 * l) return -1;                                        // (head down: there is no behind)
    return (x - n[a] - dx * u) * F[0] + (y - n[a + 1] - dy * u) * F[1] + (z - n[a + 2] - dz * u) * F[2];
  }
  // a step of her turn and of her hips' drop, for what is long (WHIP): it is carried along, without getting any speed by it
  along() {
    if (this.hipNode < 0) return;
    const N = this.nn, a = this.hipNode * 8, h1 = this.heading(N), h0 = this.heading(this.np), { cur, prv } = this; this.head = h1;
    let w = h1 === null || h0 === null ? 0 : Math.atan2(Math.sin(h1 - h0), Math.cos(h1 - h0)); if (Math.abs(w) > 0.3) w = 0;
    if (!w && !this.sink) return;
    this.list.forEach((o, i) => {
      const s = this.whip[i], sinks = Math.max(s * (WHIP[o.kind]?.drop ?? 0), o.kind === 'hair' ? SINKS * this.with[i] : 0); if (!sinks || o.center >= 0) return;
      const a1 = s ? w * s * WHIP[o.kind].turn : 0, cs = Math.cos(a1), sn = Math.sin(a1), y = this.sink * sinks, k = i * 3;
      for (const v of [cur, prv]) { const x = v[k] - N[a], z = v[k + 2] - N[a + 2]; v[k] = N[a] + x * cs + z * sn; v[k + 1] += y; v[k + 2] = N[a + 2] - x * sn + z * cs; }
    });
  }

  step() {
    const HC = Math.cos(this.head ?? 0), HS = Math.sin(this.head ?? 0), caps = this.whips && this.hipNode >= 0 && this.head !== null && this.head !== undefined ? this.capped : 0;
    const L = this.list, nn = this.nn, np = this.np, cur = this.cur, prv = this.prv, wq = this.wq, wp = this.wp, ws = this.ws, lo = this.lo, G = this.g, t = this.t;
    this.b0.set(this.b1);
    const tuck = this.tucked ? smooth(this.tucked) * smooth(clamp((this.bent(nn) * 57.3 - (this.seated ? 5 : TUCK.from)) / (this.seated ? 20 : TUCK.all - TUCK.from), 0, 1)) : 0;
    if (tuck || this.given) { this.given = tuck > 0; L.forEach((o, i) => { this.give[i] = tuck && o.lies && !o.firm ? 1 + (this.gives(o.lies) - 1) * tuck : 1; }); this.moved = true; }
    // the breeze: gusts of uneven length, a little different along her and later at the tips
    const wind = this.wind, gust = wind > 0.001 ? 0.55 + 0.45 * Math.sin(t * 0.43 + 1.7 * Math.sin(t * 0.171)) : 0;
    for (let i = 0; i < L.length; i++) {
      const o = L[i], j = o.j, k = i * 3, m = i * 4;
      let px, py, pz, qx, qy, qz, qw, s;
      if (o.parent >= 0) { const p = o.parent, a = p * 4, b = p * 3; qx = wq[a]; qy = wq[a + 1]; qz = wq[a + 2]; qw = wq[a + 3]; px = wp[b]; py = wp[b + 1]; pz = wp[b + 2]; s = ws[p]; } else { const a = o.anchor * 8; px = nn[a]; py = nn[a + 1]; pz = nn[a + 2]; qx = nn[a + 3]; qy = nn[a + 4]; qz = nn[a + 5]; qw = nn[a + 6]; s = nn[a + 7]; }
      const far = o.parent >= 0 && !o.preQ ? s * this.give[o.parent] : s; rot(T3, qx, qy, qz, qw, o.p0.x * far, o.p0.y * far, o.p0.z * far); px += T3[0]; py += T3[1]; pz += T3[2];
      mul(QI, 0, qx, qy, qz, qw, o.q0.x, o.q0.y, o.q0.z, o.q0.w);
      const len = o.len * s * this.give[i];
      if (len < 1e-4) {                              // a bone without a length (its child sits on it): it has no direction to swing in
        wq[m] = QI[0]; wq[m + 1] = QI[1]; wq[m + 2] = QI[2]; wq[m + 3] = QI[3]; wp[k] = px; wp[k + 1] = py; wp[k + 2] = pz; ws[i] = s * o.scale;
        cur[k] = prv[k] = px; cur[k + 1] = prv[k + 1] = py; cur[k + 2] = prv[k + 2] = pz; const q = o.own0; this.b1[m] = q.x; this.b1[m + 1] = q.y; this.b1[m + 2] = q.z; this.b1[m + 3] = q.w;
        continue;
      }
      if (o.center >= 0) this.ride(o.center, k, nn, np);
      if (o.tuned) { const e = this.vy * this.fall[i] * this.with[i]; cur[k + 1] += e; prv[k + 1] += e; }
      const c0 = cur[k], c1 = cur[k + 1], c2 = cur[k + 2]; let keep = this.keep[i], heavy = 1, lies = 0, led = false, lx = 0, ly = 0, lz = 0;
      rot(T3, QI[0], QI[1], QI[2], QI[3], lo[k], lo[k + 1], lo[k + 2]);
      if (o.cape && this.weights.clothes > 0) {                  // CAPE: led, not swung
        if (o.cape.on) rot(T3, QI[0], QI[1], QI[2], QI[3], o.axis.x, o.axis.y, o.axis.z); else this.led(o, qx, qy, qz, qw);
        const w = CAPE.quick * STEP; led = true; lx = T3[0]; ly = T3[1]; lz = T3[2]; heavy = 0; keep = Math.exp(-2 * CAPE.damp * w);
        T3[0] = (lx * len + px - c0) * w * w; T3[1] = (ly * len + py - c1) * w * w; T3[2] = (lz * len + pz - c2) * w * w;
      } else if (tuck && o.lies) {
        const e = lies = tuck * this.lying(o, o.down * this.give[i], _s); _s.x -= px; _s.y -= py; _s.z -= pz; const a = e * TUCK.pull * this.height / 1.5 * STEP * STEP / (_s.length() || 1);
        T3[0] = T3[0] * (1 - e) + _s.x * a; T3[1] = T3[1] * (1 - e) + _s.y * a; T3[2] = T3[2] * (1 - e) + _s.z * a; heavy = mix(1, TUCK.weight, e); keep *= mix(1, keep, 0.4 * e);
      }
      let x = c0 + (c0 - prv[k]) * keep + T3[0] + G[k] * heavy, y = c1 + (c1 - prv[k + 1]) * keep + T3[1] + G[k + 1] * heavy, z = c2 + (c2 - prv[k + 2]) * keep + T3[2] + G[k + 2] * heavy;
      if (o.tuned) { const e = (1 - keep) * this.with[i]; x += this.vx * e; y += this.vy * e * o.falls[1] * (1 - this.fall[i]); z += this.vz * e; }
      if (gust && this.air[i]) {
        const late = t - o.down * 0.9, u = px * 2.1 + pz * 3.3, a = this.air[i] * wind * gust;
        x += a * (0.62 * Math.sin(late * 1.31 + u) + 0.38 * Math.sin(late * 2.87 + u * 1.7 + 1)); z += a * 0.6 * Math.sin(late * 0.97 + u * 1.3 + 2.2);
      }
      x -= px; y -= py; z -= pz;
      let f = len / (Math.sqrt(x * x + y * y + z * z) || 1); x *= f; y *= f; z *= f;
      if (led) {
        const co = clamp((x * lx + y * ly + z * lz) / len, -1, 1), most = CAPE.most / 57.3; if (Math.acos(co) > most) {
          let bx = x / len - lx * co, by = y / len - ly * co, bz = z / len - lz * co; const l = Math.hypot(bx, by, bz) || 1, c = Math.cos(most), s1 = Math.sin(most) / l; x = (lx * c + bx * s1) * len; y = (ly * c + by * s1) * len; z = (lz * c + bz * s1) * len; }
      }
      if (j.limit) {
        _q.set(QI[0], QI[1], QI[2], QI[3]); j.limit.internalPrecalcRotation(_q, o.axis);
        _v.set(x / len, y / len, z / len); j.limit.calculateLimit(_v); x = _v.x * len; y = _v.y * len; z = _v.z * len;
      }
      if (caps && this.whip[i]) {
        // no further than so many degrees from where it hangs: a skirt from the shape it was made in, a strand from straight down (or as far out as it was made)
        const W1 = WHIP[o.kind], M = o.made, hair = o.kind === 'hair', ax = hair ? 0 : M[0] * HC + M[2] * HS, ay = hair ? -1 : M[1], az = hair ? 0 : M[2] * HC - M[0] * HS;
        const most = Math.max(this.level === 3 ? W1.held : W1.most, hair ? Math.acos(clamp(-M[1], -1, 1)) * 57.3 + 15 : 0) / 57.3, co = clamp((x * ax + y * ay + z * az) / len, -1, 1), an = Math.acos(co);
        if (an > most * 0.6) {
          const to = an + (most * 0.6 + most * 0.4 * Math.tanh((an - most * 0.6) / (most * 0.4)) - an) * this.whip[i] * caps;           // softly, from 60% of it on
          let bx = x / len - ax * co, by = y / len - ay * co, bz = z / len - az * co; const l = Math.hypot(bx, by, bz);
          if (l > 1e-4) { const c = Math.cos(to), s1 = Math.sin(to) / l; x = (ax * c + bx * s1) * len; y = (ay * c + by * s1) * len; z = (az * c + bz * s1) * len; }
        }
      }
      if (caps && o.back < -0.02 * this.height && this.whip[i]) {
        const over = this.ahead(x + px, y + py, z + pz) - Math.max(o.back + 0.03 * this.height, -0.02 * this.height);
        if (over > 0) { const e = over * 0.5 * this.whip[i] * caps, F = this.fore; x -= F[0] * e; y -= F[1] * e; z -= F[2] * e; f = len / (Math.sqrt(x * x + y * y + z * z) || 1); x *= f; y *= f; z *= f; }
      }
      const fx = x, fy = y, fz = z; let hit = false;
      if (!led) for (const { col, r, slack } of this.cols[i]) {
        if (col.arm && !this.armsNear) continue;
        let d, nx, ny, nz;
        if (col.type === 5) {
          if (col.part === this.shell.lower && !this.shell.standing) continue;
          const a = col.node * 8, s = nn[a + 7] || 1, q = col.q; rot(T3, -nn[a + 3], -nn[a + 4], -nn[a + 5], nn[a + 6], x + px - nn[a], y + py - nn[a + 1], z + pz - nn[a + 2]);
          const f0 = col.s / s; rot(T3, q.x, q.y, q.z, q.w, T3[0] * f0, T3[1] * f0, T3[2] * f0);
          const P = col.part, Y = T3[1] + col.t.y; if (Y < P.lo || Y > P.lo + P.step * P.cz.length) continue;
          const dx = T3[0] + col.t.x - P.x, dz = T3[2] + col.t.z - this.shell.mid(P, Y), l = Math.hypot(dx, dz) || 1e-6;
          d = (l - this.shell.radius(P, Y, Math.atan2(dx, dz)) + slack) / f0 - o.own.hit; if (d >= 0) continue;
          rot(T3, -q.x, -q.y, -q.z, q.w, dx / l, 0, dz / l); rot(T3, nn[a + 3], nn[a + 4], nn[a + 5], nn[a + 6], T3[0], T3[1], T3[2]); nx = T3[0]; ny = T3[1]; nz = T3[2]; d = Math.max(d * 0.5, -0.03);      // (half of it each step: two contacts would hand it back and forth)
        } else if (col.type > 1) {
          if (col.type === 3 && (!col.c.shape.on || (col.c.shape.face && o.kind === 'skirt'))) continue;       // (hanging, her skirt may go behind the window's face: nobody sees it there, but pushed out it opens)
          _v.set(x + px, y + py, z + pz); d = col.c.shape.calculateCollision(col.c.colliderMatrix, _v, o.own.hit, _w); if (d >= 0) continue;
          nx = _w.x; ny = _w.y; nz = _w.z;
        } else {
          const A = col.A; let ax = x + px - A[0], ay = y + py - A[1], az = z + pz - A[2];
          if (col.type) { const B = col.B, bx = B[0] - A[0], by = B[1] - A[1], bz = B[2] - A[2], u = clamp((ax * bx + ay * by + az * bz) / (bx * bx + by * by + bz * bz || 1), 0, 1); ax -= bx * u; ay -= by * u; az -= bz * u; }
          const sq = ax * ax + ay * ay + az * az, R = col.inside ? r - o.own.hit : (lies && !col.body && !col.arm ? r * (1 - lies) : r) + o.own.hit;      // (the model's own shapes are made for standing, and wide: they would hold it off her)
          if (col.inside ? sq <= R * R : sq >= R * R) continue;
          const l = Math.sqrt(sq) || 1e-6, g = (col.inside ? -1 : 1) / l; d = col.inside ? R - l : l - R; nx = ax * g; ny = ay * g; nz = az * g;
          if (col.arm && o.kind === 'skirt' && this.hipNode >= 0) {                 // a hand presses the skirt in or along, it doesn't lift it or pull it out over itself
            const a = this.hipNode * 8, hx = x + px - nn[a], hz = z + pz - nn[a + 2], l2 = Math.hypot(hx, hz) || 1, out = (nx * hx + nz * hz) / l2;
            if (out > 0) { nx -= out * hx / l2; nz -= out * hz / l2; } if (ny > 0) ny = 0;
            const l3 = Math.hypot(nx, ny, nz); if (l3 < 0.25) continue; nx /= l3; ny /= l3; nz /= l3; d = Math.max(d, -0.02);
          }
        }
        x -= nx * d; y -= ny * d; z -= nz * d; f = len / (Math.sqrt(x * x + y * y + z * z) || 1); x *= f; y *= f; z *= f; hit = true;
      }
      // pushed out: a push is no swing (else they would tremble on her legs)
      const push = hit && o.tuned && this.air[i] ? 0.9 : 0;
      let vx = x + px - c0 - (x - fx) * push, vy = y + py - c1 - (y - fy) * push, vz = z + pz - c2 - (z - fz) * push;
      if (hit && o.kind === 'hair' && o.tuned) {                  // hair lying on her sticks a little: below GRIP it comes to rest (else it creeps down her side for seconds)
        const mx = x + px - c0, my = y + py - c1, mz = z + pz - c2, q = Math.sqrt(mx * mx + my * my + mz * mz) / (GRIP * STEP);
        if (q < 1) { x = c0 + mx * q - px; y = c1 + my * q - py; z = c2 + mz * q - pz; f = len / (Math.sqrt(x * x + y * y + z * z) || 1); x *= f; y *= f; z *= f; vx *= q; vy *= q; vz *= q; }
      }
      cur[k] = x + px; cur[k + 1] = y + py; cur[k + 2] = z + pz;
      prv[k] = cur[k] - vx; prv[k + 1] = cur[k + 1] - vy; prv[k + 2] = cur[k + 2] - vz;
      // the bone's turn: from its rest direction to the tail
      rot(T3, QI[0], QI[1], QI[2], QI[3], o.axis.x, o.axis.y, o.axis.z);
      const e = 1 / len, dx = x * e, dy = y * e, dz = z * e, dot = T3[0] * dx + T3[1] * dy + T3[2] * dz;
      let rx, ry, rz, rw;
      if (dot < -0.99999) { rx = 0; ry = 0; rz = 1; rw = 0; } else { rx = T3[1] * dz - T3[2] * dy; ry = T3[2] * dx - T3[0] * dz; rz = T3[0] * dy - T3[1] * dx; rw = 1 + dot; const l = 1 / Math.sqrt(rx * rx + ry * ry + rz * rz + rw * rw); rx *= l; ry *= l; rz *= l; rw *= l; }
      mul(wq, m, rx, ry, rz, rw, QI[0], QI[1], QI[2], QI[3]);
      wp[k] = px; wp[k + 1] = py; wp[k + 2] = pz; ws[i] = s * o.scale;
      // in its parent's frame
      mul(Q4, 0, -qx, -qy, -qz, qw, wq[m], wq[m + 1], wq[m + 2], wq[m + 3]);
      if (o.preQ) { const p = o.preQ; mul(this.b1, m, -p.x, -p.y, -p.z, p.w, Q4[0], Q4[1], Q4[2], Q4[3]); } else { this.b1[m] = Q4[0]; this.b1[m + 1] = Q4[1]; this.b1[m + 2] = Q4[2]; this.b1[m + 3] = Q4[3]; }
    }
  }

  // a joint with a center: its tail goes along with that bone
  ride(c, k, nn, np) {
    const a = c * 8;
    for (const v of [this.cur, this.prv]) {
      rot(T3, -np[a + 3], -np[a + 4], -np[a + 5], np[a + 6], v[k] - np[a], v[k + 1] - np[a + 1], v[k + 2] - np[a + 2]);
      rot(T3, nn[a + 3], nn[a + 4], nn[a + 5], nn[a + 6], T3[0], T3[1], T3[2]); v[k] = T3[0] + nn[a]; v[k + 1] = T3[1] + nn[a + 1]; v[k + 2] = T3[2] + nn[a + 2];
    }
  }

  // the picture: f of the way from the last step but one to the last one
  show(f) {
    const a = this.b0, b = this.b1, e = 1 - f;
    this.list.forEach((o, i) => {
      const m = i * 4, g = a[m] * b[m] + a[m + 1] * b[m + 1] + a[m + 2] * b[m + 2] + a[m + 3] * b[m + 3] < 0 ? -f : f, bone = o.j.bone;
      bone.quaternion.set(a[m] * e + b[m] * g, a[m + 1] * e + b[m + 1] * g, a[m + 2] * e + b[m + 2] * g, a[m + 3] * e + b[m + 3] * g).normalize();
      if (this.moved && o.parent >= 0 && !o.preQ) bone.position.copy(o.p0).multiplyScalar(this.give[o.parent]);
      bone.updateMatrix();
      const k = i * 3;
      if (!o.j.center) { o.j._currentTail.set(this.cur[k], this.cur[k + 1], this.cur[k + 2]); o.j._prevTail.set(this.prv[k], this.prv[k + 1], this.prv[k + 2]); }      // (drape.js measures them)
    });
    this.moved = this.given;
  }

  // how many of what, for the logs and the model check
  count() {
    const c = {}; for (const o of this.list) c[o.kind] = (c[o.kind] || 0) + 1;
    return c;
  }
}

const vrmOf = (s) => s.vrm;
// her forearms and hands: capsules (rest pose)
function armCapsules(vrm, height) {
  const raw = (b) => vrm.humanoid.getRawBoneNode(b), at = (n) => n.getWorldPosition(new THREE.Vector3()), out = [];
  for (const s of ['left', 'right']) {
    const e = raw(s + 'LowerArm'), h = raw(s + 'Hand'), k = raw(s + 'MiddleProximal'), t = raw(s + 'MiddleDistal') || k;
    if (e && h) out.push({ node: e, a: e.worldToLocal(at(e).lerp(at(h), 0.3)), b: e.worldToLocal(at(h)), r: 0.016 * height });
    if (h && k) out.push({ node: h, a: new THREE.Vector3(), b: h.worldToLocal(at(t)), r: 0.018 * height });
  }
  return out;
}
// is one of them near her skirt at all?
function armsNear(s) {
  for (const b of ['leftHand', 'rightHand', 'leftLowerArm', 'rightLowerArm']) { const n = s.vrm.humanoid.getRawBoneNode(b); if (n && s.shell.depth(_v.setFromMatrixPosition(n.matrixWorld).clone(), 0.06 * s.height) > 0) return true; }
  return false;
}
function hangsOnSpring(n, index) { for (let x = n; x; x = x.parent) if (index.has(x)) return true; return false; }
function segDist(p, a, b) { const ab = b.clone().sub(a), t = clamp(p.clone().sub(a).dot(ab) / (ab.lengthSq() || 1), 0, 1); return p.distanceTo(ab.multiplyScalar(t).add(a)); }
