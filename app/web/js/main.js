// Alice overlay page. The GTK host gives us a transparent, full-screen layer surface (logical px);
// we draw her on a canvas moved with a CSS transform and report her body box, which the host makes
// the surface's input region (clicks elsewhere pass through to the desktop).
import * as THREE from 'three';
import { boot, send, on } from './bridge.js';
import { loadAvatar, disposeAvatar } from './avatar.js';
import { Animator } from './motion.js';
import { Body } from './physics.js';
import { Scheduler } from './scheduler.js';
import { Brain } from './brain.js';

let S = boot.settings;
const ROOT = new URL('../../', location.href);          // repo root (index.html is app/web/index.html)
const canvas = document.getElementById('c');
const hud = document.getElementById('hud');
const bubble = document.getElementById('bubble');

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

// --- clip map (state -> files) ---
let animDefs = { states: {} };
try { animDefs = await (await fetch(new URL('app/defaults/animations.json', ROOT))).json(); }
catch (e) { send('error', { where: 'animations.json', msg: String(e) }); }

// --- avatar + sizes ---
let av = null, anim = null;
let H = 0, PPM = 0, CW = 0, CH = 0;                      // her height px, px per metre, canvas size
let canvasAt = null;                                     // [x, y] of the canvas's top-left, logical px
function layout() {
  H = S.avatar.height;
  PPM = H / av.height;
  // Big enough for any pose (arms up when hanging: ~1.3 H; arms out: ~1.1 H wide); it follows her body.
  CW = Math.round(H * 1.3); CH = Math.round(H * 1.6);
  canvas.style.width = CW + 'px'; canvas.style.height = CH + 'px';
  renderer.setPixelRatio(S.render.pixel_ratio || devicePixelRatio);
  renderer.setSize(CW, CH, false);
  cam.left = -CW / 2 / PPM; cam.right = CW / 2 / PPM; cam.top = CH / 2 / PPM; cam.bottom = -CH / 2 / PPM;
  cam.updateProjectionMatrix();
  canvasAt = null;
  if (body) applyMetrics();
}

async function setModel(url) {
  const next = await loadAvatar(url);
  if (av) { anim?.dispose(); disposeAvatar(av.vrm); }
  av = next;
  anim = new Animator(av.vrm, (k, d) => send('evt', { kind: k, ...d }));
  scene.add(av.root);
  layout();
  send('evt', { kind: 'model', url, ...av.info });
  const a = anim, t0 = performance.now();
  a.load(animDefs, ROOT).then((r) => {
    if (a !== anim) return;                              // the model changed meanwhile
    applyMetrics();
    send('evt', { kind: 'clips', ms: Math.round(performance.now() - t0), loaded: r.loaded, missing: r.missing,
      metrics: Object.fromEntries(Object.entries(a.metrics).map(([k, v]) => [k, +v.toFixed(3)])) });
    sched.wake();
  });
  if (brain) brain.api.anim = anim;
}

// sizes measured from the clips -> physics
function applyMetrics() {
  const m = anim.metrics;
  body.hangReach = (m.hangReach || av.height * 1.25) * PPM - H * 0.03;   // hands just over the edge
  const natural = (m.walkSpeed || 0.8) * PPM;                          // px/s at the clip's own pace
  const want = S.behavior.walk_speed > 0 ? S.behavior.walk_speed : natural;
  anim.walkPace = Math.max(0.6, Math.min(1.5, want / natural));
  body.walkSpeed = natural * anim.walkPace;
}

const world = { w: innerWidth, h: innerHeight, top: 0, platforms: [] };
let body = null, brain = null;
await setModel(boot.model);
body = new Body(S, H);
applyMetrics();
brain = new Brain(S, { body, anim, log: (k, d) => send('evt', { kind: k, ...d }) });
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
const inBody = (x, y) => x >= rect.x && x <= rect.x + rect.width && y >= rect.y && y <= rect.y + rect.height;

