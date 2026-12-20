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

export class Blush {
  // vrm in its rest pose, facing +Z, world matrices up to date (avatar.js, right after loading)
  constructor(vrm, headTop) {
    this.level = 0; this.to = 0; this.until = Infinity;
    const h = vrm.humanoid, head = h.getRawBoneNode('head'); this.mat = null;
    if (!head) return;
    const p = (b) => h.getRawBoneNode(b)?.getWorldPosition(new THREE.Vector3());
    const hd = p('head'), le = p('leftEye'), re = p('rightEye');
    // (some rigs keep the eye bones near the middle of the head: at least as far apart as eyes are on such a head)
    const half = Math.max(le && re ? Math.abs(le.x - re.x) / 2 : 0, headTop * 0.15), mid = le && re ? (le.x + re.x) / 2 : hd.x;
    const ey = le && re ? (le.y + re.y) / 2 : hd.y + headTop * 0.28, ez = le && re ? le.z : hd.z + headTop * 0.25;
    this.mat = new THREE.MeshBasicMaterial({ map: tex(), color: 0xff6f8b, transparent: true, opacity: 0, depthWrite: false, side: THREE.DoubleSide,
      polygonOffset: true, polygonOffsetFactor: -4, polygonOffsetUnits: -4, toneMapped: false });
    const geo = new THREE.PlaneGeometry(half * 1.5, half * 0.85);
    const faces = []; vrm.scene.traverse((o) => { if (o.isMesh && o.morphTargetInfluences?.length) faces.push(o); });
    const ray = new THREE.Raycaster();
    for (const s of [-1, 1]) {
      const x = mid + s * half * 1.35, y = ey - half * 0.95;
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
  }
  set(level, ms = 0) { this.to = level; this.until = ms ? performance.now() + ms : Infinity; }
  get busy() { return Math.abs(this.level - this.to) > 0.01; }
  update(dt, now) {
    if (now > this.until) { this.to = 0; this.until = Infinity; }
    if (!this.mat || (this.level === 0 && this.to === 0)) return;
    this.level += (this.to - this.level) * Math.min(1, dt * 2.5);
    if (Math.abs(this.level - this.to) < 0.01) this.level = this.to;
    this.mat.opacity = this.level * 0.75;
    for (const m of this.meshes) m.visible = this.level > 0.01;
  }
}
