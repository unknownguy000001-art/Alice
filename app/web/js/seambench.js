// Do her clothes tear when she lifts or crosses an arm? (test:seams; tools/cursortest.py --seams) Not in real time: an arm is put in a pose, her
// clothes hang until they are still, and every seam is measured against its length as she was made. Pictures of each pose.
import * as THREE from 'three';
import { twoBone, ARM } from './ik.js';
import { garments, torn } from './handbench.js';

// where the hand goes from its shoulder, in arm lengths: to its own side, up, to the front
export const POSES = { down: [0.18, -0.9, 0.12], out: [0.85, -0.1, 0.35], up: [-0.1, 0.85, 0.25], front: [0.1, 0, 0.9], across: [-0.75, 0, 0.5], low: [-0.45, -0.6, 0.45] };
const W = 260, HH = 300;

export function worst(G) { let r = { p99: 1, worst: 1, at: '' }; for (const [n, l] of G) { const t = torn(l); if (t.p99 > r.p99) r = { p99: +t.p99.toFixed(2), worst: +t.worst.toFixed(1), at: n }; } return r; }

export async function run(av, tries = ['now']) {
  const h = av.vrm.humanoid, sp = av.springs, G = garments(av), out = {}, r = new THREE.WebGLRenderer({ alpha: true, antialias: true, preserveDrawingBuffer: true }), scene = new THREE.Scene(), was = av.root.parent;
  r.setSize(W, HH, false); r.outputColorSpace = THREE.SRGBColorSpace; scene.add(new THREE.AmbientLight(0xffffff, 1.2)); const sun = new THREE.DirectionalLight(0xffffff, 2.2); sun.position.set(1, 2, 3); scene.add(sun);
  const names = Object.keys(POSES), sheet = Object.assign(document.createElement('canvas'), { width: W * names.length, height: HH * tries.length }), g = sheet.getContext('2d'); g.fillStyle = '#e9c9c9'; g.fillRect(0, 0, sheet.width, sheet.height); g.font = '13px sans-serif';
  const keep = { pos: av.root.position.clone(), rot: av.root.rotation.clone(), w: { ...sp.weights }, cols: sp.cols, up: sp.upright }, S = new THREE.Vector3(), v = new THREE.Vector3(), hint = new THREE.Vector3();
  scene.add(av.root); av.root.position.set(0, 0, 0); av.root.rotation.set(0, 0, 0); sp.upright = true; sp.setLevel(0);
  tries.forEach((t, row) => {
    sp.set({ ...keep.w, ...(t === 'own' ? { clothes: 0 } : {}), breeze: 0 });
    const no = { nobody: (c) => c.col.body, noarm: (c) => c.col.arm, nomodel: (c) => !c.col.body && !c.col.arm && c.col.type < 3, nothing: () => true }[t]; sp.cols = no ? keep.cols.map((l) => l.filter((c) => !no(c))) : keep.cols;
    out[t] = {};
    names.forEach((n, i) => {
      h.resetNormalizedPose(); for (const s of ['left', 'right']) h.getNormalizedBoneNode(s + 'UpperArm').rotation.z = (s === 'left' ? -1 : 1) * 1.25 * (av.vrm.meta?.metaVersion === '0' ? -1 : 1) * (av.vrm.meta?.metaVersion === '0' ? 1 : 1);
      av.root.updateMatrixWorld(true); const U = h.getNormalizedBoneNode('rightUpperArm'), E = h.getNormalizedBoneNode('rightLowerArm'), K = h.getNormalizedBoneNode('rightHand'), L = E.position.length() + K.position.length(); U.getWorldPosition(S);
      const [x, y, z] = POSES[n]; twoBone(h, ARM.right, v.set(S.x - x * L, S.y + y * L, S.z + z * L), hint.set(-0.5, -1, -0.35), 1);
      av.vrm.update(0); av.root.updateMatrixWorld(true); sp.settle(1.2); av.root.updateMatrixWorld(true); out[t][n] = worst(G);
      const H = av.height * 0.62, w = H * W / HH, cam = new THREE.OrthographicCamera(-w / 2, w / 2, H / 2, -H / 2, 0.1, 20); cam.position.set(0, av.height * 0.76, 5); r.render(scene, cam);
      g.drawImage(r.domElement, i * W, row * HH, W, HH); g.fillStyle = '#222'; g.fillText(`${t} ${n}: ${out[t][n].p99}x ${out[t][n].at.slice(-18)}`, i * W + 5, row * HH + 14);
    });
  });
  sp.cols = keep.cols; sp.set(keep.w); sp.upright = keep.up; h.resetNormalizedPose(); av.root.position.copy(keep.pos); av.root.rotation.copy(keep.rot); was?.add(av.root); av.vrm.update(0); av.root.updateMatrixWorld(true); sp.reset(); r.dispose(); r.forceContextLoss();
  return { res: out, img: sheet.toDataURL('image/png') };
}
