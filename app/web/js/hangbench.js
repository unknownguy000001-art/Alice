// How her hair hangs, on the model she wears (test:springs hang; tools/springtest.py --hang). springbench.js's movement with the springs as
// they are; whenever she is still again (standing, after walk and stop, after the turn, after jump and landing) every long strand is
// measured: the angle between straight down and the line from its root to its tip, and of its lower half. A picture: front, side, back,
// the strands drawn on it (green: hangs, red: stands off), the ones with no weight dashed.
import * as THREE from 'three';
import { pose } from './springbench.js';

export const LONG = 0.14;                                    // a strand from this length on (metres on a 1.5 m model) is a long one
const T = { turn: 1.5, walk: 2, stop: 4, turn2: 6.4, back: 7, jump: 9.2, end: 12 };              // springbench.js's, with time to come to rest
const STILL = { stand: 1.4, 'walk, stop': T.turn2 - 0.05, turn: T.jump - 0.3, 'jump, land': T.end };
const deg = (r) => Math.round(r * 180 / Math.PI);
const _a = new THREE.Vector3(), _b = new THREE.Vector3();
const tilt = (a, b) => { _b.subVectors(b, a); return Math.acos(Math.max(-1, Math.min(1, -_b.y / (_b.length() || 1)))); };

// [{ name, kind, tuned, len (of 1.5 m), ids (root to tip), on (the humanoid bone it hangs on) }]
export function strands(av) {
  const L = av.springs.list, human = new Map(), out = [];
  for (const b of Object.keys(av.vrm.humanoid.humanBones)) { const n = av.vrm.humanoid.getRawBoneNode(b); if (n) human.set(n, b); }
  const hasKid = new Set(L.map((o) => o.parent));
  L.forEach((o, i) => {
    if (hasKid.has(i)) return;
    const ids = []; for (let k = i; k >= 0; k = L[k].parent) ids.unshift(k);
    let on = null; for (let x = L[ids[0]].j.bone.parent; x && !on; x = x.parent) on = human.get(x);
    const len = ids.reduce((s, k) => s + L[k].len, 0) / av.height * 1.5, top = L[ids[0]];
    out.push({ name: top.j.bone.userData.name ?? top.j.bone.name, tip: o.j.bone.userData.name ?? o.j.bone.name, kind: o.kind, tuned: ids.some((k) => L[k].tuned), len, ids, on });
  });
  return out;
}
export const isHair = (s) => s.on === 'head' || s.on === 'neck' || s.kind === 'hair';

// the points of a strand now, world: the root, then every tail
export function points(av, s) {
  const L = av.springs.list, p = [L[s.ids[0]].j.bone.getWorldPosition(new THREE.Vector3())];
  for (const k of s.ids) p.push(L[k].j.bone.localToWorld(L[k].j._initialLocalChildPosition.clone()));
  return p;
}
function measure(av, s) { const p = points(av, s); return [tilt(p[0], p.at(-1)), tilt(p[Math.floor((p.length - 1) / 2)], p.at(-1))]; }

export function picture(av, list, name) {
  const W = 420, HH = 620, r = new THREE.WebGLRenderer({ alpha: true, antialias: true, preserveDrawingBuffer: true });
  r.setSize(W, HH, false); r.outputColorSpace = THREE.SRGBColorSpace;
  const scene = new THREE.Scene(), was = av.root.parent, h = av.height * 1.12, w = h * W / HH, cam = new THREE.OrthographicCamera(-w / 2, w / 2, h * 0.955, -h * 0.045, 0.1, 20);
  scene.add(new THREE.AmbientLight(0xffffff, 1.2)); const sun = new THREE.DirectionalLight(0xffffff, 2.2); scene.add(sun);
  scene.add(av.root);
  const c = document.createElement('canvas'); c.width = W * 3; c.height = HH + 26; const g = c.getContext('2d');
  g.fillStyle = '#30353c'; g.fillRect(0, 0, c.width, c.height); g.fillStyle = '#fff'; g.font = '15px sans-serif'; g.fillText(name, 8, 18);
  const at = av.root.position, v = new THREE.Vector3();
  [0, Math.PI / 2, Math.PI].forEach((yaw, i) => {
    cam.position.set(at.x + 5 * Math.sin(yaw), at.y, at.z + 5 * Math.cos(yaw)); cam.rotation.set(0, yaw, 0); cam.updateMatrixWorld(true);
    sun.position.set(at.x + 3 * Math.sin(yaw) + 1, at.y + 2, at.z + 3 * Math.cos(yaw)); sun.target.position.copy(at); sun.target.updateMatrixWorld();
    r.render(scene, cam); g.drawImage(r.domElement, i * W, 26);
    for (const s of list) {
      const a = s.now ?? 0; g.strokeStyle = g.fillStyle = `hsl(${Math.max(0, 120 - a * 2.4)} 95% 55%)`; g.lineWidth = 2; g.setLineDash(s.tuned ? [] : [4, 3]); g.beginPath();
      const p = points(av, s).map((q) => { v.copy(q).project(cam); return [(v.x + 1) / 2 * W + i * W, (1 - v.y) / 2 * HH + 26]; });
      p.forEach(([x, y], k) => (k ? g.lineTo(x, y) : g.moveTo(x, y))); g.stroke(); g.setLineDash([]);
      if (s.no) { g.font = 'bold 12px sans-serif'; g.fillText(s.no, p.at(-1)[0] + 3, p.at(-1)[1] + 4); }
    }
  });
  was?.add(av.root); r.dispose(); r.forceContextLoss();
  return c.toDataURL('image/png');
}

