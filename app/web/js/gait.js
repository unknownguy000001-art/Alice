// Walking: turn -> start -> walk (-> stop), as one motion. The body follows the clips here, not the other way round: in a
// turn, start or stop clip her place on the screen and the way she faces come from the clip's own travel, and in the walk
// loop from how fast the foot on the ground goes back at that moment. So her feet stay where she puts them.
//
// A walk (body.walkTo) goes one of these ways ([clips] start_walk, turn, stop_walk: a take's label; '' = as before, no clip):
//   turn + start   she stands facing you: the turn clip; as its last foot comes down, the start clip takes over in the middle
//                  of its wind-up, so she turns and walks off without standing still in between
//   start          she faces that way already
//   ease           a very short walk, a jog, peeking, or the clip is missing: the walk loop, slow at first
// Everything the joins need (when a foot lifts, when the last one lands, where in the walk loop a clip ends) is measured from
// the clips on her model. Grabbed, poked, falling, asked for something else: the gait ends at once, and her pose goes on by
// dead blending or a cross-fade (motion.js), her turn by its spring.
import * as THREE from 'three';
import { nodeName } from './clips.js';

export const WALK_YAW = 1.1;                    // how far she turns to the side to walk (rad)
const EARLY = 0.12;                             // s before the turn's last footfall: the start clip begins to take over
const WIND_UP = 0.34;                           // s from then to the first step
const JOIN = 0.3;                               // s: the cross-fade
const SIDES = ['left', 'right'], POSE = ['UpperLeg', 'LowerLeg', 'Foot', 'UpperArm', 'LowerArm'].flatMap((b) => SIDES.map((s) => s + b)).concat('spine', 'chest');
const smooth = (t) => { t = Math.max(0, Math.min(1, t)); return t * t * (3 - 2 * t); };
const wrap = (a) => Math.atan2(Math.sin(a), Math.cos(a));
const _v = new THREE.Vector3(), _q = new THREE.Quaternion(), _qy = new THREE.Quaternion(), UP = new THREE.Vector3(0, 1, 0);

// The points of her soles that touch the ground, heel and ball of each foot (world), from the normalized bones as posed now.
function rest(vrm) {
  if (vrm._soles) return vrm._soles;
  const h = vrm.humanoid, m = vrm.meta?.metaVersion === '0' ? -1 : 1, out = {};
  h.resetNormalizedPose(); vrm.scene.updateMatrixWorld(true);
  for (const s of SIDES) {
    const f = h.getNormalizedBoneNode(s + 'Foot'), t = h.getNormalizedBoneNode(s + 'Toes');
    if (!f) continue;
    const fy = vrm.scene.worldToLocal(f.getWorldPosition(_v)).y, ty = t ? vrm.scene.worldToLocal(t.getWorldPosition(_v)).y : 0;
    out[s] = [[f, new THREE.Vector3(0, -fy, -0.04 * m)], t ? [t, new THREE.Vector3(0, -ty, 0)] : [f, new THREE.Vector3(0, -fy, 0.12 * m)]];
  }
  return (vrm._soles = out);
}
export function solePoints(vrm) {
  const r = vrm._soles || rest(vrm);
  return SIDES.filter((s) => r[s]).flatMap((s) => r[s].map(([n, o]) => n.localToWorld(o.clone())));
}

// [[heel, ball, heel, ball] in her own frame: x to her left, y up, z forward] at each time of a clip
function sampleSoles(vrm, clip, times) {
  rest(vrm);
  const scene = vrm.scene, mix = new THREE.AnimationMixer(scene), a = mix.clipAction(clip), top = vrm.humanoid.normalizedHumanBonesRoot;
  const m = vrm.meta?.metaVersion === '0' ? -1 : 1;
  a.play();
  const out = times.map((t) => {
    mix.setTime(Math.min(t, clip.duration - 1e-3)); top.updateWorldMatrix(true, true);
    return solePoints(vrm).map((p) => { scene.worldToLocal(p); return [p.x * m, p.y, p.z * m]; });
  });
  a.stop(); mix.uncacheRoot(scene);
  vrm.humanoid.resetNormalizedPose();
  return out;
}

