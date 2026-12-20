// Hair and skirt lie on what she is on (instead of going through it): one more spring-bone collider, shared by all
// her spring joints. three-vrm has plane colliders, but a plane through a window's top edge would also hold up the
// cloth that should hang down in front of it, so this is a ledge: a top that ends at a front face.
//
//   sitting on an edge: the top ends a little past the middle of her thighs; behind that, hair and skirt lie on it,
//                       in front of it they hang down with her legs
//   sitting or lying on a top or the floor: the top, everywhere
//   hanging: the window's face in front of her (what is under the edge)
//
// World space in metres; the camera looks along -z, so the window's face is toward +z. It rises into place over
// 0.4 s, so it lifts the hair that is already there gently.
import * as THREE from 'three';

const RISE = 0.4, BELOW = 0.35;          // seconds to rise, from this far below (metres)
const LIP = 0.05;                        // this close behind the front face, cloth goes over it, not onto the top
const MOST = 0.1;                        // the most it moves a tail in one frame (metres)

class Ledge {
  constructor() { this.on = false; this.y = 0; this.front = Infinity; this.mid = 0; this.face = false; }
  get type() { return 'ledge'; }
  // three-vrm's collider contract: how far the tail (a ball) is outside (< 0: inside), and in target the way out
  calculateCollision(_matrix, p, r, target) {
    if (!this.on) return 1;
    const up = p.y - r - this.y, out = p.z - r - this.front;
    if (up >= 0 || out >= 0) return 1;
    if (out > up && (this.face || out > -LIP)) { target.set(0, 0, 1); return Math.max(-MOST, out); }
    if (this.face) return 1;
    // up and a little away from her: a tail that hangs straight down would only be put back where it was
    target.set(0, 0.87, p.z < this.mid ? -0.5 : 0.5);
    return Math.max(-MOST, up);
  }
}

export class Drape {
  constructor(vrm) {
    this.vrm = vrm; this.k = 0; this.enabled = true; this.ledge = new Ledge();
    const c = new THREE.Object3D();      // (three-vrm only reads these two)
    c.shape = this.ledge; c.colliderMatrix = new THREE.Matrix4();
    const group = { name: 'alice-ledge', colliders: [c] };
    this.joints = [...(vrm.springBoneManager?.joints ?? [])];
    for (const j of this.joints) j.colliderGroups = [...j.colliderGroups, group];
  }

  // Every frame, before the springs. on: null, or { y, front (Infinity: none), mid, face }.
  update(dt, on) {
    const L = this.ledge;
    if (!on || !this.enabled || !this.joints.length) { this.k = 0; L.on = false; return; }
    if (on.face !== L.face) this.k = 0;
    this.k = Math.min(1, this.k + dt / RISE);
    const low = (1 - this.k) * (1 - this.k) * BELOW;
    L.on = true; L.face = !!on.face; L.mid = on.mid;
    L.y = on.face ? on.y : on.y - low; L.front = on.face ? on.front - low : on.front;
  }

  // How deep (metres) the worst spring tail is inside it, and how many are (the tests' measure). at: measure against
  // this ledge even while it is switched off.
  inside(at) {
    let worst = 0, n = 0;
    for (const j of this.joints) {
      const p = j._currentTail; if (!p || j.center) continue;
      const up = p.y - at.y, out = p.z - at.front; if (up >= 0 || out >= -LIP) continue;
      const d = -up; if (d > 0.01) n++;
      if (d > worst) worst = d;
    }
    return [worst, n];
  }
}
