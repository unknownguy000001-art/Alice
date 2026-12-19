#!/usr/bin/env node
// Convert Mate Engine's humanoid animation clips (Unity `.anim`, Mecanim muscle curves) into VRM Animation
// (`.vrma`) files that Alice loads. No Unity needed: the muscle -> bone rotation math is done here.
//
//   node tools/mate_engine/convert.mjs [--src ~/Projects/mate-engine] [--out assets/animations/mate-engine]
//                                      [--only REGEX] [--fps 30] [--check]
//
// The clips are © Shiny (Mate Engine), licensed for personal, non-commercial use with attribution
// (LICENSE.md of github.com/shinyflvre/Mate-Engine, assets section). The converted files are made on
// your machine and are git-ignored: never commit or share them. `./setup.sh` runs this when it finds a
// local Mate Engine clone.
//
// How a humanoid clip becomes bone rotations (Unity's muscle space):
// - Each humanoid bone has up to 3 muscles: twist about the bone (x) and two swings (y, z). A muscle value
//   m in [-1, 1] maps to an angle: m * max if m >= 0, else -m * min (degrees, Unity's default limits).
// - local rotation = preQ * SwingTwist(sign * angles) * inverse(postQ), where SwingTwist(x, y, z) is a
//   swing of |(y, z)| degrees about (0, y, z) after a twist of x degrees about X.
// - preQ / postQ / sign per bone: the axes of a normalized (T-pose, identity-rotation) skeleton, from
//   ShaderMotion by lox9973 (MIT; see AXES below). With them the muscle values of Unity's T-pose give
//   identity rotations (checked with --check).
// - The body (RootT, RootQ: centre of mass position in human-scale units, and orientation) gives the hips:
//   hips rotation = RootQ * inverse(spread), spread being the part of the spine/chest bend Unity counts in
//   the body orientation (ShaderMotion's HumanPoser); hips position ~ RootT * hips height.
// - Clip settings: start/stop, mirror, orientation offset (Y), level (height offset), loop pose (the end
//   is blended into the start so the loop has no pop).
// Unity space is left-handed; glTF/VRM right-handed: positions (x, y, z) -> (-x, y, z), rotations
// (x, y, z, w) -> (x, -y, -z, w).
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import { fileURLToPath } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(HERE, '../..');
const { Quaternion, Vector3 } = await import(path.join(ROOT, 'app/web/node_modules/three/build/three.module.js'));

// --- Unity humanoid tables ---
// Muscle names in Unity's order (HumanTrait.MuscleName).
const MUSCLES = [
  'Spine Front-Back', 'Spine Left-Right', 'Spine Twist Left-Right', 'Chest Front-Back', 'Chest Left-Right',
  'Chest Twist Left-Right', 'UpperChest Front-Back', 'UpperChest Left-Right', 'UpperChest Twist Left-Right',
  'Neck Nod Down-Up', 'Neck Tilt Left-Right', 'Neck Turn Left-Right', 'Head Nod Down-Up', 'Head Tilt Left-Right',
  'Head Turn Left-Right', 'Left Eye Down-Up', 'Left Eye In-Out', 'Right Eye Down-Up', 'Right Eye In-Out',
  'Jaw Close', 'Jaw Left-Right', 'Left Upper Leg Front-Back', 'Left Upper Leg In-Out', 'Left Upper Leg Twist In-Out',
  'Left Lower Leg Stretch', 'Left Lower Leg Twist In-Out', 'Left Foot Up-Down', 'Left Foot Twist In-Out',
  'Left Toes Up-Down', 'Right Upper Leg Front-Back', 'Right Upper Leg In-Out', 'Right Upper Leg Twist In-Out',
  'Right Lower Leg Stretch', 'Right Lower Leg Twist In-Out', 'Right Foot Up-Down', 'Right Foot Twist In-Out',
  'Right Toes Up-Down', 'Left Shoulder Down-Up', 'Left Shoulder Front-Back', 'Left Arm Down-Up',
  'Left Arm Front-Back', 'Left Arm Twist In-Out', 'Left Forearm Stretch', 'Left Forearm Twist In-Out',
  'Left Hand Down-Up', 'Left Hand In-Out', 'Right Shoulder Down-Up', 'Right Shoulder Front-Back',
  'Right Arm Down-Up', 'Right Arm Front-Back', 'Right Arm Twist In-Out', 'Right Forearm Stretch',
  'Right Forearm Twist In-Out', 'Right Hand Down-Up', 'Right Hand In-Out',
];
for (const side of ['Left', 'Right']) {
  for (const f of ['Thumb', 'Index', 'Middle', 'Ring', 'Little']) {
    MUSCLES.push(`${side}Hand.${f}.1 Stretched`, `${side}Hand.${f}.Spread`, `${side}Hand.${f}.2 Stretched`, `${side}Hand.${f}.3 Stretched`);
  }
}
const MUSCLE_INDEX = new Map(MUSCLES.map((m, i) => [m, i]));