const track = (clip, bone, prop = 'quaternion') => clip.tracks.find((t) => t.name === `${nodeName(bone)}.${prop}`);
function poseAt(clip, t) {
  return POSE.map((b) => { const k = track(clip, b); return k ? Array.from((k._ip ||= k.createInterpolant()).evaluate(Math.min(t, clip.duration - 1e-3))) : null; });
}
// how far apart two poses are: the mean angle between their bones (rad)
function apart(a, b) {
  let sum = 0, n = 0;
  a.forEach((q, i) => { const p = b[i]; if (q && p) { sum += 2 * Math.acos(Math.min(1, Math.abs(q[0] * p[0] + q[1] * p[1] + q[2] * p[2] + q[3] * p[3]))); n++; } });
  return n ? sum / n : Infinity;
}

// How fast the ground goes by in a walk loop, at each moment of it (v.curve, m/s): the speed at which the sole on the ground
// moves back. v.walkSpeed: its mean; v.together: when her feet pass each other (a gentle place to start from).
export function measureWalk(vrm, v) {
  const T = v.clip.duration, n = Math.max(12, Math.round(T * 30)), p = sampleSoles(vrm, v.clip, Array.from({ length: n + 1 }, (_, i) => i * T / n));
  let raw = [], best = Infinity;
  for (let i = 0; i < n; i++) {
    const a = p[i], b = p[i + 1], y = a.map((q, k) => (q[1] + b[k][1]) / 2), low = Math.min(...y);
    let sum = 0, w = 0;
    a.forEach((q, k) => { const f = Math.exp(-(y[k] - low) / 0.004); sum += f * (q[2] - b[k][2]); w += f; });
    raw.push(sum / w * n / T);
    const gap = Math.abs(a[0][2] - a[2][2]); if (gap < best) { best = gap; v.together = i * T / n; }
  }
  const mid = Math.max(0.05, raw.slice().sort((x, y) => x - y)[n >> 1]);
  raw = raw.map((x) => Math.max(0.5 * mid, Math.min(1.6 * mid, x)));
  for (let r = 0; r < 2; r++) raw = raw.map((x, i) => (raw[(i + n - 1) % n] + 2 * x + raw[(i + 1) % n]) / 4);
  v.curve = raw; v.walkSpeed = raw.reduce((x, y) => x + y) / n;
}
// The loop plays a little faster where its ground goes by slowly, and slower where it is fast: her body glides on instead of
// surging with every step, and her feet still stay put. (0: at the clip's own beat; 1: her speed never changes)
const EVEN = 0.65;
export const evenPace = (v, t) => (v?.curve ? Math.max(0.6, Math.min(1.8, (v.walkSpeed / walkSpeedAt(v, t)) ** EVEN)) : 1);
export function walkSpeedAt(v, t) {
  const c = v?.curve; if (!c) return v?.walkSpeed ?? 0.8;
  const x = ((t / v.clip.duration) % 1 + 1) % 1 * c.length, i = Math.floor(x) % c.length;
  return c[i] + (c[(i + 1) % c.length] - c[i]) * (x - Math.floor(x));
}

