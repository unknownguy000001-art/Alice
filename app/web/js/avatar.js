// Loads a VRM (0.x or 1.0) with MToon, spring bones and expressions.
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { VRMLoaderPlugin, VRMUtils } from '@pixiv/three-vrm';
import { nodeName } from './clips.js';
import { Blush } from './blush.js';
import { Face } from './faces.js';
import { Drape } from './drape.js';

// The names the file gives its spring groups (three-vrm drops them): Map(bone -> name). springs.js reads them.
async function springNames(gltf) {
  const ext = gltf.parser.json.extensions || {}, out = new Map();
  const node = (i) => gltf.parser.getDependency('node', i);
  for (const s of ext.VRMC_springBone?.springs ?? []) for (const j of s.joints ?? []) out.set(await node(j.node), s.name || '');
  for (const g of (ext.VRMC_vrm ? null : ext.VRM?.secondaryAnimation?.boneGroups) ?? []) for (const b of g.bones ?? []) (await node(b))?.traverse((n) => out.set(n, g.comment || ''));
  return out;
}

export async function loadAvatar(url) {
  const t0 = performance.now();
  const loader = new GLTFLoader();
  loader.register((parser) => new VRMLoaderPlugin(parser));
  const buf = await (await fetch(url)).arrayBuffer();
  const gltf = await loader.parseAsync(buf, '');
  const vrm = gltf.userData.vrm;
  if (!vrm) throw new Error(`not a VRM: ${url}`);
  if (vrm.springBoneManager) vrm.springBoneManager.groupNames = await springNames(gltf);
  VRMUtils.removeUnnecessaryVertices(gltf.scene);
  VRMUtils.combineSkeletons(gltf.scene);
  if (vrm.meta?.metaVersion === '0') VRMUtils.rotateVRM0(vrm);   // VRM 0.x faces -Z
  vrm.scene.traverse((o) => { o.frustumCulled = false; });
  // Our own names for the normalized bones: animation tracks address them by name (clips.js).
  for (const b of Object.keys(vrm.humanoid.humanBones)) {
    const n = vrm.humanoid.getNormalizedBoneNode(b);
    if (n) n.name = nodeName(b);
  }

  // Height in the rest pose: head top above the feet, in metres.
  vrm.scene.updateMatrixWorld(true);
  const box = new THREE.Box3().setFromObject(vrm.scene);
  const height = box.max.y - Math.min(0, box.min.y);
  const head = vrm.humanoid.getNormalizedBoneNode('head').getWorldPosition(new THREE.Vector3());

  // where her spring bones begin and end as she was made: nobody has posed, placed or turned her yet (hangs.js)
  const rest = new Map(), hx = vrm.humanoid.getNormalizedBoneNode('hips').matrixWorld.elements;
  for (const j of vrm.springBoneManager?.joints ?? []) rest.set(j.bone, [j.bone.getWorldPosition(new THREE.Vector3()), j.bone.localToWorld(j._initialLocalChildPosition.clone())]);
  rest.yaw = Math.atan2(-hx[2], hx[0]);

  let tris = 0;
  vrm.scene.traverse((o) => {
    if (o.isMesh) tris += (o.geometry.index ? o.geometry.index.count : o.geometry.attributes.position.count) / 3;
  });
  // The app moves and turns `root`, never vrm.scene: rotateVRM0 turned vrm.scene to face the camera.
  const root = new THREE.Group();
  root.add(vrm.scene);
  const headTop = Math.max(0.05, box.max.y - head.y), blush = new Blush(vrm, headTop);
  vrm.face = new Face(vrm, blush);                  // (motion.js moves it)
  return {
    vrm, root, height, headTop, rest, url, blush, drape: new Drape(vrm),
    info: { name: vrm.meta?.name ?? vrm.meta?.title, version: vrm.meta?.metaVersion, loadMs: Math.round(performance.now() - t0),
      tris: Math.round(tris), springJoints: vrm.springBoneManager?.joints?.size ?? null, heightM: +height.toFixed(3) },
  };
}

export function disposeAvatar(vrm) {
  const root = vrm.scene.parent;
  root?.parent?.remove(root);
  VRMUtils.deepDispose(vrm.scene);
}
