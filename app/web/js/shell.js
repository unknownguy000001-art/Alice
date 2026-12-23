// The outside of her body and clothes, as far as something else of hers may come: a radius for each height and direction round her
// middle, measured from her mesh. Two parts, each in its own bone's frame: below her waist (hips, thighs, skirt; it goes with her hips)
// and above it (it goes with her chest). Arms, head, hair, tails and loose ribbons are not part of it.
//
//   new Shell(vrm, height, kinds)    kinds: Map(spring bone -> its kind, springs.js). The model must be in its rest pose.
//   shell.update()                   once a frame, after her pose: where the two parts are now
//   shell.depth(p, r, yields)        how deep a ball at p (world) with radius r is inside (metres; < 0: that far outside); shell.out: the way out
//                                    (world). yields: so far it may go into cloth that swings (it gives way), not into her or what is fixed on her
//   shell.face(p, side, turn)        how far a point of that arm must go to be beside her face or under it, seen from her front (0: it is); shell.out
//                                    as above. turn: which way she stands (quaternion)
//   shell.live(), shell.deep(p, r)   the same against the mesh as it is drawn now, skirt swinging and all (slow: for the tests)
import * as THREE from 'three';

const TURN = 24, ROWS = 48, TAU = Math.PI * 2, FACE = 0.05;        // FACE: how wide the field round her face is that stays free, share of her height
const _v = new THREE.Vector3(), _w = new THREE.Vector3(), _m = new THREE.Matrix4(), _q = new THREE.Quaternion();
const LOWER = new Set(['hips', 'leftUpperLeg', 'rightUpperLeg', 'leftLowerLeg', 'rightLowerLeg', 'leftFoot', 'rightFoot', 'leftToes', 'rightToes']);
const UPPER = new Set(['spine', 'chest', 'upperChest']);

