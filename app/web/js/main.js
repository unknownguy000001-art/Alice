// Alice overlay page. The GTK host gives us a transparent, full-screen layer surface (logical px);
// we draw her on a body-sized canvas moved with a CSS transform and report her body box, which the
// host makes the surface's input region (clicks elsewhere pass through to the desktop).
import * as THREE from 'three';
import { boot, send, on } from './bridge.js';
import { loadAvatar, disposeAvatar } from './avatar.js';
import { Animator } from './motion.js';
import { Body } from './physics.js';
import { Scheduler } from './scheduler.js';
import { Wander } from './behavior.js';

let S = boot.settings;
const canvas = document.getElementById('c');
const hud = document.getElementById('hud');

const renderer = new THREE.WebGLRenderer({ canvas, alpha: true, premultipliedAlpha: true,
  antialias: S.render.antialias, powerPreference: 'low-power' });
renderer.setClearColor(0x000000, 0);
renderer.outputColorSpace = THREE.SRGBColorSpace;
const gl = renderer.getContext();
const dbg = gl.getExtension('WEBGL_debug_renderer_info');
const rendererName = dbg ? gl.getParameter(dbg.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER);
send('evt', { kind: 'webgl', renderer: rendererName, dpr: devicePixelRatio, css: [innerWidth, innerHeight] });

const scene = new THREE.Scene();
scene.add(new THREE.AmbientLight(0xffffff, 1.2));
const sun = new THREE.DirectionalLight(0xffffff, 2.2); sun.position.set(1, 2, 3); scene.add(sun);
const cam = new THREE.OrthographicCamera(-1, 1, 1, -1, 0.1, 20);
const sched = new Scheduler(frame);
let rect = { x: 0, y: 0, width: 0, height: 0 };        // her input box, logical px

// --- avatar + sizes ---
let av = null, anim = null;
let H = 0, PPM = 0, CW = 0, CH = 0, FEET = 0;            // her height px, px per metre, canvas size, feet margin
function layout() {
  H = S.avatar.height;
  PPM = H / av.height;
  CW = Math.round(H * 0.95); CH = Math.round(H * 1.22); FEET = Math.round(H * 0.04);
  canvas.style.width = CW + 'px'; canvas.style.height = CH + 'px';
  renderer.setPixelRatio(S.render.pixel_ratio || devicePixelRatio);
  renderer.setSize(CW, CH, false);
  cam.left = -CW / 2 / PPM; cam.right = CW / 2 / PPM; cam.top = CH / 2 / PPM; cam.bottom = -CH / 2 / PPM;
  cam.updateProjectionMatrix();
}

async function setModel(url) {
  const next = await loadAvatar(url);
  if (av) disposeAvatar(av.vrm);
  av = next; anim = new Animator(av.vrm);
  scene.add(av.vrm.scene);
  layout();
  send('evt', { kind: 'model', url, ...av.info });
}

const world = { w: innerWidth, h: innerHeight, top: 0, platforms: [] };
await setModel(boot.model);
const body = new Body(S, H);
const wander = new Wander(S);
body.setWorld(world);
body.place(world.w * S.avatar.start_x, world.h);
body.state = 'ground'; body.platform = 'floor';

// --- state for the frame policy ---
let paused = false, hidden = false, screencast = false;
let lastActivity = performance.now();        // last time anything moved / changed
let hovering = false;
const moods = [];                            // [{at, name, value}] expression changes scheduled ahead
function mood(name, value, holdMs = 0, after = 0) {
  anim.setExpression(name, value);
  if (holdMs) moods.push({ at: performance.now() + holdMs, name, value: after });
}

// --- input: drag, throw, poke, hover ---
let press = null;                             // {x, y, t} while the button is down on her
let lastMouse = 0;                            // time of the last mouse event (stale-press guard)
const logMouse = () => S.debug.log_mouse;
const inBody = (x, y) => x >= rect.x && x <= rect.x + rect.width && y >= rect.y && y <= rect.y + rect.height;

