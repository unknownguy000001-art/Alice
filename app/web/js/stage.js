// The stage: renderer, lights, camera, the canvas (its size, its place on the screen, her input box), Big Screen, pictures of her.
import * as THREE from 'three';
import { send } from './bridge.js';
import { G, canvas } from './state.js';
import { applyMetrics } from './wear.js';
import { BOUND_BONES } from './stats.js';

export const renderer = new THREE.WebGLRenderer({ canvas, alpha: true, premultipliedAlpha: true,
  antialias: G.S.render.antialias, powerPreference: 'low-power' });
renderer.setClearColor(0x000000, 0);
renderer.outputColorSpace = THREE.SRGBColorSpace;
const gl = renderer.getContext();
const dbg = gl.getExtension('WEBGL_debug_renderer_info');
const rendererName = dbg ? gl.getParameter(dbg.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER);
send('evt', { kind: 'webgl', renderer: rendererName, dpr: devicePixelRatio, css: [innerWidth, innerHeight] });

export const scene = new THREE.Scene();
const ambient = new THREE.AmbientLight(0xffffff, 1.2);
 scene.add(ambient);
const sun = new THREE.DirectionalLight(0xffffff, 2.2);
 sun.position.set(1, 2, 3);
 scene.add(sun);
// Lights ([look]; Mate Engine's light settings and day/night): brightness, a colour, and optionally the time of
// day: daylight, a warm evening, a dim blue night, a soft dawn (checked once a minute).
const DAY = [[0, '#a9b6ff', 0.72], [5.5, '#a9b6ff', 0.72], [7, '#ffe2c4', 0.92], [8.5, '#ffffff', 1], [17, '#ffffff', 1],
  [19, '#ffcf9e', 0.95], [21, '#c9c4ff', 0.82], [23, '#a9b6ff', 0.72], [24, '#a9b6ff', 0.72]];