export function hang(av) {
  const sp = av.springs, was = { ...sp.weights }, keep = av.root.position.clone(), rot = av.root.rotation.clone(), at = new THREE.Vector3(), prev = new THREE.Vector3(), move = new THREE.Vector3();
  const all = strands(av), hair = all.filter((s) => isHair(s) && s.len >= LONG), dt = 1 / 72;
  av.vrm.humanoid.resetNormalizedPose();                          // (not on top of whatever idle she was in)
  sp.setLevel(0); sp.set({ hair: 1, clothes: 1, breeze: 0 });
  pose(av, 0, at, T); av.vrm.update(0); av.root.updateMatrixWorld(true); sp.reset(); av.root.updateMatrixWorld(true); prev.copy(av.root.position);
  hair.forEach((s) => { s.made = measure(av, s); s.still = {}; s.top = 0; });
  const todo = Object.entries(STILL); let img = null;
  for (let t = dt; t <= T.end + dt / 2; t += dt) {
    pose(av, t, at, T); move.subVectors(av.root.position, prev); prev.copy(av.root.position);
    av.vrm.update(0); sp.update(dt, move, 0.75, false, false); av.root.updateMatrixWorld(true);
    if (t > T.walk) for (const s of hair) s.top = Math.max(s.top, measure(av, s)[0]);
    if (todo.length && t >= todo[0][1] - dt / 2) { const [k] = todo.shift(); for (const s of hair) s.still[k] = measure(av, s); }
  }
  for (const s of hair) s.now = deg(Math.max(...Object.values(s.still).map((x) => x[0])));
  hair.sort((a, b) => b.now - a.now).forEach((s, i) => { s.no = String(i + 1); });
  img = picture(av, hair, `${av.info?.name || ''}: long strands, still (green 0 degrees from straight down, red 50 and more; dashed: no weight)`);
  const rows = hair.map((s) => ({ no: s.no, name: s.name, tip: s.tip, kind: s.kind, tuned: s.tuned, on: s.on, cm: +(s.len * 100).toFixed(1), n: s.ids.length, made: s.made.map(deg), top: deg(s.top),
    still: Object.fromEntries(Object.entries(s.still).map(([k, x]) => [k, x.map(deg)])) }));
  const none = sp.list.filter((o) => !o.tuned).map((o) => { const s = all.find((q) => q.ids.some((k) => sp.list[k] === o)); return [o.j.bone.userData.name ?? o.j.bone.name, s?.on]; });
  // short ones (bangs, buns, styled): how far each is from the shape it was made in, in degrees between then and now
  av.root.position.copy(keep); av.root.rotation.copy(rot); sp.set(was);
  return { rows, none, img, joints: sp.list.length };
}

