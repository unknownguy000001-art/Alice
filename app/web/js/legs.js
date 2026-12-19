// Seated on an edge, legs over the front: her legs are posed here, not by the sit clip. The clips' legs
// (Mate Engine's sits swing them wide open and shut, the Mixamo ones sit on a chair) don't fit a narrow edge
// seen from the front; this does, on every model, because it works in the normalized rig (T-pose = identity)
// and measures the model's hips and legs:
//   - knees together, feet a little apart (the "∧" seen from the front), thighs forward along the top,
//     shins hanging over the front, toes relaxed downward
//   - small alternating kicks from the knee, now and then pausing, and every so often the ankles cross for a
//     while (one foot in front of the other) with a slow joint swing
// It blends over the clip with its own weight (a critically damped spring, so it eases in and out), and only
// touches the legs: the clip keeps her hips, upper body and arms.
import * as THREE from 'three';

const DOWN = new THREE.Vector3(0, -1, 0);
const _a = new THREE.Vector3(), _b = new THREE.Vector3(), _q = new THREE.Quaternion(), _qi = new THREE.Quaternion(),
  _t = new THREE.Quaternion(), _f = new THREE.Quaternion(), _hq = new THREE.Quaternion(), _sq = new THREE.Quaternion(),
  _pq = new THREE.Quaternion(), _yq = new THREE.Quaternion();
const _rf = new THREE.Vector3(), _cf = new THREE.Vector3(), UP = new THREE.Vector3(0, 1, 0);
const _p0 = new THREE.Quaternion(), _h0 = new THREE.Quaternion(), _h1 = new THREE.Quaternion(), _s0 = new THREE.Quaternion(),
  _s1 = new THREE.Quaternion(), _c0 = new THREE.Quaternion(), _r = new THREE.Quaternion();
const AX = new THREE.Vector3(1, 0, 0);

export class SitLegs {
  constructor() {
    this.w = 0; this.v = 0;            // blend weight and its velocity
    this.t = Math.random() * 10;       // kick phase clock
    this.cross = 0; this.crossV = 0;   // ankles crossed (0..1)
    this.crossOn = false; this.crossAt = 6 + Math.random() * 8;
    this.resting = false; this.restAt = 4 + Math.random() * 6;   // kick pauses
    this.dims = null; this.vrm = null;
  }

  // the model's hip spacing and leg lengths (metres, normalized rig)
  measure(vrm) {
    const h = vrm.humanoid, n = (b) => h.getNormalizedBoneNode(b);
    const ul = n('leftUpperLeg'), ll = n('leftLowerLeg'), ft = n('leftFoot');
    if (!ul || !ll || !ft) return null;
    const hipHalf = Math.abs(ul.position.x), thigh = ll.position.length(), shin = ft.position.length();
    const kneeHalf = Math.max(0.04, Math.min(hipHalf * 0.55, thigh * 0.14));
    const footHalf = kneeHalf + Math.max(0.03, shin * 0.09);
    return { hipHalf, thigh, shin, kneeHalf, footHalf, vrm0: vrm.meta?.metaVersion === '0' };
  }

  // Turn the pelvis by `corr` about the vertical; the spine keeps half of that back and the chest all of it.
  untwist(n, hips, corr) {
    const spine = n('spine'), chest = n('chest') || n('upperChest');
    hips.parent.getWorldQuaternion(_p0);
    hips.getWorldQuaternion(_h0);
    const sw = spine ? _s0.copy(_h0).multiply(spine.quaternion) : null;           // spine world, before
    const cw = spine && chest ? _c0.copy(sw).multiply(chest.quaternion) : null;   // chest world, before
    _r.setFromAxisAngle(UP, corr);
    _h1.copy(_r).multiply(_h0);                                                     // hips world, after
    hips.quaternion.copy(_p0.invert()).multiply(_h1);
    if (spine) {
      _r.setFromAxisAngle(UP, corr * 0.5);
      _s1.copy(_r).multiply(sw);
      spine.quaternion.copy(_h1.invert()).multiply(_s1);
      if (chest) chest.quaternion.copy(_s1.invert()).multiply(cw);
    }
    hips.updateWorldMatrix(false, false);
  }