const _lc = new THREE.Color(), _lc2 = new THREE.Color();
export function applyLights() {
  const L = G.S.look || {};
  let k = 1; _lc.set(L.light_color || '#ffffff');
  if (L.day_night) {
    const d = new Date(), h = d.getHours() + d.getMinutes() / 60;
    let i = 0; while (i < DAY.length - 2 && h >= DAY[i + 1][0]) i++;
    const [h0, c0, k0] = DAY[i], [h1, c1, k1] = DAY[i + 1], f = (h - h0) / Math.max(1e-6, h1 - h0);
    _lc2.set(c0).lerp(new THREE.Color(c1), f); _lc.multiply(_lc2); k = k0 + (k1 - k0) * f;
  }
  const b = (L.light ?? 1) * k;
  ambient.color.copy(_lc); ambient.intensity = 1.2 * b * (L.ambient ?? 1);
  sun.color.copy(_lc); sun.intensity = 2.2 * b;
}
setInterval(() => { if (G.S.look?.day_night) { applyLights(); G.sched.wake(); } }, 60000);
export const cam = new THREE.OrthographicCamera(-1, 1, 1, -1, 0.1, 20);
applyLights();
// --- Big Screen (Mate Engine's): she fills the screen, framed on her head and upper body, and keeps looking at
// you; the screen saver is the same with its own clips and ends at any input. Physics and the brain wait.
export const big = { on: false, saver: false, cx: null, cy: 0, timer: 0 };
export function setBig(on, saver = false) {
  if (on === big.on && (!on || saver === big.saver)) return;
  canvas.style.transition = 'opacity 0.45s'; canvas.style.opacity = '0';           // a fade (Mate Engine: 1 s)
  clearTimeout(big.timer);
  big.timer = setTimeout(() => {
    big.on = on; big.saver = on && saver; big.cx = null;
    if (on) { G.body.stopWalking(); G.talk.clear(); if (G.hands.active) G.hands.letGo(null); G.anim.endShot(0.3); }
    layout();
    setTimeout(() => { canvas.style.opacity = '1'; }, 60);
    G.lastActivity = performance.now(); G.sched.wake();
    send('evt', { kind: 'bigscreen', on, saver: big.saver });
  }, 460);
  G.sched.wake();
}
// Big Screen camera: 55% of her height fills the screen height, her head near the top; it follows her head
// slowly. Her input box is her projected bones (her lower part runs off the bottom of the screen).
const _bv = new THREE.Vector3();
export function bigFrame(dt) {
  const k = G.S.avatar.chibi ? CHIBI_BODY : 1;
  const head = G.av.vrm.humanoid.getNormalizedBoneNode('head'); head.getWorldPosition(_bv);
  const ppm = G.world.h / (G.av.height * 0.55 * k), top = _bv.y + G.av.headTop * headScale() * k + 0.04;
  const tx = _bv.x, ty = top - G.world.h / 2 / ppm;
  if (big.cx === null) { big.cx = tx; big.cy = ty; }
  big.cx += (tx - big.cx) * Math.min(1, dt * 1.5); big.cy += (ty - big.cy) * Math.min(1, dt * 1.5);
  cam.left = -G.world.w / 2 / ppm; cam.right = G.world.w / 2 / ppm; cam.top = G.world.h / 2 / ppm; cam.bottom = -G.world.h / 2 / ppm;
  cam.updateProjectionMatrix();
  cam.position.set(big.cx, big.cy, 5);
  renderer.render(scene, cam);
  canvas.style.transform = 'translate(0px, 0px)';
  let x1 = Infinity, y1 = Infinity, x2 = -Infinity;
  for (const b of BOUND_BONES) {
    const n = G.av.vrm.humanoid.getRawBoneNode(b); if (!n) continue;
    n.getWorldPosition(_bv);
    const sx = (_bv.x - big.cx) * ppm + G.world.w / 2, sy = G.world.h / 2 - (_bv.y - big.cy) * ppm;
    x1 = Math.min(x1, sx); x2 = Math.max(x2, sx); y1 = Math.min(y1, sy);
  }
  const pad = G.world.h * 0.12;
  const r = { x: Math.max(0, Math.floor(x1 - pad)), y: Math.max(0, Math.floor(y1 - pad * 1.5)) };
  r.width = Math.min(G.world.w, Math.ceil(x2 + pad)) - r.x; r.height = G.world.h - r.y;
  if (r.x !== G.rect.x || r.y !== G.rect.y || r.width !== G.rect.width || r.height !== G.rect.height) { G.rect = r; send('rect', G.rect); }
  if (G.pictureWanted) takePicture();
}

// Mate Engine's chibi mode: the body at 0.6 of its size with the head twice as big (feet stay on the ground).
const CHIBI_BODY = 0.6, CHIBI_HEAD = 2;
export const headScale = () => (G.S.avatar.chibi ? CHIBI_HEAD : 1);

