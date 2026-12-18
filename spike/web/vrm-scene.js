// Phase 0 shared scene: a real VRM (MToon + spring bones + expressions) on a body-sized
// transparent canvas that moves around the screen. Host-agnostic: talks to the host through
// window.spikeHost (Electron preload or WebKit script-message bridge), see host.js.
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { VRMLoaderPlugin, VRMUtils } from '@pixiv/three-vrm';

const host = window.spikeHost;
const cfg = await host.config();            // { fps, still, modelUrl? }
const HEIGHT_PX = cfg.heightPx || 300;      // on-screen height of the avatar, logical px
const CW = Math.round(HEIGHT_PX * 0.75), CH = Math.round(HEIGHT_PX * 1.12);

// surface 'body': the host window IS her rect and the host moves it; the canvas stays at 0,0.
const BODY_SURFACE = cfg.surface === 'body';
const SCREEN_W = () => (BODY_SURFACE ? cfg.screenW : innerWidth);
const SCREEN_H = () => (BODY_SURFACE ? cfg.screenH : innerHeight);
const canvas = document.getElementById('c');
const hud = document.getElementById('hud');
canvas.style.width = CW + 'px'; canvas.style.height = CH + 'px';

const renderer = new THREE.WebGLRenderer({ canvas, alpha: true, premultipliedAlpha: true, antialias: true,
  powerPreference: 'low-power' });
renderer.setPixelRatio(cfg.pixelRatio || devicePixelRatio);   // WebKit reports 2 at a 1.5 output scale
renderer.setSize(CW, CH, false);
renderer.setClearColor(0x000000, 0);
renderer.outputColorSpace = THREE.SRGBColorSpace;
const gl = renderer.getContext();
const dbg = gl.getExtension('WEBGL_debug_renderer_info');
const rendererName = dbg ? gl.getParameter(dbg.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER);
host.event({ kind: 'webgl', renderer: rendererName, dpr: devicePixelRatio, css: [innerWidth, innerHeight] });

// --- scene: orthographic camera in metres, scaled so the model is HEIGHT_PX tall ---
const MODEL_H = 1.6;                                   // nominal avatar height, m
const PPM = HEIGHT_PX / MODEL_H;                       // px per metre
const scene = new THREE.Scene();
const cam = new THREE.OrthographicCamera(-CW / 2 / PPM, CW / 2 / PPM, CH / 2 / PPM, -CH / 2 / PPM, 0.1, 20);
cam.position.set(0, 0, 5);
scene.add(new THREE.AmbientLight(0xffffff, 1.2));
const sun = new THREE.DirectionalLight(0xffffff, 2.2); sun.position.set(1, 2, 3); scene.add(sun);

// --- load the VRM ---
const t0 = performance.now();
const loader = new GLTFLoader();
loader.register((parser) => new VRMLoaderPlugin(parser));
const bytes = await host.modelBytes();
const gltf = await loader.parseAsync(bytes.buffer ? bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength) : bytes, '');
const vrm = gltf.userData.vrm;
VRMUtils.removeUnnecessaryVertices(gltf.scene);
VRMUtils.combineSkeletons(gltf.scene);
if (vrm.meta?.metaVersion === '0') VRMUtils.rotateVRM0(vrm);   // VRM0 faces -Z
vrm.scene.traverse((o) => { o.frustumCulled = false; });
scene.add(vrm.scene);
let tris = 0;
vrm.scene.traverse((o) => { if (o.isMesh) tris += (o.geometry.index ? o.geometry.index.count : o.geometry.attributes.position.count) / 3; });
host.event({ kind: 'model', name: vrm.meta?.name, version: vrm.meta?.metaVersion, loadMs: Math.round(performance.now() - t0),
  tris: Math.round(tris), springJoints: vrm.springBoneManager?.joints?.size ?? null });

const hb = (name) => vrm.humanoid.getNormalizedBoneNode(name);
const bones = Object.fromEntries(['hips', 'spine', 'chest', 'neck', 'head', 'leftUpperArm', 'rightUpperArm',
  'leftLowerArm', 'rightLowerArm', 'leftUpperLeg', 'rightUpperLeg', 'leftLowerLeg', 'rightLowerLeg']
  .map((n) => [n, hb(n)]));
