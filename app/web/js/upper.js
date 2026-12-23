// Upper-body overlay: arms, hands, fingers and spine posed on top of whatever the clips and her legs are doing
// (standing, walking, sitting, lying). Anything that wants her hands (holding yours now; later waving, pointing,
// gesturing while she sits or walks) drives this layer and never touches bones itself:
//
//   upper.reach('left', goal, { curl: 0.1, follow: 14 })   put that hand's knuckles at `goal` (world metres)
//   upper.drop('left')                                     give the arm back to the clip
//   upper.lean({ x, y, z })                                bend the spine (radians, her frame: forward, turn, side)
//   upper.allowed = false                                  (main, every frame) climbing, flying, falling, held:
//                                                          the layer fades out and the clip has her arms again
//
// Each arm has its own weight on a critically damped spring, so it starts and stops moving gently. Runs after the
// clips posed her and she was placed, and before three-vrm copies the pose to the model and updates the springs.
import * as THREE from 'three';
import { twoBone, poseFingers, ARM } from './ik.js';

// (shares of her height) how thick a forearm and a hand are; how far they may go into cloth that swings (springs.js: they push it aside);
// air between a hand that reaches and her; how fast a hand that reaches may move, heights a second
const THICK = { arm: 0.013, hand: 0.009 }, GIVES = 0.014, AIR = 0.012, FASTEST = 1.5, BOW = 0.07, OUT = 2, SEATED = 0.035;        // OUT: how fast the guard moves a hand, heights a second

const SIDES = ['left', 'right'];
const _w = new THREE.Vector3(), _k = new THREE.Vector3(), _t = new THREE.Vector3(), _s = new THREE.Vector3(), _hint = new THREE.Vector3(),
  _q = new THREE.Quaternion(), _I = new THREE.Quaternion(), _s0 = new THREE.Vector3();
const _S = new THREE.Vector3(), _E = new THREE.Vector3(), _W = new THREE.Vector3(), _K = new THREE.Vector3(), _E2 = new THREE.Vector3(), _W2 = new THREE.Vector3(), _p = new THREE.Vector3(), _need = new THREE.Vector3(), _pole = new THREE.Vector3(),
  _d = new THREE.Vector3(), _h = new THREE.Vector3(), _hq = new THREE.Quaternion(), _F = new THREE.Vector3(), _way = new THREE.Vector3(), _u = new THREE.Vector3(), _rq = new THREE.Quaternion(), _g = new THREE.Vector3(), _goal = new THREE.Vector3();

// critically damped spring toward `to`: [value, velocity] after dt
export function damp(x, v, to, k, dt) {
  const n = Math.max(1, Math.ceil(dt * 120)), h = dt / n;
  for (let i = 0; i < n; i++) { v += (k * k * (to - x) - 2 * k * v) * h; x += v * h; }
  return Math.abs(to - x) < 1e-4 && Math.abs(v) < 1e-3 ? [to, 0] : [x, v];
}

export class UpperBody {
  constructor() {
    this.allowed = true;
    this.arms = {};
    for (const s of SIDES) this.arms[s] = { on: false, w: 0, v: 0, goal: new THREE.Vector3(), at: new THREE.Vector3(), vel: new THREE.Vector3(), curl: 0, curlTo: 0, follow: 14, miss: 0, fresh: true, push: new THREE.Vector3(), pushV: new THREE.Vector3(), pole: new THREE.Vector3(), poleV: new THREE.Vector3() };
    this.bend = { x: 0, y: 0, z: 0 }; this.bendV = { x: 0, y: 0, z: 0 }; this.bendTo = { x: 0, y: 0, z: 0 };
  }

  reach(side, goal, { curl = 0.1, follow = 14 } = {}) {
    const a = this.arms[side];
    a.goal.copy(goal); a.curlTo = curl; a.follow = follow; a.on = true;
  }
  drop(side) { for (const s of side ? [side] : SIDES) { this.arms[s].on = false; this.arms[s].curlTo = 0; } }
  lean(to) { Object.assign(this.bendTo, { x: 0, y: 0, z: 0 }, to); }

  get active() { return SIDES.some((s) => this.arms[s].w > 0.003 || this.arms[s].on) || Object.values(this.bend).some((b) => Math.abs(b) > 0.002); }
  weight(side) { return this.arms[side].w; }