// Take a turn, start or stop clip apart, once: its travel (v.root: metres forward and to her left at each frame; her turn: v.lands)
// goes out of the hips track, which leaves a clip in place that blends with any other.
function prepare(vrm, v, kind) {
  if (v.root) return;
  const clip = v.clip, P = track(clip, 'hips', 'position'), Q = track(clip, 'hips'), T = clip.duration, n = P.times.length;
  const m = vrm.meta?.metaVersion === '0' ? -1 : 1, hp = vrm.humanoid.normalizedRestPose.hips?.position || [0, 1, 0];
  const times = Array.from({ length: Math.round(T * 60) + 1 }, (_, i) => i / 60), feet = sampleSoles(vrm, clip, times);
  const ankle = (i, k) => feet[i][k], went = (i, j, k) => Math.hypot(ankle(i, k)[0] - ankle(j, k)[0], ankle(i, k)[2] - ankle(j, k)[2]);
  const x = (i) => P.values[i * 3], z = (i) => P.values[i * 3 + 2];
  if (kind === 'turn') {
    let i = times.length - 1; while (i > 6 && Math.max(went(i, i - 3, 0), went(i, i - 3, 2)) < 0.008) i--;
    v.lands = Math.min(T, times[i]);                                    // the last foot is down
    const yaw = (k) => { _v.set(0, 0, 1).applyQuaternion(_q.fromArray(Q.values, k * 4)); return Math.atan2(_v.x, _v.z); };
    const A = v.angle = wrap(yaw(Q.times.length - 1) - yaw(0)) >= 0 ? WALK_YAW : -WALK_YAW;
    // the spot she turns about: the one that her first place, turned, lands on her last place from
    const c = Math.cos(A), s = Math.sin(A), ex = x(n - 1) - (c * x(0) + s * z(0)), ez = z(n - 1) - (-s * x(0) + c * z(0)), d = 2 - 2 * c;
    const cx = ((1 - c) * ex + s * ez) / d, cz = (-s * ex + (1 - c) * ez) / d;
    for (let k = 0; k < Q.times.length; k++) _q.fromArray(Q.values, k * 4).premultiply(_qy.setFromAxisAngle(UP, -A * turned(v, Q.times[k]))).toArray(Q.values, k * 4);
    for (let k = 0; k < n; k++) {
      _v.set(x(k) - cx, 0, z(k) - cz).applyAxisAngle(UP, -A * turned(v, P.times[k]));
      P.values[k * 3] = _v.x + hp[0]; P.values[k * 3 + 2] = _v.z + hp[2];
    }
    v.root = { T };
    return;
  }
  let i = 0; while (i < times.length - 1 && Math.max(went(i, 0, 0), went(i, 0, 2)) < 0.02) i++;
  v.lifts = Math.max(0, times[i] - 0.05);                               // the first foot leaves the ground
  const x0 = x(0), z0 = z(0), fwd = [], left = [];
  for (let k = 0; k < n; k++) { fwd.push((z(k) - z0) * m); left.push((x(k) - x0) * m); P.values[k * 3] = hp[0]; P.values[k * 3 + 2] = hp[2]; }
  v.root = { T, times: Array.from(P.times), fwd, left };
  v.ends = Math.max(0.1, (fwd.at(-1) - rootAt(v.root, T - 0.2)[0]) / 0.2);        // m/s at its end
}
// how much of its turn a turn clip has done (0..1): the part her body does; the rest stays in the clip's hips
const turned = (v, t) => smooth((t - 0.3 * v.lands) / (0.7 * v.lands));
function rootAt(r, t) {
  const T = r.times; let i = Math.min(T.length - 2, Math.max(0, Math.floor(t / r.T * (T.length - 1))));
  while (i > 0 && T[i] > t) i--; while (i < T.length - 2 && T[i + 1] < t) i++;
  const f = Math.max(0, Math.min(1, (t - T[i]) / (T[i + 1] - T[i])));
  return [r.fwd[i] + (r.fwd[i + 1] - r.fwd[i]) * f, r.left[i] + (r.left[i + 1] - r.left[i]) * f];
}

export class Gait {
  // c: { anim(), body, settings(), ppm(), pace() (how fast you want her to walk, 1 = the clip's own speed), log(kind, data) }
  constructor(c) { this.c = c; this.mode = null; this.fade = null; this.el = 0; }

  // The take picked for this part: a variant, null (not there), or 'today' (no clip)
  take(state, key = state) {
    const label = this.c.settings().clips?.[key], a = this.c.anim();
    if (!label) return 'today';
    const v = (a.variants.get(state) || []).find((x) => x.real && x.label === label);
    if (v) prepare(a.vrm, v, state.startsWith('turn') ? 'turn' : 'walk');
    return v || null;
  }
  // Measure the picked takes now (after loading, or when you pick another), not in the middle of her first step.
  prepare() {
    this.takes = { start: this.take('start_walk'), stop: this.take('stop_walk'), left: this.take('turn_left', 'turn'), right: this.take('turn_right', 'turn') };
    const a = this.c.anim(), first = [this.takes.left, this.takes.start].find((v) => v?.clip);
    this.home = null;                                      // the idle the takes begin and end in
    if (first) {
      const p = poseAt(first.clip, 0); let best = 0.06;
      for (const v of a.variants.get('idle') || []) { const d = v.real ? apart(p, poseAt(v.clip, 0)) : Infinity; if (d < best) { best = d; this.home = v; } }
    }
  }
  // where in the walk loop w the pose of a clip at time t is: { at, off (rad) }
  join(v, t, w) {
    const key = `${w.file}@${t}`, known = (v.joins ||= {})[key]; if (known) return known;
    const p = poseAt(v.clip, t), T = w.clip.duration, best = { at: 0, off: Infinity };
    for (let s = 0; s < T; s += 1 / 60) { const off = apart(p, poseAt(w.clip, s)); if (off < best.off) { best.at = s; best.off = off; } }
    return (v.joins[key] = best);
  }