const HIPS_REST_Y = bones.hips.position.y;

// --- body state, logical screen px; (x, y) = feet position ---
const FEET_MARGIN = 6;
const body = { x: 260, y: SCREEN_H(), vx: cfg.still ? 0 : 70, vy: 0, held: false, facing: 1, onGround: true };
let dragOff = [0, 0], trail = [], hovering = false;
const rect = () => ({ x: body.x - CW / 2, y: body.y - CH + FEET_MARGIN, width: CW, height: CH });
const toScreen = (e) => { const r = rect(); return BODY_SURFACE ? [e.clientX + r.x, e.clientY + r.y] : [e.clientX, e.clientY]; };
const inBody = (e) => { const r = rect(); const [x, y] = toScreen(e); return x >= r.x && x <= r.x + r.width && y >= r.y && y <= r.y + r.height; };

addEventListener('mousemove', (e) => {
  const [sx, sy] = toScreen(e);
  host.event({ kind: 'mousemove', x: Math.round(sx), y: Math.round(sy), inBody: inBody(e) });
  hovering = inBody(e);
  if (body.held) { body.x = sx - dragOff[0]; body.y = sy - dragOff[1];
    trail.push([performance.now(), body.x, body.y]); if (trail.length > 6) trail.shift(); }
});
addEventListener('mousedown', (e) => {
  const [sx, sy] = toScreen(e);
  host.event({ kind: 'mousedown', x: Math.round(sx), y: Math.round(sy), inBody: inBody(e), button: e.button });
  if (!inBody(e)) return;
  body.held = true; body.vx = body.vy = 0; dragOff = [sx - body.x, sy - body.y]; trail = [];
  host.event({ kind: 'dragstart' });
});
addEventListener('mouseup', () => {
  if (!body.held) return;
  body.held = false;
  if (trail.length >= 2) { const a = trail[0], b = trail[trail.length - 1], dt = (b[0] - a[0]) / 1000 || 1;
    body.vx = (b[1] - a[1]) / dt; body.vy = (b[2] - a[2]) / dt; }
  host.event({ kind: 'dragend', vx: Math.round(body.vx), vy: Math.round(body.vy) });
});

function physics(dt) {
  if (body.held) { body.onGround = false; return; }
  const floor = SCREEN_H();
  body.vy += 2200 * dt;
  body.x += body.vx * dt; body.y += body.vy * dt;
  body.onGround = body.y >= floor;
  if (body.onGround) {
    body.y = floor; body.vy = Math.abs(body.vy) > 250 ? -body.vy * 0.3 : 0;
    body.vx *= Math.pow(0.02, dt);                        // ground friction
    if (!cfg.still && Math.abs(body.vx) < 70) body.vx = (body.facing || 1) * 70;   // keep walking
  }
  const half = CW / 2;
  if (body.x < half) { body.x = half; body.vx = Math.abs(body.vx); }
  if (body.x > SCREEN_W() - half) { body.x = SCREEN_W() - half; body.vx = -Math.abs(body.vx); }
  if (Math.abs(body.vx) > 5) body.facing = Math.sign(body.vx);
}