addEventListener('mousemove', (e) => {
  const x = e.clientX, y = e.clientY, inside = inBody(x, y);
  lastMouse = performance.now();
  if (S.debug.log_mouse) send('evt', { kind: 'mousemove', x, y, inBody: inside });
  if (press && body.state !== 'held' && (Math.hypot(x - press.x, y - press.y) > 6 || performance.now() - press.t > 220)) {
    body.grabAt(press.x, press.y);
    brain.onEvent({ kind: 'dragstart' });
    send('evt', { kind: 'dragstart' });
    mood('surprised', 0.35); mood('happy', 0.3);
  }
  if (body.state === 'held') { body.dragTo(x, y); sched.wake(); }
  if (inside !== hovering) { hovering = inside; mood('happy', inside && !brain.asleep ? 0.45 : 0); sched.wake(); }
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
    const wasAsleep = brain.asleep;
    send('evt', { kind: 'poke', asleep: wasAsleep });
    brain.onEvent({ kind: 'poke' });
    if (body.state === 'ground' && brain.pose === 'stand' && !wasAsleep) { anim.once('poke', { fade: 0.12, fadeOut: 0.5 }); body.hop(200); }
    else if (body.state === 'hang') anim.once('poke', { fade: 0.12 });
    mood('surprised', 1, wasAsleep ? 1500 : 900, 0);
  }
  sched.wake();
}
function pointerLeft() { if (hovering && body.state !== 'held') { hovering = false; mood('happy', 0); sched.wake(); } }
document.documentElement.addEventListener('mouseleave', pointerLeft);
addEventListener('mouseout', (e) => { if (!e.relatedTarget) pointerLeft(); });

// --- host messages ---
on('world', (m) => {
  Object.assign(world, m.world);
  body.setWorld(world);
  brain.onEvent({ kind: 'world', world });
  sched.wake();
});
on('screencast', (m) => { screencast = !!m.active; });
on('settings', async (m) => {
  const old = S; S = m.settings;
  brain.configure(S);
  hud.hidden = !S.debug.hud;
  if (m.model !== boot.model) { boot.model = m.model; await setModel(m.model); body.configure(S, H); }
  else if (old.avatar.height !== S.avatar.height || old.render.pixel_ratio !== S.render.pixel_ratio) layout();
  body.configure(S, H);
  applyMetrics();
  lastActivity = performance.now(); sched.wake();
});
on('command', (m) => {
  if (m.name === 'pause') { paused = true; body.stopWalking(); }
  else if (m.name === 'resume') { paused = false; lastActivity = performance.now(); }
  else if (m.name === 'hidden') hidden = true;
  else if (m.name === 'shown') { hidden = false; lastActivity = performance.now(); }
  else if (m.name === 'reset') { brain.abort('reset'); body.place(world.w * S.avatar.start_x, world.top + H + 10); lastActivity = performance.now(); }
  else if (m.name === 'do') brain.request(m.what);
  send('evt', { kind: 'command', name: m.name, what: m.what });
  sched.wake();
});

// --- frame ---
let lastFrame = performance.now(), swing = 0, swingV = 0, prevX = body.x;
const stats = { frames: 0, intervals: [], js: [], modes: {}, lastPlan: '' };
const wp = new THREE.Vector3();
const BOUND_BONES = ['head', 'neck', 'hips', 'leftHand', 'rightHand', 'leftLowerArm', 'rightLowerArm',
  'leftFoot', 'rightFoot', 'leftLowerLeg', 'rightLowerLeg', 'leftUpperArm', 'rightUpperArm'];
const ACTIVE_SHOTS = new Set(['land', 'land_hard', 'poke', 'crouch']);

// The animation loop for what her body and brain are doing.
function loopFor(walking) {
  switch (body.state) {
    case 'held': return 'held';
    case 'fly': return 'float';
    case 'climb': return 'climb';
    case 'hang': return 'hang';
    case 'air': return body.jumping ? 'jump' : 'fall';
  }
  if (walking) return 'walk';
  return brain.pose === 'stand' ? 'idle' : brain.pose;
}

function yawFor(state, walking) {
  const f = body.facing;
  if (walking) return 1.1 * f;
  switch (state) {
    case 'climb': return 1.4 * f;          // side-on, facing the wall
    case 'air': return (body.jumping ? 0.6 : 0.35) * f;
    case 'held': return 0.25 * f;
    case 'fly': return 0.45 * f;
  }
  return 0;
}