  // Shoulder position (world metres) and arm length up to the knuckles, for choosing goals.
  shoulder(av, side, out) {
    const h = av.vrm.humanoid, [u, l, e] = ARM[side].map((b) => h.getNormalizedBoneNode(b));
    if (!u || !l || !e) return 0;
    u.getWorldPosition(out);
    const k = h.getNormalizedBoneNode(side + 'MiddleProximal');
    return (l.position.length() + e.position.length() + (k ? k.position.length() : 0)) * u.getWorldScale(_s).x;
  }
  knuckle(av, side) { const h = av.vrm.humanoid; return h.getNormalizedBoneNode(side + 'MiddleProximal') || h.getNormalizedBoneNode(side + 'Hand'); }

  update(dt, av, anim) {
    const h = av.vrm.humanoid;
    // the spine: what was asked for, plus a lean toward a goal that is just out of reach
    const to = this.allowed ? { ...this.bendTo } : { x: 0, y: 0, z: 0 };
    if (this.allowed) for (const s of SIDES) {
      const a = this.arms[s]; if (a.on) to.z += (s === 'left' ? -1 : 1) * Math.min(0.22, a.miss * 1.6) * a.w;
    }
    let bent = false;
    for (const ax of ['x', 'y', 'z']) {
      [this.bend[ax], this.bendV[ax]] = damp(this.bend[ax], this.bendV[ax], to[ax], 7, dt);
      bent ||= Math.abs(this.bend[ax]) > 1e-3;
    }
    if (bent) {
      const { x, y, z } = this.bend;
      anim.add('spine', x * 0.4, y * 0.35, z * 0.4); anim.add('chest', x * 0.35, y * 0.35, z * 0.35); anim.add('upperChest', x * 0.25, y * 0.3, z * 0.25);
      anim.add('neck', -x * 0.4, -y * 0.3, -z * 0.45);              // the head stays level
    }
    let any = false;
    for (const s of SIDES) {
      const a = this.arms[s], on = a.on && this.allowed;
      [a.w, a.v] = damp(a.w, a.v, on ? 1 : 0, this.allowed ? 7 : 14, dt); a.w = Math.max(0, Math.min(1, a.w));
      if (!on && a.w < 0.003) { a.w = a.v = 0; a.curl = 0; a.miss = 0; a.fresh = true; }
      any ||= a.w > 0;
    }
    if (!any) return;
    av.root.updateMatrixWorld(true); av.shell?.update();
    for (const s of SIDES) {
      const a = this.arms[s]; if (!(a.w > 0)) continue;
      const [u, l, hand] = ARM[s].map((b) => h.getNormalizedBoneNode(b)), k = this.knuckle(av, s);
      if (!u || !l || !hand || !k) continue;
      // the hand moves to its goal on a spring of its own (from where the clip has it), so a jumping goal never snaps
      if (a.fresh) { k.getWorldPosition(a.at); a.vel.set(0, 0, 0); a.fresh = false; }
      _s0.copy(a.at);
      for (const ax of ['x', 'y', 'z']) [a.at[ax], a.vel[ax]] = damp(a.at[ax], a.vel[ax], a.goal[ax], a.follow, dt);
      // on its way there it goes round her, not through her
      if (av.shell?.ok) for (let i = 0; i < 3; i++) { const d = av.shell.depth(a.at, (THICK.hand + AIR) * av.height); if (d <= 0) break; a.at.addScaledVector(av.shell.out, d); }
      const most = FASTEST * av.height * dt, went = _w.subVectors(a.at, _s0).length();       // (last: the way round her must not make it jump either)
      if (went > most) { a.at.copy(_s0).addScaledVector(_w, most / went); a.vel.clampLength(0, FASTEST * av.height); }     // (a cursor that races about)
      [a.curl] = damp(a.curl, 0, a.curlTo, 10, dt);
      const w = a.w * a.w * (3 - 2 * a.w);
      // Fading in and out, the place of her hand and the way her elbow points are blended, not the turns of the bones: with the clip's arm and the
      // reaching one far apart, the shorter way between two turns flips from one frame to the next, and her hand with it (up to 40 m/s).
      const mixes = w < 1; _hint.set(s === 'left' ? 0.5 : -0.5, -1, -0.35).applyQuaternion(av.root.quaternion);   // elbow out, down, back
      _goal.copy(a.at);
      if (mixes) {
        u.getWorldPosition(_S); l.getWorldPosition(_E); hand.getWorldPosition(_W); k.getWorldPosition(_k); _goal.lerpVectors(_k, a.at, w);
        // letting go it falls at her side in a bow outward, not straight across her chest
        if (!a.on) { const up = Math.max(0, Math.min(1, (a.at.y - _k.y) / (0.2 * av.height))); _goal.addScaledVector(_t.set(s === 'left' ? 1 : -1, 0, 0.35).applyQuaternion(av.root.quaternion), BOW * av.height * up * 4 * w * (1 - w)); }
        _d.subVectors(_W, _S).normalize(); _p.subVectors(_E, _S).addScaledVector(_d, -_p.dot(_d));
        _hint.normalize(); if (_p.lengthSq() > 1e-7) _hint.lerpVectors(_p.normalize(), _t.copy(_hint), w);
      }
      hand.quaternion.slerp(_I, mixes ? 0.75 * w : 0.75);           // a straight wrist, along the forearm
      hand.updateMatrixWorld(true);
      for (let i = 0; i < 2; i++) {                                  // (twice: the hand turns with the forearm)
        hand.getWorldPosition(_w); k.getWorldPosition(_k);
        a.miss = twoBone(h, ARM[s], _t.copy(_goal).sub(_k).add(_w), _hint, 1);
      }
      poseFingers(h, s, a.curl, w, av.vrm.meta?.metaVersion === '0');
      u.updateMatrixWorld(true);
    }
  }