  // want: 0..1 (seated on an edge, by the sit loop's weight); live: liveliness (0 = still)
  update(dt, vrm, want, live = 1) {
    if (vrm !== this.vrm) { this.vrm = vrm; this.dims = this.measure(vrm); this.w = 0; this.v = 0; }
    const k = 9;
    this.v += (k * k * (want - this.w) - 2 * k * this.v) * Math.min(dt, 0.05);
    this.w = Math.max(0, Math.min(1, this.w + this.v * Math.min(dt, 0.05)));
    if (want === 0 && this.w < 0.005) { this.w = 0; this.v = 0; return; }
    const d = this.dims; if (!d) return;
    const h = vrm.humanoid, n = (b) => h.getNormalizedBoneNode(b);

    // what she does with them: kick, pause, cross the ankles
    this.t += dt;
    if (this.t > this.crossAt) {
      this.crossOn = !this.crossOn;
      this.crossAt = this.t + (this.crossOn ? 5 + Math.random() * 7 : 9 + Math.random() * 12);
    }
    const cTarget = this.crossOn && live > 0 ? 1 : 0, kc = 3;
    this.crossV += (kc * kc * (cTarget - this.cross) - 2 * kc * this.crossV) * Math.min(dt, 0.05);
    this.cross = Math.max(0, Math.min(1, this.cross + this.crossV * Math.min(dt, 0.05)));
    // now and then a pause (1.5–3 s) in the kicking; the envelope eases in and out of it
    if (this.t > this.restAt) { this.resting = !this.resting; this.restAt = this.t + (this.resting ? 1.5 + Math.random() * 1.5 : 4 + Math.random() * 6); }
    const eTarget = this.resting ? 0.15 : 1, ke = 2.5;
    this.envV = (this.envV || 0) + (ke * ke * (eTarget - (this.env ?? 1)) - 2 * ke * (this.envV || 0)) * Math.min(dt, 0.05);
    this.env = Math.max(0, Math.min(1, (this.env ?? 1) + this.envV * Math.min(dt, 0.05)));
    const amp = 0.2 * Math.min(1.5, live) * this.env;
    const ph = this.t * 2 * Math.PI / 1.35, c = this.cross;
    // Directions are chosen in her upright frame (x = her left, y = up, z = toward you), whatever the clip
    // does with her pelvis (Mate Engine's sits tilt and turn it), then turned into each bone's parent frame.
    const hips = n('hips'); if (!hips) return;
    hips.updateWorldMatrix(true, false);
    hips.getWorldQuaternion(_hq); vrm.scene.getWorldQuaternion(_sq);
    // her frame turns with the clip's pelvis about the vertical (a sit turned sideways keeps its legs under
    // it), but not with its tilt or roll
    _rf.set(0, 0, d.vrm0 ? -1 : 1);
    _cf.copy(_rf).applyQuaternion(_hq).applyQuaternion(_qi.copy(_sq).invert());
    _cf.y = 0;
    let yaw = 0;
    if (_cf.lengthSq() > 1e-4) { _cf.normalize(); yaw = Math.atan2(_rf.z * _cf.x - _rf.x * _cf.z, _rf.x * _cf.x + _rf.z * _cf.z); }
    // A clip that turns her pelvis far sideways: the pelvis (and so the legs) stays within ±20° of facing
    // you, the spine and chest take the rest of the turn back, so her upper body is where the clip has it.
    const keep = Math.max(-0.35, Math.min(0.35, yaw)), corr = (keep - yaw) * this.w;
    if (Math.abs(corr) > 1e-3) this.untwist(n, hips, corr);
    _yq.setFromAxisAngle(UP, keep);
    _sq.multiply(_yq);
    hips.getWorldQuaternion(_hq);
    const toWorld = (v) => { if (d.vrm0) { v.x = -v.x; v.z = -v.z; } return v.applyQuaternion(_sq); };   // VRM 0.x rigs face -Z
    for (const [side, s] of [['left', 1], ['right', -1]]) {
      const ul = n(side + 'UpperLeg'), ll = n(side + 'LowerLeg'), ft = n(side + 'Foot');
      if (!ul || !ll) continue;
      // thigh: forward along the top, a little down, toward the middle so the knees meet
      const inward = (d.hipHalf - d.kneeHalf) / d.thigh;
      toWorld(_a.set(-s * inward, -0.12, 1).normalize());
      // shin: hanging over the front; feet apart (or crossed: this foot past the other, the left one in front)
      const apart = (d.footHalf - d.kneeHalf) / d.shin, crossed = -(d.kneeHalf * 1.15) / d.shin;
      const alt = amp * Math.sin(ph + (s > 0 ? 0 : Math.PI)), joint = amp * 0.4 * Math.sin(ph * 0.5);
      const kick = alt + (joint - alt) * c;               // crossed: both swing together, slowly
      toWorld(_b.set(s * (apart + (crossed - apart) * c), -1, 0.16 + kick + (s > 0 ? 0.07 : -0.02) * c).normalize());
      // upper leg (parent: hips; T-pose leg points down)
      _qi.copy(_hq).invert(); _a.applyQuaternion(_qi);
      _q.setFromUnitVectors(DOWN, _a);
      ul.quaternion.slerp(_q, this.w);
      // lower leg: the shin direction seen from the thigh as it is now
      _pq.copy(_hq).multiply(ul.quaternion);
      _qi.copy(_pq).invert(); _b.applyQuaternion(_qi);
      _t.setFromUnitVectors(DOWN, _b);
      ll.quaternion.slerp(_t, this.w);
      // foot: level with her frame, toes relaxed a little downward
      if (ft) {
        _pq.multiply(ll.quaternion);
        _f.setFromAxisAngle(AX, (d.vrm0 ? -1 : 1) * (0.38 + 0.1 * c)).premultiply(_sq);
        _f.premultiply(_qi.copy(_pq).invert());
        ft.quaternion.slerp(_f, this.w);
      }
    }
  }
}