addEventListener('mousemove', (e) => {
  const x = e.clientX, y = e.clientY, inside = inBody(x, y);
  lastMouse = performance.now();
  if (logMouse()) send('evt', { kind: 'mousemove', x, y, inBody: inside });
  if (press && body.state !== 'held' && (Math.hypot(x - press.x, y - press.y) > 6 || performance.now() - press.t > 220)) {
    body.grabAt(press.x, press.y); wander.reset(performance.now());
    send('evt', { kind: 'dragstart' });
    mood('surprised', 0.35); mood('happy', 0.3);
  }
  if (body.state === 'held') { body.dragTo(x, y); sched.wake(); }
  if (inside !== hovering) { hovering = inside; mood('happy', inside ? 0.45 : 0); sched.wake(); }
});
addEventListener('mousedown', (e) => {
  const x = e.clientX, y = e.clientY, inside = inBody(x, y);
  send('evt', { kind: 'mousedown', x, y, inBody: inside, button: e.button });
  if (!inside || e.button !== 0) return;
  press = { x, y, t: performance.now() }; lastMouse = press.t;
});
addEventListener('mouseup', () => endPress(true));
function endPress(poke) {
  if (!press) return;
  press = null;
  if (body.state === 'held') {
    body.release();
    const sp = Math.hypot(body.vx, body.vy);
    send('evt', { kind: 'dragend', vx: Math.round(body.vx), vy: Math.round(body.vy) });
    mood('happy', 0); mood('surprised', sp > 600 ? 0.8 : 0.3);
  } else if (poke) {
    // a click without a drag: poke
    send('evt', { kind: 'poke' });
    anim.trigger('poke'); body.hop(260); wander.reset(performance.now());
    mood('surprised', 1, 700, 0);
  }
  sched.wake();
}
// The pointer left her input box (WebKit may report either event).
function pointerLeft() { if (hovering && body.state !== 'held') { hovering = false; mood('happy', 0); sched.wake(); } }
document.documentElement.addEventListener('mouseleave', pointerLeft);
addEventListener('mouseout', (e) => { if (!e.relatedTarget) pointerLeft(); });

// --- host messages ---
on('world', (m) => {
  Object.assign(world, m.world);
  body.setWorld(world);
  sched.wake();
});
on('screencast', (m) => { screencast = !!m.active; });
on('settings', async (m) => {
  const old = S; S = m.settings;
  wander.configure(S);
  hud.hidden = !S.debug.hud;
  if (old.avatar.model !== S.avatar.model || m.model !== boot.model) { boot.model = m.model; await setModel(m.model); }
  else if (old.avatar.height !== S.avatar.height || old.render.pixel_ratio !== S.render.pixel_ratio) layout();
  body.configure(S, H);
  lastActivity = performance.now(); sched.wake();
});
on('command', (m) => {
  if (m.name === 'pause') { paused = true; body.walkDir = 0; }
  else if (m.name === 'resume') { paused = false; lastActivity = performance.now(); }
  else if (m.name === 'hidden') hidden = true;
  else if (m.name === 'shown') { hidden = false; lastActivity = performance.now(); }
  else if (m.name === 'reset') { body.place(world.w * S.avatar.start_x, world.top + H + 10); lastActivity = performance.now(); }
  send('evt', { kind: 'command', name: m.name });
  sched.wake();
});

// --- frame ---
let lastFrame = performance.now(), simT = 0, walkPhase = 0, swing = 0, swingV = 0, prevX = body.x;
const stats = { frames: 0, intervals: [], js: [], modes: {}, lastPlan: '' };
const wp = new THREE.Vector3();
const BOUND_BONES = ['head', 'neck', 'hips', 'leftHand', 'rightHand', 'leftLowerArm', 'rightLowerArm',
  'leftFoot', 'rightFoot', 'leftLowerLeg', 'rightLowerLeg', 'leftUpperArm', 'rightUpperArm'];