  // where the elbow is with the wrist at w: a, b: upper arm, forearm; hint: the way it bends
  elbow(out, s, w, a, b, hint) {
    _d.subVectors(w, s); const l = _d.length() || 1e-6, d = Math.max(Math.abs(a - b) * 1.01 + 1e-4, Math.min(l, (a + b) * 0.995)); _d.divideScalar(l);
    _h.copy(hint).addScaledVector(_d, -hint.dot(_d)); if (_h.lengthSq() < 1e-9) _h.set(0, -1, 0).addScaledVector(_d, _d.y); _h.normalize();
    const c = Math.max(-1, Math.min(1, (a * a + d * d - b * b) / (2 * a * d)));
    return out.copy(s).addScaledVector(_d, a * c).addScaledVector(_h, a * Math.sqrt(1 - c * c));
  }

  // How far to her own left (+) or right (-) of her middle a point on the screen is, as her upper body stands now (metres; null: unknown)
  aside(av, x, y) { const sh = av.shell; if (!sh?.ok) return null; sh.update(); const p = sh.upper; _g.setFromMatrixPosition(p.node.matrixWorld); _g.set(x, y, _g.z + 0.17 * av.height).applyMatrix4(p.to); return _g.x - p.x; }

  // A hand that holds yours stays on its own side of her: beside her face, not before it; in front of her chest and waist up to her middle.
  // Moves goal (world) out to there; how far it had to (metres).
  keepSide(av, side, goal) {
    const sh = av.shell, H = av.height; if (!sh?.ok) return 0; sh.update(); const p = sh.upper, sx = side === 'left' ? 1 : -1, top = p.lo + p.step * p.cz.length;
    _g.copy(goal).applyMatrix4(p.to); const high = Math.max(0, Math.min(1, (_g.y - (top - 0.1 * H)) / (0.1 * H))), least = (0.02 + 0.1 * high) * H, own = (_g.x - p.x) * sx;
    if (own >= least) return 0; _g.x = p.x + sx * least; goal.copy(_g.applyMatrix4(p.from)); return least - own;
  }