// Default limits in degrees (HumanTrait.GetMuscleDefaultMin / Max), by muscle index.
const LIMITS = [
  [-40, 40], [-40, 40], [-40, 40], [-40, 40], [-40, 40], [-40, 40], [-20, 20], [-20, 20], [-20, 20],
  [-40, 40], [-40, 40], [-40, 40], [-40, 40], [-40, 40], [-40, 40], [-10, 15], [-20, 20], [-10, 15], [-20, 20],
  [-10, 10], [-10, 10], [-90, 50], [-60, 60], [-60, 60], [-80, 80], [-90, 90], [-50, 50], [-30, 30], [-50, 50],
  [-90, 50], [-60, 60], [-60, 60], [-80, 80], [-90, 90], [-50, 50], [-30, 30], [-50, 50], [-15, 30], [-15, 15],
  [-60, 100], [-100, 100], [-90, 90], [-80, 80], [-90, 90], [-80, 80], [-40, 40], [-15, 30], [-15, 15],
  [-60, 100], [-100, 100], [-90, 90], [-80, 80], [-90, 90], [-80, 80], [-40, 40],
];
for (let s = 0; s < 2; s++) {   // per hand: thumb, index, middle, ring, little (1 Stretched, Spread, 2, 3)
  LIMITS.push([-20, 20], [-25, 25], [-40, 35], [-40, 35]);
  for (const spread of [[-20, 20], [-7.5, 7.5], [-7.5, 7.5], [-20, 20]]) LIMITS.push([-50, 50], spread, [-45, 45], [-45, 45]);
}

// Unity HumanBodyBones order -> VRM 1.0 humanoid bone names, parents, and muscles per bone [x twist, y, z]
// (HumanTrait.MuscleFromBone; -1 = no muscle).
const BONES = ['hips', 'leftUpperLeg', 'rightUpperLeg', 'leftLowerLeg', 'rightLowerLeg', 'leftFoot', 'rightFoot',
  'spine', 'chest', 'neck', 'head', 'leftShoulder', 'rightShoulder', 'leftUpperArm', 'rightUpperArm',
  'leftLowerArm', 'rightLowerArm', 'leftHand', 'rightHand', 'leftToes', 'rightToes', 'leftEye', 'rightEye', 'jaw'];
for (const side of ['left', 'right']) {
  BONES.push(`${side}ThumbMetacarpal`, `${side}ThumbProximal`, `${side}ThumbDistal`);
  for (const f of ['Index', 'Middle', 'Ring', 'Little']) BONES.push(`${side}${f}Proximal`, `${side}${f}Intermediate`, `${side}${f}Distal`);
}
BONES.push('upperChest');
const PARENTS = [-1, 0, 0, 1, 2, 3, 4, 0, 7, 54, 9, 54, 54, 11, 12, 13, 14, 15, 16, 5, 6, 10, 10, 10,
  17, 24, 25, 17, 27, 28, 17, 30, 31, 17, 33, 34, 17, 36, 37, 18, 39, 40, 18, 42, 43, 18, 45, 46, 18, 48, 49, 18, 51, 52, 8];
const BONE_MUSCLES = [[-1, -1, -1], [23, 22, 21], [31, 30, 29], [25, -1, 24], [33, -1, 32], [-1, 27, 26], [-1, 35, 34],
  [2, 1, 0], [5, 4, 3], [11, 10, 9], [14, 13, 12], [-1, 38, 37], [-1, 47, 46], [41, 40, 39], [50, 49, 48],
  [43, -1, 42], [52, -1, 51], [-1, 45, 44], [-1, 54, 53], [-1, -1, 28], [-1, -1, 36], [-1, 16, 15], [-1, 18, 17], [-1, 20, 19]];
for (let base = 55; base <= 75; base += 20) {
  for (let f = 0; f < 5; f++) { const m = base + f * 4; BONE_MUSCLES.push([-1, m + 1, m], [-1, -1, m + 2], [-1, -1, m + 3]); }
}
BONE_MUSCLES.push([8, 7, 6]);