export class Shell {
  constructor(vrm, height, kinds = new Map()) {
    this.vrm = vrm; this.height = height; this.out = new THREE.Vector3(); this.part = null; this.standing = true; this.thigh = 0; this.legs = [0, 1].map(() => ({ a: new THREE.Vector3(), b: new THREE.Vector3() }));      // (thigh: how thick one is, from springs.js)
    const raw = (b) => vrm.humanoid.getRawBoneNode(b);
    const waist = raw('spine') || raw('hips'), chest = raw('chest') || raw('spine') || raw('hips'), hips = raw('hips');
    this.ok = !!(hips && waist); if (!this.ok) return;
    const nrm = (b, n) => vrm.humanoid.getNormalizedBoneNode(b) || n;              // (posed before the drawn bones are)
    vrm.scene.updateWorldMatrix(true, true);
    const y0 = vrm.scene.getWorldPosition(new THREE.Vector3()).y, at = (n) => n.getWorldPosition(new THREE.Vector3()), W = at(waist).y, H = at(hips), C = at(chest);
    const top = (raw('neck') || raw('head')) ? at(raw('neck') || raw('head')).y : W + 0.25 * height;
    const mk = (name, node, lo, hi, c) => ({ name, node, rest: node.matrixWorld.clone(), lo, step: (hi - lo) / ROWS, x: c.x, cz: new Float64Array(ROWS).fill(c.z), r: new Float64Array(ROWS * TURN), b: new Float64Array(ROWS * TURN), to: new THREE.Matrix4(), from: new THREE.Matrix4(), pts: [] });
    this.lower = mk('hips', nrm('hips', hips), y0, W, H); this.upper = mk('chest', nrm(raw('chest') ? 'chest' : raw('spine') ? 'spine' : 'hips', chest), W, top, C); this.parts = [this.lower, this.upper];
    // which vertices are hers: by the bone that moves them most
    const human = new Map(); for (const b of Object.keys(vrm.humanoid.humanBones)) { const n = raw(b); if (n) human.set(n, b); }
    const partOf = (n, soft = false) => {
      for (let x = n; x; x = x.parent) {
        const k = kinds.get(x); if (k && k !== 'skirt' && k !== 'other') return null; soft ||= k === 'skirt';
        const b = human.get(x); if (b) return LOWER.has(b) || UPPER.has(b) ? (soft ? 2 : 1) : 0;
      }
      return null;
    };
    // points all over her surface, not only the corners of her mesh (a simple dress has few): [mesh, a, b, c, share of b, share of c, part]
    const fine = 0.012 * height, A = new THREE.Vector3(), B = new THREE.Vector3(), Cc = new THREE.Vector3(); this.spots = [];
    vrm.scene.traverse((o) => {
      if (!o.isSkinnedMesh) return;
      const g = o.geometry, pos = g.attributes.position, si = g.attributes.skinIndex, sw = g.attributes.skinWeight, of = o.skeleton.bones.map((b) => partOf(b)), ix = g.index, n = ix ? ix.count : pos.count;
      const kind = new Uint8Array(pos.count), xyz = new Float32Array(pos.count * 3);
      for (let i = 0; i < pos.count; i++) {
        let b = 0; for (let k = 1; k < 4; k++) if (sw.getComponent(i, k) > sw.getComponent(i, b)) b = k;
        kind[i] = of[si.getComponent(i, b)] || 0; if (kind[i]) { o.getVertexPosition(i, _v); o.localToWorld(_v); xyz[i * 3] = _v.x; xyz[i * 3 + 1] = _v.y; xyz[i * 3 + 2] = _v.z; }
      }
      for (let t = 0; t < n; t += 3) {
        const a = ix ? ix.getX(t) : t, b = ix ? ix.getX(t + 1) : t + 1, c = ix ? ix.getX(t + 2) : t + 2; if (!kind[a] || !kind[b] || !kind[c]) continue;
        A.fromArray(xyz, a * 3); B.fromArray(xyz, b * 3); Cc.fromArray(xyz, c * 3);
        const m = Math.min(12, Math.ceil(Math.max(A.distanceTo(B), B.distanceTo(Cc), Cc.distanceTo(A)) / fine)), soft = Math.max(kind[a], kind[b], kind[c]);
        for (let u = 0; u < m; u++) for (let v = 0; u + v < m; v++) {
          const fb = (u + 1 / 3) / m, fc = (v + 1 / 3) / m; _v.copy(A).multiplyScalar(1 - fb - fc).addScaledVector(B, fb).addScaledVector(Cc, fc);
          const q = _v.y < W ? this.lower : this.upper;                   // (a long coat hanging from her chest is round her legs too)
          q.pts.push([_v.x, _v.y, _v.z, soft]); this.spots.push([o, a, b, c, fb, fc, q]);
        }
      }
    });
    for (const p of this.parts) {
      const lo = new Float64Array(ROWS).fill(1e9), hi = new Float64Array(ROWS).fill(-1e9);
      for (const [, y, z] of p.pts) { const k = this.row(p, y); lo[k] = Math.min(lo[k], z); hi[k] = Math.max(hi[k], z); }
      const mid = lo.map((l, k) => (hi[k] > l ? (l + hi[k]) / 2 : NaN));                     // her middle, without steps from one height to the next
      for (let k = 0; k < ROWS; k++) { let sum = 0, n = 0; for (let j = Math.max(0, k - 5); j <= Math.min(ROWS - 1, k + 5); j++) if (mid[j] === mid[j]) { sum += mid[j]; n++; } if (n) p.cz[k] = sum / n; }
      this.fill(p, p.pts, p.r); this.fill(p, p.pts.filter((q) => q[3] === 1), p.b); p.pts = null;
    }
    // between her eyes, in her head's frame
    const head = raw('head') || raw('neck'), l = raw('leftEye'), r = raw('rightEye'); this.head = nrm('head', head); this.eyes = new THREE.Vector3(); this.eye0 = null;
    if (head) { this.eye0 = l && r ? at(l).add(at(r)).multiplyScalar(0.5) : at(head).add(_v.set(0, 0.045 * height, 0)); this.head.worldToLocal(this.eye0); }
    this.update();
  }