// Does her skirt cover her hips in the pose she is in? (test:springs cover; springtest.py --float) Four views round her, and the same in plain
// colours, where the pixels of her seat and hips (whatever her hips or thighs move there, up to 5 cm below her hip joints and 4 cm above) are
// counted that nothing hides (cm² on a 1.5 m model; shorts count too).
export function cover(av) {
  const W = 480, HH = 480, r = new THREE.WebGLRenderer({ alpha: true, antialias: false, preserveDrawingBuffer: true }), scene = new THREE.Scene(), was = av.root.parent, H = av.height, h = H * 1.05, w = h * W / HH, cam = new THREE.OrthographicCamera(-w / 2, w / 2, h / 2, -h / 2, 0.1, 20);
  r.setSize(W, HH, false); r.outputColorSpace = THREE.SRGBColorSpace; const amb = new THREE.AmbientLight(0xffffff, 1.2), sun = new THREE.DirectionalLight(0xffffff, 2.2); scene.add(amb, sun, av.root);
  const c = document.createElement('canvas'); c.width = W * 4; c.height = HH; const g = c.getContext('2d', { willReadFrequently: true }), at = av.vrm.humanoid.getRawBoneNode('hips').getWorldPosition(new THREE.Vector3());
  const shoot = (then) => [0, Math.PI / 2, Math.PI, -Math.PI / 2].forEach((yaw, i) => { cam.position.set(at.x + 5 * Math.sin(yaw), at.y, at.z + 5 * Math.cos(yaw)); cam.rotation.set(0, yaw, 0); cam.updateMatrixWorld(true); sun.position.set(at.x + 3 * Math.sin(yaw) + 1, at.y + 2, at.z + 3 * Math.cos(yaw)); sun.target.position.copy(at); sun.target.updateMatrixWorld(); r.render(scene, cam); g.clearRect(i * W, 0, W, HH); g.drawImage(r.domElement, i * W, 0); then?.(i); });
  g.fillStyle = '#30353c'; const img = (() => { shoot(); g.globalCompositeOperation = 'destination-over'; g.fillRect(0, 0, c.width, HH); g.globalCompositeOperation = 'source-over'; return c.toDataURL('image/png'); })();
  // plain: red where her seat and hips are, everything else grey
  const raw = (b) => av.vrm.humanoid.getRawBoneNode(b), hers = new Set(['hips', 'leftUpperLeg', 'rightUpperLeg'].map(raw)), human = new Set(Object.keys(av.vrm.humanoid.humanBones).map(raw)), springs = new Set(av.springs.list.map((o) => o.j.bone)), back = [];
  av.root.traverse((o) => {
    if (!o.isMesh) return; const mats = [o.material].flat(); back.push([o, o.material, o.geometry]);
    const geo = o.geometry.clone(), n = geo.attributes.position.count, col = new Float32Array(n * 3).fill(0.3), v = new THREE.Vector3(), m = new THREE.Matrix4();
    if (o.isSkinnedMesh) {
      const { skinIndex: si, skinWeight: sw } = geo.attributes, B = o.skeleton.bones, of = B.map((b) => { for (let x = b; x; x = x.parent) { if (springs.has(x)) return null; if (human.has(x)) return hers.has(x) ? x : null; } return null; });
      const J = o.skeleton.boneInverses, L = B.indexOf(raw('leftUpperLeg')), y0 = L >= 0 ? m.copy(J[L]).invert().elements[13] : null, up = L >= 0 ? Math.sign(m.elements[13] - (B.includes(raw('leftLowerLeg')) ? new THREE.Matrix4().copy(J[B.indexOf(raw('leftLowerLeg'))]).invert().elements[13] : -1e9)) : 1;
      if (y0 !== null) for (let i = 0; i < n; i++) { let b = 0; for (let k = 1; k < 4; k++) if (sw.getComponent(i, k) > sw.getComponent(i, b)) b = k; if (!of[si.getComponent(i, b)]) continue; v.fromBufferAttribute(geo.attributes.position, i); const d = (v.y - y0) * up / H * 150; if (d > -5 && d < 4) { col[i * 3] = 1; col[i * 3 + 1] = col[i * 3 + 2] = 0; } }
    }
    geo.setAttribute('color', new THREE.BufferAttribute(col, 3)); o.geometry = geo;
    const plain = mats.map((x) => new THREE.MeshBasicMaterial({ vertexColors: true, side: THREE.DoubleSide, visible: x.visible && !x.isOutline, map: null, toneMapped: false })); o.material = Array.isArray(o.material) ? plain : plain[0];
  });
  const cm2 = (h / HH / H * 150) ** 2, bare = []; r.outputColorSpace = THREE.LinearSRGBColorSpace;
  shoot((i) => { const d = g.getImageData(i * W, 0, W, HH).data; let n = 0; for (let k = 0; k < d.length; k += 4) if (d[k + 3] > 128 && d[k] > 140 && d[k + 1] < 90) n++; bare.push(Math.round(n * cm2)); });
  for (const [o, m, geo] of back) { o.geometry.dispose(); [o.material].flat().forEach((x) => x.dispose()); o.material = m; o.geometry = geo; }
  was?.add(av.root); r.dispose(); r.forceContextLoss();
  // what her springs cost here: ms of a core per second at 72 fps
  const still = new THREE.Vector3(), t0 = performance.now(); for (let i = 0; i < 216; i++) av.springs.update(1 / 72, still, 1, false, false);
  return { img, bare, cost: +((performance.now() - t0) / 3).toFixed(1), skirt: av.springs.list.filter((o) => o.kind === 'skirt').length };
}