// Muscle axes of a normalized humanoid (Unity space): [preQ, postQ, sign] per bone, in the order above.
// From ShaderMotion (https://github.com/lox9973/ShaderMotion, JS port V-Sekai/shader-motion-navy-lead-ostrich,
// Skeleton.js). MIT License, Copyright 2021 lox9973, Copyright 2021-2022 K. S. Ernest (iFire) Lee:
//   Permission is hereby granted, free of charge, to any person obtaining a copy of this software and
//   associated documentation files (the "Software"), to deal in the Software without restriction, including
//   without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
//   copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to the
//   following conditions: The above copyright notice and this permission notice shall be included in all
//   copies or substantial portions of the Software. THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF
//   ANY KIND.
const AXES = [
  [[0, 0, 0, 1], [0, 0, 0, 1], [1, 1, 1]],
  [[-0.62644, 0.34855, -0.59144, 0.36918], [-0.50952, 0.48977, -0.48105, 0.51876], [1, 1, 1]],
  [[-0.59144, 0.36918, -0.62644, 0.34855], [-0.48105, 0.51876, -0.50952, 0.48977], [-1, -1, 1]],
  [[-0.04422, 0.69691, -0.04313, 0.7145], [-0.49312, 0.50616, -0.48097, 0.51894], [1, -1, -1]],
  [[-0.04313, 0.7145, -0.04422, 0.69691], [-0.48097, 0.51894, -0.49312, 0.50616], [-1, 1, -1]],
  [[-0.5, 0.5, -0.5, 0.5], [-0.5, 0.5, -0.5, 0.5], [1, 1, 1]],
  [[-0.5, 0.5, -0.5, 0.5], [-0.5, 0.5, -0.5, 0.5], [-1, -1, 1]],
  [[0.46815, 0.52994, -0.46815, -0.52994], [0.46815, 0.52994, -0.46815, -0.52994], [1, 1, 1]],
  [[0.52661, 0.47189, -0.52661, -0.47189], [0.52661, 0.47189, -0.52661, -0.47189], [1, 1, 1]],
  [[0.46642, 0.5316, -0.46748, -0.5304], [0.46642, 0.5316, -0.46748, -0.5304], [1, 1, 1]],
  [[-0.5, -0.5, 0.5, 0.5], [-0.5, -0.5, 0.5, 0.5], [1, 1, 1]],
  [[0.03047, 0.00261, 0.9959, -0.08517], [0.03047, 0.00261, 0.9959, -0.08517], [1, 1, -1]],
  [[-0.00261, -0.03047, -0.08518, 0.9959], [-0.00261, -0.03047, -0.08518, 0.9959], [-1, 1, 1]],
  [[0.24793, -0.0042, 0.90224, -0.35282], [0.00419, 0.0001, 0.99972, -0.02326], [1, 1, -1]],
  [[0.0042, -0.24793, -0.35282, 0.90224], [-0.0001, -0.00419, -0.02326, 0.99972], [-1, 1, 1]],
  [[0.47584, 0.52201, 0.52305, -0.47697], [0.02834, 0.70648, 0.70654, -0.02988], [1, 1, -1]],
  [[-0.52202, -0.47584, -0.47697, 0.52305], [-0.70648, -0.02834, -0.02988, 0.70654], [-1, 1, 1]],
  [[0.04117, 0.00004, 0.99915, -0.00109], [0.04117, 0.00004, 0.99915, -0.00109], [1, 1, -1]],
  [[-0.00004, -0.04117, -0.00109, 0.99915], [-0.00004, -0.04117, -0.00109, 0.99915], [-1, 1, 1]],
  [[0.70711, 0, 0.70711, 0], [0.70711, 0, 0.70711, 0], [1, 1, 1]],
  [[0.70711, 0, 0.70711, 0], [0.70711, 0, 0.70711, 0], [-1, -1, 1]],
  [[0.70711, 0, 0.70711, 0], [0.70711, 0, 0.70711, 0], [-1, 1, -1]],
  [[0.70711, 0, 0.70711, 0], [0.70711, 0, 0.70711, 0], [1, -1, -1]],
  [[0, 0, 0, 1], [0, 0, 0, 1], [1, 1, 1]],
  [[0.25516, 0.62821, 0.5807, -0.4506], [0.25711, 0.64267, 0.65871, -0.29491], [1, -1, 1]],
  [[0.09906, 0.69392, 0.70013, -0.1359], [0.23444, 0.6538, 0.66711, -0.26935], [1, -1, 1]],
  [[0.09906, 0.69392, 0.70013, -0.1359], [0.23444, 0.6538, 0.66711, -0.26935], [1, -1, 1]],
  [[0.15036, 0.02227, 0.94561, -0.2876], [0.07773, 0.00016, 0.99697, -0.00204], [-1, -1, -1]],
  [[0.05321, 0.01854, 0.94281, -0.32854], [0.05634, 0.00093, 0.99827, -0.01654], [-1, -1, -1]],
  [[0.05321, 0.01854, 0.94281, -0.32854], [0.05634, 0.00093, 0.99827, -0.01654], [-1, -1, -1]],
  [[0.06963, 0.00934, 0.94994, -0.30443], [0.03295, 0.0006, 0.99929, -0.01826], [-1, -1, -1]],
  [[0.01913, 0.00746, 0.93156, -0.363], [0.02051, 0.00108, 0.99839, -0.05279], [-1, -1, -1]],
  [[0.01913, 0.00746, 0.93156, -0.363], [0.02051, 0.00108, 0.99839, -0.05279], [-1, -1, -1]],
  [[-0.03589, 0.00104, 0.95494, -0.29463], [0.00251, 0.00002, 0.99997, -0.00784], [1, 1, -1]],
  [[0.006, 0.00186, 0.955, -0.29653], [0.00628, -0.00011, 0.99982, 0.01768], [1, 1, -1]],
  [[0.006, 0.00186, 0.955, -0.29653], [0.00628, -0.00011, 0.99982, 0.01768], [1, 1, -1]],
  [[-0.07607, 0.00044, 0.9538, -0.29066], [0.00035, 0, 0.99999, -0.00435], [1, 1, -1]],
  [[-0.02491, -0.0077, 0.95502, -0.29538], [-0.02607, 0.00049, 0.99948, 0.01878], [1, 1, -1]],
  [[-0.02491, -0.0077, 0.95502, -0.29538], [-0.02607, 0.00049, 0.99948, 0.01878], [1, 1, -1]],
  [[0.62827, 0.2554, 0.45053, -0.58057], [-0.6427, -0.25738, -0.29486, 0.6586], [-1, -1, -1]],
  [[0.69394, 0.0993, 0.13583, -0.7001], [-0.65382, -0.23468, -0.26929, 0.66703], [-1, -1, -1]],
  [[0.69394, 0.0993, 0.13583, -0.7001], [-0.65382, -0.23468, -0.26929, 0.66703], [-1, -1, -1]],
  [[0.02227, 0.15036, 0.28761, -0.94561], [-0.00016, -0.07773, -0.00204, 0.99697], [1, -1, 1]],
  [[0.01854, 0.0532, 0.32854, -0.94281], [-0.00093, -0.05633, -0.01654, 0.99827], [1, -1, 1]],
  [[0.01854, 0.0532, 0.32854, -0.94281], [-0.00093, -0.05633, -0.01654, 0.99827], [1, -1, 1]],
  [[0.00934, 0.06962, 0.30443, -0.94994], [-0.0006, -0.03295, -0.01826, 0.99929], [1, -1, 1]],
  [[0.00746, 0.01913, 0.36299, -0.93157], [-0.00108, -0.0205, -0.05278, 0.9984], [1, -1, 1]],
  [[0.00746, 0.01913, 0.36299, -0.93157], [-0.00108, -0.0205, -0.05278, 0.9984], [1, -1, 1]],
  [[0.00104, -0.03589, 0.29463, -0.95494], [-0.00002, -0.00251, -0.00784, 0.99997], [-1, 1, 1]],
  [[0.00186, 0.00599, 0.29654, -0.955], [0.00011, -0.00627, 0.01767, 0.99982], [-1, 1, 1]],
  [[0.00186, 0.00599, 0.29654, -0.955], [0.00011, -0.00627, 0.01767, 0.99982], [-1, 1, 1]],
  [[0.00044, -0.07606, 0.29066, -0.9538], [0, -0.00036, -0.00435, 0.99999], [-1, 1, 1]],
  [[-0.0077, -0.0249, 0.29537, -0.95503], [-0.00049, 0.02606, 0.01879, 0.99948], [-1, 1, 1]],
  [[-0.0077, -0.0249, 0.29537, -0.95503], [-0.00049, 0.02606, 0.01879, 0.99948], [-1, 1, 1]],
  [[0.56563, 0.42434, -0.56563, -0.42434], [0.56563, 0.42434, -0.56563, -0.42434], [1, 1, 1]],
].map(([pre, post, sign]) => ({ pre: new Quaternion(...pre).normalize(), postInv: new Quaternion(...post).normalize().invert(), sign }));
// The part of the body orientation that comes from the spine and chest bend (ShaderMotion HumanPoser):
// bone index and degrees per unit muscle for (x, y, z).
const SPREAD = [[7, [21.04, -29.166, -29.166]], [8, [21.04, -18.517, -18.517]]];
const SPREAD_U = new Quaternion(0.5, 0.5, 0.5, 0.5), SPREAD_UI = new Quaternion(-0.5, -0.5, -0.5, 0.5);

