// Code-generated poses, baked into ordinary AnimationClips so they play through the same mixer as the
// Mixamo clips. They are fallbacks for clips that are missing (a fresh checkout has no FBX files) and
// the only source for moves we have no clip for yet (climb, jump crouch/air).
//
// Each pose function writes Euler rotations (radians, XYZ) per normalized bone; T-pose = all zero.
// Axes (normalized humanoid, VRM 1.0 facing +Z toward the camera):
//   upperArm z: left -1.2 / right +1.2 = arms down, left +1.4 / right -1.4 = arms up; x + = swing back
//   lowerArm y: left - / right + = elbow bends forward
//   upperLeg x: - = leg forward, + = back;  lowerLeg x + = knee bends;  spine/chest/head x + = lean/nod forward
// VRM 0.x models face -Z in their own space: bake() mirrors x/z like the Mixamo retarget does.
import * as THREE from 'three';
import { nodeName } from './clips.js';

export const BONES = ['hips', 'spine', 'chest', 'upperChest', 'neck', 'head',
  'leftShoulder', 'rightShoulder', 'leftUpperArm', 'rightUpperArm', 'leftLowerArm', 'rightLowerArm',
  'leftHand', 'rightHand', 'leftUpperLeg', 'rightUpperLeg', 'leftLowerLeg', 'rightLowerLeg', 'leftFoot', 'rightFoot'];

const TAU = Math.PI * 2;

function newPose() {
  const p = { hipsPos: [0, 0, 0] };
  for (const b of BONES) p[b] = [0, 0, 0];
  return p;
}
function add(p, bone, x, y, z) { const v = p[bone]; v[0] += x; v[1] += y; v[2] += z; }

function base(p, t, armDown = 1.22, period = 4.5) {
  const br = Math.sin(t * TAU / period);              // breathing
  add(p, 'spine', 0.015 * br, 0, 0);
  add(p, 'chest', -0.02 * br, 0, 0);
  add(p, 'leftUpperArm', 0.04, 0, -armDown + 0.02 * br);
  add(p, 'rightUpperArm', 0.04, 0, armDown - 0.02 * br);
  add(p, 'leftLowerArm', 0, -0.28, 0);
  add(p, 'rightLowerArm', 0, 0.28, 0);
  add(p, 'leftHand', 0, 0, -0.12);
  add(p, 'rightHand', 0, 0, 0.12);
}

function crouch(p, k) {
  add(p, 'leftUpperLeg', -0.55 * k, 0, 0.03);
  add(p, 'rightUpperLeg', -0.55 * k, 0, -0.03);
  add(p, 'leftLowerLeg', 1.05 * k, 0, 0);
  add(p, 'rightLowerLeg', 1.05 * k, 0, 0);
  add(p, 'leftFoot', -0.5 * k, 0, 0);
  add(p, 'rightFoot', -0.5 * k, 0, 0);
  p.hipsPos[1] -= 0.11 * k;
  add(p, 'spine', 0.3 * k, 0, 0);
  add(p, 'leftUpperArm', -0.3 * k, 0, -1.2 + 0.35 * k);
  add(p, 'rightUpperArm', -0.3 * k, 0, 1.2 - 0.35 * k);
  add(p, 'head', -0.15 * k, 0, 0);
}

