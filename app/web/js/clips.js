// Animation clips retargeted onto a VRM's normalized humanoid bones: Mixamo FBX, and VRM Animation (.vrma,
// made for VRM characters: VRoid's motion pack, Booth packs). Body only: a .vrma's face and look-at tracks
// are dropped (the Animator's face and look layers own those).
//
// Ported from pixiv/three-vrm's example `examples/humanoidAnimation/loadMixamoAnimation.js` and
// `mixamoVRMRigMap.js` (MIT, Copyright (c) 2019-2024 pixiv Inc.), with additions:
// - an FBX is parsed once and can be retargeted onto any number of models (hot-swap, tests);
// - sub-ranges (`from`/`to` seconds), so one file gives several clips (e.g. a landing without the fall);
// - `inPlace`: hips x/z drift removed (physics owns her position on screen);
// - normalized bone nodes are addressed by our own names (`avatar.js` names them `N_<bone>`), because
//   raw bone names with dots or spaces would break three's track-name parsing.
import * as THREE from 'three';
import { FBXLoader } from 'three/addons/loaders/FBXLoader.js';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { VRMAnimationLoaderPlugin } from '@pixiv/three-vrm-animation';

export const MIXAMO_RIG = {
  mixamorigHips: 'hips', mixamorigSpine: 'spine', mixamorigSpine1: 'chest', mixamorigSpine2: 'upperChest',
  mixamorigNeck: 'neck', mixamorigHead: 'head',
  mixamorigLeftShoulder: 'leftShoulder', mixamorigLeftArm: 'leftUpperArm', mixamorigLeftForeArm: 'leftLowerArm', mixamorigLeftHand: 'leftHand',
  mixamorigLeftHandThumb1: 'leftThumbMetacarpal', mixamorigLeftHandThumb2: 'leftThumbProximal', mixamorigLeftHandThumb3: 'leftThumbDistal',
  mixamorigLeftHandIndex1: 'leftIndexProximal', mixamorigLeftHandIndex2: 'leftIndexIntermediate', mixamorigLeftHandIndex3: 'leftIndexDistal',
  mixamorigLeftHandMiddle1: 'leftMiddleProximal', mixamorigLeftHandMiddle2: 'leftMiddleIntermediate', mixamorigLeftHandMiddle3: 'leftMiddleDistal',
  mixamorigLeftHandRing1: 'leftRingProximal', mixamorigLeftHandRing2: 'leftRingIntermediate', mixamorigLeftHandRing3: 'leftRingDistal',
  mixamorigLeftHandPinky1: 'leftLittleProximal', mixamorigLeftHandPinky2: 'leftLittleIntermediate', mixamorigLeftHandPinky3: 'leftLittleDistal',
  mixamorigRightShoulder: 'rightShoulder', mixamorigRightArm: 'rightUpperArm', mixamorigRightForeArm: 'rightLowerArm', mixamorigRightHand: 'rightHand',
  mixamorigRightHandThumb1: 'rightThumbMetacarpal', mixamorigRightHandThumb2: 'rightThumbProximal', mixamorigRightHandThumb3: 'rightThumbDistal',
  mixamorigRightHandIndex1: 'rightIndexProximal', mixamorigRightHandIndex2: 'rightIndexIntermediate', mixamorigRightHandIndex3: 'rightIndexDistal',
  mixamorigRightHandMiddle1: 'rightMiddleProximal', mixamorigRightHandMiddle2: 'rightMiddleIntermediate', mixamorigRightHandMiddle3: 'rightMiddleDistal',
  mixamorigRightHandRing1: 'rightRingProximal', mixamorigRightHandRing2: 'rightRingIntermediate', mixamorigRightHandRing3: 'rightRingDistal',
  mixamorigRightHandPinky1: 'rightLittleProximal', mixamorigRightHandPinky2: 'rightLittleIntermediate', mixamorigRightHandPinky3: 'rightLittleDistal',
  mixamorigLeftUpLeg: 'leftUpperLeg', mixamorigLeftLeg: 'leftLowerLeg', mixamorigLeftFoot: 'leftFoot', mixamorigLeftToeBase: 'leftToes',
  mixamorigRightUpLeg: 'rightUpperLeg', mixamorigRightLeg: 'rightLowerLeg', mixamorigRightFoot: 'rightFoot', mixamorigRightToeBase: 'rightToes',
};

export const nodeName = (bone) => `N_${bone}`;

const sources = new Map();          // url -> Promise<source>

