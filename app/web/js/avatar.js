// Loads a VRM (0.x or 1.0) with MToon, spring bones and expressions.
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { VRMLoaderPlugin, VRMUtils } from '@pixiv/three-vrm';

export async function loadAvatar(url) {
  const t0 = performance.now();
  const loader = new GLTFLoader();
  loader.register((parser) => new VRMLoaderPlugin(parser));
  const buf = await (await fetch(url)).arrayBuffer();
  const gltf = await loader.parseAsync(buf, '');
  const vrm = gltf.userData.vrm;
  if (!vrm) throw new Error(`not a VRM: ${url}`);
  VRMUtils.removeUnnecessaryVertices(gltf.scene);
  VRMUtils.combineSkeletons(gltf.scene);
  if (vrm.meta?.metaVersion === '0') VRMUtils.rotateVRM0(vrm);   // VRM 0.x faces -Z
  vrm.scene.traverse((o) => { o.frustumCulled = false; });

  // Height in the rest pose: head top above the feet, in metres.
  vrm.scene.updateMatrixWorld(true);
  const box = new THREE.Box3().setFromObject(vrm.scene);
  const height = box.max.y - Math.min(0, box.min.y);
  const head = vrm.humanoid.getNormalizedBoneNode('head').getWorldPosition(new THREE.Vector3());

  let tris = 0;
  vrm.scene.traverse((o) => {
    if (o.isMesh) tris += (o.geometry.index ? o.geometry.index.count : o.geometry.attributes.position.count) / 3;
  });
  return {
    vrm, height, headTop: Math.max(0.05, box.max.y - head.y),
    info: { name: vrm.meta?.name ?? vrm.meta?.title, version: vrm.meta?.metaVersion, loadMs: Math.round(performance.now() - t0),
      tris: Math.round(tris), springJoints: vrm.springBoneManager?.joints?.size ?? null, heightM: +height.toFixed(3) },
  };
}

export function disposeAvatar(vrm) {
  vrm.scene.parent?.remove(vrm.scene);
  VRMUtils.deepDispose(vrm.scene);
}
