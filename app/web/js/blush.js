// A blush on any model: two soft pink patches on her cheeks, fixed to the head bone (most models have no blush
// expression, some no expressions at all). Where the cheeks are: under and a little outside the eye bones, on the
// face's surface (found once per model, in its rest pose, by a ray from the front).
import * as THREE from 'three';

let texture = null;
function tex() {
  if (texture) return texture;
  const c = document.createElement('canvas'); c.width = c.height = 64;
  const g = c.getContext('2d'), r = g.createRadialGradient(32, 32, 0, 32, 32, 32);
  r.addColorStop(0, 'rgba(255,255,255,1)'); r.addColorStop(0.45, 'rgba(255,255,255,0.6)'); r.addColorStop(1, 'rgba(255,255,255,0)');
  g.fillStyle = r; g.fillRect(0, 0, 64, 64);
  return (texture = new THREE.CanvasTexture(c));
}

// a drop: pale blue with a darker edge, round below and pointed above
let drops = null;
function drop() {
  if (drops) return drops;
  const c = document.createElement('canvas'); c.width = 64; c.height = 96;
  const g = c.getContext('2d'), p = () => { g.beginPath(); g.moveTo(32, 5); g.bezierCurveTo(37, 32, 57, 45, 57, 64); g.arc(32, 64, 25, 0, Math.PI); g.bezierCurveTo(7, 45, 27, 32, 32, 5); };
  p(); g.fillStyle = '#a9dcff'; g.fill(); g.lineWidth = 6; g.strokeStyle = '#4d8fd6'; g.stroke();
  g.fillStyle = '#fff'; g.beginPath(); g.ellipse(23, 64, 6, 11, 0.2, 0, 7); g.fill();
  drops = new THREE.CanvasTexture(c); drops.colorSpace = THREE.SRGBColorSpace;
  return drops;
}

