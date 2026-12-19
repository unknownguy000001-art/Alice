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
let av = null, anim = null, springDrag = 0;   // springDrag: see springDamp()
// Life settings in effect: [life] as set, scaled down on battery (power_mode auto) or in saver mode.
let power = { ac: true, full: true }, LIFE = null;
function lifeProfile() {
  const L = S.life;
  if (power.full) return { ...L, life_fps: Math.max(L.life_fps, L.plugged_life_fps), life_fps_min: Math.max(L.life_fps_min, L.plugged_life_fps_min),
    smooth_px: Math.min(L.smooth_px, L.plugged_smooth_px) };
  return { ...L, liveliness: L.liveliness * L.battery_liveliness, cursor_fps: Math.max(20, L.cursor_fps * L.battery_fps_scale) };
}
function applyLife() {
  LIFE = lifeProfile();
  if (anim) {
    anim.liveliness = LIFE.liveliness; anim.idleSwitch = LIFE.idle_switch_time; anim.idleFade = LIFE.idle_transition_time;
    anim.lookBlend = { head: LIFE.head_blend / 0.7, spine: LIFE.spine_blend / 0.5, eye: LIFE.eye_blend };
  }
}
LIFE = lifeProfile();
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
  av = next; springDrag = 0;
  anim = new Animator(av.vrm, (k, d) => send('evt', { kind: k, ...d }));
  anim.force('fly', S.avatar.fly_clip);
  applyLife();
  scene.add(av.root);
  layout();
  send('evt', { kind: 'model', url, ...av.info });
  const a = anim, t0 = performance.now();
  a.load(animDefs, ROOT).then((r) => {
    if (a !== anim) return;                              // the model changed meanwhile
    applyMetrics();
    send('evt', { kind: 'clips', ms: Math.round(performance.now() - t0), loaded: r.loaded, missing: r.missing,
      metrics: JSON.parse(JSON.stringify(a.metrics, (k, v) => typeof v === 'number' ? +v.toFixed(3) : v)) });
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
brain = new Brain(S, { body, anim, log: (k, d) => send('evt', { kind: k, ...d }), ppm: () => PPM });
body.setWorld(world);
body.place(world.w * S.avatar.start_x, world.h);
body.state = 'ground'; body.platform = 'floor';

// --- state for the frame policy ---
let paused = false, hidden = false, screencast = false;
let lastActivity = performance.now();        // last time anything moved / changed
let hovering = false;
let lastInteraction = performance.now();     // last poke, drag or hover (a greeting after a long gap)
const pokes = [];                            // times of recent pokes (poked again and again: annoyed)
let cursor = null;                           // {x, y, t: when it last moved}, from the host (Hyprland)
let headAt = null;                           // her head on screen last frame [x, y]
let hipsAt = null;                           // her hips on screen last frame [x, y]
const glance = { at: 0, yaw: 0, pitch: 0, w: 0 };
const sway = { px: null, py: 0, vx: 0, vy: 0, a: 0, aV: 0 };
let attachedTo = undefined;
let flyFast = false, faceKey = '', lifeFps = 10, leanRoll = 0, clipKey = '';
let hoverSince = 0, hoverReactAt = 0;        // cursor resting on her: a little reaction (Mate Engine's hover)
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
  if (inside && !press) patTrack(x, y, lastMouse);
  if (S.debug.log_mouse) send('evt', { kind: 'mousemove', x, y, inBody: inside });
  if (press && body.state !== 'held' && (Math.hypot(x - press.x, y - press.y) > 6 || performance.now() - press.t > 220)) {
    body.grabAt(press.x, press.y);
    pickGrab(press.x, press.y);
    brain.onEvent({ kind: 'dragstart' });
    send('evt', { kind: 'dragstart' });
    lastInteraction = performance.now();
    mood('surprised', 0.35); mood('happy', 0.3);
  }
  if (body.state === 'held') { body.dragTo(x, y); sched.wake(); }
  if (inside !== hovering) {
    hovering = inside; mood('happy', inside && !brain.asleep ? 0.45 : 0); sched.wake();
    hoverSince = inside ? performance.now() : 0;
    if (inside) {
      const gap = performance.now() - lastInteraction;
      if (gap > 120000 && LIFE.liveliness > 0 && body.state === 'ground' && brain.pose === 'stand' && !brain.asleep &&
          !brain.busyTask && !anim.shot && anim.has('greet')) anim.once('greet', { fade: 0.3, fadeOut: 0.6 });
      lastInteraction = performance.now();
    }
  }
});
addEventListener('mousedown', (e) => {
  const x = e.clientX, y = e.clientY, inside = inBody(x, y);
  send('evt', { kind: 'mousedown', x, y, inBody: inside, button: e.button });
  if (!inside || e.button !== 0) return;
  press = { x, y, t: performance.now() }; lastMouse = press.t;
});
addEventListener('mouseup', () => endPress(true));
// --- head pat: rub the cursor over her head, no click (Mate Engine's rule) ---
// Over her head (a circle round the head bone), either circling it (540 degrees in all) or wiggling across it
// (150 px of back and forth with 3+ turns); a pause of 0.6 s or leaving the head starts the count again.
// While you keep rubbing she keeps laughing; 0.5 s cooldown between pats.
const pat = { ang: 0, lastAng: null, wig: 0, dir: 0, turns: 0, lastX: null, lastT: 0, until: 0, cool: 0 };
function patReset() { pat.ang = 0; pat.lastAng = null; pat.wig = 0; pat.dir = 0; pat.turns = 0; pat.lastX = null; }
function patTrack(x, y, now) {
  if (!S.interact.head_pat || !headAt) return;
  const r = Math.hypot(x - headAt[0], y - headAt[1]), R = 0.16 * PPM;
  if (r > R || now - pat.lastT > 600) patReset();
  if (r > R) return;
  pat.lastT = now;
  if (r > 6) {
    const a = Math.atan2(y - headAt[1], x - headAt[0]);
    if (pat.lastAng !== null) { let d = a - pat.lastAng; d = Math.atan2(Math.sin(d), Math.cos(d)); pat.ang += d; }
    pat.lastAng = a;
  }
  if (pat.lastX !== null && Math.abs(x - pat.lastX) > 0.5) {
    const s = Math.sign(x - pat.lastX);
    if (pat.dir && s !== pat.dir) pat.turns++;
    pat.dir = s; pat.wig += Math.abs(x - pat.lastX);
  }
  pat.lastX = x;
  if ((Math.abs(pat.ang) >= 3 * Math.PI || (pat.wig >= 150 && pat.turns >= 3)) && now >= pat.cool) {
    if (!pat.until || now > pat.until) send('evt', { kind: 'headpat', how: Math.abs(pat.ang) >= 3 * Math.PI ? 'circles' : 'wiggle' });
    pat.until = now + 1200; pat.cool = now + 500;
    pat.ang = 0; pat.wig = 0; pat.turns = 0;
    lastInteraction = now; sched.wake();
  }
}
// In the frame: while being patted she laughs (the whole body when she stands idle, a smile otherwise).
function patStep(now) {
  if (!pat.until || now > pat.until) return;
  mood('happy', 1, 1500, 0); mood('surprised', 0);
  const idle = body.state === 'ground' && brain.pose === 'stand' && !body.walkDir && !brain.asleep;
  if (idle && anim.has('headpat') && anim.shotName !== 'headpat') {
    if (brain.task) brain.abort('headpat');
    anim.once('headpat', { fade: 0.25, fadeOut: 1.0 });          // Mate Engine: 0.25 s in, 1 s out
    brain.onEvent({ kind: 'poke', head: true });                  // a pat counts as attention, like a poke
  }
}