// The canvas itself changes only together with the next picture of her (fitCanvas, in the frame): its size on the page
// at once, its drawing buffer (a lot of GPU memory, and every new one is extra until the old one is given back) once
// her size has stopped changing for BUFFER_MS. While it goes on changing (the wheel turned notch by notch) there is a
// new one at most every BUFFER_GAP ms: an old one is given back only 2 to 4 s later. Meanwhile her picture is
// stretched to the new size.
// `resizing`: the mouse wheel or the Size slider is at work; the canvas then grows and shrinks about the point that
// holds her (holdPoint), so that she stays put even if the page shows the new canvas size a frame before the picture.
export const BUFFER_MS = 200, BUFFER_GAP = 3000;
export const buf = { due: 1, timer: 0, css: '', made: 0, at: -1e9 };
G.rescaled = false;                                  // her size changed since the last frame (springStep)
G.drawn = false;                                     // while paused, the picture after a change of size (or the first after a crash) is still drawn
export function holdPoint() {
  const hangs = G.body.state === 'hang' || G.body.state === 'pull';
  return [G.body.x + G.body.lag[0], hangs ? G.ledge.edge : G.body.y + G.body.lag[1]];   // her hands on the edge, or her feet / seat
}
export function layout(resizing = false) {
  const hs = headScale(), was = [G.CW, G.CH];
  G.PPM = G.S.avatar.height * (G.S.avatar.chibi ? CHIBI_BODY : 1) / G.av.height;
  G.H = Math.round(G.PPM * (G.av.height + (hs - 1) * G.av.headTop));          // her real height, big head included
  G.av.vrm.humanoid.getRawBoneNode('head')?.scale.setScalar(hs);
  // Big enough for any pose (arms up when hanging: ~1.3 H; arms out: ~1.1 H wide); it follows her body.
  // Big Screen: the whole screen (the camera frames her head and upper body, see bigFrame).
  G.CW = big.on ? G.world.w : Math.round(G.H * 1.3); G.CH = big.on ? G.world.h : Math.round(G.H * 1.6);
  cam.left = -G.CW / 2 / G.PPM; cam.right = G.CW / 2 / G.PPM; cam.top = G.CH / 2 / G.PPM; cam.bottom = -G.CH / 2 / G.PPM;
  cam.updateProjectionMatrix();
  if (resizing && G.canvasAt && !big.on) {
    const [hx, hy] = holdPoint();
    G.canvasAt = [hx - (hx - G.canvasAt[0]) * G.CW / was[0], hy - (hy - G.canvasAt[1]) * G.CH / was[1]];
  } else G.canvasAt = null;
  G.rescaled = true; G.drawn = false;
  clearTimeout(buf.timer);
  if (!resizing || buf.due === 1) buf.due = 1;         // with the next frame
  else {
    const now = performance.now();
    buf.due = Math.max(now + BUFFER_MS, buf.at + BUFFER_GAP);
    buf.timer = setTimeout(() => G.sched.wake(), buf.due - now + 5);
  }
  if (G.body) applyMetrics();
}
// In the frame, just before she is drawn: a new buffer is empty until then.
export function fitCanvas() {
  const css = `${G.CW} ${G.CH}`;
  if (css !== buf.css) { buf.css = css; canvas.style.width = G.CW + 'px'; canvas.style.height = G.CH + 'px'; }
  if (!buf.due || performance.now() < buf.due) return;
  buf.due = 0;
  if (G.canvasAt) G.canvasAt = G.canvasAt.map(Math.round);
  const pr = G.S.render.pixel_ratio || devicePixelRatio;
  if (canvas.width === Math.floor(G.CW * pr) && canvas.height === Math.floor(G.CH * pr) && renderer.getPixelRatio() === pr) return;
  renderer.setDrawingBufferSize(G.CW, G.CH, pr); buf.made++; buf.at = performance.now();
}

// Keep the canvas still while her box stays well inside it; re-centre it on her when she nears an edge.
export function placeCanvas(b, follow = false) {
  const m = G.H * 0.12;
  if (G.canvasAt && !follow) {
    const [cx, cy] = G.canvasAt;
    if (b.x1 - m >= cx && b.x2 + m <= cx + G.CW && b.y1 - m >= cy && b.y2 + m * 0.5 <= cy + G.CH) return;
  }
  G.canvasAt = [Math.round((b.x1 + b.x2) / 2 - G.CW / 2), Math.round((b.y1 + b.y2) / 2 - G.CH / 2)];
}

// Input region: her posed box (+ padding), in logical px, kept inside the canvas.
export function updateRect(b, dy, cx, cy) {
  const px = G.H * 0.07, py = G.H * 0.03, grid = 4;               // padding; snap outward to a 4 px grid
  let x1 = Math.floor(Math.max(cx, b.x1 - px) / grid) * grid, x2 = Math.ceil(Math.min(cx + G.CW, b.x2 + px) / grid) * grid;
  const y1 = Math.floor(Math.max(cy, b.y1 - py) / grid) * grid, y2 = Math.ceil(Math.min(cy + G.CH, Math.max(b.y2, G.body.state === 'ground' && !G.brain.seat ? dy : b.y2) + py) / grid) * grid;
  if (G.brain.clip) {                                           // nothing to click behind the edge
    if (G.brain.clip.hide < 0) x1 = Math.max(x1, Math.floor(G.brain.clip.x)); else x2 = Math.min(x2, Math.ceil(G.brain.clip.x));
    if (x2 < x1) x2 = x1;
  }
  if (x1 !== G.rect.x || y1 !== G.rect.y || x2 - x1 !== G.rect.width || y2 - y1 !== G.rect.height) {
    G.rect = { x: x1, y: y1, width: x2 - x1, height: y2 - y1 };
    send('rect', G.rect);
  }
  G.body.extentUp = G.body.y - y1;
}