export class Blush {
  // vrm in its rest pose, facing +Z, world matrices up to date (avatar.js, right after loading)
  constructor(vrm, headTop) {
    this.level = 0; this.to = 0; this.until = Infinity; this.face = this.tears = this.sweat = 0; this.t = 0;
    const h = vrm.humanoid, head = h.getRawBoneNode('head'); this.mat = null;
    if (!head) return;
    const p = (b) => h.getRawBoneNode(b)?.getWorldPosition(new THREE.Vector3());
    const hd = p('head'), le = p('leftEye'), re = p('rightEye');
    // (some rigs keep the eye bones near the middle of the head: at least as far apart as eyes are on such a head)
    let half = Math.max(le && re ? Math.abs(le.x - re.x) / 2 : 0, headTop * 0.15), mid = le && re ? (le.x + re.x) / 2 : hd.x;
    let ey = le && re ? (le.y + re.y) / 2 : hd.y + headTop * 0.28, ez = le && re ? le.z : hd.z + headTop * 0.25;
    this.mat = new THREE.MeshBasicMaterial({ map: tex(), color: 0xff6f8b, transparent: true, opacity: 0, depthWrite: false, side: THREE.DoubleSide,
      polygonOffset: true, polygonOffsetFactor: -4, polygonOffsetUnits: -5000, toneMapped: false });
    const faces = []; vrm.scene.traverse((o) => { if (o.isMesh && o.morphTargetInfluences?.length) faces.push(o); });
    // (a face mesh that closes its eyes by the shape 'Eye_Close' says itself where they are: Lazuli's cat ears make her head look bigger than it is)
    const eyes = new THREE.Box3(), at = new THREE.Vector3();
    for (const m of faces) {
      const d = m.geometry.morphAttributes.position?.[m.morphTargetDictionary?.Eye_Close]; if (!d) continue;
      for (let i = 0; i < d.count; i += 3) if (Math.abs(d.getY(i)) > 0.004) eyes.expandByPoint(m.localToWorld(m.getVertexPosition(i, at)));
      break;
    }
    if (!eyes.isEmpty()) { half = (eyes.max.x - eyes.min.x) * 0.3; ey = (eyes.min.y + eyes.max.y) / 2; ez = eyes.max.z - half; }
    const ray = new THREE.Raycaster();
    const geo = new THREE.PlaneGeometry(half * 1.5, half * 0.85), out = eyes.isEmpty() ? 1.35 : 1.1;
    for (const s of [-1, 1]) {
      const x = mid + s * half * out, y = ey - half * 0.95;
      ray.set(new THREE.Vector3(x, y, ez + 1), new THREE.Vector3(0, 0, -1));
      // the face is close in front of the eyes; hair in the same mesh may be hit first, so the hit nearest to there
      const hits = ray.intersectObjects(faces, false).filter((q) => q.point.z > ez - half && q.point.z < ez + half * 2.5);
      const hit = hits.sort((a, b) => Math.abs(a.point.z - ez - half * 0.4) - Math.abs(b.point.z - ez - half * 0.4))[0];
      const m = new THREE.Mesh(geo, this.mat);
      m.position.set(x, y, (hit ? hit.point.z : ez + half * 0.5) + half * 0.06);
      m.rotation.y = s * 0.45;                                        // turned with the cheek
      m.renderOrder = 10; m.visible = false; m.frustumCulled = false;
      head.attach(m); (this.meshes ||= []).push(m);
    }
    // tears (two on each cheek, running down one after the other) and a drop of sweat at her temple
    const one = new THREE.PlaneGeometry(half * 0.42, half * 0.62);
    const add = (x, y, zz, k) => { const mt = new THREE.MeshBasicMaterial({ map: drop(), transparent: true, opacity: 0, depthWrite: false, side: THREE.DoubleSide, toneMapped: false }), m = new THREE.Mesh(one, mt);
      m.position.set(x, y, zz); m.renderOrder = 11; m.visible = false; m.frustumCulled = false; head.attach(m); m.userData = { y: m.position.y, k }; return m; };
    const front = this.meshes.map((m) => m.getWorldPosition(new THREE.Vector3()).z);
    this.drops = [-1, 1].flatMap((s, i) => [0, 0.5].map((k) => add(mid + s * half * 1.05, ey - half * 0.55, front[i] + half * 0.25, k)));
    this.bead = add(mid + half * 1.75, ey + half * 1.1, front[1] + half * 1.2, 0); this.bead.scale.setScalar(1.25);
    this.run = half * 1.5;
  }
  set(level, ms = 0) { this.to = level; this.until = ms ? performance.now() + ms : Infinity; }
  // what goes with her face (faces.js): cheeks, tears, sweat, each 0..1
  mood(face, tears, sweat) { this.face = face; this.tears = tears; this.sweat = sweat; }
  get goal() { return Math.max(this.to, this.face); }
  get busy() { return Math.abs(this.level - this.goal) > 0.01 || this.tears > 0.02; }
  update(dt, now) {
    if (now > this.until) { this.to = 0; this.until = Infinity; }
    if (!this.mat) return;
    if (this.level !== this.goal) {
      this.level += (this.goal - this.level) * Math.min(1, dt * 3.5);
      if (Math.abs(this.level - this.goal) < 0.01) this.level = this.goal;
      this.mat.opacity = this.level * 0.85;
      for (const m of this.meshes) m.visible = this.level > 0.01;
    }
    this.t = this.tears > 0.02 ? this.t + dt : 0;
    for (const m of this.drops) {
      const f = (this.t / 1.5 + m.userData.k) % 1, on = this.t / 1.5 + m.userData.k >= 0.5;                       // down her cheek, faster and faster
      m.visible = this.tears > 0.02 && on; m.position.y = m.userData.y - this.run * f * f;
      m.material.opacity = this.tears * Math.min(1, f * 6, (1 - f) * 5); m.scale.setScalar(0.75 + 0.35 * f);
    }
    this.bead.visible = this.sweat > 0.02; this.bead.material.opacity = Math.min(1, this.sweat * 1.2); this.bead.position.y = this.bead.userData.y - this.run * 0.15 * this.sweat;
  }
}
