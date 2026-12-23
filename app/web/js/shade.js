// Contact shadows: a soft dark spot under each part of her that touches what she is on (her feet; sitting or lying her hips, back, knees),
// so she stands on it instead of in front of it. A few flat planes behind her in her own picture: no light, no shadow map, they move with her.
import * as THREE from 'three';
import { G } from './state.js';
import { scene } from './stage.js';

// how wide the spot is, and up to how far above the surface the bone still makes one (shares of her height)
const SPOTS = { leftFoot: [0.15, 0.1], rightFoot: [0.15, 0.1], hips: [0.34, 0.17], upperChest: [0.3, 0.15], leftLowerLeg: [0.17, 0.09], rightLowerLeg: [0.17, 0.09] };
const FLAT = 0.034, DARK = 0.42, REST = 0.055;        // how high it is; how dark; a bone this close to the surface lies on it
const _p = new THREE.Vector3(); let spots = null, on = 0;

function make() {
  const c = document.createElement('canvas'); c.width = c.height = 64; const g = c.getContext('2d'), r = g.createRadialGradient(32, 32, 0, 32, 32, 32);
  for (const [at, a] of [[0, 1], [0.35, 0.72], [0.7, 0.2], [1, 0]]) r.addColorStop(at, `rgba(12,10,24,${a})`);
  g.fillStyle = r; g.fillRect(0, 0, 64, 64);
  const map = new THREE.CanvasTexture(c), flat = new THREE.PlaneGeometry(1, 1);
  spots = Object.entries(SPOTS).map(([bone, [wide, reach]]) => { const m = new THREE.Mesh(flat, new THREE.MeshBasicMaterial({ map, transparent: true, opacity: 0, depthWrite: false, toneMapped: false })); m.renderOrder = -10; m.visible = false; scene.add(m); return { bone, wide, reach, m }; });
}

// every frame, after she is placed. show: false in the big pictures
export function shade(dt, show) {
  const b = G.body, stands = show && b.state === 'ground', p = stands && b.plat(b.platform); if (!spots) { if (!p) return; make(); }
  on += ((p ? 1 : 0) - on) * Math.min(1, dt * (p ? 14 : 22)); if (on < 0.01 && !p) { for (const s of spots) s.m.visible = false; return; }
  const H = G.av.height, h = G.av.vrm.humanoid, y = (G.world.h - b.y - b.lag[1]) / G.PPM;
  for (const s of spots) {
    const n = h.getRawBoneNode(s.bone); s.m.visible = false; if (!n || !p) continue;
    n.getWorldPosition(_p); const up = (_p.y - y) / H, x = _p.x * G.PPM;
    if (up < -0.04 || up > s.reach || x < p.x1 || x > p.x2) continue;                         // (her feet over the edge she sits on, a lifted foot)
    const a = 1 - Math.max(0, up - (s.bone.endsWith('Foot') ? REST : s.reach * 0.55)) / (s.reach - (s.bone.endsWith('Foot') ? REST : s.reach * 0.55)); if (a <= 0.02) continue;
    s.m.visible = true; s.m.material.opacity = DARK * on * a; s.m.scale.set(s.wide * H * (1.25 - 0.25 * a), FLAT * H, 1); s.m.position.set(_p.x, y + 0.1 * FLAT * H, -0.8);
  }
}