// Bones written to the .vrma (eyes and jaw stay with Alice's own face and look-at layers).
const SKIP = new Set(['leftEye', 'rightEye', 'jaw']);

// Rest skeleton of the .vrma (glTF space, metres, T-pose, identity rotations): only the hips height matters
// to the loader (it scales hips motion by the model's own hips height); the rest is a plausible body.
const HIPS_Y = 0.95;
function restOffsets() {
  const o = { hips: [0, HIPS_Y, 0], spine: [0, 0.08, 0], chest: [0, 0.12, 0], upperChest: [0, 0.12, 0], neck: [0, 0.12, 0],
    head: [0, 0.08, 0], leftEye: [0.03, 0.06, 0.08], rightEye: [-0.03, 0.06, 0.08], jaw: [0, 0, 0.05] };
  for (const [s, k] of [['left', 1], ['right', -1]]) {
    Object.assign(o, {
      [`${s}UpperLeg`]: [0.09 * k, -0.05, 0], [`${s}LowerLeg`]: [0, -0.42, 0], [`${s}Foot`]: [0, -0.4, 0], [`${s}Toes`]: [0, -0.06, 0.12],
      [`${s}Shoulder`]: [0.03 * k, 0.08, 0], [`${s}UpperArm`]: [0.09 * k, 0, 0], [`${s}LowerArm`]: [0.25 * k, 0, 0], [`${s}Hand`]: [0.23 * k, 0, 0],
      [`${s}ThumbMetacarpal`]: [0.02 * k, -0.01, 0.02], [`${s}ThumbProximal`]: [0.03 * k, 0, 0.01], [`${s}ThumbDistal`]: [0.03 * k, 0, 0],
    });
    for (const [f, z] of [['Index', 0.02], ['Middle', 0], ['Ring', -0.015], ['Little', -0.03]]) {
      Object.assign(o, { [`${s}${f}Proximal`]: [0.08 * k, 0, z], [`${s}${f}Intermediate`]: [0.035 * k, 0, 0], [`${s}${f}Distal`]: [0.025 * k, 0, 0] });
    }
  }
  return o;
}