function frame(now) {
  const t0 = performance.now();
  const rawDt = (now - lastFrame) / 1000;
  lastFrame = now;
  if (paused || hidden) { sched.set('none', 0); return; }
  const dt = Math.min(rawDt, 0.25);

  for (let i = moods.length - 1; i >= 0; i--) if (now >= moods[i].at) { anim.setExpression(moods[i].name, moods[i].value); moods.splice(i, 1); }

  // brain + physics (fixed substeps so a long timer frame stays stable)
  brain.update(now);
  const wasState = body.state;
  let left = Math.min(rawDt, 0.1);
  while (left > 1e-6) { const h = Math.min(left, 1 / 120); body.step(h); left -= h; }
  for (const ev of body.events) onBodyEvent(ev);
  body.events.length = 0;

  // animation
  const walking = body.state === 'ground' && (body.walkDir !== 0 || Math.abs(body.vx) > 25);
  const loop = loopFor(walking);
  anim.play(loop, wasState === 'held' ? 0.15 : loop === 'walk' || anim.loopName === 'walk' ? 0.25 : 0.3);
  const dragVx = (body.x - prevX) / Math.max(dt, 1e-3); prevX = body.x;
  const swingTarget = body.state === 'held' ? Math.max(-0.6, Math.min(0.6, -dragVx / 1600)) : 0;
  for (let h = dt; h > 1e-6; h -= 1 / 60) { const k = Math.min(h, 1 / 60); swingV += ((swingTarget - swing) * 60 - swingV * 9) * k; swing += swingV * k; }
  if (Math.abs(swing) < 1e-3 && Math.abs(swingV) < 1e-3) swing = swingV = 0;
  anim.update(dt, { swing, yaw: yawFor(body.state, walking), breathe: true, sleepy: brain.asleep });

  // place the model; world position follows the screen so spring bones feel the motion
  const seated = body.state === 'ground' && (brain.seat === 'edge' || anim.shotName === 'stand_up');
  const drop = seated ? anim.seatDrop() * PPM : 0;
  const bob = body.state === 'fly' ? Math.sin(now / 1000 * 2.2) * H * 0.02 : 0;
  const dx = body.x + body.lag[0], dy = body.y + body.lag[1] + drop + bob;
  const wx = dx / PPM, wy = (world.h - dy) / PPM;
  av.root.position.set(wx, wy, 0);
  av.root.rotation.y = anim.yaw;
  av.vrm.update(Math.min(dt, 1 / 30));
  av.root.updateMatrixWorld(true);

  // her posed box on screen -> canvas placement (moves only when she nears its edge), camera, input box
  const box = boneBox(dx, dy, wx, wy);
  placeCanvas(box);
  const [cx, cy] = canvasAt;
  cam.position.set((cx + CW / 2) / PPM, (world.h - (cy + CH / 2)) / PPM, 5);
  renderer.render(scene, cam);
  canvas.style.transform = `translate(${cx}px, ${cy}px)`;
  updateRect(box, dy, cx, cy);
  updateBubble(box);
  if (!hud.hidden) hud.style.transform = `translate(${Math.max(0, box.x1)}px, ${Math.max(0, box.y1 - 18)}px)`;

  // A release we never saw (shouldn't happen with Wayland's implicit grab): don't stay "pressed" forever.
  if (press && now - lastMouse > (body.state === 'held' ? 8000 : 2000)) endPress(false);

  // --- frame policy ---
  const shot = anim.shotName;
  const moving = body.moving || swing !== 0 || press !== null;
  if (moving || anim.busy || hovering) lastActivity = now;      // a task that is only waiting is not activity
  const R = S.render, idleFor = now - lastActivity;
  let kind = 'timer', fps, wait = Infinity;
  if (body.state === 'air' || body.state === 'held' || body.lag[0] || body.lag[1] || swing !== 0 || ACTIVE_SHOTS.has(shot)) {
    kind = 'raf'; fps = R.fps_active;
  } else if (walking || body.state === 'climb' || body.state === 'fly' || anim.fading || shot) {
    kind = 'raf'; fps = shot === 'gesture' ? R.fps_gesture : R.fps_walk;
  } else if (body.state === 'hang') {
    kind = 'raf'; fps = R.fps_gesture;
  } else if (anim.busy || anim.blinking || idleFor < R.settle * 1000) {
    fps = 30;                                       // blink, expression fade, hair settling
  } else if (idleFor < R.rest_after * 1000) {
    fps = R.fps_idle;
  } else {
    fps = anim.timeScale > 0.01 ? 15 : brain.asleep ? R.fps_sleep : R.fps_rest;   // 15: the clip slowing to a stop
  }
  anim.rest(idleFor >= R.rest_after * 1000);
  if (kind === 'timer') wait = Math.min(anim.nextBlinkIn * 1000 + 1, brain.nextInMs(now) + 1);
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
    if (!ev.soft && ev.impact > 150 && brain.pose === 'stand') {
      anim.once(ev.impact > 1150 && anim.has('land_hard') ? 'land_hard' : 'land', { fade: 0.06, fadeOut: 0.4 });
    }
    mood('surprised', 0);
  } else if (ev.kind === 'bounce') {
    anim.once('land', { fade: 0.05, fadeOut: 0.2 });
  } else if (ev.kind === 'fall') {
    if (!brain.expectFall) mood('surprised', 0.6);
  } else if (ev.kind === 'jump' || ev.kind === 'takeoff') {
    mood('happy', 0.35, 1200, 0);
  }
  brain.onEvent(ev);
  send('evt', { kind: ev.kind, ...ev });
}