// Parse a file once. FBX: keep only the clip and the rest rotations the retarget needs.
export function loadSource(url) {
  if (!sources.has(url)) {
    const p = /\.vrma$/i.test(url) ? loadVRMA(url) : new FBXLoader().loadAsync(url).then((asset) => {
      const clip = THREE.AnimationClip.findByName(asset.animations, 'mixamo.com') || asset.animations[0];
      if (!clip) throw new Error(`no animation in ${url}`);
      asset.updateMatrixWorld(true);
      const rest = {};
      for (const track of clip.tracks) {
        const rig = track.name.split('.')[0];
        const node = asset.getObjectByName(rig);
        if (!node || rest[rig]) continue;
        rest[rig] = {
          restInv: node.getWorldQuaternion(new THREE.Quaternion()).invert(),
          parentWorld: node.parent.getWorldQuaternion(new THREE.Quaternion()),
        };
      }
      const hips = asset.getObjectByName('mixamorigHips');
      return { url, clip, rest, hipsHeight: hips ? hips.position.y : 100, fps: 30 };
    });
    p.catch(() => sources.delete(url));       // let a later attempt retry (file added afterwards)
    sources.set(url, p);
  }
  return sources.get(url);
}

function loadVRMA(url) {
  const loader = new GLTFLoader();
  loader.register((parser) => new VRMAnimationLoaderPlugin(parser));
  return loader.loadAsync(url).then((gltf) => {
    const anim = gltf.userData.vrmAnimations?.[0];
    if (!anim) throw new Error(`no VRM animation in ${url}`);
    return { url, vrma: anim, duration: anim.duration };
  });
}

const _q = new THREE.Quaternion();

// keyframes of a track inside [from, to] (plus the boundary frames), times shifted to start at 0
function slice(track, from, to) {
  const n = track.getValueSize(), T = track.times;
  let i0 = 0, i1 = T.length - 1;
  while (i0 < i1 && T[i0 + 1] <= from + 1e-4) i0++;
  while (i1 > i0 && T[i1 - 1] >= to - 1e-4) i1--;
  const times = new Float32Array(i1 - i0 + 1), values = new Float32Array((i1 - i0 + 1) * n);
  for (let i = i0; i <= i1; i++) {
    times[i - i0] = Math.max(0, T[i] - T[i0]);
    for (let k = 0; k < n; k++) values[(i - i0) * n + k] = track.values[i * n + k];
  }
  return { times, values };
}

// hips positions (model space, already scaled and mirrored for VRM 0.x): drop drift, keep the rest x/z
// The clip's own travel (metres over the whole clip: x, y, z) is returned before it is removed, so a climb's
// speed can follow its clip (hands and feet then don't slip on the wall).
function placeHips(values, hp, opts) {
  const m = values.length / 3;
  const x0 = values[0], z0 = values[2], dx = values[(m - 1) * 3] - x0, dz = values[(m - 1) * 3 + 2] - z0;
  const drift = [dx, values[(m - 1) * 3 + 1] - values[1], dz];
  const dy = opts.inPlaceY ? drift[1] : 0;
  for (let i = 0; i < m; i++) {
    const f = m > 1 ? i / (m - 1) : 0;
    if (opts.inPlace !== false) {
      values[i * 3] += hp[0] - x0 - dx * f;
      values[i * 3 + 2] += hp[2] - z0 - dz * f;
    }
    values[i * 3 + 1] -= dy * f;
  }
  return drift;
}

function retargetVRMA(src, vrm, opts) {
  const vrm0 = vrm.meta?.metaVersion === '0';
  const hp = vrm.humanoid.normalizedRestPose.hips?.position || [0, 1, 0];
  const a = src.vrma, dur = a.duration;
  const from = Math.max(0, opts.from ?? 0), to = Math.min(dur, opts.to ?? dur);
  const tracks = [];
  let drift = [0, 0, 0];
  for (const [bone, track] of a.humanoidTracks.rotation) {
    if (!vrm.humanoid.getNormalizedBoneNode(bone)) continue;
    const { times, values } = slice(track, from, to);
    if (vrm0) for (let i = 0; i < values.length; i += 4) { values[i] = -values[i]; values[i + 2] = -values[i + 2]; }
    tracks.push(new THREE.QuaternionKeyframeTrack(`${nodeName(bone)}.quaternion`, times, values));
  }
  const hips = a.humanoidTracks.translation.get('hips');
  if (hips && vrm.humanoid.getNormalizedBoneNode('hips')) {
    const { times, values } = slice(hips, from, to);
    const scale = hp[1] / (a.restHipsPosition.y || 1);
    for (let i = 0; i < values.length; i++) values[i] *= (vrm0 && i % 3 !== 1 ? -scale : scale);
    drift = placeHips(values, hp, opts);
    tracks.push(new THREE.VectorKeyframeTrack(`${nodeName('hips')}.position`, times, values));
  }
  const clip = new THREE.AnimationClip(opts.name || src.url, to - from, tracks);
  clip.userData = { drift };
  return clip;
}

/**
 * Retarget a loaded source onto a VRM.
 * opts: { name, from = 0, to = end (seconds), inPlace = true (drop x/z drift), inPlaceY = false (drop y drift:
 *         climbing clips rise; physics owns her height) }
 * The clip's userData.drift is its own travel before that ([x, y, z] metres over the clip).
 */