  // Can that hand go to a point on the screen (goal, world; its z may change: toward you, in front of her) without crossing her body?
  // Her arm is long enough, it is not far over on her other side or behind her, and her forearm finds a way round her.
  // had: she has it already, or is on her way: then a little more is allowed (a clear end further out than the start: no flipping)
  canReach(av, side, goal, had = false) {
    const sh = av.shell, H = av.height, more = had ? 1 : 0; if (!sh?.ok) return true;
    const L = this.shoulder(av, side, _S); if (!L) return false;
    sh.update();
    for (let i = 0; i < 10; i++) { const d = sh.depth(goal, (THICK.hand + AIR) * H); if (d <= 0) break; goal.z += Math.max(d, 0.004 * H); }
    if (_S.distanceTo(goal) > L * (1.03 + 0.12 * more)) return false;
    const p = sh.upper, sx = side === 'left' ? 1 : -1; _g.copy(goal).applyMatrix4(p.to);
    const own = (_g.x - p.x) * sx, front = _g.z - p.cz[sh.row(p, _g.y)];
    if (own < (-0.02 - 0.06 * more) * H || (front < -0.02 * H && own < 0.13 * H)) return false;
    // her forearm, with her elbow out
    const h = av.vrm.humanoid, [u, l, e] = ARM[side].map((b) => h.getNormalizedBoneNode(b)), k = u.getWorldScale(_s).x, a = l.position.length() * k, b = e.position.length() * k, hand = L - a - b;
    for (const [x, y, z] of [[0.5, -1, -0.35], [1, -0.7, -0.2], [1, -0.2, 0]]) {
      _pole.set(x * sx, y, z).applyQuaternion(av.root.quaternion);
      _W2.copy(goal).addScaledVector(_p.subVectors(_S, goal).normalize(), hand); this.elbow(_E2, _S, _W2, a, b, _pole);
      let deep = 0; for (const f of [0.35, 0.65, 0.95]) deep = Math.max(deep, sh.depth(_p.lerpVectors(_E2, _W2, f), THICK.arm * H, GIVES * H));
      if (deep < (0.012 + 0.013 * more) * H) return true;
    }
    return false;
  }