// name -> { dur, loop, fn(pose, t) }
export const POSES = {
  idle: { dur: 9, loop: true, fn(p, t) {
    base(p, t);
    const ws = Math.sin(t * TAU / 9);
    p.hipsPos[0] += 0.012 * ws;
    add(p, 'hips', 0, 0, -0.025 * ws);
    add(p, 'spine', 0, 0, 0.02 * ws);
    add(p, 'leftUpperLeg', 0, 0, 0.025 * ws + 0.03);
    add(p, 'rightUpperLeg', 0, 0, 0.025 * ws - 0.03);
    add(p, 'leftLowerLeg', 0.02 + Math.max(0, -ws) * 0.06, 0, 0);
    add(p, 'rightLowerLeg', 0.02 + Math.max(0, ws) * 0.06, 0, 0);
    add(p, 'head', 0.03 * Math.sin(t * TAU / 4.5), 0.12 * Math.sin(t * TAU / 9), 0);
  } },

  walk: { dur: 1.1, loop: true, fn(p, t) {
    base(p, t, 1.25, 1.1);
    const ph = t / 1.1 * TAU, s = Math.sin(ph), c = Math.cos(ph);
    add(p, 'leftUpperLeg', -0.42 * s, 0, 0.02);
    add(p, 'rightUpperLeg', 0.42 * s, 0, -0.02);
    add(p, 'leftLowerLeg', 0.12 + 0.75 * Math.max(0, c) ** 1.5, 0, 0);
    add(p, 'rightLowerLeg', 0.12 + 0.75 * Math.max(0, -c) ** 1.5, 0, 0);
    add(p, 'leftFoot', 0.25 * s - 0.1, 0, 0);
    add(p, 'rightFoot', -0.25 * s - 0.1, 0, 0);
    add(p, 'leftUpperArm', 0.38 * s, 0, 0);
    add(p, 'rightUpperArm', -0.38 * s, 0, 0);
    add(p, 'hips', 0, 0.09 * s, 0.03 * c);
    p.hipsPos[1] += -0.022 * Math.abs(s);
    add(p, 'spine', 0.05, -0.06 * s, -0.02 * c);
    add(p, 'head', -0.02, 0.05 * s, 0);
  } },

  fall: { dur: 1.2, loop: true, fn(p, t) {
    const w = TAU / 1.2, fl = Math.sin(t * w * 2), fl2 = Math.sin(t * w * 2 + 1.3), fl3 = Math.sin(t * w + 0.4);
    add(p, 'leftUpperArm', -0.15, 0.1 * fl3, 0.95 + 0.28 * fl);
    add(p, 'rightUpperArm', -0.15, -0.1 * fl3, -0.95 - 0.28 * fl2);
    add(p, 'leftLowerArm', 0, -0.35, 0.45 + 0.25 * fl2);
    add(p, 'rightLowerArm', 0, 0.35, -0.45 - 0.25 * fl);
    add(p, 'leftUpperLeg', -0.45 + 0.3 * fl2, 0, 0.22);
    add(p, 'rightUpperLeg', -0.05 - 0.3 * fl2, 0, -0.18);
    add(p, 'leftLowerLeg', 0.75 + 0.3 * fl, 0, 0);
    add(p, 'rightLowerLeg', 0.45 - 0.3 * fl, 0, 0);
    add(p, 'head', 0.25, 0, -0.08 * fl3);
  } },

  held: { dur: 2.6, loop: true, fn(p, t) {
    const k = Math.sin(t * TAU / 2.6), k2 = Math.sin(t * TAU / 2.6 + 2.1);
    add(p, 'leftUpperArm', 0.1, 0, -0.75 + 0.05 * k);
    add(p, 'rightUpperArm', 0.1, 0, 0.75 - 0.05 * k2);
    add(p, 'leftLowerArm', 0, -0.4, 1.25);
    add(p, 'rightLowerArm', 0, 0.4, -1.25);
    add(p, 'spine', 0.08, 0, 0);
    add(p, 'leftUpperLeg', -0.25 + 0.12 * k, 0, 0.12);
    add(p, 'rightUpperLeg', -0.15 + 0.12 * k2, 0, -0.12);
    add(p, 'leftLowerLeg', 0.55 - 0.15 * k, 0, 0);
    add(p, 'rightLowerLeg', 0.45 - 0.15 * k2, 0, 0);
    add(p, 'head', 0.12, 0, 0.05 * k);
  } },

  // Wall climb, seen side-on (she is turned to face the wall): hands reach up in turn, knees lift opposite.
  climb: { dur: 1.3, loop: true, fn(p, t) {
    const ph = t / 1.3 * TAU, s = Math.sin(ph);
    const up = (v) => Math.max(0, v);
    add(p, 'leftUpperArm', -0.35, 0, 0.95 + 0.5 * s);
    add(p, 'rightUpperArm', -0.35, 0, -0.95 + 0.5 * s);
    add(p, 'leftLowerArm', 0, -0.2 - 1.0 * up(-s), 0);
    add(p, 'rightLowerArm', 0, 0.2 + 1.0 * up(s), 0);
    add(p, 'leftUpperLeg', -0.25 - 0.75 * up(s), 0, 0.05);
    add(p, 'rightUpperLeg', -0.25 - 0.75 * up(-s), 0, -0.05);
    add(p, 'leftLowerLeg', 0.35 + 1.0 * up(s), 0, 0);
    add(p, 'rightLowerLeg', 0.35 + 1.0 * up(-s), 0, 0);
    add(p, 'leftFoot', 0.3, 0, 0);
    add(p, 'rightFoot', 0.3, 0, 0);
    add(p, 'spine', 0.12, 0.05 * s, 0);
    add(p, 'head', -0.25, 0, 0);                     // looks up the wall
    p.hipsPos[1] += 0.015 * Math.abs(s);
  } },

  // Take-off crouch before a jump (fades in over ~0.15 s), and the air pose on the way up.
  crouch: { dur: 0.4, loop: false, fn(p) { base(p, 0); crouch(p, 1); } },
  jump: { dur: 1.0, loop: true, fn(p, t) {
    const k = Math.sin(t * TAU);
    add(p, 'leftUpperArm', -0.5, 0, 0.75 + 0.05 * k);
    add(p, 'rightUpperArm', -0.5, 0, -0.75 - 0.05 * k);
    add(p, 'leftLowerArm', 0, -0.5, 0);
    add(p, 'rightLowerArm', 0, 0.5, 0);
    add(p, 'leftUpperLeg', -0.9, 0, 0.05);
    add(p, 'rightUpperLeg', -0.35, 0, -0.05);
    add(p, 'leftLowerLeg', 1.4, 0, 0);
    add(p, 'rightLowerLeg', 0.8, 0, 0);
    add(p, 'leftFoot', 0.4, 0, 0);
    add(p, 'rightFoot', 0.4, 0, 0);
    add(p, 'spine', -0.08, 0, 0);
    add(p, 'head', -0.12, 0, 0);
  } },

  // Fallbacks for one-shots and poses that normally come from clips.
  land: { dur: 0.5, loop: false, fn(p, t) {
    const k = t < 0.07 ? t / 0.07 : Math.max(0, 1 - (t - 0.07) / 0.43);
    base(p, t); crouch(p, k * k * (3 - 2 * k));
  } },
  poke: { dur: 0.7, loop: false, fn(p, t) {
    const k0 = t < 0.06 ? t / 0.06 : Math.max(0, 1 - (t - 0.06) / 0.64), k = k0 * k0 * (3 - 2 * k0);
    base(p, t);
    add(p, 'spine', -0.18 * k, 0, 0.05 * k);
    add(p, 'head', -0.18 * k, 0, 0.12 * k);
    add(p, 'leftUpperArm', -0.4 * k, 0, 0.5 * k);
    add(p, 'rightUpperArm', -0.4 * k, 0, -0.5 * k);
    add(p, 'leftLowerArm', 0, -0.6 * k, 0);
    add(p, 'rightLowerArm', 0, 0.6 * k, 0);
  } },
  hang: { dur: 4, loop: true, fn(p, t) {
    const s = Math.sin(t * TAU / 4);
    add(p, 'leftUpperArm', 0, 0, 1.45);
    add(p, 'rightUpperArm', 0, 0, -1.45);
    add(p, 'hips', 0, 0, 0.04 * s);
    add(p, 'leftUpperLeg', -0.1 - 0.05 * s, 0, 0.02);
    add(p, 'rightUpperLeg', -0.05 + 0.05 * s, 0, -0.02);
    add(p, 'leftLowerLeg', 0.2, 0, 0);
    add(p, 'rightLowerLeg', 0.15, 0, 0);
    add(p, 'head', -0.1, 0, 0);
  } },
  sit: { dur: 4.5, loop: true, fn(p, t) {
    base(p, t, 1.05);
    add(p, 'leftUpperLeg', -1.5, 0, 0.06);
    add(p, 'rightUpperLeg', -1.5, 0, -0.06);
    add(p, 'leftLowerLeg', 1.45, 0, 0);
    add(p, 'rightLowerLeg', 1.45, 0, 0);
    add(p, 'leftUpperArm', -0.35, 0, 0);
    add(p, 'rightUpperArm', -0.35, 0, 0);
    p.hipsPos[1] -= 0.4;
  } },
};
POSES.float = POSES.held;
POSES.sit_floor = POSES.sit;