// Mouse wheel over her: bigger / smaller, 10% a notch (Mate Engine's avatar size), eased; saved when you stop.
let sizeTarget = 0, sizeSaveAt = 0;
addEventListener('wheel', (e) => {
  if (!S.interact.scroll_resize || !inBody(e.clientX, e.clientY) || body.state === 'held') return;
  e.preventDefault();
  sizeTarget = Math.round(Math.max(80, Math.min(600, (sizeTarget || H) * Math.pow(1.1, -Math.sign(e.deltaY)))));
  sched.wake();
}, { passive: false });
function resizeStep(dt, now) {
  if (!sizeTarget) return;
  if (Math.abs(sizeTarget - H) < 0.6) {
    if (S.avatar.height !== sizeTarget) { S.avatar.height = sizeTarget; layout(); body.configure(S, H); applyMetrics(); }
    if (!sizeSaveAt) sizeSaveAt = now + 800;
    if (now >= sizeSaveAt) { send('set', { section: 'avatar', key: 'height', value: sizeTarget }); sizeTarget = 0; sizeSaveAt = 0; }
    return;
  }
  sizeSaveAt = 0;
  S.avatar.height = Math.round(H + (sizeTarget - H) * Math.min(1, dt * 10)) || sizeTarget;
  if (Math.abs(S.avatar.height - H) < 1) S.avatar.height = sizeTarget;
  layout(); body.configure(S, H); applyMetrics();
}
function endPress(poke) {
  if (!press) return;
  const at = press;
  press = null;
  if (body.state === 'held') {
    // she is drawn where the grab pin put her: start the fall from there (no jump on release)
    body.x += drag.pin[0]; body.y += drag.pin[1]; drag.pin = [0, 0]; drag.bone = null;
    body.release();
    const sp = Math.hypot(body.vx, body.vy);
    send('evt', { kind: 'dragend', vx: Math.round(body.vx), vy: Math.round(body.vy) });
    mood('happy', 0); mood('surprised', sp > 600 ? 0.8 : 0.3);
  } else if (poke) {
    // A click without a drag: poke. She reacts where she stands; no hop (a hop made her land, and the
    // landing clip replaced the reaction). On the head it is a pat: she laughs / smiles instead.
    const wasAsleep = brain.asleep;
    const onHead = at.y < rect.y + rect.height * 0.24;
    send('evt', { kind: 'poke', asleep: wasAsleep, head: onHead });
    brain.onEvent({ kind: 'poke', head: onHead });
    const now = performance.now();
    lastInteraction = now;
    pokes.push(now); while (pokes.length && now - pokes[0] > 6000) pokes.shift();
    const annoyed = !wasAsleep && !onHead && pokes.length >= 3 && anim.has('poke_annoyed');
    if (body.state === 'ground' && brain.pose === 'stand' && !wasAsleep) {
      if (annoyed) { anim.once('poke_annoyed', { fade: 0.15, fadeOut: 0.5 }); pokes.length = 0; }
      else anim.once(onHead && anim.has('headpat') ? 'headpat' : 'poke', { fade: 0.15, fadeOut: 0.5 });
    } else if (body.state === 'hang') anim.once('poke', { fade: 0.12 });
    else if (body.state === 'ground' && brain.pose === 'sit' && !wasAsleep && !annoyed && anim.has('sit_gesture') && !anim.shot) {
      anim.once('sit_gesture', { fade: 0.3, fadeOut: 0.6 });
    }
    if (annoyed) { mood('angry', 0.7, 2200, 0); mood('surprised', 0); }
    else if (onHead && !wasAsleep) { mood('happy', 1, 2500, 0); mood('surprised', 0); }
    else mood('surprised', 1, wasAsleep ? 1500 : 900, 0);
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
on('power', (m) => {
  power = { ac: !!m.ac, full: !!m.full }; applyLife();
  send('evt', { kind: 'power', ...power, liveliness: LIFE.liveliness }); sched.wake();
});
on('cursor', (m) => { cursor = { x: m.x, y: m.y, t: cursor ? performance.now() : -1e9 }; });   // the first report isn't a move
on('settings', async (m) => {
  const old = S; S = m.settings;
  brain.configure(S);
  applyLife();
  hud.hidden = !S.debug.hud;
  if (m.model !== boot.model) { boot.model = m.model; await setModel(m.model); body.configure(S, H); }
  else if (old.avatar.height !== S.avatar.height || old.render.pixel_ratio !== S.render.pixel_ratio) layout();
  body.configure(S, H);
  applyMetrics();
  if (old.avatar.fly_clip !== S.avatar.fly_clip) anim.force('fly', S.avatar.fly_clip);
  lastActivity = performance.now(); sched.wake();
});
on('command', (m) => {
  if (m.name === 'pause') { paused = true; body.stopWalking(); }
  else if (m.name === 'resume') { paused = false; lastActivity = performance.now(); }
  else if (m.name === 'hidden') hidden = true;
  else if (m.name === 'shown') { hidden = false; lastActivity = performance.now(); }
  else if (m.name === 'reset') { brain.abort('reset'); body.place(world.w * S.avatar.start_x, world.top + H + 10); lastActivity = performance.now(); }
  else if (m.name === 'do' && m.what?.startsWith('test:')) testCommand(m.what.slice(5).trim().split(/\s+/));
  else if (m.name === 'do') brain.request(m.what);
  send('evt', { kind: 'command', name: m.name, what: m.what });
  sched.wake();
});

// Test hooks (tools/stucktest.py, edgetest.py; through the D-Bus Do method as 'test:<cmd> <args>'):
//   place X Y   put her at (X, Y) (her feet), falling from there
//   catch X Y   put her there and let go as if dropped: she catches an edge at her chest if there is one
//   hover X Y   flying, hovering at (X, Y)
function testCommand([cmd, a, b]) {
  const x = +a, y = +b;
  if (!Number.isFinite(x) || !Number.isFinite(y)) return;
  brain.abort('test');
  body.place(x, y);
  if (cmd === 'catch') { body.grabAt(x, y); body.samples = []; body.release(); }
  else if (cmd === 'hover') body.flyTo(x, y);
  lastActivity = performance.now();
}

// --- frame ---
let lastFrame = performance.now(), prevX = body.x;
const stats = { frames: 0, intervals: [], js: [], modes: {}, lastPlan: '' };
const wp = new THREE.Vector3();
const BOUND_BONES = ['head', 'neck', 'hips', 'leftHand', 'rightHand', 'leftLowerArm', 'rightLowerArm',
  'leftFoot', 'rightFoot', 'leftLowerLeg', 'rightLowerLeg', 'leftUpperArm', 'rightUpperArm'];
const ACTIVE_SHOTS = new Set(['land', 'land_hard', 'poke', 'poke_annoyed', 'headpat', 'crouch', 'fly_land', 'dance']);

// The animation loop for what her body and brain are doing.
function loopFor(walking) {
  switch (body.state) {
    case 'held':
      if (body.snap?.kind === 'sit' && anim.has('sit')) return 'sit';
      if (body.snap?.kind === 'hide') return body.snap.side < 0 ? 'peek_left' : 'peek_right';
      return 'held';
    case 'fly': {
      // the flying clip for the whole flight; floating while she hovers and on the last stretch down onto a
      // platform (the float settles into the landing clip). One switch each way, no flipping in between.
      const f = body.fly;
      const landing = f?.moving && f.platform && f.L - f.s < H * 0.9;
      flyFast = anim.has('fly') && !!f?.moving && !landing;
      return flyFast ? 'fly' : 'float';
    }
    case 'climb':
      if (body.climbDir === 0 && body.wall?.peek) return body.wall.peek < 0 ? 'peek_left' : 'peek_right';
      return 'climb';
    case 'hang': return 'hang';
    case 'air': return body.jumping ? 'jump' : 'fall';
  }
  if (walking) return 'walk';
  if (brain.asleep && brain.sleepPose && brain.pose === 'sit_floor') return brain.sleepPose;
  if (brain.asleep && brain.pose === 'lie') return anim.has('sleep_lie') ? 'sleep_lie' : 'lie';
  switch (brain.pose) {
    case 'stand': return 'idle';
    case 'lean': return anim.has('lean') ? 'lean' : 'idle';
    case 'peek': return brain.peekDir > 0 ? 'peek_left' : 'peek_right';
    default: return brain.pose;
  }
}

function yawFor(state, walking) {
  const f = body.facing;
  if (walking) return 1.1 * f;
  switch (state) {
    case 'climb': return body.climbDir === 0 && body.wall?.peek ? 0 : 1.4 * f;   // side-on, facing the wall
    case 'air': return (body.jumping ? 0.6 : 0.35) * f;
    case 'held': return body.snap ? 0 : 0.25 * f;
    case 'fly': return (flyFast ? 1.25 : 0.45) * f;
    case 'hang': return Math.PI * (f < 0 ? -1 : 1);    // facing the window, back to you
  }
  if (anim.shotName === 'pull_up') return Math.PI * (f < 0 ? -1 : 1);
  // lying along the edge, not toward you (clips lying toward the camera say so with their own yaw)
  if (anim.loopName === 'sleep_lie' || anim.loopName === 'lie') return (anim.loop?.v?.yaw ?? (anim.loopName === 'lie' ? 0 : Math.PI / 2)) * (f < 0 ? -1 : 1);
  return 0;
}

// --- life layer: where she looks, how she sways, her face ---
const clampN = (v, a, b) => Math.max(a, Math.min(b, v));

// Look target relative to her facing (radians; pitch > 0 is down) and its weight.
function lookTarget(now) {
  const L = LIFE, live = Math.min(1, L.liveliness);
  const off = { yaw: 0, pitch: 0, w: 0 };
  if (!live || brain.asleep || !headAt || body.state === 'climb' || body.state === 'hang') return off;
  let w = { held: 0.7, air: 0.5, fly: 0.5 }[body.state] ?? (body.walkDir ? 0.4 : brain.pose === 'stand' ? 1 : 0.9);
  if (anim.shot) w *= anim.shotName === 'gesture' || anim.shotName === 'emote' ? 0.25 : 0.4;   // the clip moves her head
  const recent = cursor && (now - cursor.t < 6000 || hovering);
  if (L.look_at_cursor && recent) {
    const dx = cursor.x - headAt[0], dy = cursor.y - headAt[1], depth = H * 0.9;
    let yaw = Math.atan2(dx, depth) - anim.yaw;
    yaw = Math.atan2(Math.sin(yaw), Math.cos(yaw));
    return { yaw, pitch: Math.atan2(dy, Math.hypot(dx, depth)), w: w * live };
  }
  if (!L.glances || body.state !== 'ground') return off;
  // the cursor is still: look around now and then, often back at you
  if (now >= glance.at) {
    const r = Math.random();
    if (r < 0.35) { glance.yaw = 0; glance.pitch = -0.05; glance.w = 0.8; }               // at you
    else if (r < 0.85) { glance.yaw = (Math.random() * 2 - 1) * 0.75; glance.pitch = -0.2 + Math.random() * 0.4; glance.w = 0.7; }
    else glance.w = 0;                                                                  // just the clip
    glance.at = now + (2500 + Math.random() * 5000) / Math.max(0.3, L.liveliness);
  }
  return { yaw: glance.yaw, pitch: glance.pitch, w: glance.w * w * live };
}

// Sway spring: her upper body lags behind sideways acceleration (2.6 Hz, damping 0.35). Returns the
// lean as small rotations in her own frame.
function swayStep(dt) {
  const px = body.x + body.lag[0], py = body.y + body.lag[1];
  const live = Math.min(1.5, LIFE.liveliness);
  if (sway.px === null || dt > 0.2 || !live || brain.asleep || body.state === 'climb' || body.state === 'hang' || body.state === 'held') {
    sway.px = px; sway.py = py; sway.vx = 0; sway.a = sway.aV = 0;
    return null;
  }
  const vx = dt > 0 ? (px - sway.px) / dt : 0;
  const prev = sway.vx;
  sway.vx += (vx - sway.vx) * Math.min(1, dt / 0.06);
  sway.px = px; sway.py = py;
  const ax = dt > 0 ? clampN((sway.vx - prev) / dt, -40 * H, 40 * H) : 0;
  const om = 2 * Math.PI * 2.6, c = 2 * 0.35 * om, G = 5 * live;
  for (let h = dt; h > 1e-6; h -= 1 / 120) {
    const k = Math.min(h, 1 / 120);
    sway.aV += (-om * om * sway.a - c * sway.aV + G * ax / H) * k;
    sway.a = clampN(sway.a + sway.aV * k, -0.44, 0.44);
  }
  if (Math.abs(sway.a) < 1e-3 && Math.abs(sway.aV) < 1e-2) { sway.a = sway.aV = 0; return null; }
  // a lean about the screen's z axis, seen from her (turned by anim.yaw)
  return { x: clampN(-sway.a * Math.sin(anim.yaw), -0.21, 0.21), z: sway.a * Math.cos(anim.yaw) };
}

// Face layer: expression levels that go with what she is doing (moods from events add on top).
function faceFor(walking) {
  if (brain.asleep) return {};
  let f;
  switch (body.state) {
    case 'held': f = { surprised: 0.2, happy: 0.2 }; break;
    case 'fly': f = { happy: 0.45 }; break;
    case 'climb': f = { angry: 0.15 }; break;
    case 'hang': f = { surprised: 0.15, angry: 0.1 }; break;
    case 'air': f = { happy: 0.2 }; break;
    default:
      if (walking) f = { happy: 0.15 };
      else if (brain.pose === 'peek') f = { happy: 0.35 };
      else if (brain.pose === 'lie') f = { happy: 0.2, relaxed: 0.2 };
      else if (brain.pose !== 'stand') f = { relaxed: 0.25 };
      else if (brain.energy < 0.3) f = { relaxed: 0.3 };
      else if (brain.boredom > 0.7) f = { sad: 0.12 };
      else f = { happy: 0.08 };
  }
  const live = Math.min(1, LIFE.liveliness);
  for (const k in f) f[k] *= live;
  return f;
}

// Hair and skirt feel only part of her movement across the screen (Mate Engine's window moves, not the
// model, and it adds back 0.35 of the motion as a force): before the spring update, the spring tails are
// carried along with the rest of her movement since the last frame. Falling and flying keep more of it.
const prevRoot = new THREE.Vector3(NaN, 0, 0), _hd = new THREE.Vector3();
function hairFollow() {
  const p = av.root.position;
  if (!Number.isNaN(prevRoot.x) && av.vrm.springBoneManager) {
    _hd.subVectors(p, prevRoot);
    const felt = body.state === 'air' || body.state === 'fly' ? Math.max(0.7, LIFE.hair_motion) : LIFE.hair_motion;
    const k = _hd.length() > H / PPM ? 1 : 1 - Math.max(0, Math.min(1, felt));   // a jump across the screen: none
    if (k > 0) for (const j of av.vrm.springBoneManager.joints) {
      if (j.center || !j._currentTail) continue;
      j._currentTail.addScaledVector(_hd, k); j._prevTail.addScaledVector(_hd, k);
    }
  }
  prevRoot.copy(p);
}

// --- dragging ---
// The body part you grabbed (the bone nearest to where you pressed, and your offset from it) stays exactly
// under the cursor: after each frame's pose and swing, she is moved so that point is at the cursor. Her
// body swings about it like a pendulum: a critically damped spring (no overshoot, so she settles without
// bouncing back and forth) toward a lean against the cursor's filtered sideways speed (Mate Engine: 1° per
// px/frame at 60 fps; capped at 34°).
const GRAB_BONES = ['head', 'neck', 'upperChest', 'chest', 'spine', 'hips', 'leftUpperArm', 'rightUpperArm',
  'leftLowerArm', 'rightLowerArm', 'leftHand', 'rightHand', 'leftUpperLeg', 'rightUpperLeg', 'leftLowerLeg',
  'rightLowerLeg', 'leftFoot', 'rightFoot'];
const drag = { bone: null, off: [0, 0], pin: [0, 0], vx: 0, swing: 0, swingV: 0, sign: -1 };
const _dv = new THREE.Vector3();
function screenOf(n, out) { n.getWorldPosition(_dv); out[0] = _dv.x * PPM; out[1] = world.h - _dv.y * PPM; return out; }
function pickGrab(x, y) {
  drag.bone = null; drag.off = [0, 0]; drag.pin = [0, 0];
  if (!av) return;
  av.root.updateMatrixWorld(true);
  let bd = Infinity; const p = [0, 0];
  for (const b of GRAB_BONES) {
    const n = av.vrm.humanoid.getNormalizedBoneNode(b); if (!n) continue;
    screenOf(n, p);
    const d = Math.hypot(p[0] - x, p[1] - y);
    if (d < bd) { bd = d; drag.bone = n; drag.off = [x - p[0], y - p[1]]; }
  }
  // held above her middle, the body hangs below the hand and trails behind; held by the legs, the reverse
  const hips = av.vrm.humanoid.getNormalizedBoneNode('hips');
  drag.sign = hips && y > screenOf(hips, p)[1] ? 1 : -1;
}
function pinGrab(dx, dy) {
  if (body.state !== 'held' || !drag.bone || body.snap) { drag.pin = [0, 0]; return null; }
  av.root.updateMatrixWorld(true);
  const p = screenOf(drag.bone, [0, 0]);
  const cx = body.x + body.grab[0], cy = body.y + body.grab[1];        // the cursor
  const ex = cx - (p[0] + drag.off[0]), ey = cy - (p[1] + drag.off[1]);
  drag.pin = [dx + ex - body.x, dy + ey - body.y];
  return [ex, ey];
}
const DRAG_LEAN = Math.PI / 180 / 60;            // rad per px/s
function dragSwingStep(dt) {
  const held = body.state === 'held';
  const rvx = (body.x - prevX) / Math.max(dt, 1e-3); prevX = body.x;
  drag.vx += ((held ? rvx : 0) - drag.vx) * (1 - Math.exp(-dt / 0.08));
  const target = held && !body.snap ? clampN(drag.sign * drag.vx * DRAG_LEAN, -0.6, 0.6) : 0;
  const om = 2 * Math.PI * (held ? 1.1 : 2.2);    // after release: back to upright quickly
  for (let h = dt; h > 1e-6; h -= 1 / 240) {
    const k = Math.min(h, 1 / 240);
    drag.swingV += (om * om * (target - drag.swing) - 2 * om * drag.swingV) * k;   // damping ratio 1
    drag.swing += drag.swingV * k;
  }
  if (!held && Math.abs(drag.swing) < 1e-3 && Math.abs(drag.swingV) < 1e-2) drag.swing = drag.swingV = 0;
}

// Mate Engine's snaps while dragging (AvatarWindowHandler, AvatarHideHandler): after holding her for 0.5 s
// and moving 10 px, her hips near a window's top edge (with room to sit) -> she sits on it; one of her hands at
// a screen side -> she hides behind it and peeks out. 0.275 s before she snaps again after coming off.
function snapCheck(now) {
  if (body.state !== 'held' || body.snap || !hipsAt || !body.cursor) return;
  if (now - body.heldAt < 500 || now - (body.unsnapAt || 0) < 275) return;
  if (Math.hypot(body.cursor[0] - body.press[0], body.cursor[1] - body.press[1]) < 10) return;
  if (S.interact.window_sit_drag && anim.has('sit')) {
    for (const p of body.plats.values()) {
      if (p.floor || p.ledge || !body.fits(p, 'sit')) continue;
      // Mate Engine's probe: 130 px (physical) round a point just under her hips, i.e. about 0.4 of her height
      if (hipsAt[0] < p.x1 + H * 0.12 || hipsAt[0] > p.x2 - H * 0.12 || hipsAt[1] < p.y - H * 0.3 || hipsAt[1] > p.y + H * 0.15) continue;
      body.snapSit(p, hipsAt[0]);
      mood('happy', 0.6, 1500, 0.2);
      return;
    }
  }
  if (S.interact.edge_hide_drag && anim.has('peek_left') && anim.has('peek_right')) {
    for (const side of [-1, 1]) {
      const n = av.vrm.humanoid.getNormalizedBoneNode(side < 0 ? 'leftHand' : 'rightHand');
      const m = av.vrm.humanoid.getNormalizedBoneNode(side < 0 ? 'rightHand' : 'leftHand');
      const xs = [n, m].filter(Boolean).map((b) => screenOf(b, [0, 0])[0]);
      const edge = side < 0 ? 0 : world.w;
      if (!xs.some((x) => Math.abs(x - edge) <= 12 || (side < 0 ? x < 0 : x > edge))) continue;
      // where the floor peek puts her: her head just past the edge
      const lean = (anim.metrics.peekLean?.[side < 0 ? 'left' : 'right'] || 0.25) * PPM;
      body.snapHide(side, edge - side * (H * 0.07 - lean));
      mood('happy', 0.5, 1500, 0);
      return;
    }
  }
}

// --- hanging: hands on the edge ---
// Each frame, after the pose is set, the knuckles (middle-finger base; the hand bone if a model has no
// finger bones) are measured and she is moved so their midpoint sits on the edge she hangs from, at her
// physics x. Blends in and out with the hang loop's weight, so catching an edge and pulling up stay smooth.
// The measured reach also goes back into the physics (body.hangReach), so her input box and the next
// frames agree with the picture.
const hang = { edge: 0, w: 0, gap: null, reach: null, t0: 0 };
const GRIP_UP = 0.012;                           // knuckles this far above the edge (metres): fingers over it
function gripPoint(out) {
  let n = 0; out.set(0, 0, 0);
  for (const side of ['left', 'right']) {
    const b = av.vrm.humanoid.getNormalizedBoneNode(side + 'MiddleProximal') || av.vrm.humanoid.getNormalizedBoneNode(side + 'Hand');
    if (!b) continue;
    b.getWorldPosition(_gv); out.add(_gv); n++;
  }
  return n ? out.multiplyScalar(1 / n) : null;
}
const _gv = new THREE.Vector3(), _gp = new THREE.Vector3();
function pinHands(dt, dx) {
  if (body.state === 'hang') { const p = body.plat(body.platform); if (p) hang.edge = p.y; }
  const target = body.state === 'hang' && anim.loopName === 'hang' ? Math.min(1, anim.loop?.w ?? 1) : 0;
  hang.w = target > hang.w ? target : hang.w + (target - hang.w) * Math.min(1, dt * 10);
  if (hang.w < 0.01) { hang.w = 0; hang.gap = null; return null; }
  av.root.updateMatrixWorld(true);
  const g = gripPoint(_gp); if (!g) return null;
  const gx = g.x * PPM, gy = world.h - g.y * PPM;            // knuckles on screen (logical px)
  const wantY = hang.edge - GRIP_UP * PPM;
  hang.gap = gy - wantY;                                      // px, + = hands below the edge (before the fix)
  // physics learns the reach (origin to knuckles), smoothed
  const reach = (av.root.position.y - g.y) * -PPM + GRIP_UP * PPM;
  if (body.state === 'hang' && reach > H * 0.5 && reach < H * 1.6) body.hangReach += (reach - body.hangReach) * Math.min(1, dt * 4);
  return [(dx - gx) * hang.w, (wantY - gy) * hang.w];
}

// The test's check: the drawn hands (raw bones, after spring/IK updates) against the edge, px.
function checkGrip() {
  let n = 0, x = 0, y = 0;
  for (const side of ['left', 'right']) {
    const b = av.vrm.humanoid.getRawBoneNode(side + 'MiddleProximal') || av.vrm.humanoid.getRawBoneNode(side + 'Hand');
    if (!b) continue;
    b.getWorldPosition(_gv); x += _gv.x; y += _gv.y; n++;
  }
  if (!n) return;
  const gy = world.h - y / n * PPM, gap = gy - (hang.edge - GRIP_UP * PPM);
  if (stats.hangGap === undefined || Math.abs(gap) > Math.abs(stats.hangGap)) stats.hangGap = +gap.toFixed(1);
  stats.hangEdge = hang.edge; stats.hangHands = [Math.round(x / n * PPM), Math.round(gy)];
}

// Climbing: move her sideways so the part of her that reaches furthest toward the wall (hands, knees, feet,
// head: whatever this clip and model put there) touches the wall's edge (the screen side or the window
// side): never past it, never floating off it. Blended with the climb loop's weight.
const climb = { w: 0, edge: 0, dir: 1 };
function pinClimb(dt) {
  if (body.state === 'climb' && body.wall) { climb.edge = body.wall.edge ?? body.wall.x; climb.dir = climb.edge < body.x ? -1 : 1; }
  const target = body.state === 'climb' && anim.loopName === 'climb' ? Math.min(1, anim.loop?.w ?? 1) : 0;
  climb.w = target > climb.w ? target : climb.w + (target - climb.w) * Math.min(1, dt * 10);
  if (climb.w < 0.01) { climb.w = 0; return 0; }
  av.root.updateMatrixWorld(true);
  let ext = null;
  for (const b of BOUND_BONES) {
    const n = av.vrm.humanoid.getNormalizedBoneNode(b); if (!n) continue;
    n.getWorldPosition(_gv); const x = _gv.x * PPM;
    if (ext === null || (climb.dir < 0 ? x < ext : x > ext)) ext = x;
  }
  if (ext === null) return 0;
  // a hand-width of margin: the bones are joint centres, the skin reaches a little further
  return (climb.edge - climb.dir * H * 0.03 - ext) * climb.w;
}

// A calm hang: a slow, small pendulum sway about her hands (pinHands keeps them on the edge).
function hangSwing(now, dt) {
  if (body.state !== 'hang') { hang.t0 = 0; return 0; }
  if (!hang.t0) hang.t0 = now;
  const live = Math.max(0.3, Math.min(1, LIFE?.liveliness ?? 1));
  const t = (now - hang.t0) / 1000, ramp = Math.min(1, t / 2);
  return 0.035 * live * ramp * Math.sin(t * 2 * Math.PI / 3.4) * hang.w;
}

// Flying: lean into the flight: forward with speed, more when diving, less (or back) when climbing.
// leanRoll eases toward it, so turns stay smooth.
function flightLean() {
  if (body.state !== 'fly' || !body.fly?.moving) return 0;
  const sp = S.behavior.fly_speed || 160;
  const th = clampN((Math.abs(body.vx) * 0.22 + body.vy * 0.3) / sp, -0.3, 0.45);
  return -body.facing * th;
}

function frame(now) {
  const t0 = performance.now();
  const rawDt = (now - lastFrame) / 1000;
  lastFrame = now;
  if (paused || hidden) { sched.set('none', 0); return; }
  const dt = Math.min(rawDt, 0.25);

  resizeStep(dt, now);
  patStep(now);
  for (let i = moods.length - 1; i >= 0; i--) if (now >= moods[i].at) { anim.setExpression(moods[i].name, moods[i].value); moods.splice(i, 1); }

  // brain + physics (fixed substeps so a long timer frame stays stable)
  brain.update(now);
  const wasState = body.state;
  let left = Math.min(rawDt, 0.1);
  while (left > 1e-6) { const h = Math.min(left, 1 / 120); body.step(h); left -= h; }
  snapCheck(now);
  for (const ev of body.events) onBodyEvent(ev);
  body.events.length = 0;
  // tell the host what she is attached to (it polls window geometry faster while that is a floating window)
  const att = body.state === 'fly' ? body.fly?.platform ?? null : ['ground', 'hang', 'climb'].includes(body.state) ? body.platform : null;
  if (att !== attachedTo) { attachedTo = att; send('attach', { platform: att, state: body.state }); }

  // animation
  const walking = body.state === 'ground' && (body.walkDir !== 0 || Math.abs(body.vx) > 25);
  const loop = loopFor(walking);
  const sleepy = loop.startsWith('sleep_') || anim.loopName?.startsWith('sleep_');
  // Mate Engine's drag blends: 0.25 s into the drag clip and 0.25 s back out
  anim.play(loop, loop === 'held' || wasState === 'held' ? 0.25 : sleepy ? 1.6 : loop === 'walk' || anim.loopName === 'walk' ? 0.25 : 0.3);
  dragSwingStep(dt);
  const sw = swayStep(dt);
  const face = faceFor(walking), fk = JSON.stringify(face);
  if (fk !== faceKey) { faceKey = fk; anim.setFace(face); }
  anim.update(dt, { swing: 0, yaw: yawFor(body.state, walking), yawRate: sleepy ? 1.8 : 7, breathe: true, sleepy: brain.asleep && !brain.sleepPose,
    sway: sw, swayHips: body.state === 'air' || body.state === 'fly', look: lookTarget(now) });

  // place the model; world position follows the screen so spring bones feel the motion
  const seated = (body.state === 'ground' && (brain.seat === 'edge' || anim.shotName === 'stand_up')) || (body.state === 'held' && body.snap?.kind === 'sit');
  const drop = (seated ? anim.seatDrop() : 0) * PPM + (body.state === 'ground' ? anim.floorGap() * PPM : 0);
  const bob = body.state === 'fly' && !body.fly?.moving ? Math.sin(now / 1000 * 2.2) * H * 0.02 : 0;
  let dx = body.x + body.lag[0], dy = body.y + body.lag[1] + drop + bob;
  let wx = dx / PPM, wy = (world.h - dy) / PPM;
  av.root.position.set(wx, wy, 0);
  av.root.rotation.y = anim.yaw;
  // leaning on an edge: her whole body tilts about her feet toward it; flying: she leans into the flight
  const leanTo = brain.pose === 'lean' && body.state === 'ground' ? -brain.leanDir * 0.15 : flightLean(dt);
  leanRoll += (leanTo - leanRoll) * Math.min(1, dt * 3);
  if (Math.abs(leanRoll - leanTo) < 1e-3) leanRoll = leanTo;
  av.root.rotation.z = leanRoll + hangSwing(now, dt) + drag.swing;
  // hanging: put her hands on the edge (measured from this frame's pose, so it fits every model and clip)
  const pin = pinHands(dt, dx);
  if (pin) { dx += pin[0]; dy += pin[1]; wx = dx / PPM; wy = (world.h - dy) / PPM; av.root.position.set(wx, wy, 0); }
  // climbing: her hands on the wall's edge (the screen side or the window side), not past it
  const cpin = pinClimb(dt);
  if (cpin) { dx += cpin; wx = dx / PPM; av.root.position.set(wx, wy, 0); }
  // dragged: the spot you grabbed stays exactly under the cursor, whatever the clip and the swing do
  const dpin = pinGrab(dx, dy);
  if (dpin) { dx += dpin[0]; dy += dpin[1]; wx = dx / PPM; wy = (world.h - dy) / PPM; av.root.position.set(wx, wy, 0); }
  springDamp(body.state === 'fly' ? (anim.loopName === 'float' ? 2 : 1) : body.state === 'held' ? 1 : 0);   // held: the dress hangs down
  hairFollow();
  av.vrm.update(Math.min(dt, 1 / 30));
  av.root.updateMatrixWorld(true);
  if (hang.w > 0.99) checkGrip();

  // her posed box on screen -> canvas placement (moves only when she nears its edge), camera, input box
  const box = boneBox(dx, dy, wx, wy, dt);
  // Fast moves (falling, thrown, dragged, flying, riding): the canvas follows her every frame, so its
  // picture barely changes and the CSS move carries the motion. With a still canvas she slid across it
  // and the canvas jumped back every few frames; if WebKit shows the new canvas position and the new
  // picture one frame apart, that jump is a visible hitch (the "hard fall lags").
  const fast = body.state === 'air' || body.state === 'held' || body.state === 'fly' || Math.abs(body.lag[0]) + Math.abs(body.lag[1]) > 2;
  placeCanvas(box, fast);
  const [cx, cy] = canvasAt;
  cam.position.set((cx + CW / 2) / PPM, (world.h - (cy + CH / 2)) / PPM, 5);
  renderer.render(scene, cam);
  canvas.style.transform = `translate(${cx}px, ${cy}px)`;
  // behind an edge (peeking): hide the part of her past it
  const ck = brain.clip ? `${brain.clip.hide < 0 ? Math.max(0, Math.round(brain.clip.x - cx)) + 'L' : Math.max(0, Math.round(cx + CW - brain.clip.x)) + 'R'}` : '';
  if (ck !== clipKey) {
    clipKey = ck;
    canvas.style.clipPath = !ck ? '' : brain.clip.hide < 0 ? `inset(0 0 0 ${parseInt(ck)}px)` : `inset(0 ${parseInt(ck)}px 0 0)`;
  }
  updateRect(box, dy, cx, cy);
  updateBubble(box);
  if (!hud.hidden) hud.style.transform = `translate(${Math.max(0, box.x1)}px, ${Math.max(0, box.y1 - 18)}px)`;

  // the cursor rests on her a moment while she stands around: a small shy/happy reaction (cooldown 25 s)
  if (hovering && hoverSince && !press && now - hoverSince > 900 && now > hoverReactAt && body.state === 'ground' &&
      brain.pose === 'stand' && !brain.asleep && !anim.shot && !body.walkDir && anim.has('hover') && LIFE.liveliness > 0) {
    const mid = S.interact.shy_hover && cursor && hipsAt && Math.hypot(cursor.x - hipsAt[0], cursor.y - hipsAt[1]) < H * 0.12;
    if (mid && anim.has('shy')) { anim.once('shy', { fade: 0.25, fadeOut: 0.5 }); mood('happy', 0.5, 1800, 0); mood('surprised', 0.4, 900, 0); }
    else anim.once('hover', { fade: 0.35, fadeOut: 0.6 });
    hoverReactAt = now + 25000; hoverSince = 0;
  }

  // A release we never saw (shouldn't happen with Wayland's implicit grab): don't stay "pressed" forever.
  if (press && now - lastMouse > (body.state === 'held' ? 8000 : 2000)) endPress(false);

  // --- frame policy ---
  const shot = anim.shotName;
  const moving = body.moving || drag.swing !== 0 || sway.a !== 0 || press !== null;
  if (moving || anim.busy || hovering) lastActivity = now;      // a task that is only waiting is not activity
  const R = S.render, idleFor = now - lastActivity;
  const alive = LIFE.liveliness > 0 && !brain.asleep;     // life layer on: no rest, the idle keeps going
  let kind = 'timer', fps, wait = Infinity;
  if (body.state === 'held') {
    kind = 'raf'; fps = R.fps_drag;                 // dragged: as fast as the cursor (the display rate)
  } else if (body.state === 'air' || body.lag[0] || body.lag[1] || drag.swing !== 0 || ACTIVE_SHOTS.has(shot) || sizeTarget) {
    kind = 'raf'; fps = R.fps_active;
  } else if (walking || body.state === 'climb' || body.state === 'fly' || anim.fading || shot || sway.a !== 0) {
    kind = 'raf'; fps = shot === 'gesture' ? R.fps_gesture : R.fps_walk;
  } else if (body.state === 'hang') {
    kind = 'raf'; fps = R.fps_gesture;
  } else if (anim.busy || anim.blinking || idleFor < R.settle * 1000) {
    kind = 'raf'; fps = 36;                         // blink, expression fade, hair settling
  } else if (alive) {
    // the idle keeps playing: just enough frames that no bone jumps more than ~smooth_px per frame
    kind = 'raf';                                   // timers are too uneven for a moving idle
    const L = LIFE, top = Math.max(L.life_fps_min, Math.min(72, L.life_fps * L.liveliness));
    const want = motionPx / Math.max(0.3, L.smooth_px);
    lifeFps = want > lifeFps ? want : lifeFps + (want - lifeFps) * Math.min(1, dt * 0.8);   // up at once, down slowly
    fps = Math.round(Math.max(L.life_fps_min, Math.min(top, lifeFps)));
  } else if (idleFor < R.rest_after * 1000) {
    fps = R.fps_idle;
  } else {
    fps = anim.timeScale > 0.01 ? 12 : brain.asleep ? R.fps_sleep : R.fps_rest;   // 12: the clip slowing to a stop
  }
  // the cursor is moving and she follows it (or it is near her): enough frames that her head never stutters
  if (alive && LIFE.look_at_cursor && cursor && headAt && body.state !== 'climb' && body.state !== 'hang') {
    const near = Math.hypot(cursor.x - headAt[0], cursor.y - headAt[1]) < H * 1.5;
    if (hovering || now - cursor.t < 900 || (near && now - cursor.t < 2500)) {
      if (kind !== 'raf' || fps < LIFE.cursor_fps) { kind = 'raf'; fps = Math.max(fps || 0, Math.round(LIFE.cursor_fps)); wait = Infinity; }
    }
  }
  anim.rest(!alive && idleFor >= R.rest_after * 1000);
  if (kind === 'timer') wait = Math.min(anim.nextBlinkIn * 1000 + 1, brain.nextInMs(now) + 1);
  if (screencast) fps = Math.min(fps, R.fps_screencast);
  sched.set(kind, fps, wait);

  // stats
  const mode = kind === 'raf' ? `raf${Math.round(sched.effective(fps))}` : `t${fps}`;
  stats.swayMax = Math.max(stats.swayMax || 0, +Math.abs(sway.a).toFixed(3));
  stats.frames++; stats.modes[mode] = (stats.modes[mode] || 0) + 1;
  stats.intervals.push(rawDt * 1000); stats.js.push(performance.now() - t0);
  stats.lastPlan = mode; stats.lastKind = kind; stats.lastFps = fps;
}

function onBodyEvent(ev) {
  if (ev.kind === 'land') {
    if (!ev.soft && !ev.low && ev.impact > 250 && brain.pose === 'stand') {
      const hard = ev.impact > 1100 && anim.has('land_hard');
      anim.once(hard ? 'land_hard' : 'land', { fade: 0.05, fadeOut: hard ? 0.5 : 0.35 });
      if (hard) mood('surprised', 0.7, 900, 0);
    }
    mood('surprised', 0);
    if (ev.flew && brain.pose === 'stand' && anim.has('fly_land')) anim.once('fly_land', { fade: 0.25, fadeOut: 0.4 });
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

// Where her face points on screen: [x (+ right), y (+ up)] of the head's forward vector (tests).
const _fq = new THREE.Quaternion(), _fv = new THREE.Vector3();
function faceDir() {
  const n = av?.vrm.humanoid.getNormalizedBoneNode('head'); if (!n) return null;
  n.getWorldQuaternion(_fq);
  _fv.set(0, 0, av.vrm.meta?.metaVersion === '0' ? -1 : 1).applyQuaternion(_fq);   // VRM 0 faces -Z in its own space
  return [+_fv.x.toFixed(2), +_fv.y.toFixed(2)];
}

// Her posed body (bones + head top) in screen px.
// Also measures how far her bones moved on screen since the last frame, relative to her body position
// (motionPx: px/s of the fastest bone), which sets the frame rate of the moving idle.
const prevBone = new Map();
let motionPx = 0;
function boneBox(dx, dy, wx, wy, dt) {
  let x1 = Infinity, y1 = Infinity, x2 = -Infinity, y2 = -Infinity, move = 0;
  for (const b of BOUND_BONES) {
    const n = av.vrm.humanoid.getRawBoneNode(b); if (!n) continue;
    n.getWorldPosition(wp);
    const sx = dx + (wp.x - wx) * PPM, sy = dy - (wp.y - wy) * PPM;
    const rx = sx - dx, ry = sy - dy, pv = prevBone.get(b);
    if (pv) { const d = Math.hypot(rx - pv[0], ry - pv[1]); if (d > move) move = d; pv[0] = rx; pv[1] = ry; }
    else prevBone.set(b, [rx, ry]);
    if (sx < x1) x1 = sx; if (sx > x2) x2 = sx; if (sy < y1) y1 = sy; if (sy > y2) y2 = sy;
    if (b === 'head') { const top = sy - av.headTop * PPM; if (top < y1) y1 = top; headAt = [sx, sy - av.headTop * PPM * 0.45]; }
    else if (b === 'hips') hipsAt = [sx, sy];
  }
  motionPx = dt > 0 ? move / dt : 0;
  return { x1, y1, x2, y2 };
}

// Keep the canvas still while her box stays well inside it; re-centre it on her when she nears an edge.
// Flying: hair and skirt get extra drag and gravity, so a long dress trails and hangs down instead of
// staying "down from her hips" (which points up when she floats reclined). level 0: the model's own
// spring settings; 1: flying or held (Mate Engine's drag clip tilts her ~64°: without gravity the skirt sticks
// out along her tilted hips); 2: floating reclined.
function springDamp(level) {
  if (level === springDrag || !av?.vrm.springBoneManager) return;
  springDrag = level;
  for (const j of av.vrm.springBoneManager.joints) {
    const st = j.settings;
    if (j._alice === undefined) j._alice = { drag: st.dragForce, grav: st.gravityPower, stiff: st.stiffness };
    const o = j._alice;
    st.dragForce = level ? Math.max(o.drag, 0.45) : o.drag;
    st.gravityPower = level ? Math.max(o.grav, level * 0.8) : o.grav;
    st.stiffness = level === 2 ? o.stiff * 0.4 : o.stiff;
  }
}

function placeCanvas(b, follow = false) {
  const m = H * 0.12;
  if (canvasAt && !follow) {
    const [cx, cy] = canvasAt;
    if (b.x1 - m >= cx && b.x2 + m <= cx + CW && b.y1 - m >= cy && b.y2 + m * 0.5 <= cy + CH) return;
  }
  canvasAt = [Math.round((b.x1 + b.x2) / 2 - CW / 2), Math.round((b.y1 + b.y2) / 2 - CH / 2)];
}

// Input region: her posed box (+ padding), in logical px, kept inside the canvas.
function updateRect(b, dy, cx, cy) {
  const px = H * 0.07, py = H * 0.03, G = 4;               // padding; snap outward to a 4 px grid
  let x1 = Math.floor(Math.max(cx, b.x1 - px) / G) * G, x2 = Math.ceil(Math.min(cx + CW, b.x2 + px) / G) * G;
  const y1 = Math.floor(Math.max(cy, b.y1 - py) / G) * G, y2 = Math.ceil(Math.min(cy + CH, Math.max(b.y2, body.state === 'ground' && !brain.seat ? dy : b.y2) + py) / G) * G;
  if (brain.clip) {                                           // nothing to click behind the edge
    if (brain.clip.hide < 0) x1 = Math.max(x1, Math.floor(brain.clip.x)); else x2 = Math.min(x2, Math.ceil(brain.clip.x));
    if (x2 < x1) x2 = x1;
  }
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
  const expected = stats.lastKind === 'raf' ? 1000 / sched.effective(stats.lastFps) : 0;
  const st = { fps: stats.frames, mode: stats.lastPlan, modes: stats.modes, rafHz: Math.round(sched.rafHz),
    p50: q(s, 0.5), p99: q(s, 0.99), late: expected ? s.filter((x) => x > expected * 1.5).length : 0,
    timerLate: sched.lateMs ? q(sched.lateMs.sort((a, b) => a - b), 0.5) : 0, jsMsP50: q(j, 0.5), calls: renderer.info.render.calls,
    state: body.state, loop: anim.loopName, shot: anim.shotName, task: brain.taskName, pose: brain.pose, asleep: brain.asleep,
    energy: +brain.energy.toFixed(2), boredom: +brain.boredom.toFixed(2), screencast,
    clip: anim.loop?.v?.file?.split('/').pop() ?? null, look: [+anim.look.yaw.toFixed(2), +anim.look.pitch.toFixed(2), +anim.look.w.toFixed(2)],
    hips: hipsAt && hipsAt.map(Math.round), snap: body.snap?.kind ?? null, sway: stats.swayMax, hangGap: stats.hangGap ?? null, hangEdge: stats.hangEdge ?? null, hangHands: stats.hangHands ?? null,
    hangReach: body.state === 'hang' ? Math.round(body.hangReach) : null, face: faceKey, faceDir: faceDir(), head: headAt && headAt.map(Math.round), box: [rect.x, rect.y, rect.width, rect.height].map(Math.round) };
  stats.swayMax = 0; stats.hangGap = undefined; stats.hangHands = undefined;
  if (stats.frames || S.debug.hud) send('stats', st);
  if (!hud.hidden) hud.textContent = `${st.mode} fps ${st.fps} p99 ${st.p99} js ${st.jsMsP50}ms ${body.state}/${anim.loopName} ${brain.taskName}`;
  sched.lateMs = []; stats.frames = 0; stats.intervals = []; stats.js = []; stats.modes = {};
}, 1000);

hud.hidden = !S.debug.hud;
send('ready', { w: innerWidth, h: innerHeight, dpr: devicePixelRatio });
sched.wake();