// --- .anim (Unity YAML) reader: float curves + clip settings ---
export function parseAnim(text) {
  const lines = text.split('\n');
  const out = { name: '', curves: new Map(), settings: {} };
  let i = 0;
  const n = lines.length;
  for (; i < n; i++) {
    const l = lines[i];
    if (l.startsWith('  m_Name: ')) out.name = l.slice(10).trim();
    if (l.startsWith('  m_FloatCurves:')) { i++; break; }
  }
  // entries start with "  - " at indent 2; keys are "      - serializedVersion: 3" blocks inside m_Curve
  let keys = null, attr = null, classID = null;
  const flush = () => { if (keys && attr !== null && (classID === null || classID === 95)) out.curves.set(attr, keys); };
  for (; i < n; i++) {
    const l = lines[i];
    if (!l.startsWith('  ') || (l[2] !== ' ' && l[2] !== '-')) break;              // end of m_FloatCurves
    if (l.startsWith('  - ')) { flush(); keys = []; attr = null; classID = null; }
    const t = l.trim();
    if (t.startsWith('time: ')) keys.push({ t: +t.slice(6), v: 0, i: 0, o: 0 });
    else if (t.startsWith('value: ')) keys[keys.length - 1].v = parseFloat(t.slice(7));
    else if (t.startsWith('inSlope: ')) keys[keys.length - 1].i = parseFloat(t.slice(9));
    else if (t.startsWith('outSlope: ')) keys[keys.length - 1].o = parseFloat(t.slice(10));
    else if (t.startsWith('attribute: ')) attr = t.slice(11).trim();
    else if (t.startsWith('classID: ')) classID = +t.slice(9);
  }
  flush();
  for (; i < n; i++) {
    const m = /^    (m_\w+): ([-\d.eE]+)\s*$/.exec(lines[i]);
    if (m && i > 0 && out.inSettings) out.settings[m[1]] = +m[2];
    if (lines[i].startsWith('  m_AnimationClipSettings:')) out.inSettings = true;
    else if (out.inSettings && /^  m_/.test(lines[i])) out.inSettings = false;
  }
  delete out.inSettings;
  return out;
}

// Unity keyframe curve (cubic Hermite with in/out slopes; an infinite slope holds the value).
function sampleCurve(keys, t) {
  if (!keys.length) return 0;
  if (t <= keys[0].t) return keys[0].v;
  const last = keys[keys.length - 1];
  if (t >= last.t) return last.v;
  let lo = 0, hi = keys.length - 1;
  while (hi - lo > 1) { const mid = (lo + hi) >> 1; if (keys[mid].t <= t) lo = mid; else hi = mid; }
  const a = keys[lo], b = keys[hi], dt = b.t - a.t;
  if (dt <= 0) return b.v;
  if (!Number.isFinite(a.o) || !Number.isFinite(b.i)) return a.v;
  const s = (t - a.t) / dt, s2 = s * s, s3 = s2 * s;
  return (2 * s3 - 3 * s2 + 1) * a.v + (s3 - 2 * s2 + s) * a.o * dt + (-2 * s3 + 3 * s2) * b.v + (s3 - s2) * b.i * dt;
}