  // Last, over whatever posed her arms (a clip, turning toward the cursor, holding hands, the start of a drag): a forearm or hand that
  // is in her body goes out of it, its elbow outward; into cloth only as far as that gives way; and one in front of her face goes beside it. on: false lets go again, gently.
  guard(dt, av, on) {
    const sh = av.shell, h = av.vrm.humanoid, H = av.height; if (!sh?.ok) return;
    if (!on && SIDES.every((s) => this.arms[s].push.lengthSq() < 1e-8 && this.arms[s].pole.lengthSq() < 1e-8)) return;
    av.root.updateMatrixWorld(true); sh.update(); _rq.copy(av.root.quaternion);
    for (const s of SIDES) {
      const arm = this.arms[s], [u, l, hand] = ARM[s].map((b) => h.getNormalizedBoneNode(b)), k = this.knuckle(av, s); if (!u || !l || !hand || !k) continue;
      u.getWorldPosition(_S); l.getWorldPosition(_E); hand.getWorldPosition(_W); k.getWorldPosition(_K); _K.sub(_W); hand.getWorldQuaternion(_hq);
      const tip = h.getNormalizedBoneNode(s + 'MiddleDistal') || h.getNormalizedBoneNode(s + 'MiddleIntermediate'); if (tip) tip.getWorldPosition(_F).sub(_W); else _F.copy(_K).multiplyScalar(1.6);
      const a = _S.distanceTo(_E), b = _E.distanceTo(_W); if (a < 1e-4 || b < 1e-4) continue;
      _d.subVectors(_W, _S).normalize(); const bend = _hint.subVectors(_E, _S).addScaledVector(_d, -_hint.dot(_d)); if (bend.lengthSq() < 1e-7) bend.set(s === 'left' ? 0.5 : -0.5, -0.4, -0.6).applyQuaternion(_rq); bend.normalize();
      _need.set(0, 0, 0); _pole.set(0, 0, 0);
      // near her middle every way out is as short as the other: then the one it is on already, else to the front on her own side (no flipping over)
      const held = arm.push.length() > 0.004 * H; if (held) _way.copy(arm.push).normalize(); else _way.set(s === 'left' ? 0.5 : -0.5, 0, 0.87); _way.applyQuaternion(_rq);
      let faced = false;                                                                                  // (a hand in front of her face goes beside it)
      if (on) for (let i = 0; i < 6; i++) {
        _W2.copy(_W).add(_need); this.elbow(_E2, _S, _W2, a, b, _t.copy(bend).add(_pole));
        let deep = 0, at = 0, face = false; _u.set(0, 0, 0);
        for (const f of [0.3, 0.55, 0.8, 1, 1.5, 2, 3, 4]) {                                // (2: knuckles, 3: fingers, 4: their tips)
          if (f <= 1) _p.lerpVectors(_E2, _W2, f); else if (f <= 2) _p.copy(_W2).addScaledVector(_K, f - 1); else _p.copy(_W2).add(_F).addScaledVector(_g.subVectors(_F, _K), f === 4 ? 0.35 : 0);
          const d = sh.depth(_p, (f <= 1 ? THICK.arm : THICK.hand) * H, GIVES * H); if (d > deep) { deep = d; at = f; face = false; _u.copy(sh.out); }
          const e = sh.face(_p, s, _rq); if (e > deep) { deep = e; at = 1; _u.copy(sh.out); face = true; }
        }
        if (deep < 0.0005 * H) break;
        if (face) { _need.addScaledVector(_u, deep); faced = true; continue; }
        // (a way that hardly leads out any more is dropped; the last tries go straight out)
        if (_way.dot(_u) < 0.35) _way.set(s === 'left' ? 0.5 : -0.5, 0, 0.87).applyQuaternion(_rq);
        if (i < 4 && _way.dot(_u) > -0.2) _u.addScaledVector(_way, Math.min(1.5, deep / (0.045 * H))).normalize();
        _need.addScaledVector(_u, deep * (at < 1 ? 0.6 : 1)); if (at < 1) _pole.addScaledVector(_u, Math.min(1.5, deep / (0.05 * H)) * (1.2 - at));
      }
      if (!sh.standing) { if (!faced) _need.clampLength(0, SEATED * H); _pole.clampLength(0, 0.6); }                   // (hands in her lap belong there: only out of her skin, not out of her lap)
      // (in her own frame, on a spring: it comes and goes without a jump)
      _rq.invert(); _need.applyQuaternion(_rq); _pole.applyQuaternion(_rq); _rq.invert();
      // out quickly, back slowly; but what is left of an old push goes quickly, too, once it is what presses her hand into her
      let wrong = false;
      if (arm.push.distanceToSquared(_need) > (0.006 * H) ** 2) {
        _W2.copy(arm.push).applyQuaternion(_rq).add(_W); this.elbow(_E2, _S, _W2, a, b, _t.copy(arm.pole).applyQuaternion(_rq).add(bend));
        for (const f of [0.55, 0.8, 1, 2]) if (sh.depth(f <= 1 ? _p.lerpVectors(_E2, _W2, f) : _p.copy(_W2).add(_K), THICK.arm * H, GIVES * H) > 0.004 * H) { wrong = true; break; }
      }
      const kp = wrong || _need.lengthSq() > arm.push.lengthSq() ? 90 : 14;
      _s0.copy(arm.push); _t.copy(arm.pole);
      for (const ax of ['x', 'y', 'z']) { [arm.push[ax], arm.pushV[ax]] = damp(arm.push[ax], arm.pushV[ax], _need[ax], kp, dt); [arm.pole[ax], arm.poleV[ax]] = damp(arm.pole[ax], arm.poleV[ax], _pole[ax], 24, dt); }
      const go = OUT * H * dt, went = _p.subVectors(arm.push, _s0).length(), turn = 10 * dt, bent = _g.subVectors(arm.pole, _t).length();
      if (went > go) { arm.push.copy(_s0).addScaledVector(_p, go / went); arm.pushV.clampLength(0, OUT * H); }
      if (bent > turn) { arm.pole.copy(_t).addScaledVector(_g, turn / bent); arm.poleV.clampLength(0, 10); }
      if (arm.push.lengthSq() < 1e-8 && arm.pole.lengthSq() < 1e-6) continue;
      twoBone(h, ARM[s], _W2.copy(arm.push).applyQuaternion(_rq).add(_W), _t.copy(arm.pole).applyQuaternion(_rq).add(bend), 1);
      hand.quaternion.copy(l.getWorldQuaternion(_q).invert().multiply(_hq)); hand.updateMatrixWorld(true);         // (her hand stays turned as it was)
    }
  }
}