  row(p, y) { return Math.max(0, Math.min(ROWS - 1, Math.floor((y - p.lo) / p.step))); }
  // her middle at this height, front to back: without steps from row to row (a strand lying there would tremble on them)
  mid(p, y) { const f = Math.max(0, Math.min(ROWS - 1.001, (y - p.lo) / p.step - 0.5)), k = Math.floor(f); return p.cz[k] + (p.cz[Math.min(ROWS - 1, k + 1)] - p.cz[k]) * (f - k); }
  // the largest radius in each field; an empty one takes what is round it
  fill(p, pts, r) {
    r.fill(0);
    for (const [x, y, z] of pts) {
      if (y < p.lo - p.step * 2 || y > p.lo + p.step * (ROWS + 1)) continue;
      const k = this.row(p, y), dx = x - p.x, dz = z - p.cz[k], a = Math.floor(((Math.atan2(dx, dz) / TAU + 1) % 1) * TURN) % TURN, i = k * TURN + a, d = Math.hypot(dx, dz);
      if (d > r[i]) r[i] = d;
    }
    for (let k = 0; k < ROWS; k++) for (let a = 0; a < TURN; a++) if (!r[k * TURN + a]) {
      let l = 0, h = 0; for (let n = 1; n < TURN / 2 && !(l && h); n++) { l ||= r[k * TURN + (a + TURN - n) % TURN]; h ||= r[k * TURN + (a + n) % TURN]; }
      r[k * TURN + a] = -(l + h) / 2;
    }
    for (let i = 0; i < r.length; i++) r[i] = Math.abs(r[i]);
    for (let k = 1; k < ROWS - 1; k++) for (let a = 0; a < TURN; a++) if (!r[k * TURN + a]) r[k * TURN + a] = Math.max(r[(k - 1) * TURN + a], r[(k + 1) * TURN + a]);
  }

  update() {
    if (!this.ok) return;
    for (const p of this.parts) { _m.copy(p.node.matrixWorld).invert(); p.to.multiplyMatrices(p.rest, _m); p.from.copy(p.to).invert(); }
    this.scale = this.lower.from.getMaxScaleOnAxis();
    if (this.eye0) this.eyes.copy(this.eye0).applyMatrix4(this.head.matrixWorld);
    // sitting, lying: her thighs are no longer under her, what is measured there no longer holds
    const h = this.vrm.humanoid, [u, k, u2, k2] = ['leftUpperLeg', 'leftLowerLeg', 'rightUpperLeg', 'rightLowerLeg'].map((b) => h.getNormalizedBoneNode(b));
    this.standing = true;
    if (u && k && u2 && k2) for (const [a, b] of [[u, k], [u2, k2]]) {
      _v.setFromMatrixPosition(a.matrixWorld).applyMatrix4(this.lower.to); _w.setFromMatrixPosition(b.matrixWorld).applyMatrix4(this.lower.to).sub(_v);
      if (-_w.y < 0.72 * _w.length()) this.standing = false;
    }
    if (!this.standing) this.legs.forEach((l, i) => { l.a.setFromMatrixPosition((i ? u2 : u).matrixWorld); l.b.setFromMatrixPosition((i ? k2 : k).matrixWorld); });
  }

  // the radius at a height and direction of a part, between the fields
  radius(p, y, ang, r = p.r) {
    const fy = Math.max(0, Math.min(ROWS - 1.001, (y - p.lo) / p.step - 0.5)), fa = ((ang / TAU + 1) % 1) * TURN - 0.5 + TURN, k = Math.floor(fy), a = Math.floor(fa), u = fy - k, v = fa - a;
    const at = (i, j) => r[Math.min(ROWS - 1, i) * TURN + (j % TURN)];
    return (at(k, a) * (1 - v) + at(k, a + 1) * v) * (1 - u) + (at(k + 1, a) * (1 - v) + at(k + 1, a + 1) * v) * u;
  }

  depth(q, r = 0, yields = 0) {
    if (!this.ok) return -1;
    let best = -1;
    // sitting: her thighs, where they are now
    if (!this.standing && this.thigh) for (const l of this.legs) {
      _w.subVectors(l.b, l.a); const t = Math.max(0, Math.min(1, _v.subVectors(q, l.a).dot(_w) / (_w.lengthSq() || 1))); _v.addScaledVector(_w, -t); const d = _v.length(), deep = this.thigh - d + r;
      if (d > 1e-4 && deep > best) { best = deep; this.part = this.lower; this.out.copy(_v).divideScalar(d); }
    }
    for (const p of this.parts) {
      if (p === this.lower && !this.standing) continue;
      _w.copy(q).applyMatrix4(p.to);
      if (_w.y < p.lo || _w.y > p.lo + p.step * ROWS) continue;
      const k = this.row(p, _w.y), dx = _w.x - p.x, dz = _w.z - this.mid(p, _w.y), d = Math.hypot(dx, dz), ang = Math.atan2(dx, dz), R = this.radius(p, _w.y, ang);
      if (!R) continue;
      const deep = Math.max(R * this.scale - yields, yields ? this.radius(p, _w.y, ang, p.b) * this.scale : 0) - d * this.scale + r;
      if (deep > best) { best = deep; this.part = p; this.out.set(d > 1e-5 ? dx / d : 1, 0, d > 1e-5 ? dz / d : 0).transformDirection(p.from); }
    }
    return best;
  }