// --- muscles -> pose ---
const _q = new Quaternion(), _q2 = new Quaternion(), _v = new Vector3();
function swingTwist(out, x, y, z) {   // degrees
  const len = Math.hypot(y, z);
  if (len > 1e-9) out.setFromAxisAngle(_v.set(0, y / len, z / len), len * Math.PI / 180);
  else out.identity();
  return out.multiply(_q2.setFromAxisAngle(_v.set(1, 0, 0), x * Math.PI / 180));
}
const angle = (mi, m) => (m >= 0 ? m * LIMITS[mi][1] : -m * LIMITS[mi][0]);

// One frame: muscles (Float64Array by index), body T/Q (Unity space) -> { rot: Map(bone -> Quaternion glTF), hips: [x,y,z] glTF }
function pose(muscles, rootT, rootQ) {
  const rot = new Map();
  for (let b = 1; b < BONES.length; b++) {
    if (SKIP.has(BONES[b])) continue;
    const mm = BONE_MUSCLES[b], ax = AXES[b], d = [0, 0, 0];
    for (let k = 0; k < 3; k++) if (mm[k] >= 0) d[k] = ax.sign[k] * angle(mm[k], muscles[mm[k]]);
    const q = ax.pre.clone().multiply(swingTwist(new Quaternion(), d[0], d[1], d[2])).multiply(ax.postInv);
    rot.set(BONES[b], new Quaternion(q.x, -q.y, -q.z, q.w));
  }
  // hips: body orientation without the spine spread
  const spread = new Quaternion();
  for (const [b, sc] of SPREAD) {
    const mm = BONE_MUSCLES[b];
    spread.multiply(swingTwist(_q, muscles[mm[0]] * sc[0], muscles[mm[1]] * sc[1], muscles[mm[2]] * sc[2]));
  }
  spread.premultiply(SPREAD_U).multiply(SPREAD_UI);
  const hq = rootQ.clone().multiply(spread.invert());
  rot.set('hips', new Quaternion(hq.x, -hq.y, -hq.z, hq.w));
  return { rot, hips: [-rootT.x * HIPS_Y, rootT.y * HIPS_Y, rootT.z * HIPS_Y] };
}

// Mirror (clip setting): left <-> right muscles; centre left-right/twist muscles and the body flip.
const MIRROR_PAIR = MUSCLES.map((m, i) => {
  const other = m.startsWith('Left') ? m.replace(/^Left/, 'Right') : m.startsWith('Right') ? m.replace(/^Right/, 'Left') : null;
  if (other) return [MUSCLE_INDEX.get(other), 1];
  return [i, /Left-Right/.test(m) ? -1 : 1];
});

// --- clip -> frames ---
export function convertClip(anim, fps = 30) {
  const S = anim.settings, C = anim.curves;
  const start = S.m_StartTime ?? 0, stop = S.m_StopTime ?? Math.max(0, ...[...C.values()].map((k) => k.at(-1)?.t ?? 0));
  const dur = Math.max(1 / fps, stop - start);
  const nF = Math.max(2, Math.round(dur * fps) + 1);
  const mirror = !!S.m_Mirror, level = S.m_Level || 0, yaw = (S.m_OrientationOffsetY || 0) * Math.PI / 180;
  const get = (name, t, dflt) => (C.has(name) ? sampleCurve(C.get(name), t) : dflt);
  const muscleCurves = MUSCLES.map((m) => C.get(m) || null);
  const frames = [];
  for (let f = 0; f < nF; f++) {
    const t = start + Math.min(dur, f / fps);
    let muscles = new Float64Array(MUSCLES.length);
    for (let i = 0; i < MUSCLES.length; i++) muscles[i] = muscleCurves[i] ? sampleCurve(muscleCurves[i], t) : 0;
    const T = new Vector3(get('RootT.x', t, 0), get('RootT.y', t, 1), get('RootT.z', t, 0));
    const Q = new Quaternion(get('RootQ.x', t, 0), get('RootQ.y', t, 0), get('RootQ.z', t, 0), get('RootQ.w', t, 1)).normalize();
    if (mirror) {
      const m2 = new Float64Array(MUSCLES.length);
      for (let i = 0; i < MUSCLES.length; i++) m2[MIRROR_PAIR[i][0]] = muscles[i] * MIRROR_PAIR[i][1];
      muscles = m2; T.x = -T.x; Q.set(Q.x, -Q.y, -Q.z, Q.w);
    }
    if (yaw) { const r = new Quaternion().setFromAxisAngle(new Vector3(0, 1, 0), yaw); Q.premultiply(r); T.applyQuaternion(r); }
    T.y += level;
    frames.push({ muscles, T, Q });
  }
  // Loop pose: blend the end into the start (muscles and body) so the loop has no pop.
  if (S.m_LoopTime && S.m_LoopBlend) {
    const a = frames[0], z = frames[nF - 1];
    const dm = a.muscles.map((v, i) => z.muscles[i] - v), dT = z.T.clone().sub(a.T);
    const dQ = a.Q.clone().invert().premultiply(z.Q);         // z = dQ * a
    for (let f = 1; f < nF; f++) {
      const k = f / (nF - 1), fr = frames[f];
      for (let i = 0; i < dm.length; i++) fr.muscles[i] -= dm[i] * k;
      if (S.m_LoopBlendPositionY) fr.T.y -= dT.y * k;
      if (S.m_LoopBlendPositionXZ) { fr.T.x -= dT.x * k; fr.T.z -= dT.z * k; }
      if (S.m_LoopBlendOrientation) fr.Q.premultiply(new Quaternion().slerp(dQ, k).invert());
    }
  }
  return { duration: (nF - 1) / fps, fps, loop: !!S.m_LoopTime, frames: frames.map((fr) => pose(fr.muscles, fr.T, fr.Q)) };
}