// --- procedural pose (stand-in for real clips in Phase 1) ---
let blinkT = 2, phase = 0, yaw = 0;
function pose(dt, t) {
  const walking = body.onGround && Math.abs(body.vx) > 20 && !body.held;
  phase += dt * (walking ? Math.abs(body.vx) / 22 : 0);
  const sw = walking ? Math.sin(phase) : 0;
  const breathe = Math.sin(t * 2.1) * 0.02;
  const targetYaw = walking ? body.facing * 0.9 : 0;
  yaw += (targetYaw - yaw) * Math.min(1, dt * 6);
  vrm.scene.rotation.y = yaw;
  bones.leftUpperArm.rotation.set(0, 0, -1.2 + breathe - (body.held ? 0.9 : 0));
  bones.rightUpperArm.rotation.set(0, 0, 1.2 - breathe + (body.held ? 0.9 : 0));
  bones.leftUpperArm.rotation.x = -sw * 0.45; bones.rightUpperArm.rotation.x = sw * 0.45;
  bones.leftLowerArm.rotation.set(0, -0.15, 0); bones.rightLowerArm.rotation.set(0, 0.15, 0);
  bones.leftUpperLeg.rotation.x = sw * 0.5 + (body.held ? 0.25 : 0);
  bones.rightUpperLeg.rotation.x = -sw * 0.5 - (body.held ? 0.15 : 0);
  bones.leftLowerLeg.rotation.x = Math.max(0, -Math.sin(phase - 0.6)) * (walking ? 0.7 : 0) + (body.held ? 0.3 : 0);
  bones.rightLowerLeg.rotation.x = Math.max(0, Math.sin(phase - 0.6)) * (walking ? 0.7 : 0) + (body.held ? 0.3 : 0);
  bones.spine.rotation.set(breathe, 0, 0);
  bones.head.rotation.set(Math.sin(t * 0.7) * 0.04, Math.sin(t * 0.43) * 0.12, 0);
  bones.hips.position.y = HIPS_REST_Y + (walking ? Math.abs(Math.cos(phase)) * 0.02 : 0);
  // blink
  blinkT -= dt;
  const b = blinkT < 0 ? Math.max(0, 1 - Math.abs(blinkT + 0.08) / 0.08) : 0;
  if (blinkT < -0.16) blinkT = 2 + Math.random() * 3;
  vrm.expressionManager?.setValue('blink', b);
  vrm.expressionManager?.setValue('happy', hovering || body.held ? 0.6 : 0);
}

// --- frame loop with cap + pacing stats ---
const target = cfg.fps > 0 ? 1000 / cfg.fps : 0;
let lastRaf = performance.now(), acc = 0, lastDraw = performance.now();
let intervals = [], rafCount = 0, statT = performance.now(), lastRectKey = '', cpuMs = [];
function sendStats(now) {
  const s = intervals.slice().sort((a, b) => a - b);
  const q = (p) => (s.length ? +s[Math.min(s.length - 1, Math.floor(p * s.length))].toFixed(2) : 0);
  const expected = target || q(0.5);
  const c = cpuMs.slice().sort((a, b) => a - b);
  const st = { fps: s.length, rafHz: rafCount, p50: q(0.5), p95: q(0.95), p99: q(0.99), max: q(1),
    late: s.filter((x) => x > expected * 1.5).length, cap: cfg.fps,
    jsMsP50: c.length ? +c[Math.floor(c.length / 2)].toFixed(2) : 0, calls: renderer.info.render.calls };
  host.stats(st);
  hud.textContent = `fps ${st.fps}  p99 ${st.p99}ms  late ${st.late}  js ${st.jsMsP50}ms  ${rendererName.slice(0, 40)}`;
  intervals = []; rafCount = 0; cpuMs = []; statT = now;
}

const clock = { t: 0 };
function frame(now) {
  requestAnimationFrame(frame);
  rafCount++;
  const dtRaf = now - lastRaf; lastRaf = now;
  if (target) { acc += dtRaf; if (acc < target - 1) { if (now - statT >= 1000) sendStats(now); return; }
    acc = Math.min(acc - target, target); }
  const a = performance.now();
  const dt = Math.min((now - lastDraw) / 1000, 0.05);
  intervals.push(now - lastDraw); lastDraw = now; clock.t += dt;

  physics(dt);
  pose(dt, clock.t);
  // World position follows the screen position so spring bones feel being walked/thrown.
  const wx = body.x / PPM, wy = (SCREEN_H() - body.y) / PPM;
  vrm.scene.position.set(wx, wy, 0);
  cam.position.set(wx, wy + CH / 2 / PPM - FEET_MARGIN / PPM, 5);
  vrm.update(dt);
  renderer.render(scene, cam);

  const r = rect();
  if (!BODY_SURFACE) {
    canvas.style.transform = `translate(${r.x}px, ${r.y}px)`;
    hud.style.transform = `translate(${Math.max(0, r.x)}px, ${Math.max(0, r.y - 22)}px)`;
  }
  const key = `${Math.round(r.x)},${Math.round(r.y)}`;
  if (key !== lastRectKey) { lastRectKey = key; host.bodyRect(r); }
  cpuMs.push(performance.now() - a);
  if (now - statT >= 1000) sendStats(now);
}
requestAnimationFrame(frame);
