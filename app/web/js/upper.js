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

const SIDES = ['left', 'right'];
const _w = new THREE.Vector3(), _k = new THREE.Vector3(), _t = new THREE.Vector3(), _s = new THREE.Vector3(), _hint = new THREE.Vector3(),
  _u0 = new THREE.Quaternion(), _l0 = new THREE.Quaternion(), _h0 = new THREE.Quaternion(), _q = new THREE.Quaternion(), _I = new THREE.Quaternion();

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
    for (const s of SIDES) this.arms[s] = { on: false, w: 0, v: 0, goal: new THREE.Vector3(), at: new THREE.Vector3(), vel: new THREE.Vector3(), curl: 0, curlTo: 0, follow: 14, miss: 0, fresh: true };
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
    av.root.updateMatrixWorld(true);
    for (const s of SIDES) {
      const a = this.arms[s]; if (!(a.w > 0)) continue;
      const [u, l, hand] = ARM[s].map((b) => h.getNormalizedBoneNode(b)), k = this.knuckle(av, s);
      if (!u || !l || !hand || !k) continue;
      // the hand moves to its goal on a spring of its own (from where the clip has it), so a jumping goal never snaps
      if (a.fresh) { k.getWorldPosition(a.at); a.vel.set(0, 0, 0); a.fresh = false; }
      for (const ax of ['x', 'y', 'z']) [a.at[ax], a.vel[ax]] = damp(a.at[ax], a.vel[ax], a.goal[ax], a.follow, dt);
      [a.curl] = damp(a.curl, 0, a.curlTo, 10, dt);
      const w = a.w * a.w * (3 - 2 * a.w);
      _u0.copy(u.quaternion); _l0.copy(l.quaternion); _h0.copy(hand.quaternion);
      hand.quaternion.slerp(_I, 0.75);                              // a straight wrist, along the forearm
      hand.updateMatrixWorld(true);
      _hint.set(s === 'left' ? 0.5 : -0.5, -1, -0.35).applyQuaternion(av.root.quaternion);   // elbow out, down, back
      for (let i = 0; i < 2; i++) {                                  // (twice: the hand turns with the forearm)
        hand.getWorldPosition(_w); k.getWorldPosition(_k);
        a.miss = twoBone(h, ARM[s], _t.copy(a.at).sub(_k).add(_w), _hint, 1);
      }
      if (w < 1) {
        u.quaternion.copy(_q.copy(_u0).slerp(u.quaternion, w)); l.quaternion.copy(_q.copy(_l0).slerp(l.quaternion, w));
        hand.quaternion.copy(_q.copy(_h0).slerp(hand.quaternion, w));
      }
      poseFingers(h, s, a.curl, w, av.vrm.meta?.metaVersion === '0');
      u.updateMatrixWorld(true);
    }
  }
}