// --- .vrma writer (glTF binary with VRMC_vrm_animation) ---
export function writeVRMA(clip, name) {
  const off = restOffsets();
  const nodes = [], index = new Map();
  for (let b = 0; b < BONES.length; b++) {
    index.set(BONES[b], nodes.length);
    nodes.push({ name: BONES[b], translation: off[BONES[b]] || [0, 0, 0] });
  }
  for (let b = 0; b < BONES.length; b++) {
    const p = PARENTS[b];
    if (p >= 0) (nodes[p].children ||= []).push(b);
  }
  const bin = [], views = [], accessors = [];
  let byteLen = 0;
  const addAccessor = (arr, type, minmax = false) => {
    const buf = Buffer.from(new Float32Array(arr).buffer);
    views.push({ buffer: 0, byteOffset: byteLen, byteLength: buf.length });
    bin.push(buf); byteLen += buf.length;
    const pad = (4 - (byteLen % 4)) % 4; if (pad) { bin.push(Buffer.alloc(pad)); byteLen += pad; }
    const comps = { SCALAR: 1, VEC3: 3, VEC4: 4 }[type];
    const acc = { bufferView: views.length - 1, componentType: 5126, count: arr.length / comps, type };
    if (minmax) { acc.min = [Math.min(...arr)]; acc.max = [Math.max(...arr)]; }
    accessors.push(acc);
    return accessors.length - 1;
  };
  const N = clip.frames.length;
  const times = addAccessor(Array.from({ length: N }, (_, f) => f / clip.fps), 'SCALAR', true);
  const samplers = [], channels = [];
  for (const bone of clip.frames[0].rot.keys()) {
    const vals = [];
    let prev = null;
    for (const fr of clip.frames) {
      const q = fr.rot.get(bone).clone();
      if (prev && prev.dot(q) < 0) q.set(-q.x, -q.y, -q.z, -q.w);   // keep the quaternion on one side (smooth slerp)
      vals.push(q.x, q.y, q.z, q.w); prev = q;
    }
    samplers.push({ input: times, output: addAccessor(vals, 'VEC4'), interpolation: 'LINEAR' });
    channels.push({ sampler: samplers.length - 1, target: { node: index.get(bone), path: 'rotation' } });
  }
  samplers.push({ input: times, output: addAccessor(clip.frames.flatMap((fr) => fr.hips), 'VEC3'), interpolation: 'LINEAR' });
  channels.push({ sampler: samplers.length - 1, target: { node: index.get('hips'), path: 'translation' } });
  const humanBones = {};
  for (const b of BONES) if (!SKIP.has(b)) humanBones[b] = { node: index.get(b) };
  const json = {
    asset: { version: '2.0', generator: 'Alice tools/mate_engine/convert.mjs (from Mate Engine, © Shiny, personal non-commercial use)' },
    scene: 0, scenes: [{ nodes: [0] }], nodes,
    animations: [{ name, channels, samplers }],
    buffers: [{ byteLength: byteLen }], bufferViews: views, accessors,
    extensionsUsed: ['VRMC_vrm_animation'],
    extensions: { VRMC_vrm_animation: { specVersion: '1.0', humanoid: { humanBones } } },
  };
  let js = Buffer.from(JSON.stringify(json));
  if (js.length % 4) js = Buffer.concat([js, Buffer.alloc(4 - (js.length % 4), 0x20)]);
  const body = Buffer.concat(bin);
  const header = Buffer.alloc(12); header.writeUInt32LE(0x46546c67, 0); header.writeUInt32LE(2, 4);
  header.writeUInt32LE(12 + 8 + js.length + 8 + body.length, 8);
  const ch = (len, type) => { const b = Buffer.alloc(8); b.writeUInt32LE(len, 0); b.writeUInt32LE(type, 4); return b; };
  return Buffer.concat([header, ch(js.length, 0x4e4f534a), js, ch(body.length, 0x004e4942), body]);
}