export function retarget(src, vrm, opts = {}) {
  if (src.vrma) return retargetVRMA(src, vrm, opts);
  const vrm0 = vrm.meta?.metaVersion === '0';
  const hp = vrm.humanoid.normalizedRestPose.hips?.position || [0, 1, 0];
  const scale = hp[1] / src.hipsHeight;
  const dur = src.clip.duration;
  const from = Math.max(0, opts.from ?? 0), to = Math.min(dur, opts.to ?? dur);
  const tracks = [];
  let drift = [0, 0, 0];
  for (const track of src.clip.tracks) {
    const [rig, prop] = track.name.split('.');
    const bone = MIXAMO_RIG[rig];
    if (!bone || !vrm.humanoid.getNormalizedBoneNode(bone)) continue;
    const { times, values } = slice(track, from, to);
    const name = `${nodeName(bone)}.${prop}`;
    if (prop === 'quaternion') {
      const r = src.rest[rig];
      for (let i = 0; i < values.length; i += 4) {
        // parent's rest world rotation * track rotation * inverse rest world rotation
        _q.fromArray(values, i).premultiply(r.parentWorld).multiply(r.restInv).toArray(values, i);
        if (vrm0) { values[i] = -values[i]; values[i + 2] = -values[i + 2]; }
      }
      tracks.push(new THREE.QuaternionKeyframeTrack(name, times, values));
    } else if (prop === 'position' && bone === 'hips') {
      for (let i = 0; i < values.length; i++) values[i] *= (vrm0 && i % 3 !== 1 ? -scale : scale);
      drift = placeHips(values, hp, opts);
      tracks.push(new THREE.VectorKeyframeTrack(name, times, values));
    }
  }
  const clip = new THREE.AnimationClip(opts.name || src.url, to - from, tracks);
  clip.userData = { drift };
  return clip;
}

const PLACE_JOINTS = ['hips', 'spine', 'chest', 'head', 'leftHand', 'rightHand', 'leftFoot', 'rightFoot', 'leftToes', 'rightToes',
  'leftLowerLeg', 'rightLowerLeg', 'leftLowerArm', 'rightLowerArm', 'leftUpperLeg', 'rightUpperLeg'];
const _pv = new THREE.Vector3();

/**
 * Put a retargeted clip where it belongs on this model, by shifting its hips track up or down:
 *   'floor': its lowest joint (over the whole clip) a body's thickness above the ground (floor sits, lying);
 *   'feet':  standing: the foot she stands on as high as in her rest pose (motion.js UPRIGHT: idles, gestures, dances ...);
 *   'seat':  its mean hips height at 0.6 of the standing hips height (edge sits; the seat drop then puts
 *            the seat on the edge).
 * Returns the shift (metres).
 */
export function placeClip(clip, vrm, how) {
  const hipsTrack = clip.tracks.find((t) => t.name === `${nodeName('hips')}.position`);
  if (!hipsTrack) return 0;
  const scene = vrm.scene, m = new THREE.AnimationMixer(scene), a = m.clipAction(clip);
  const y = (b) => { const n = vrm.humanoid.getNormalizedBoneNode(b); return n ? scene.worldToLocal(n.getWorldPosition(_pv)).y : null; };
  const restHips = vrm.humanoid.normalizedRestPose.hips?.position?.[1] || 0.9;
  a.play();
  const FEET = ['leftFoot', 'rightFoot', 'leftToes', 'rightToes'], lowest = (list) => Math.min(...list.map((j) => y(j) ?? Infinity));
  let low = Infinity, hipsSum = 0, n = 0; const feet = [];
  const steps = Math.max(2, Math.min(24, Math.round(clip.duration * 4)));
  for (let i = 0; i <= steps; i++) {
    m.setTime(Math.min(clip.duration - 1e-3, clip.duration * i / steps));
    vrm.humanoid.update();                       // normalized -> raw bones
    scene.updateMatrixWorld(true);
    for (const j of PLACE_JOINTS) { const v = y(j); if (v !== null && v < low) low = v; }
    hipsSum += y('hips'); n++; feet.push(lowest(FEET));
  }
  a.stop(); m.uncacheRoot(scene);
  vrm.humanoid.resetNormalizedPose();
  let dy = 0;
  if (how === 'feet') {                          // standing: the foot she stands on is as high as in her rest pose (the middle of all moments)
    vrm.humanoid.update(); scene.updateMatrixWorld(true);
    dy = lowest(FEET) - feet.sort((a, b) => a - b)[feet.length >> 1];
    if (!Number.isFinite(dy)) dy = 0;
  }
  if (how === 'floor' && Number.isFinite(low)) dy = restHips * 0.1 - low;
  else if (how === 'seat' && n) dy = restHips * 0.6 - hipsSum / n;
  const v = hipsTrack.values;
  for (let i = 1; i < v.length; i += 3) v[i] += dy;
  return dy;
}