// "Take a picture of her" (tray / right-click): the canvas copied right after it was drawn (the WebGL picture
// is only readable in the same task), cropped to her silhouette, as a transparent PNG; the host saves it to
// Pictures/Alice.
G.pictureWanted = false;
export function takePicture() {
  G.pictureWanted = false;
  const W = canvas.width, Hc = canvas.height;
  const c2 = document.createElement('canvas'); c2.width = W; c2.height = Hc;
  const g = c2.getContext('2d');
  g.drawImage(canvas, 0, 0);
  // crop to what was drawn (her whole silhouette: hair, dress and all), plus a few pixels
  const a = g.getImageData(0, 0, W, Hc).data;
  let x1 = W, y1 = Hc, x2 = -1, y2 = -1;
  for (let y = 0; y < Hc; y++) for (let x = 0; x < W; x++) {
    if (a[(y * W + x) * 4 + 3] > 8) { if (x < x1) x1 = x; if (x > x2) x2 = x; if (y < y1) y1 = y; if (y > y2) y2 = y; }
  }
  if (x2 < 0) return;
  const pad = 4; x1 = Math.max(0, x1 - pad); y1 = Math.max(0, y1 - pad); x2 = Math.min(W - 1, x2 + pad); y2 = Math.min(Hc - 1, y2 + pad);
  const c3 = document.createElement('canvas'); c3.width = x2 - x1 + 1; c3.height = y2 - y1 + 1;
  c3.getContext('2d').drawImage(c2, x1, y1, c3.width, c3.height, 0, 0, c3.width, c3.height);
  send('picture', { data: c3.toDataURL('image/png'), w: c3.width, h: c3.height });
}

// A picture of her face for the Models tab, for a model whose file brings none: drawn in the moment she stands and looks
// this way with her eyes open, just before the normal picture of that frame replaces it on the canvas.
G.portraitOf = null; G.portraitAt = 0;
export function portrait(now) {
  const calm = G.body.state === 'ground' && !G.brain.asleep && !G.anim.fading && Math.abs(G.anim.yaw) < 0.2 && !G.anim.blinking && G.panel.rel(G.wearing) === G.portraitOf && now - G.portraitAt > 1200;
  if (!calm) return;
  const path = G.portraitOf; G.portraitOf = null;
  const p = G.av.vrm.humanoid.getNormalizedBoneNode('head').getWorldPosition(new THREE.Vector3());
  const W = canvas.width, Hc = canvas.height, n = Math.min(W, Hc), half = Math.max(0.13, G.av.headTop * 0.85) * headScale() / n, N = 192;
  const was = [cam.left, cam.right, cam.top, cam.bottom, cam.position.clone()];
  [cam.left, cam.right, cam.top, cam.bottom] = [-W * half, W * half, Hc * half, -Hc * half]; cam.updateProjectionMatrix();
  cam.position.set(p.x, p.y + G.av.headTop * 0.36 * headScale(), 5);
  renderer.render(scene, cam);
  const c = document.createElement('canvas'); c.width = c.height = N;
  const g = c.getContext('2d'); g.imageSmoothingQuality = 'high';
  g.drawImage(canvas, (W - n) / 2, (Hc - n) / 2, n, n, 0, 0, N, N);
  [cam.left, cam.right, cam.top, cam.bottom] = was; cam.position.copy(was[4]); cam.updateProjectionMatrix();
  send('portrait', { path, data: c.toDataURL('image/png') });
}