  // Her face is a round field from her brows to her chin. The way out is to the arm's own side, below her nose more and more downward.
  face(q, side, turn) {
    if (!this.eye0) return 0;
    const H = this.height, R = FACE * H, own = side === 'left' ? 1 : -1; _v.subVectors(q, this.eyes).applyQuaternion(_q.copy(turn).invert());
    const x = _v.x * own, y = _v.y + 0.018 * H; if (_v.z < -0.05 * H || x * x + y * y >= R * R) return 0;
    let dx = x + R * 1.1, dy = Math.min(0, y) * 1.6; const n = Math.hypot(dx, dy); dx /= n; dy /= n;
    const b = x * dx + y * dy; this.out.set(dx * own, dy, 0).applyQuaternion(turn); return Math.sqrt(b * b - x * x - y * y + R * R) - b;
  }

  // how deep a point is in one part (rest pose)
  inside(p, q) {
    if (q.y < p.lo || q.y > p.lo + p.step * ROWS) return 0;
    const dx = q.x - p.x, dz = q.z - this.mid(p, q.y); return this.radius(p, q.y, Math.atan2(dx, dz)) - Math.hypot(dx, dz);
  }

  live() {
    if (!this.ok) return;
    if (!this.thin) {                                               // (a tenth of a million spots is more than it needs: evenly thinned out)
      const every = Math.max(1, this.spots.length / 9000); this.thin = []; for (let i = 0; i < this.spots.length; i += every) this.thin.push(this.spots[Math.floor(i)]);
      const seen = new Map(); this.corners = []; const id = (o, i) => { const key = o.id * 1e7 + i; if (!seen.has(key)) { seen.set(key, this.corners.length); this.corners.push([o, i]); } return seen.get(key); };
      this.thin = this.thin.map(([o, a, b, c, fb, fc, p]) => [id(o, a), id(o, b), id(o, c), fb, fc, p]); this.nowOf = this.thin.map((t) => t[5]);
      this.at = new Float64Array(this.corners.length * 3); this.now = new Float64Array(this.thin.length * 3);
    }
    this.corners.forEach(([o, i], k) => { o.getVertexPosition(i, _v); o.localToWorld(_v); this.at[k * 3] = _v.x; this.at[k * 3 + 1] = _v.y; this.at[k * 3 + 2] = _v.z; });
    this.thin.forEach(([a, b, c, fb, fc, p], k) => { const t = this.at, fa = 1 - fb - fc; _v.set(...[0, 1, 2].map((j) => t[a * 3 + j] * fa + t[b * 3 + j] * fb + t[c * 3 + j] * fc)).applyMatrix4(p.to); this.now[k * 3] = _v.x; this.now[k * 3 + 1] = _v.y; this.now[k * 3 + 2] = _v.z; });
  }
  // the outermost of her mesh within 1.4 cm beside the line from her middle through q, against q
  deep(q, r = 0) {
    let best = -1; const near = 0.009 * this.height;
    for (const p of this.parts) {
      if (p === this.lower && !this.standing) continue;              // (crouching: what is furthest out there is her knee)
      _w.copy(q).applyMatrix4(p.to); if (_w.y < p.lo || _w.y > p.lo + p.step * ROWS) continue;
      const dx = _w.x - p.x, cz = p.cz[this.row(p, _w.y)], dz = _w.z - cz, d = Math.hypot(dx, dz) || 1e-6, ux = dx / d, uz = dz / d; let R = 0;
      for (let k = 0; k < this.nowOf.length; k++) {
        if (this.nowOf[k] !== p || Math.abs(this.now[k * 3 + 1] - _w.y) > near) continue;
        const x = this.now[k * 3] - p.x, z = this.now[k * 3 + 2] - cz; if (Math.abs(x * uz - z * ux) > near) continue;
        const a = x * ux + z * uz; if (a > R) R = a;
      }
      const deep = R ? (R - d) * this.scale + r : -1; if (deep > best) { best = deep; this.part = p; }
    }
    return best;
  }
}