const _e = new THREE.Euler(), _q = new THREE.Quaternion();

// Sample a pose function at 30 fps into a clip for this model.
export function bake(name, vrm) {
  const def = POSES[name];
  if (!def) return null;
  const vrm0 = vrm.meta?.metaVersion === '0';
  const hp = vrm.humanoid.normalizedRestPose.hips?.position || [0, 1, 0];
  const scale = hp[1] / 0.95;                         // offsets above were tuned on a ~0.95 m hip height
  const n = Math.max(2, Math.round(def.dur * 30) + 1);
  const times = new Float32Array(n);
  const rot = {}, pos = new Float32Array(n * 3);
  for (const b of BONES) rot[b] = new Float32Array(n * 4);
  for (let i = 0; i < n; i++) {
    const t = def.dur * i / (n - 1);
    times[i] = t;
    const p = newPose();
    def.fn(p, def.loop ? t % def.dur : t);
    for (const b of BONES) {
      const v = p[b];
      _q.setFromEuler(_e.set(v[0], v[1], v[2]));
      if (vrm0) { _q.x = -_q.x; _q.z = -_q.z; }
      _q.toArray(rot[b], i * 4);
    }
    const s = vrm0 ? -1 : 1;
    pos[i * 3] = hp[0] + s * p.hipsPos[0] * scale; pos[i * 3 + 1] = hp[1] + p.hipsPos[1] * scale; pos[i * 3 + 2] = hp[2] + s * p.hipsPos[2] * scale;
  }
  const tracks = [new THREE.VectorKeyframeTrack(`${nodeName('hips')}.position`, times, pos)];
  for (const b of BONES) if (vrm.humanoid.getNormalizedBoneNode(b)) tracks.push(new THREE.QuaternionKeyframeTrack(`${nodeName(b)}.quaternion`, times, rot[b]));
  return new THREE.AnimationClip(`proc:${name}`, def.dur, tracks);
}