// --- check: Unity's T-pose muscle values must give (near) identity rotations ---
const T_POSE = { 'Left Upper Leg Front-Back': 0.6, 'Right Upper Leg Front-Back': 0.6, 'Left Lower Leg Stretch': 1, 'Right Lower Leg Stretch': 1,
  'Left Arm Down-Up': 0.4, 'Right Arm Down-Up': 0.4, 'Left Arm Front-Back': 0.3, 'Right Arm Front-Back': 0.3,
  'Left Forearm Stretch': 1, 'Right Forearm Stretch': 1 };
function check() {
  const m = new Float64Array(MUSCLES.length);
  for (const [k, v] of Object.entries(T_POSE)) m[MUSCLE_INDEX.get(k)] = v;
  const p = pose(m, new Vector3(0, 1, 0), new Quaternion());
  let worst = 0;
  for (const [bone, q] of p.rot) {
    if (/Thumb|Index|Middle|Ring|Little/.test(bone)) continue;
    const deg = 2 * Math.acos(Math.min(1, Math.abs(q.w))) * 180 / Math.PI;
    worst = Math.max(worst, deg);
    if (deg > 3) console.log(`  ${bone}: ${deg.toFixed(1)} deg from the T-pose`);
  }
  console.log(`T-pose check: worst body bone ${worst.toFixed(2)} deg from identity`);
  return worst < 3;
}

// --- CLI ---
function main() {
  const args = process.argv.slice(2), opt = (k, d) => { const i = args.indexOf(k); return i >= 0 ? args[i + 1] : d; };
  if (args.includes('--check')) process.exit(check() ? 0 : 1);
  const src = path.resolve(opt('--src', path.join(os.homedir(), 'Projects/mate-engine')).replace(/^~/, os.homedir()));
  const out = path.resolve(ROOT, opt('--out', 'assets/animations/mate-engine'));
  const only = opt('--only', null), fps = +opt('--fps', 30);
  const dir = path.join(src, 'Assets', 'MATE ENGINE - Animations');
  if (!fs.existsSync(dir)) { console.error(`No Mate Engine clone at ${src} (expected "${dir}")`); process.exit(2); }
  const lic = path.join(src, 'LICENSE.md');
  if (fs.existsSync(lic) && !/Personal, educational, or non-commercial use is allowed/.test(fs.readFileSync(lic, 'utf8'))) {
    console.error('Mate Engine LICENSE.md no longer has the assets clause this conversion relies on: check it before converting.');
    process.exit(3);
  }
  const files = [];
  const walk = (d) => { for (const e of fs.readdirSync(d, { withFileTypes: true })) { const p = path.join(d, e.name); if (e.isDirectory()) walk(p); else if (e.name.endsWith('.anim')) files.push(p); } };
  walk(dir);
  const manifest = { source: 'Mate Engine by Shiny (github.com/shinyflvre/Mate-Engine), personal non-commercial use, do not redistribute', clips: {} };
  let ok = 0;
  for (const f of files.sort()) {
    const rel = path.relative(dir, f).replace(/\.anim$/, '');
    if (only && !new RegExp(only, 'i').test(rel)) continue;
    const t0 = Date.now();
    try {
      const anim = parseAnim(fs.readFileSync(f, 'utf8'));
      const muscleCount = MUSCLES.filter((m) => anim.curves.has(m)).length;
      if (muscleCount < 10) { console.log(`skip ${rel} (not a humanoid body clip: ${muscleCount} muscle curves)`); continue; }
      const clip = convertClip(anim, fps);
      const name = rel.replace(/[ ]+/g, '_');
      const dst = path.join(out, name + '.vrma');
      fs.mkdirSync(path.dirname(dst), { recursive: true });
      fs.writeFileSync(dst, writeVRMA(clip, name));
      manifest.clips[name] = { duration: +clip.duration.toFixed(3), loop: clip.loop, mirror: !!anim.settings.m_Mirror, muscles: muscleCount };
      ok++;
      console.log(`${name}.vrma  ${clip.duration.toFixed(2)} s${clip.loop ? ' loop' : ''}  (${Date.now() - t0} ms)`);
    } catch (e) { console.log(`FAIL ${rel}: ${e.stack || e}`); }
  }
  fs.mkdirSync(out, { recursive: true });
  fs.writeFileSync(path.join(out, 'manifest.json'), JSON.stringify(manifest, null, 1));
  fs.writeFileSync(path.join(out, 'README.txt'), 'Converted from Mate Engine (© Shiny, github.com/shinyflvre/Mate-Engine) by tools/mate_engine/convert.mjs.\n' +
    'Personal, non-commercial use only, with attribution to Shiny. Do not commit, upload or share these files.\n');
  console.log(`${ok} clips written to ${path.relative(ROOT, out) || out}`);
}
if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) main();