function frame(now, src) {
  const t0 = performance.now();
  const rawDt = (now - lastFrame) / 1000;
  lastFrame = now;
  if (paused || hidden) { sched.set('none', 0); return; }
  const dt = Math.min(rawDt, 0.25);

  // moods scheduled to change
  for (let i = moods.length - 1; i >= 0; i--) if (now >= moods[i].at) { anim.setExpression(moods[i].name, moods[i].value); moods.splice(i, 1); }

  // behaviour + physics (fixed substeps so a long timer frame stays stable)
  wander.update(now, body);
  const wasState = body.state;
  let left = Math.min(rawDt, 0.1);
  while (left > 1e-6) { const h = Math.min(left, 1 / 120); body.step(h); left -= h; }
  for (const ev of body.events) onBodyEvent(ev);
  body.events.length = 0;

  // animation state
  const walking = body.state === 'ground' && (body.walkDir !== 0 || Math.abs(body.vx) > 25);
  if (body.state === 'held') anim.play('held', 0.15);
  else if (body.state === 'air') anim.play('fall', wasState === 'held' ? 0.12 : 0.2);
  else if (walking) anim.play('walk', 0.3);
  else anim.play('idle', 0.35);
  if (walking) walkPhase += Math.abs(body.vx) * dt / (H * 0.36) * Math.PI;
  // held: swing like a pendulum against the drag direction
  const dragVx = (body.x - prevX) / Math.max(dt, 1e-3); prevX = body.x;
  const swingTarget = body.state === 'held' ? Math.max(-0.6, Math.min(0.6, -dragVx / 1600)) : 0;
  for (let h = dt; h > 1e-6; h -= 1 / 60) { const k = Math.min(h, 1 / 60); swingV += ((swingTarget - swing) * 60 - swingV * 9) * k; swing += swingV * k; }
  if (Math.abs(swing) < 1e-3 && Math.abs(swingV) < 1e-3) swing = swingV = 0;
  simT += dt;
  anim.update(dt, { t: simT, walkPhase, vx: body.vx, vy: body.vy, swing, walking, facing: body.facing });

  // place model + camera; world position follows the screen so spring bones feel the motion
  const dx = body.x + body.lag[0], dy = body.y + body.lag[1];
  const wx = dx / PPM, wy = (world.h - dy) / PPM;
  av.vrm.scene.position.set(wx, wy, 0);
  cam.position.set(wx, wy + (CH / 2 - FEET) / PPM, 5);
  av.vrm.update(Math.min(dt, 1 / 30));
  renderer.render(scene, cam);
  const cx = Math.round(dx - CW / 2), cy = Math.round(dy - CH + FEET);
  canvas.style.transform = `translate(${cx}px, ${cy}px)`;
  updateRect(dx, dy, wx, wy, cx, cy);
  if (!hud.hidden) hud.style.transform = `translate(${Math.max(0, cx)}px, ${Math.max(0, cy - 4)}px)`;

  // A release we never saw (shouldn't happen with Wayland's implicit grab): don't stay "pressed" forever.
  if (press && now - lastMouse > (body.state === 'held' ? 8000 : 2000)) endPress(false);

  // --- frame policy ---
  const moving = body.moving || swing !== 0 || press !== null;
  if (moving || anim.busy || hovering) lastActivity = now;
  const R = S.render;
  let kind, fps, wait = Infinity;
  if (body.state !== 'ground' || body.lag[0] || body.lag[1] || swing !== 0 || anim.shots.length) {
    kind = 'raf'; fps = R.fps_active;
  } else if (walking || anim.layers.length > 1) {          // walking, or fading between idle and walk
    kind = 'raf'; fps = R.fps_walk;
  } else if (anim.busy || anim.blinking || now - lastActivity < R.settle * 1000) {
    kind = 'timer'; fps = 30;                         // blink, expression fade, hair settling
  } else if (now - lastActivity < R.rest_after * 1000) {
    kind = 'timer'; fps = R.fps_idle;
  } else {
    kind = 'timer'; fps = R.fps_rest;
    wait = Math.min(anim.nextBlinkIn * 1000, wander.nextInMs(now));
  }
  if (kind === 'timer') wait = Math.min(wait, anim.nextBlinkIn * 1000 + 1, wander.nextInMs(now) + 1);
  if (screencast) fps = Math.min(fps, R.fps_screencast);
  sched.set(kind, fps, wait);

  // stats
  const mode = kind === 'raf' ? `raf${fps}` : `t${fps}`;
  stats.frames++; stats.modes[mode] = (stats.modes[mode] || 0) + 1;
  stats.intervals.push(rawDt * 1000); stats.js.push(performance.now() - t0);
  stats.lastPlan = mode; stats.lastKind = kind; stats.lastFps = fps;
}