  get loop() { return { turn: this.dir > 0 ? 'turn_left' : 'turn_right', start: 'start_walk', stop: 'stop_walk', walk: 'walk' }[this.mode] ?? null; }
  get clipped() { return this.mode === 'turn' || this.mode === 'start' || this.mode === 'stop'; }        // a clip moves her
  // seconds since she made up her mind where to go: her eyes go there at once, then her head (null: she looks around as always)
  get leads() { return this.dir && (this.mode === 'turn' || (this.mode === 'start' && this.t < this.v.lifts + 0.25) || (this.eased && this.el < 0.5)) ? this.el : null; }

  end() { this.mode = null; this.dir = 0; this.yaw = null; this.eased = false; }

  begin(dir, dist) {
    const a = this.c.anim(), b = this.c.body, tk = this.takes, ppm = this.c.ppm(), walk = a.layers.find((l) => l.name === 'walk' && l.w > 0.3);
    this.dir = b.facing = dir; this.el = 0; this.yaw = null; this.eased = false;
    const to = WALK_YAW * dir - a.yaw, side = Math.abs(to) < 0.5, S = tk.start, turn = dir > 0 ? tk.left : tk.right;
    this.w = walk?.v || a.pick('walk');
    const travel = S?.root ? (S.root.fwd.at(-1) * Math.sin(WALK_YAW)) * ppm : 0;
    const fits = S?.root ? this.c.pace() * this.w.walkSpeed / S.ends : 1;                         // (a jog is too fast for it)
    let how;
    if (walk && side) { this.walk(walk.action.time, 0.25, true); how = 'on'; }                  // she was still walking that way
    else if (b.peek || (S !== 'today' && (!S || dist < travel * 1.05 || fits > 1.7 || fits < 0.6)) || Math.abs(to) > (walk ? 1.5 : 2)) { this.walk(this.w.together, 0.3, true); how = 'ease'; }
    else if (!side && turn?.clip) {
      const l = a.layers.find((x) => x.v === turn), s = l ? turned(turn, l.action.time) : 0;
      this.mode = 'turn'; this.v = turn; this.t = l && s < 0.95 ? l.action.time : 0;             // (the same turn, taken up again)
      this.fade = a.loop?.v === this.home ? 0.3 : 0.45;
      const k = this.t ? s : 0; this.yaw0 = (a.yaw - WALK_YAW * dir * k) / (1 - k);
      how = 'turn';
    } else if (S === 'today') { this.walk(null, 0.25, false); how = 'today'; }
    else { this.start(0, a.loop?.v === this.home ? 0.3 : 0.45); how = 'start'; }
    this.c.log('gait', { how, dir, px: Math.round(dist) });
  }
  start(t, fade) { this.mode = 'start'; this.joined = false; this.v = this.takes.start; this.t = t; this.t0 = this.el; this.fade = fade; }
  walk(at, fade, eased) { this.mode = 'walk'; this.yaw = null; this.joined = false; this.at = at; this.fade = fade; this.eased = eased; this.t0 = this.el; this.today = at === null; this.fresh = true; }

