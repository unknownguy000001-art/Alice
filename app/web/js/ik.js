// Small IK helpers on a VRM's normalized bones (world space, after the pose of this frame is set):
// two-bone limbs (arm: upper arm, lower arm, hand; leg: upper leg, lower leg, foot) and finger curls.
// Each blends with weight w against the pose the clip gave, so a layer can fade in and out.
import * as THREE from 'three';

export const ARM = { left: ['leftUpperArm', 'leftLowerArm', 'leftHand'], right: ['rightUpperArm', 'rightLowerArm', 'rightHand'] };
export const LEG = { left: ['leftUpperLeg', 'leftLowerLeg', 'leftFoot'], right: ['rightUpperLeg', 'rightLowerLeg', 'rightFoot'] };

const _a = new THREE.Vector3(), _b = new THREE.Vector3(), _q = new THREE.Quaternion(), _qw = new THREE.Quaternion(), _qp = new THREE.Quaternion();
const _S = new THREE.Vector3(), _E = new THREE.Vector3(), _W = new THREE.Vector3(), _D = new THREE.Vector3(), _P = new THREE.Vector3();
const _el = new THREE.Vector3(), _want = new THREE.Vector3(), _have = new THREE.Vector3(), _goal = new THREE.Vector3(), _t = new THREE.Vector3();
const _u0 = new THREE.Quaternion(), _l0 = new THREE.Quaternion(), _u1 = new THREE.Quaternion(), _l1 = new THREE.Quaternion();

// rotate `bone` (in world space) so its direction `from` points along `to`
export function turnBone(bone, from, to) {
  _a.copy(from).normalize(); _b.copy(to).normalize();
  _q.setFromUnitVectors(_a, _b);
  bone.getWorldQuaternion(_qw).premultiply(_q);
  bone.parent.getWorldQuaternion(_qp);
  bone.quaternion.copy(_qp.invert().multiply(_qw));
  bone.updateMatrixWorld(true);
}

// Two-bone IK: put the end of the chain [upper, lower, end] at `target` (world), the middle joint bent toward
// `hint` (a world direction), blended by w. Unreachable targets are approached along the line (no overshoot).
// Returns how far the end still is from the target (metres) after the full solve.
export function twoBone(h, names, target, hint, w = 1) {
  const u = h.getNormalizedBoneNode(names[0]), l = h.getNormalizedBoneNode(names[1]), e = h.getNormalizedBoneNode(names[2]);
  if (!u || !l || !e || w <= 0) return 0;
  _u0.copy(u.quaternion); _l0.copy(l.quaternion);
  u.getWorldPosition(_S); l.getWorldPosition(_E); e.getWorldPosition(_W);
  const a = _S.distanceTo(_E), b = _E.distanceTo(_W);
  _D.copy(target).sub(_S); let d = _D.length();
  if (d < 1e-4 || a < 1e-4 || b < 1e-4) return 0;
  const miss = Math.max(0, d - (a + b) * 0.995);
  d = Math.max(Math.abs(a - b) * 1.01 + 1e-4, Math.min(d, (a + b) * 0.995)); _D.normalize();
  _P.copy(hint); _P.addScaledVector(_D, -_P.dot(_D));
  if (_P.lengthSq() < 1e-8) _P.set(0, -1, 0).addScaledVector(_D, -_D.y);
  _P.normalize();
  const cosA = Math.max(-1, Math.min(1, (a * a + d * d - b * b) / (2 * a * d))), sinA = Math.sqrt(1 - cosA * cosA);
  _el.copy(_S).addScaledVector(_D, a * cosA).addScaledVector(_P, a * sinA);
  _want.copy(_el).sub(_S); _have.copy(_E).sub(_S);
  turnBone(u, _have, _want);
  l.getWorldPosition(_E); e.getWorldPosition(_W);
  _goal.copy(_S).addScaledVector(_D, d);
  _have.copy(_W).sub(_E); _t.copy(_goal).sub(_E);
  turnBone(l, _have, _t);
  if (w < 1) {
    _u1.copy(u.quaternion); _l1.copy(l.quaternion);
    u.quaternion.copy(_u0).slerp(_u1, w); l.quaternion.copy(_l0).slerp(_l1, w);
    u.updateMatrixWorld(true);
  }
  return miss;
}

// Curl a hand's fingers (0 = as the clip has them, 1 = a closed grip) and the thumb a little less.
const FINGERS = ['Index', 'Middle', 'Ring', 'Little'], SEG = ['Proximal', 'Intermediate', 'Distal'];
const _e = new THREE.Euler(), _fq = new THREE.Quaternion();
export function curlFingers(h, side, k, vrm0) {
  if (k <= 0.001) return;
  const s = side === 'left' ? -1 : 1, m = vrm0 ? -1 : 1;     // left fingers point +X: a curl toward the palm (-Y) is -Z
  for (const f of FINGERS) {
    for (let i = 0; i < 3; i++) {
      const n = h.getNormalizedBoneNode(side + f + SEG[i]); if (!n) continue;
      // normalized rig: fingers point along +-X (T-pose); a curl is a turn about Z (toward the palm)
      _fq.setFromEuler(_e.set(0, 0, s * m * k * (i === 0 ? 1.0 : 1.25)));
      n.quaternion.multiply(_fq);
    }
  }
  const t = h.getNormalizedBoneNode(side + 'ThumbProximal');
  if (t) { _fq.setFromEuler(_e.set(0, -s * m * k * 0.5, 0)); t.quaternion.multiply(_fq); }
}