function onBodyEvent(ev) {
  if (ev.kind === 'land') {
    if (ev.impact > 150) anim.trigger('land', Math.max(0.25, ev.impact / 1400));
    mood('surprised', 0); wander.reset(performance.now());
  } else if (ev.kind === 'bounce') {
    anim.trigger('land', Math.max(0.3, ev.impact / 1600));
  } else if (ev.kind === 'fall') {
    mood('surprised', 0.6);
  }
  send('evt', { kind: ev.kind, ...ev });
}

// Input region: a box around her posed bones (tighter than the canvas), in logical px.
function updateRect(dx, dy, wx, wy, cx, cy) {
  let x1 = Infinity, y1 = Infinity, x2 = -Infinity, y2 = -Infinity;
  for (const b of BOUND_BONES) {
    const n = av.vrm.humanoid.getRawBoneNode(b); if (!n) continue;
    n.getWorldPosition(wp);
    const sx = dx + (wp.x - wx) * PPM, sy = dy - (wp.y - wy) * PPM;
    if (sx < x1) x1 = sx; if (sx > x2) x2 = sx; if (sy < y1) y1 = sy; if (sy > y2) y2 = sy;
    if (b === 'head') { const top = sy - av.headTop * PPM; if (top < y1) y1 = top; }
  }
  const px = H * 0.07, py = H * 0.03, G = 4;               // padding; snap outward to a 4 px grid
  x1 = Math.floor(Math.max(cx, x1 - px) / G) * G; x2 = Math.ceil(Math.min(cx + CW, x2 + px) / G) * G;
  y1 = Math.floor(Math.max(cy, y1 - py) / G) * G; y2 = Math.ceil(Math.min(cy + CH, Math.max(y2, dy) + py) / G) * G;
  if (x1 !== rect.x || y1 !== rect.y || x2 - x1 !== rect.width || y2 - y1 !== rect.height) {
    rect = { x: x1, y: y1, width: x2 - x1, height: y2 - y1 };
    send('rect', rect);
  }
  body.extentUp = dy - y1;
}

// --- stats, once a second (no rendering of its own) ---
setInterval(() => {
  const s = stats.intervals.slice().sort((a, b) => a - b), j = stats.js.slice().sort((a, b) => a - b);
  const q = (arr, p) => (arr.length ? +arr[Math.min(arr.length - 1, Math.floor(p * arr.length))].toFixed(2) : 0);
  const expected = stats.lastKind === 'raf' ? 1000 / Math.min(stats.lastFps, sched.rafHz || 72) : 0;
  const st = { fps: stats.frames, mode: stats.lastPlan, modes: stats.modes, rafHz: Math.round(sched.rafHz),
    p50: q(s, 0.5), p99: q(s, 0.99), late: expected ? s.filter((x) => x > expected * 1.5).length : 0,
    timerLate: sched.lateMs ? q(sched.lateMs.sort((a, b) => a - b), 0.5) : 0, jsMsP50: q(j, 0.5), calls: renderer.info.render.calls, state: body.state, screencast };
  if (stats.frames || S.debug.hud) send('stats', st);
  if (!hud.hidden) hud.textContent = `${st.mode} fps ${st.fps} p99 ${st.p99} late ${st.late} js ${st.jsMsP50}ms ${body.state}`;
  sched.lateMs = []; stats.frames = 0; stats.intervals = []; stats.js = []; stats.modes = {};
}, 1000);

hud.hidden = !S.debug.hud;
send('ready', { w: innerWidth, h: innerHeight, dpr: devicePixelRatio });
sched.wake();