  // Before physics: how far she goes in the next h seconds (body.drive, px/s; null: at body.walkSpeed), and how fast the walk loop plays.
  step(h) {
    const b = this.c.body, a = this.c.anim(), ppm = this.c.ppm(), pace = this.c.pace();
    b.drive = null; a.walkPace = pace;
    if (b.state !== 'ground' || (!b.walkDir && b.walkTarget === null) || !this.takes) { if (this.mode) this.end(); return; }
    const lay = a.loopName === 'walk' ? a.loop : null, sin = Math.sin(a.yaw);
    if (b.ledSpeed) {                                                    // led by the hand: at your speed, the clip follows it
      if (this.mode) this.end();
      if (lay) a.walkPace = Math.max(0.5, Math.min(1.9, b.ledSpeed / Math.max(1, walkSpeedAt(lay.v, lay.action.time) * ppm * Math.max(0.5, Math.abs(sin)))));
      return;
    }
    if (b.walkTarget === null || h <= 0) return;
    const d = b.walkTarget - b.x, dir = Math.sign(d) || this.dir;
    if (Math.abs(d) < 2) return;                                         // there
    if (!this.mode || (dir !== this.dir && this.mode !== 'walk' && this.mode !== 'stop')) this.begin(dir, Math.abs(d));
    this.dir = b.facing = dir; this.el += h;
    const rate = (t0) => 0.35 + 0.65 * smooth((this.el - t0) / Math.max(0.05, this.fade));      // from an idle: its first moments are not lost in the fade
    if (this.mode === 'turn') {
      const v = this.v; this.t += h * rate(0);
      this.yaw = this.yaw0 + (WALK_YAW * dir - this.yaw0) * turned(v, this.t); b.drive = 0;
      this.turnT = this.t; this.turnV = v;
      const S = this.takes.start;
      if (this.t >= v.lands - (S?.clip ? EARLY : 0)) {
        if (S?.clip) { this.start(Math.max(0, S.lifts - WIND_UP), JOIN); this.joined = true; } else this.walk(S === 'today' ? null : this.w.together, 0.25, S !== 'today');
      }
      return;
    }
    if (this.yaw !== null) {                                             // (the end of the turn, under the start clip)
      this.turnT = Math.min(this.turnT + h, this.turnV.root.T);
      this.yaw = this.yaw0 + (WALK_YAW * dir - this.yaw0) * turned(this.turnV, this.turnT);
    }
    const Y = this.yaw ?? a.yaw, went = (r, t0, t1) => { const p = rootAt(r, t0), q = rootAt(r, t1); return ((q[0] - p[0]) * Math.sin(Y) + (q[1] - p[1]) * Math.cos(Y)) * ppm; };
    if (this.mode === 'start') {
      const v = this.v, r = v.root, was = this.t;
      // its last steps already at the speed of the walk that follows
      let k = Math.max(0.6, Math.min(1.7, pace * this.w.walkSpeed / v.ends));
      if (pace === 1 && Math.abs(k - 1) < 0.25) k = 1;                    // (the walk it was made for: every step has its own ups and downs)
      this.t += h * (this.joined ? 1 : rate(this.t0)) * (1 + (k - 1) * smooth((was - v.lifts) / (r.T - v.lifts)));
      b.drive = went(r, was, Math.min(this.t, r.T)) / h;
      if (this.t >= r.T) { const j = this.join(v, r.T, this.w); this.walk(j.at + this.t - r.T, Math.min(0.35, 0.1 + j.off), false); }
      return;
    }
    if (this.mode === 'stop') {
      const was = this.t; this.t += h;
      b.drive = this.t >= this.v.root.T ? d / h : went(this.v.root, was, this.t) * this.k / h;
      return;
    }
    // the walk loop
    const l = lay && !this.fresh ? lay : null, t = l ? l.action.time : this.at, sp = this.el - this.t0, w = this.w;
    if (l) this.w = l.v;
    a.walkPace = pace;
    if (this.today) return;
    a.walkPace *= evenPace(w, t ?? 0) * (this.eased ? 0.4 + 0.6 * smooth(sp / 0.45) : 1);
    const v = walkSpeedAt(w, (t ?? 0) + h * a.walkPace / 2) * a.walkPace * ppm * Math.max(0, Math.sin(Y) * dir);
    b.drive = dir * v * (this.eased ? smooth(l ? l.w : 0) : 1);
    // a stop take fits one moment of her stride: there if it comes at about the right distance, else blended in (her feet slide a little)
    const stop = this.takes.stop;
    if (stop?.root && !b.peek && l) {
      const T = Math.abs((stop.root.fwd.at(-1) * Math.sin(Y) + stop.root.left.at(-1) * Math.cos(Y)) * ppm), k = Math.abs(d) / T, T2 = w.clip.duration;
      const j = this.join(stop, 0, w), off = Math.abs(((t - j.at) / T2 + 1.5) % 1 - 0.5) * T2;
      if ((k < 1.3 && k > 0.75 && off < 0.05) || (k <= 0.78 && k > 0.5)) { this.mode = 'stop'; this.v = stop; this.t = 0; this.k = k; this.fade = off < 0.05 ? 0.12 : 0.3; }
    }
  }

  // How to play this.loop (motion.js play), once it has changed; and the clips that follow her place keep its time.
  play(a) {
    const name = this.loop;
    if (this.mode === 'walk') a.play('walk', this.fade, { v: this.w, at: this.at ?? undefined });
    else a.play(name, this.fade, { v: this.v, at: this.t, hold: true });
    this.fresh = false;
    for (const l of a.layers) if (l.hold && !l.once) l.at = l === a.loop && this.clipped ? this.t : l.v === this.turnV && this.yaw !== null ? this.turnT : null;
  }
}