// Her posed body (bones + head top) in screen px.
function boneBox(dx, dy, wx, wy) {
  let x1 = Infinity, y1 = Infinity, x2 = -Infinity, y2 = -Infinity;
  for (const b of BOUND_BONES) {
    const n = av.vrm.humanoid.getRawBoneNode(b); if (!n) continue;
    n.getWorldPosition(wp);
    const sx = dx + (wp.x - wx) * PPM, sy = dy - (wp.y - wy) * PPM;
    if (sx < x1) x1 = sx; if (sx > x2) x2 = sx; if (sy < y1) y1 = sy; if (sy > y2) y2 = sy;
    if (b === 'head') { const top = sy - av.headTop * PPM; if (top < y1) y1 = top; }
  }
  return { x1, y1, x2, y2 };
}

// Keep the canvas still while her box stays well inside it; re-centre it on her when she nears an edge.
function placeCanvas(b) {
  const m = H * 0.12;
  if (canvasAt) {
    const [cx, cy] = canvasAt;
    if (b.x1 - m >= cx && b.x2 + m <= cx + CW && b.y1 - m >= cy && b.y2 + m * 0.5 <= cy + CH) return;
  }
  canvasAt = [Math.round((b.x1 + b.x2) / 2 - CW / 2), Math.round((b.y1 + b.y2) / 2 - CH / 2)];
}

// Input region: her posed box (+ padding), in logical px, kept inside the canvas.
function updateRect(b, dy, cx, cy) {
  const px = H * 0.07, py = H * 0.03, G = 4;               // padding; snap outward to a 4 px grid
  const x1 = Math.floor(Math.max(cx, b.x1 - px) / G) * G, x2 = Math.ceil(Math.min(cx + CW, b.x2 + px) / G) * G;
  const y1 = Math.floor(Math.max(cy, b.y1 - py) / G) * G, y2 = Math.ceil(Math.min(cy + CH, Math.max(b.y2, body.state === 'ground' && !brain.seat ? dy : b.y2) + py) / G) * G;
  if (x1 !== rect.x || y1 !== rect.y || x2 - x1 !== rect.width || y2 - y1 !== rect.height) {
    rect = { x: x1, y: y1, width: x2 - x1, height: y2 - y1 };
    send('rect', rect);
  }
  body.extentUp = body.y - y1;
}

// "z z z" while she sleeps (changes only on the slow rest frames)
let bubbleText = '';
function updateBubble(b) {
  const want = brain.asleep && anim.eyes > 0.9 ? ['z', 'z z', 'z z Z'][Math.floor(performance.now() / 1500) % 3] : '';
  if (want !== bubbleText) { bubbleText = want; bubble.textContent = want; bubble.hidden = !want; }
  if (want) bubble.style.transform = `translate(${Math.round(b.x2 - H * 0.05)}px, ${Math.round(b.y1 - H * 0.02)}px)`;
}

// --- stats, once a second (no rendering of its own) ---
setInterval(() => {
  const s = stats.intervals.slice().sort((a, b) => a - b), j = stats.js.slice().sort((a, b) => a - b);
  const q = (arr, p) => (arr.length ? +arr[Math.min(arr.length - 1, Math.floor(p * arr.length))].toFixed(2) : 0);
  const expected = stats.lastKind === 'raf' ? 1000 / Math.min(stats.lastFps, sched.rafHz || 72) : 0;
  const st = { fps: stats.frames, mode: stats.lastPlan, modes: stats.modes, rafHz: Math.round(sched.rafHz),
    p50: q(s, 0.5), p99: q(s, 0.99), late: expected ? s.filter((x) => x > expected * 1.5).length : 0,
    timerLate: sched.lateMs ? q(sched.lateMs.sort((a, b) => a - b), 0.5) : 0, jsMsP50: q(j, 0.5), calls: renderer.info.render.calls,
    state: body.state, loop: anim.loopName, shot: anim.shotName, task: brain.taskName, pose: brain.pose, asleep: brain.asleep,
    energy: +brain.energy.toFixed(2), boredom: +brain.boredom.toFixed(2), screencast };
  if (stats.frames || S.debug.hud) send('stats', st);
  if (!hud.hidden) hud.textContent = `${st.mode} fps ${st.fps} p99 ${st.p99} js ${st.jsMsP50}ms ${body.state}/${anim.loopName} ${brain.taskName}`;
  sched.lateMs = []; stats.frames = 0; stats.intervals = []; stats.js = []; stats.modes = {};
}, 1000);

hud.hidden = !S.debug.hud;
send('ready', { w: innerWidth, h: innerHeight, dpr: devicePixelRatio });
sched.wake();
