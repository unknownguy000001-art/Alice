// Alice overlay page. The GTK host gives us a transparent, full-screen layer surface (logical px);
// we draw her on a canvas moved with a CSS transform and report her body box, which the host makes
// the surface's input region (clicks elsewhere pass through to the desktop).
import * as THREE from 'three';
import { boot, send, on } from './bridge.js';
import { loadAvatar, disposeAvatar } from './avatar.js';
import { askew, ASKEW } from './hangs.js';
import { Animator } from './motion.js';
import { Body } from './physics.js';
import { Scheduler } from './scheduler.js';
import { Brain } from './brain.js';
import { Act } from './act.js';
import { Talk } from './talk.js';
import { React } from './react.js';
import { Ledge } from './ledge.js';
import { UpperBody } from './upper.js';
import { HandHold } from './handhold.js';
import { SitLegs } from './legs.js';
import { Panel } from './panel.js';
import { Follow } from './follow.js';
import { startChat } from './chat.js';
import { startLife } from './life.js';
import { startFeelings } from './feelings.js';
import { Springs } from './springs.js';
import { Gait, solePoints, WALK_YAW } from './gait.js';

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
const ambient = new THREE.AmbientLight(0xffffff, 1.2); scene.add(ambient);
const sun = new THREE.DirectionalLight(0xffffff, 2.2); sun.position.set(1, 2, 3); scene.add(sun);
// Lights ([look]; Mate Engine's light settings and day/night): brightness, a colour, and optionally the time of
// day: daylight, a warm evening, a dim blue night, a soft dawn (checked once a minute).
const DAY = [[0, '#a9b6ff', 0.72], [5.5, '#a9b6ff', 0.72], [7, '#ffe2c4', 0.92], [8.5, '#ffffff', 1], [17, '#ffffff', 1],
  [19, '#ffcf9e', 0.95], [21, '#c9c4ff', 0.82], [23, '#a9b6ff', 0.72], [24, '#a9b6ff', 0.72]];
const _lc = new THREE.Color(), _lc2 = new THREE.Color();
function applyLights() {
  const L = S.look || {};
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
setInterval(() => { if (S.look?.day_night) { applyLights(); sched.wake(); } }, 60000);
const cam = new THREE.OrthographicCamera(-1, 1, 1, -1, 0.1, 20);
const sched = new Scheduler(frame);
applyLights();
let rect = { x: 0, y: 0, width: 0, height: 0 };        // her input box, logical px

// --- clip map (state -> files) ---
let animDefs = { states: {} };
try { animDefs = await (await fetch(new URL('app/defaults/animations.json', ROOT))).json(); }
catch (e) { send('error', { where: 'animations.json', msg: String(e) }); }
let springRules = null;                       // what a hanging part is, by its name (springs.js)
let talk = null;                              // speech bubbles (talk.js), made once the bubble element exists
try { talk = new Talk(bubble, await (await fetch(new URL('app/defaults/messages.json', ROOT))).json()); }
catch (e) { send('error', { where: 'messages.json', msg: String(e) }); talk = new Talk(bubble, {}); }
talk.mind = () => (S.mind?.provider ?? 'off') !== 'off';

springRules = await (await fetch(new URL('app/defaults/springs.json', ROOT))).json();

// --- avatar + sizes ---
let av = null, anim = null;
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
  av?.springs.set({ hair: LIFE.hair_weight, clothes: LIFE.clothes_weight, breeze: LIFE.breeze * Math.min(1, LIFE.liveliness) });
  if (anim) {
    anim.liveliness = LIFE.liveliness; anim.idleSwitch = LIFE.idle_switch_time; anim.idleFade = LIFE.idle_transition_time;
    anim.danceSwitch = S.dance.switch ? S.dance.switch_seconds : 0; anim.danceFade = S.dance.transition_seconds;
    const style = S.avatar.style === 'masculine' ? 'm' : '';
    if (anim.style !== style) { anim.style = style; const n = anim.loopName; if (n) { anim.loopName = null; anim.play(n, 0.6); } }
    anim.lookBlend = { head: LIFE.head_blend / 0.7, spine: LIFE.spine_blend / 0.5, eye: LIFE.eye_blend };
  }
}
LIFE = lifeProfile();
const follow = new Follow();                             // how she follows your cursor
let H = 0, PPM = 0, CW = 0, CH = 0;                      // her height px, px per metre, canvas size
let canvasAt = null;                                     // [x, y] of the canvas's top-left, logical px
// --- Big Screen (Mate Engine's): she fills the screen, framed on her head and upper body, and keeps looking at
// you; the screen saver is the same with its own clips and ends at any input. Physics and the brain wait.
const big = { on: false, saver: false, cx: null, cy: 0, timer: 0 };
function setBig(on, saver = false) {
  if (on === big.on && (!on || saver === big.saver)) return;
  canvas.style.transition = 'opacity 0.45s'; canvas.style.opacity = '0';           // a fade (Mate Engine: 1 s)
  clearTimeout(big.timer);
  big.timer = setTimeout(() => {
    big.on = on; big.saver = on && saver; big.cx = null;
    if (on) { body.stopWalking(); talk.clear(); if (hands.active) hands.letGo(null); anim.endShot(0.3); }
    layout();
    setTimeout(() => { canvas.style.opacity = '1'; }, 60);
    lastActivity = performance.now(); sched.wake();
    send('evt', { kind: 'bigscreen', on, saver: big.saver });
  }, 460);
  sched.wake();
}
// Big Screen camera: 55% of her height fills the screen height, her head near the top; it follows her head
// slowly. Her input box is her projected bones (her lower part runs off the bottom of the screen).
const _bv = new THREE.Vector3();
function bigFrame(dt) {
  const k = S.avatar.chibi ? CHIBI_BODY : 1;
  const head = av.vrm.humanoid.getNormalizedBoneNode('head'); head.getWorldPosition(_bv);
  const ppm = world.h / (av.height * 0.55 * k), top = _bv.y + av.headTop * headScale() * k + 0.04;
  const tx = _bv.x, ty = top - world.h / 2 / ppm;
  if (big.cx === null) { big.cx = tx; big.cy = ty; }
  big.cx += (tx - big.cx) * Math.min(1, dt * 1.5); big.cy += (ty - big.cy) * Math.min(1, dt * 1.5);
  cam.left = -world.w / 2 / ppm; cam.right = world.w / 2 / ppm; cam.top = world.h / 2 / ppm; cam.bottom = -world.h / 2 / ppm;
  cam.updateProjectionMatrix();
  cam.position.set(big.cx, big.cy, 5);
  renderer.render(scene, cam);
  canvas.style.transform = 'translate(0px, 0px)';
  let x1 = Infinity, y1 = Infinity, x2 = -Infinity;
  for (const b of BOUND_BONES) {
    const n = av.vrm.humanoid.getRawBoneNode(b); if (!n) continue;
    n.getWorldPosition(_bv);
    const sx = (_bv.x - big.cx) * ppm + world.w / 2, sy = world.h / 2 - (_bv.y - big.cy) * ppm;
    x1 = Math.min(x1, sx); x2 = Math.max(x2, sx); y1 = Math.min(y1, sy);
  }
  const pad = world.h * 0.12;
  const r = { x: Math.max(0, Math.floor(x1 - pad)), y: Math.max(0, Math.floor(y1 - pad * 1.5)) };
  r.width = Math.min(world.w, Math.ceil(x2 + pad)) - r.x; r.height = world.h - r.y;
  if (r.x !== rect.x || r.y !== rect.y || r.width !== rect.width || r.height !== rect.height) { rect = r; send('rect', rect); }
  if (pictureWanted) takePicture();
}

// Mate Engine's chibi mode: the body at 0.6 of its size with the head twice as big (feet stay on the ground).
const CHIBI_BODY = 0.6, CHIBI_HEAD = 2;
const headScale = () => (S.avatar.chibi ? CHIBI_HEAD : 1);

// The canvas itself changes only together with the next picture of her (fitCanvas, in the frame): its size on the page
// at once, its drawing buffer (a lot of GPU memory, and every new one is extra until the old one is given back) once
// her size has stopped changing for BUFFER_MS. While it goes on changing (the wheel turned notch by notch) there is a
// new one at most every BUFFER_GAP ms: an old one is given back only 2 to 4 s later. Meanwhile her picture is
// stretched to the new size.
// `resizing`: the mouse wheel or the Size slider is at work; the canvas then grows and shrinks about the point that
// holds her (holdPoint), so that she stays put even if the page shows the new canvas size a frame before the picture.
const BUFFER_MS = 200, BUFFER_GAP = 3000;
const buf = { due: 1, timer: 0, css: '', made: 0, at: -1e9 };
let rescaled = false;                                  // her size changed since the last frame (springStep)
let drawn = false;                                     // while paused, the picture after a change of size (or the first after a crash) is still drawn
function holdPoint() {
  const hangs = body.state === 'hang' || body.state === 'pull';
  return [body.x + body.lag[0], hangs ? ledge.edge : body.y + body.lag[1]];   // her hands on the edge, or her feet / seat
}
function layout(resizing = false) {
  const hs = headScale(), was = [CW, CH];
  PPM = S.avatar.height * (S.avatar.chibi ? CHIBI_BODY : 1) / av.height;
  H = Math.round(PPM * (av.height + (hs - 1) * av.headTop));          // her real height, big head included
  av.vrm.humanoid.getRawBoneNode('head')?.scale.setScalar(hs);
  // Big enough for any pose (arms up when hanging: ~1.3 H; arms out: ~1.1 H wide); it follows her body.
  // Big Screen: the whole screen (the camera frames her head and upper body, see bigFrame).
  CW = big.on ? world.w : Math.round(H * 1.3); CH = big.on ? world.h : Math.round(H * 1.6);
  cam.left = -CW / 2 / PPM; cam.right = CW / 2 / PPM; cam.top = CH / 2 / PPM; cam.bottom = -CH / 2 / PPM;
  cam.updateProjectionMatrix();
  if (resizing && canvasAt && !big.on) {
    const [hx, hy] = holdPoint();
    canvasAt = [hx - (hx - canvasAt[0]) * CW / was[0], hy - (hy - canvasAt[1]) * CH / was[1]];
  } else canvasAt = null;
  rescaled = true; drawn = false;
  clearTimeout(buf.timer);
  if (!resizing || buf.due === 1) buf.due = 1;         // with the next frame
  else {
    const now = performance.now();
    buf.due = Math.max(now + BUFFER_MS, buf.at + BUFFER_GAP);
    buf.timer = setTimeout(() => sched.wake(), buf.due - now + 5);
  }
  if (body) applyMetrics();
}
// In the frame, just before she is drawn: a new buffer is empty until then.
function fitCanvas() {
  const css = `${CW} ${CH}`;
  if (css !== buf.css) { buf.css = css; canvas.style.width = CW + 'px'; canvas.style.height = CH + 'px'; }
  if (!buf.due || performance.now() < buf.due) return;
  buf.due = 0;
  if (canvasAt) canvasAt = canvasAt.map(Math.round);
  const pr = S.render.pixel_ratio || devicePixelRatio;
  if (canvas.width === Math.floor(CW * pr) && canvas.height === Math.floor(CH * pr) && renderer.getPixelRatio() === pr) return;
  renderer.setDrawingBufferSize(CW, CH, pr); buf.made++; buf.at = performance.now();
}

// Her page crashed and was loaded again: she is back where she was (boot.back, from the host), without her entrance. She is
// not drawn before the host has told us about the desktop, so that she doesn't show up somewhere else first.
let back = boot.back?.at ? { ...boot.back, since: performance.now() } : null;
function comeBack() {
  const b = back; back = null;
  const p = body.plat(b.platform), [x, y] = b.at;
  body.place(clampN(x, 0, world.w), Math.min(y, world.h));
  if (b.state === 'ground' && p && !p.ledge) body.y = p.y - 1;          // a pixel above it: she lands at once, and sits or lies if there is no room to stand
  else if ((b.state === 'hang' || b.state === 'pull') && p) body.hangFrom(p, 'hanging', 0);
  send('evt', { kind: 'back', at: [Math.round(body.x), Math.round(body.y)], state: body.state, platform: b.platform });
}

// joints of this model whose names don't say what they are (app/defaults/springs/<file>.json, made by tools/hairjoints.py)
async function springNames(url) {
  try { const j = await (await fetch(new URL(`app/defaults/springs/${url.split('/').pop().replace(/\.vrm$/i, '')}.json`, ROOT))).json(); return new Map(Object.entries(j.joints).flatMap(([k, ns]) => ns.map((n) => [n, k]))); } catch { return new Map(); }
}
let modelAsk = 0;
// returns false when another model was asked for meanwhile: that one comes, this one is thrown away
async function setModel(url) {
  const returns = !!back, ask = ++modelAsk, asked = performance.now();
  const next = await loadAvatar(url), names = await springNames(url);
  if (ask !== modelAsk) { disposeAvatar(next.vrm); return false; }
  // Her clothes are measured from the shape she was made in, so before anybody poses, places or turns her. From here on nothing waits:
  // no frame may see a half-made model.
  next.springs = new Springs(next.vrm, springRules, next.height, names);
  if (av) { if (hands.active) hands.letGo(null); gait.end(); softTurn = false; anim?.dispose(); disposeAvatar(av.vrm); }
  av = next; av.asked = asked;
  av.shell = av.springs.shell; av.info.springs = av.springs.count();
  anim = new Animator(av.vrm, (k, d) => send('evt', { kind: k, ...d }));
  anim.onInterrupt = (d) => { if (S.debug?.jumps) cutLog = { ...d, px: 0, bone: null, at: 0, t: 0 }; };
  anim.force('fly', S.avatar.fly_clip);
  anim.force('climb', S.avatar.climb_clip);
  for (const [state, label] of Object.entries(S.clips || {})) anim.force(state, label);
  applyLife();
  scene.add(av.root);
  layout();
  send('evt', { kind: 'model', url, ...av.info });
  const a = anim, t0 = performance.now();
  // Mate Engine's intro: once when she starts or a model loads, as soon as its clip is in (not after all of
  // them), then idle with a 1 s blend; the brain waits meanwhile
  a.onLoaded = (state) => {
    if (state !== 'intro' || a !== anim || returns || !S.avatar.intro || (body && (body.state !== 'ground' || brain?.task))) return;
    a.once('intro', { fade: 0.2, fadeOut: 1.0 });
    send('evt', { kind: 'intro', ms: Math.round(performance.now() - t0) });
    sched.wake();
  };
  a.load(animDefs, ROOT).then((r) => {
    if (a !== anim) return;                              // the model changed meanwhile
    applyMetrics(); gait.prepare();
    send('evt', { kind: 'clips', ms: Math.round(performance.now() - t0), loaded: r.loaded, missing: r.missing,
      metrics: JSON.parse(JSON.stringify(a.metrics, (k, v) => typeof v === 'number' ? +v.toFixed(3) : v)) });
    sched.wake();
  });
  if (brain) brain.api.anim = anim;
}

// sizes measured from the clips -> physics
let walkPace = 1;                            // how fast the walk clip plays on her own walks
function applyMetrics() {
  const m = anim.metrics;
  body.hangReach = (m.hangReach || av.height * 1.25) * PPM - H * 0.03;   // hands just over the edge
  const wv = anim.loopName === 'walk' ? anim.loop?.v : null;           // the walk she is doing now (each has its pace)
  const natural = (wv?.walkSpeed || m.walkSpeed || 0.8) * Math.sin(WALK_YAW) * PPM;    // px/s at the clip's own pace, seen from the front
  const want = S.behavior.walk_speed > 0 ? S.behavior.walk_speed : natural;
  walkPace = anim.walkPace = Math.max(0.6, Math.min(1.5, want / natural));
  body.walkNatural = natural; body.walkSpeed = natural * walkPace;
  // climbing: she rises as fast as the clip climbs, so her hands and feet stay where they grip; climb_speed
  // (px/s, 0 = the clip's own pace) speeds the clip up or down to match
  const cn = (anim.peek('climb')?.rate || 0) * PPM, cw = S.behavior.climb_speed > 0 ? S.behavior.climb_speed : cn;
  const cp = cn > 1 ? Math.max(0.5, Math.min(1.8, cw / cn)) : 1;
  anim.pace = { climb: cp, climb_down: cp };
  body.climbSpeed = cn > 1 ? cn * cp : (S.behavior.climb_speed || 45);
  const dn = (anim.peek('climb_down')?.rate || 0) * PPM;
  body.climbDownSpeedClip = dn > 1 ? dn * cp : body.climbSpeed;
}

const world = { w: innerWidth, h: innerHeight, top: 0, platforms: [] };
let body = null, brain = null;
const gait = new Gait({ anim: () => anim, get body() { return body; }, settings: () => S, ppm: () => PPM, pace: () => walkPace, log: (k, d) => send('evt', { kind: k, ...d }) });
await setModel(boot.model);
body = new Body(S, H);
applyMetrics();
brain = new Brain(S, { body, anim, log: (k, d) => send('evt', { kind: k, ...d }), ppm: () => PPM, settings: () => S });
// every order to her comes through here (act.js): the menus and D-Bus ('do' commands), later an AI
const act = new Act({ brain: () => brain, mood: (n, v, ms) => mood(n, v, ms, 0), say: (o) => sayIt(o), look: (at, ms) => lookThere(at, ms), log: (k, d) => send('evt', { kind: k, ...d }) });
brain.api.act = act;
body.setWorld(world);
body.place(world.w * S.avatar.start_x, world.h);
body.state = 'ground'; body.platform = 'floor';
const ledge = new Ledge({ av: () => av, anim: () => anim, body, ppm: () => PPM, H: () => H, world, settings: () => S,
  log: (k, d) => send('evt', { kind: k, ...d }) });

// --- state for the frame policy ---
let paused = false, hidden = false, screencast = false;
let lastActivity = performance.now();        // last time anything moved / changed
let hovering = false;
let mouseAt = null;                          // [x, y] of the last pointer event over her
const pokes = [];                            // times of recent pokes (poked again and again: annoyed)
let cursor = null;                           // {x, y, t: when it last moved}, from the host (Hyprland)
let headAt = null;                           // her head on screen last frame [x, y]
let hipsAt = null;                           // her hips on screen last frame [x, y]
const glance = { at: 0, yaw: 0, pitch: 0, w: 0 };
const sway = { px: null, py: 0, vx: 0, vy: 0, a: 0, aV: 0 };
let attachedTo = undefined;
let walkV = null, flyFast = false, faceKey = '', lifeFps = 10, leanRoll = 0, clipKey = '';
const moods = [];                            // [{at, name, value}] expression changes scheduled ahead
let tired = { level: 0, until: 0 };          // the mood 'tired': no expression of its own (motion.js: eyes, head)
function mood(name, value, holdMs = 0, after = 0) {
  if (name === 'tired') { tired = { level: value, until: holdMs ? performance.now() + holdMs : Infinity }; return; }
  anim.setExpression(name, value);
  if (holdMs) moods.push({ at: performance.now() + holdMs, name, value: after });
}

// --- the settings panel (panel.js), beside her ---
// While it is open she stays where she is (Mate Engine does the same) unless you ask her for something or move her.
const panel = new Panel({ send, settings: () => S, preview: () => applySettings(S), world, box: () => rect, height: () => H, head: () => headAt,
  held: () => press !== null || body.state === 'held', power: () => power, wearing: () => wearing, portrait: (path) => { portraitOf = path; portraitAt = performance.now(); sched.wake(); },
  model: () => ({ name: /\p{L}/u.test(av?.info.name || '') ? av.info.name : wearing.split('/').pop().replace(/\.vrm$/i, ''), tris: av?.info.tris }),       // (a file may call itself "0")
  opened: () => { brain.stayPut = true; if (brain.task && body.state === 'ground' && ['stroll', 'visit'].includes(brain.taskName)) brain.abort('panel'); sched.wake(); },
  closed: () => { brain.stayPut = false; brain.next = Math.max(brain.next, performance.now() + 4000); portraitOf = null; } });
let chat = null;                              // the chat box (chat.js), made at the end of this file
let wearing = S.avatar.model;                 // the model she has on (as settings.toml names it)
on('panel', (m) => panel.show(m));
on('panel-state', (m) => panel.setState(m.state));
on('models', (m) => panel.setModels(m.models));
on('suggest', (m) => panel.suggest(m));
on('note', (m) => panel.refused(m));

// --- input: drag, throw, poke, hover ---
let press = null;                             // {x, y, t} while the button is down on her
let lastMouse = 0;                            // time of the last mouse event (stale-press guard)
const inBody = (x, y) => x >= rect.x && x <= rect.x + rect.width && y >= rect.y && y <= rect.y + rect.height;

addEventListener('mousemove', (e) => {
  if (panel.owns(e) && !press && body.state !== 'held') { pointerLeft(); return; }      // on the settings panel, not on her
  const x = e.clientX, y = e.clientY, inside = inBody(x, y);
  lastMouse = performance.now();
  mouseAt = inside ? [x, y, lastMouse] : null;
  if (inside && !press) patTrack(x, y, lastMouse);
  if (S.debug.log_mouse) send('evt', { kind: 'mousemove', x, y, inBody: inside });
  if (press && body.state !== 'held' && !big.on && (Math.hypot(x - press.x, y - press.y) > 6 || performance.now() - press.t > 220)) {
    if (anim.shotName === 'intro') anim.endShot(0.25);
    body.grabAt(press.x, press.y);
    pickGrab(press.x, press.y);
    brain.onEvent({ kind: 'dragstart' });
    send('evt', { kind: 'dragstart' }); send('sound', { kind: 'picked_up' });
    mood('surprised', 0.35); mood('happy', 0.3);
  }
  if (body.state === 'held') { body.dragTo(x, y); sched.wake(); }
  if (inside !== hovering) {
    hovering = inside; mood('happy', inside && !brain.asleep ? 0.45 : 0); sched.wake();
    // (the wave when you come back is a reaction now: [welcome_back] in reactions.toml, from the away sense)
  }
});
addEventListener('mousedown', (e) => {
  const x = e.clientX, y = e.clientY, inside = inBody(x, y) && !panel.owns(e);
  send('evt', { kind: 'mousedown', x, y, inBody: inside, button: e.button, panel: panel.owns(e) });
  if (!inside || e.button !== 0) return;
  press = { x, y, t: performance.now() }; lastMouse = press.t;
});
addEventListener('mouseup', () => endPress(true));
// Right-click on her: the menu (the host shows the tray's menu as a popover there); never WebKit's own menu.
addEventListener('contextmenu', (e) => {
  e.preventDefault();
  if (inBody(e.clientX, e.clientY) && !panel.owns(e) && body.state !== 'held') send('menu', { x: Math.round(e.clientX), y: Math.round(e.clientY) });
});
// --- head pat: rub the cursor over her head, no click (Mate Engine's rule) ---
// Over her head (a circle round the head bone), either circling it (540 degrees in all) or wiggling across it
// (150 px of back and forth with 3+ turns); a pause of 0.6 s or leaving the head starts the count again.
// While you keep rubbing she keeps laughing; 0.5 s cooldown between pats.
const pat = { ang: 0, lastAng: null, wig: 0, dir: 0, turns: 0, lastX: null, lastT: 0, until: 0, cool: 0 };
function patReset() { pat.ang = 0; pat.lastAng = null; pat.wig = 0; pat.dir = 0; pat.turns = 0; pat.lastX = null; }
function patTrack(x, y, now) {
  if (!S.interact.head_pat || !headAt) return;
  const r = Math.hypot(x - headAt[0], y - headAt[1]), R = 0.16 * PPM * headScale();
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
    if (!pat.until || now > pat.until) { send('evt', { kind: 'headpat', how: Math.abs(pat.ang) >= 3 * Math.PI ? 'circles' : 'wiggle' }); send('sound', { kind: 'head_pat' }); }
    if (now > sparkAt) { sparkle(5, '♡♡✦', 0.3); sparkAt = now + 900; }
    pat.until = now + 1200; pat.cool = now + 500;
    pat.ang = 0; pat.wig = 0; pat.turns = 0;
    sched.wake();
  }
}
// In the frame: while being patted she laughs (the whole body when she stands idle, a smile otherwise).
function patStep(now) {
  if (!pat.until || now > pat.until) return;
  mood('happy', 1, 1500, 0); mood('surprised', 0);
  const idle = body.state === 'ground' && brain.pose === 'stand' && !body.walkDir && !brain.asleep;
  if (idle && anim.has('headpat') && anim.shotName !== 'headpat') {
    if (brain.task) brain.abort('headpat');
    anim.once('headpat', { dead: 0.35, fade: 0.25, fadeOut: 1.0 });          // Mate Engine: 0.25 s in, 1 s out
    brain.onEvent({ kind: 'poke', head: true });                  // a pat counts as attention, like a poke
  }
}

// Sparkles round her (chibi toggle, head pat, dancing; Mate Engine's particles, much simpler): CSS-animated
// spans that the compositor moves by itself (no frames of ours), removed when their animation ends.
const SPARK_COLOURS = ['#fff6b0', '#ffd1f0', '#c9f1ff', '#ffffff'];
function sparkle(n = 14, chars = '✦✦✧', area = 0.85) {
  if (!S.avatar.particles || !rect.width || hidden) return;
  for (let i = 0; i < n; i++) {
    const s = document.createElement('span');
    s.className = 'spark'; s.textContent = chars[Math.floor(Math.random() * chars.length)];
    s.style.left = Math.round(rect.x + Math.random() * rect.width) + 'px';
    s.style.top = Math.round(rect.y + Math.random() * rect.height * area) + 'px';
    s.style.setProperty('--dx', Math.round((Math.random() - 0.5) * 60) + 'px');
    s.style.setProperty('--dy', Math.round(-20 - Math.random() * 50) + 'px');
    s.style.animationDelay = (Math.random() * 0.6).toFixed(2) + 's';
    s.style.fontSize = Math.round(10 + Math.random() * 10) + 'px';
    s.style.color = SPARK_COLOURS[Math.floor(Math.random() * SPARK_COLOURS.length)];
    s.addEventListener('animationend', () => s.remove());
    document.body.appendChild(s);
  }
}
let sparkAt = 0;

// Mouse wheel over her: bigger / smaller, 10% a notch (Mate Engine's avatar size), eased; saved when you stop.
let sizeTarget = 0, sizeSaveAt = 0;
addEventListener('wheel', (e) => {
  if (!S.interact.scroll_resize || panel.owns(e) || !inBody(e.clientX, e.clientY) || body.state === 'held') return;
  e.preventDefault();
  sizeTarget = Math.round(Math.max(80, Math.min(600, (sizeTarget || S.avatar.height) * Math.pow(1.1, -Math.sign(e.deltaY)))));
  sched.wake();
}, { passive: false });
function resizeStep(dt, now) {
  if (!sizeTarget) return;
  const cur = S.avatar.height;
  if (Math.abs(sizeTarget - cur) < 0.6) {
    if (cur !== sizeTarget) { S.avatar.height = sizeTarget; layout(true); body.configure(S, H); applyMetrics(); }
    if (!sizeSaveAt) sizeSaveAt = now + 800;
    if (now >= sizeSaveAt) { send('set', { section: 'avatar', key: 'height', value: sizeTarget }); sizeTarget = 0; sizeSaveAt = 0; }
    return;
  }
  sizeSaveAt = 0;
  S.avatar.height = Math.round(cur + (sizeTarget - cur) * Math.min(1, dt * 10)) || sizeTarget;
  if (Math.abs(S.avatar.height - cur) < 1) S.avatar.height = sizeTarget;
  layout(true); body.configure(S, H); applyMetrics();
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
  } else if (poke && ringing && ringing.what !== 'focus_back' && performance.now() - ringing.since > RING_GUARD_MS) {
    send('dismiss', {});                            // one click on her while it rings: it stops (instead of a poke)
  } else if (poke) {
    // A click without a drag: poke. She reacts where she stands; no hop (a hop made her land, and the
    // landing clip replaced the reaction). On the head it is a pat: she laughs / smiles instead.
    const wasAsleep = brain.asleep;
    const onHead = at.y < rect.y + rect.height * 0.24;
    send('evt', { kind: 'poke', asleep: wasAsleep, head: onHead }); send('sound', { kind: onHead ? 'head_pat' : 'poke' });
    brain.onEvent({ kind: 'poke', head: onHead });
    const now = performance.now();
    pokes.push(now); while (pokes.length && now - pokes[0] > 6000) pokes.shift();
    const annoyed = !wasAsleep && !onHead && pokes.length >= 3 && anim.has('poke_annoyed');
    if (body.state === 'ground' && brain.pose === 'stand' && !wasAsleep) {
      if (annoyed) { anim.once('poke_annoyed', { dead: 0.25, fade: 0.15, fadeOut: 0.5 }); pokes.length = 0; }
      else anim.once(onHead && anim.has('headpat') ? 'headpat' : 'poke', { dead: 0.25, fade: 0.15, fadeOut: 0.5 });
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
function pointerLeft() { mouseAt = null; if (hovering && body.state !== 'held') { hovering = false; mood('happy', 0); sched.wake(); } }
document.documentElement.addEventListener('mouseleave', pointerLeft);
addEventListener('mouseout', (e) => { if (!e.relatedTarget) pointerLeft(); });

// --- host messages ---
on('world', (m) => {
  if (film && !m.made) return;                // (test:film: a made-up desktop)
  Object.assign(world, m.world);
  body.setWorld(world);
  if (back) comeBack();
  brain.onEvent({ kind: 'world', world });
  sched.wake();
});
// The desktop changed under her (the host diffs its worlds): the bar shown or hidden, the workspace, the
// monitors. Up at the top when the bar goes or comes, she notices (the hang itself moves in physics.js).
let barLine = '';
on('desktop', (m) => {
  brain.onEvent({ kind: 'desktop', ...m });
  if (m.what === 'bar' && barLine && talk.text === barLine) talk.clear();        // (it says the opposite of what is there now)
  if (m.what === 'bar' && !m.moved && nearTop()) {
    mood('surprised', 0.75, 1400, 0);
    reactLine(m.visible ? 'bar_shown' : 'bar_hidden'); barLine = talk.text;
  }
  send('evt', { kind: 'desktop-seen', what: m.what, near: nearTop(), state: body.state });
  sched.wake();
});
// up at the top of the screen: hanging from the bar or a top edge, or on a window top close under it
function nearTop() {
  const top = world.top || 0;
  if (body.state === 'hang' || body.state === 'pull') return (body.plat(body.platform)?.y ?? 999) < top + H * 0.5;
  return (body.state === 'ground' || body.state === 'climb') && body.y - H * 1.1 < top + H * 0.3;
}
function reactLine(state) {
  if (S.interact?.random_messages === false || talk.talking) return;
  talk.say(talk.pick(state, S.interact?.message_language || 'en'));
}
// act.js: say a line of messages.json, or a text
function sayIt({ text, line }) {
  const t = text || talk.pick(line, S.interact?.message_language || 'en');
  if (t) { talk.say(t, performance.now(), { firm: true, own: !!text }); sched.wake(); }
  return !!t || talk.mind();       // (with her mind on most ready-made lines are left out: talk.js)
}
// act.js: look at something for a moment: the cursor, you, a side of the screen, or a place her brain knows by name
let gaze = null;                              // { point() -> [x, y] on the screen, until }
function lookThere(at, ms) {
  const side = { you: [0, 0], left: [-2, 0], right: [2, 0], up: [0, -1.2], down: [0, 0.9] }[at];
  // a corner or edge of the screen (where Noctalia shows notifications: 'top_right', 'bottom_center', ...)
  const corner = /^(top|bottom|center)_(left|right|center)$/.exec(at);
  const window = /^0x[0-9a-f]+$/i.test(at);           // (a window that has just opened: her world may not have it yet)
  if (!side && !corner && !window && !(at === 'cursor' ? cursor : brain.surface(at))) return false;
  const place = () => { const p = brain.surface(at); return p && [(p.x1 + p.x2) / 2, p.y]; };
  const screen = () => [{ left: 0.08, center: 0.5, right: 0.92 }[corner[2]] * world.w,
    corner[1] === 'top' ? (world.top ?? 0) + 40 : corner[1] === 'bottom' ? world.h - 40 : world.h / 2];
  gaze = { until: performance.now() + ms, point: side ? () => [headAt[0] + side[0] * H, headAt[1] + side[1] * H] : corner ? screen : at === 'cursor' ? () => [cursor.x, cursor.y] : place };
  lastActivity = performance.now(); sched.wake();
  return true;
}
// what she notices (the host's senses), and what she shows of it (react.js)
const react = new React({ act, settings: () => S, log: (k, d) => send('evt', { kind: k, ...d }), asleep: () => brain.asleep,
  sound: (kind) => send('sound', { kind }), strength: () => focusing ? 'focus' : S.awareness.strength,
  busy: (urgent) => (paused || hidden ? 'hidden' : press !== null || body.state === 'held' ? 'held' : hands.active ? 'your hand' : panel.open ? 'the panel is open'
    : big.on ? 'big screen' : anim.shotName === 'intro' ? 'intro' : !av || (body.state !== 'ground' && body.state !== 'hang') ? 'on the move' : brain.asleep && !urgent ? 'asleep' : null),
  calm: () => body.state === 'ground' && brain.pose === 'stand' && (!brain.task || ['rest', 'stand', 'stroll', 'gesture', 'emote'].includes(brain.taskName)) });
on('sense', (m) => { react.notice(m.event, m.quiet); sched.wake(); });
on('reactions', (m) => react.setList(m.list));
panel.c.reacted = () => react.lately;
on('aware', (m) => panel.setAware(m));
on('screencast', (m) => { screencast = !!m.active; });
on('power', (m) => {
  power = { ac: !!m.ac, full: !!m.full }; applyLife();
  send('evt', { kind: 'power', ...power, liveliness: LIFE.liveliness }); sched.wake();
});
let musicOn = false;                          // an allowed app plays music (the host tells us)
let musicTier = 'none';                       // what she hears ([dance] listen): beat (dance), calm (sway), none
const groove = { w: 0, phase: 0, nod: 0 };            // the sway to calm music (an overlay on her idle or sitting clip)
let musicBpm = 0;                             // its tempo, when her ear found a steady one
let musicSince = 0;                           // when the music started (her ear decides in ~5 s; she nods meanwhile)
const EAR_DECIDES_MS = 5500;
let focusing = false;                         // a focus session's work time (round 3.7): she reacts as in Focus, sits on your window
let ringing = null;                           // an alarm, a timer or a break call rings: { what, since, timer }
const RING_GUARD_MS = 1500;                   // a click this soon after it starts is still a poke (it was on its way already)
const CALL_LINE = { alarm: 'alarm_ring', timer: 'timer_done', focus_done: 'focus_done', focus_break: 'focus_break', focus_back: 'focus_back' };
on('bigscreen', (m) => setBig(!!m.on, !!m.saver));
on('music', (m) => { if (m.playing && !musicOn) musicSince = performance.now(); musicOn = !!m.playing; musicTier = musicOn ? m.tier || 'beat' : 'none'; musicBpm = m.bpm || 0; brain.onEvent({ kind: 'music', playing: dancing() }); sched.wake(); });
function dancing() { return musicOn && musicTier === 'beat' && S.dance.to_music; }

// --- alarms, timers, focus sessions (the host's timers.py keeps the time; here only what she does) ---
on('timers', (m) => panel.setTimers?.(m));
on('sound-actions', (m) => panel.setSound?.(m));
on('sound-library', (m) => panel.setSoundLib?.(m));
on('sound-said', (m) => panel.say(m.text, { bad: true }));
on('focus', (m) => {
  focusing = brain.focus = !!m.on;
  if (focusing) {
    if (brain.asleep) act.do('wake', {}, 'you');
    act.do('visit', {}, 'you');                     // over to your window (if there is one she can sit on), then she sits there
    if (m.start) act.do('say', { line: 'focus_start' }, 'you');
  }
  sched.wake();
});
on('ring', (m) => {
  clearInterval(ringing?.timer);
  if (!m.on) {
    if (ringing && ['click', 'you'].includes(m.how)) mood('happy', 0.8, 1800, 0);
    ringing = null; return;
  }
  ringing = { what: m.what, since: performance.now() };
  callYou(m.what, true);
  if (m.what !== 'focus_back')                      // again now and then while it rings, when she is free
    ringing.timer = setInterval(() => { if (ringing && !brain.busyTask && body.state === 'ground') callYou(ringing.what, false); }, 9000);
});
on('missed', () => { act.do('say', { line: 'alarm_missed' }, 'you'); mood('sad', 0.5, 3000, 0); });
// She calls you: an alarm or timer (waves, then calls out), a break (stretches, then calls), back to work (over to your window)
function callYou(what, first) {
  if (brain.asleep) act.do('wake', {}, 'you');
  if (what === 'focus_back') { /* the 'focus' message already sent her over to your window */ }
  else if (what === 'focus_break' && first) act.do('gesture', { clip: 'Stretches her arms (Mixamo)' }, 'you').ok || act.do('gesture', { clip: 'Stretch (Sachi, CC0)' }, 'you');
  else if (first && anim.has('greet')) act.do('greet', {}, 'you');
  else act.do('gesture', { clip: 'Calls out (Quaternius)' }, 'you').ok || act.do('greet', {}, 'you');
  act.do('say', { line: CALL_LINE[what] }, 'you');
  act.do('look', { at: 'you', seconds: 3 }, 'you');
  mood(what === 'focus_back' || what === 'focus_done' ? 'happy' : 'surprised', 0.7, 2500, 0);
}
on('cursor', (m) => { if (!armBench && !film) cursor = { x: m.x, y: m.y, t: cursor ? performance.now() : -1e9 }; });   // the first report isn't a move
on('settings', async (m) => { await applySettings(m.settings, m.model); panel.settings(); });
// next: the settings; on top of them what you are changing on the panel right now (a preview: nothing is saved yet)
async function applySettings(next, model = boot.model) {
  const old = S; S = panel.overlay(next);
  brain.configure(S);
  brain.onEvent({ kind: 'music', playing: dancing() });
  applyLights();
  applyLife();
  hud.hidden = !S.debug.hud;
  if (model !== boot.model) {
    const name = S.avatar.model; boot.model = model;
    try { if (await setModel(model) !== false) { wearing = name; panel.modelDone(); } } catch (e) {       // a damaged file: she keeps the one she has
      if (boot.model === model) boot.model = av.url;
      send('error', { where: 'model', msg: String(e?.message || e) }); panel.modelDone(String(e?.message || e));
    }
    body.configure(S, H);
  }
  else if (old.avatar.height !== S.avatar.height || old.render.pixel_ratio !== S.render.pixel_ratio || old.avatar.chibi !== S.avatar.chibi) {
    layout(old.render.pixel_ratio === S.render.pixel_ratio && old.avatar.chibi === S.avatar.chibi);
    if (old.avatar.chibi !== S.avatar.chibi) { sparkle(); mood('happy', 0.8, 1500, 0); }
  }
  body.configure(S, H);
  if (old.avatar.fly_clip !== S.avatar.fly_clip) anim.force('fly', S.avatar.fly_clip);
  if (old.avatar.climb_clip !== S.avatar.climb_clip) anim.force('climb', S.avatar.climb_clip);
  let picked = false;
  for (const [state, label] of Object.entries(S.clips || {})) picked = anim.force(state, label) || picked;
  if (picked) { anim.measure(); gait.prepare(); }      // another walk has another pace, another hang another reach
  applyMetrics();
  lastActivity = performance.now(); sched.wake();
}
on('command', (m) => {
  if (m.name === 'hidden' || m.name === 'panel-close') panel.close();
  if (m.name === 'pause') { paused = true; body.stopWalking(); }
  else if (m.name === 'resume') { paused = false; lastActivity = performance.now(); }
  else if (m.name === 'hidden') hidden = true;
  else if (m.name === 'shown') { hidden = false; lastActivity = performance.now(); }
  else if (m.name === 'reset') { brain.abort('reset'); body.place(world.w * S.avatar.start_x, world.top + H + 10); lastActivity = performance.now(); }
  if (m.name === 'picture') pictureWanted = true;
  if (m.name === 'picture-saved') talk.say(S.interact.message_language === 'ja' ? 'はい、チーズ！（写真を保存したよ）' : 'Say cheese~ (saved to Pictures/Alice)');
  if (m.name === 'hint') talk.say(m.text);
  if (m.name === 'do' && anim.shotName === 'intro') anim.endShot(0.4);       // asked to do something: intro ends
  if (m.name === 'do' && m.what?.startsWith('test:ui ')) send('evt', { kind: 'ui', ...panel.probe(m.what.slice(8)), panel: panel.rect() });
  else if (m.name === 'do' && m.what?.startsWith('test:set ')) { const [, k, v] = /^test:set (\S+) (.*)$/.exec(m.what); panel.save(k, JSON.parse(v)); }
  else if (m.name === 'do' && m.what?.startsWith('test:')) testCommand(m.what.slice(5).trim().split(/\s+/));
  else if (m.name === 'do') act.do(m.what, m.options || {});
  send('evt', { kind: 'command', name: m.name, what: m.what });
  sched.wake();
});

// Test hooks (tools/stucktest.py, edgetest.py; through the D-Bus Do method as 'test:<cmd> <args>'):
//   place X Y   put her at (X, Y) (her feet), falling from there
//   catch X Y   put her there and let go as if dropped: she catches an edge at her chest if there is one
//   hover X Y   flying, hovering at (X, Y)
//   blush L     cheeks at level L (0..1)
//   reactfree   her reactions forget when the last ones were (no waiting for the strength's limit and cooldowns)
//   fall        she loses her hold: falls from whatever she does (climbing, hanging, ...)
//   shot STATE NAME   play a one-shot clip of that state, the one whose file name has NAME in it
//   slow K      she moves at K times her speed (0.3: slow motion; 1: normal again)
//   walk DX     walk DX px from where she is (right: +)
//   trace S     S seconds of her walking, frame by frame: where she is, her turn, her soles on the screen, her look ('trace' events)
//   strip S N   a picture of her every S seconds, N of them on one sheet (saved like a picture of her; ALICE_PICTURES: where)
//   film S FPS  pictures of her for S seconds (film.js); from then on the desktop is only what 'world JSON' says (a made-up one)
//   jump DX     a jump on the spot, DX px to the side
//   her WHAT    she does that by herself (as if she had chosen it)
//   mouse X Y   a made-up cursor at (X, Y) (with film: yours is not used)
//   drag DX S   picked up by the chest without a mouse, swung DX px to each side for S seconds, let go
//   dead 0|1, drape 0|1   dead blending, the hair-and-skirt ledge off or on (to compare)
//   springs bench         springbench.js: the same movement at 16, 36, 72, 144 frames per second ('springs' event)
//   springs hang          hangbench.js: how far her long strands hang from straight down once she is still ('hang' event and a picture)
//   springs cover         hangbench.js: how much of her hips her skirt leaves bare in the pose she is in ('cover' event and a picture)
//   arms [LABEL PHASE ..]  armbench.js: a made-up cursor round her, how deep her hands and forearms go into her ('arms' event and a picture)
//   hands [plain|measure|film SCENE ..]  handbench.js: a cursor that moves like a real hand, and what she makes of it ('hands' event)
//   seams [now own nobody noarm nomodel nothing]  seambench.js: do her clothes tear with an arm up or across? (without: her body, her arms, the model's shapes; 'seams' event and a picture)
//   ui NAME     where that part of the settings panel is (a 'ui' event; panel.js probe)
//   set KEY V    change a setting as the panel does (V: JSON)
//   hold S      her brain does nothing for S seconds (she stays where she is: a hang goes on)
//   wheel MS N N ..   mouse wheel over her, a notch every MS ms: -8 14 = 8 notches smaller, then 14 bigger (an 'evt' sized at the end)
//   slide LO HI S END   the Size slider dragged up and down between LO and HI px for S seconds, let go at END ('sized')
function testDrag(dx, secs) {
  const x0 = rect.x + rect.width / 2, y0 = rect.y + rect.height * 0.4, t0 = performance.now();
  pickGrab(x0, y0); body.grabAt(x0, y0);
  const step = () => {
    const t = (performance.now() - t0) / 1000; lastActivity = performance.now();
    if (t >= secs || body.state !== 'held') { if (body.state === 'held') body.release(); sched.wake(); return; }
    body.dragTo(x0 + dx * Math.sin(Math.max(0, t - 1) * 2.4) * Math.min(1, t), y0 - Math.min(1, t * 1.5) * H * 1.2);
    sched.wake(); requestAnimationFrame(step);
  };
  step();
}
function testCommand([cmd, a, b, ...more]) {
  if (cmd === 'wheel') {
    const notches = [b, ...more].map(Number).flatMap((n) => Array(Math.abs(n)).fill(Math.sign(n)));
    const id = setInterval(() => {
      if (!notches.length) { if (!sizeTarget && !buf.due) { clearInterval(id); send('evt', { kind: 'sized', height: S.avatar.height, buffers: buf.made }); } return; }
      canvas.dispatchEvent(new WheelEvent('wheel', { deltaY: -100 * notches.shift(), clientX: rect.x + rect.width / 2, clientY: rect.y + rect.height / 2, bubbles: true, cancelable: true }));
    }, Math.max(10, +a || 70));
    return;
  }
  if (cmd === 'slide') {
    const [lo, hi, secs, end] = [a, b, ...more].map(Number), t0 = performance.now();
    const step = () => {
      const t = (performance.now() - t0) / 1000, f = (t / 2.5) % 1;
      if (t < secs) { panel.try('avatar.height', Math.round(lo + (hi - lo) * (f < 0.5 ? f * 2 : 2 - f * 2))); requestAnimationFrame(step); return; }
      panel.save('avatar.height', end);
      setTimeout(() => send('evt', { kind: 'sized', height: S.avatar.height, buffers: buf.made }), BUFFER_MS * 2);
    };
    step();
    return;
  }
  if (cmd === 'click') { press = { x: rect.x + rect.width / 2, y: rect.y + rect.height * (a === 'head' ? 0.1 : 0.6) }; endPress(true); return; }   // (tests: a click on her, no mouse)
  if (cmd === 'reactfree') { react.last = -1e9; react.at.clear(); return; }      // (tests: no waiting for the strength's limit)
  if (cmd === 'blush') { av.blush?.set(+a || 0); lastActivity = performance.now(); return; }
  if (cmd === 'fall') { brain.abort('test'); body.fall('test'); lastActivity = performance.now(); return; }
  if (cmd === 'shot') { anim.once(a, { fade: 0.3, fadeOut: 0.5, match: b && new RegExp(b) }); lastActivity = performance.now(); return; }
  if (cmd === 'slow') { slow = Math.max(0.05, Math.min(1, +a || 1)); return; }
  if (cmd === 'walk') { const to = +a || 0; brain.abort('test'); body.walkTo(body.x + to); lastActivity = performance.now(); return; }
  if (cmd === 'trace') { trace = { left: +a || 5, t: 0, rows: [] }; return; }
  if (cmd === 'strip') { strip = { every: +a || 0.1, n: +b || 20, i: 0, t: 0, c: null }; return; }
  if (cmd === 'world') { window.aliceReceive({ type: 'world', made: true, world: JSON.parse(a) }); return; }
  if (cmd === 'film') { import('./film.js').then((m) => { film = m.film({ secs: +a, fps: +b, canvas, send, where: () => ({ text: talk.text.slice(0, talk.shown), head: headAt, task: brain.taskName, loop: anim.shotName || anim.loopName, clip: brain.clip, bubble: talk.at, mouse: cursor && [cursor.x, cursor.y], blush: av.blush?.level }) }); sched.wake(); }); return; }
  if (cmd === 'her') { brain.start(a, performance.now(), false, {}, 'her'); lastActivity = performance.now(); return; }
  if (cmd === 'mouse') { cursor = { x: +a, y: +b, t: performance.now() }; canvas.dispatchEvent(new MouseEvent('mousemove', { clientX: +a, clientY: +b, bubbles: true })); sched.wake(); return; }
  if (cmd === 'dead') { anim.deadBlend = a !== '0'; return; }
  if (cmd === 'drape') { av.drape.enabled = a !== '0'; return; }
  if (cmd === 'jump') {
    brain.abort('test'); anim.once('crouch', { fade: 0.12, fadeOut: 0.12 });
    setTimeout(() => { const p = body.plat(body.platform); if (p && body.state === 'ground') body.jumpTo(p, body.x + (+a || 0)); sched.wake(); }, 260 / slow);
    lastActivity = performance.now(); return;
  }
  if (cmd === 'springs') {
    if (a === 'bench') Promise.all([import('./springbench.js'), import('./whipbench.js')]).then(([m, w]) => { const whip = w.whip(av); if (b === 'whip') { send('evt', { kind: 'springs', whip }); return; } send('evt', { kind: 'springs', ...m.bench(av, PPM, b), whip }); prevRoot.copy(av.root.position); hairOf = null; })
      .catch((e) => send('error', { where: 'springbench', msg: String(e?.stack || e) }));
    else if (a === 'hang') import('./hangbench.js').then((m) => { const { img, ...r } = m.hang(av); send('evt', { kind: 'hang', ...r }); send('picture', { data: img }); prevRoot.copy(av.root.position); hairOf = null; })
      .catch((e) => send('error', { where: 'hangbench', msg: String(e?.stack || e) }));
    else if (a === 'cover') import('./hangbench.js').then((m) => { const { img, ...r } = m.cover(av); send('evt', { kind: 'cover', loop: anim.loopName, ...r }); send('picture', { data: img }); }).catch((e) => send('error', { where: 'hangbench', msg: String(e?.stack || e) }));
    else if (a === 'hangs') import('./hangs.js').then(async (m) => {        // (her clip held at its first pose: hair falls in front of an arm or behind it, as she happens to stand)
      const act = anim.loop?.action; if (act) { act.time = 0; act.paused = true; } const hold = setInterval(() => { lastActivity = performance.now(); sched.wake(); }, 100);
      await new Promise((r) => setTimeout(r, 2500)); const rows = await m.hangs(av); if (b) send('picture', { data: (await import('./hangbench.js')).picture(av, [], [b, ...more].join(' ')) }); clearInterval(hold); if (act) act.paused = false; send('evt', { kind: 'hangs', url: boot.model, measured: m.measured(av), rows });
    }).catch((e) => send('error', { where: 'hangs', msg: String(e?.stack || e) }));
    lastActivity = performance.now(); return;
  }
  if (cmd === 'arms') { armTest(a || '', [b, ...more].filter(Boolean)).catch((e) => send('error', { where: 'armbench', msg: String(e?.stack || e) })); lastActivity = performance.now(); return; }
  if (cmd === 'hands') { armTest(a || 'measure', [b, ...more].filter(Boolean), true).catch((e) => send('error', { where: 'handbench', msg: String(e?.stack || e) })); lastActivity = performance.now(); return; }
  if (cmd === 'seams') { import('./seambench.js').then((m) => m.run(av, [a, b, ...more].filter(Boolean).length ? [a, b, ...more].filter(Boolean) : undefined)).then(({ res, img }) => { prevRoot.copy(av.root.position); hairOf = null; send('evt', { kind: 'seams', res }); send('picture', { data: img }); }).catch((e) => send('error', { where: 'seambench', msg: String(e?.stack || e) })); lastActivity = performance.now(); return; }
  if (cmd === 'hold') { brain.abort('test'); brain.holdUntil = performance.now() + (+a || 0) * 1000; return; }
  const x = +a, y = +b;
  if (!Number.isFinite(x) || !Number.isFinite(y)) return;
  if (cmd !== 'drag') brain.abort('test');
  body.place(x, y);
  hipTrail.length = 0; prevBone.clear();      // a teleport, not a pop
  if (cmd === 'drag') { testDrag(x, y); return; }
  if (cmd === 'catch') { body.grabAt(x, y); body.samples = []; body.release(); }
  else if (cmd === 'hover') body.flyTo(x, y);
  lastActivity = performance.now();
}

// How much her legs are posed by legs.js: seated on an edge (legs over the front), by the sit loop's weight;
// a seated gesture keeps it; standing up lets go.
const sitLegs = new SitLegs();
function edgeSitWeight() {
  if (S.avatar?.sit_legs === false) return 0;
  const edge = (body.state === 'ground' && brain.seat === 'edge') || (body.state === 'held' && body.snap?.kind === 'sit');
  if (!edge || anim.shotName === 'stand_up' || anim.shotName === 'sit_down') return 0;
  // (all sit layers: when the idle cycling swaps sit clips, the old one fades out as the new one fades in)
  let w = 0;
  for (const x of anim.layers) if (!x.once && (x.name === 'sit' || x.name === 'sit_m')) w += x.w;
  return Math.min(1, w);
}

// --- frame ---
let lastFrame = performance.now(), prevX = body.x;
const stats = { frames: 0, intervals: [], js: [], modes: {}, lastPlan: '' };
const wp = new THREE.Vector3();
const BOUND_BONES = ['head', 'neck', 'hips', 'leftHand', 'rightHand', 'leftLowerArm', 'rightLowerArm',
  'leftFoot', 'rightFoot', 'leftLowerLeg', 'rightLowerLeg', 'leftUpperArm', 'rightUpperArm'];
const WALKS = new Set(['walk', 'turn_left', 'turn_right', 'start_walk', 'stop_walk']);
const ACTIVE_SHOTS = new Set(['land', 'land_hard', 'poke', 'poke_annoyed', 'headpat', 'crouch', 'fly_land', 'dance', 'intro']);

// The animation loop for what her body and brain are doing.
function loopFor(walking) {
  if (big.on) return big.saver ? (anim.has('saver') ? 'saver' : 'idle') : (anim.has('big') ? 'big' : 'idle');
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
      return ledge.loopFor('climb') || 'climb';
    case 'hang': return ledge.loopFor('hang');
    case 'pull': return ledge.loopFor('pull');
    case 'air': return body.jumping ? 'jump' : 'fall';
  }
  if (walking) return gait.loop || 'walk';
  if (brain.asleep && brain.sleepPose && brain.pose === 'sit_floor') return brain.sleepPose;
  if (brain.asleep && brain.pose === 'lie') return anim.has('sleep_lie') ? 'sleep_lie' : 'lie';
  switch (brain.pose) {
    case 'stand': return 'idle';
    case 'lean': return anim.has('lean') ? 'lean' : 'idle';
    case 'peek': return brain.peekDir > 0 ? 'peek_left' : 'peek_right';
    default: return brain.pose;
  }
}

// Calm music ([dance] listen, the tier "calm"): she sways from side to side and nods a little, standing or sitting, at rest
// only (not walking, not in a clip of its own, not asleep). Fades in over 2 s and out over 1 s. One sway = two beats when
// the music has a tempo, else 3 s.
function grooveStep(dt, walking) {
  const rest = body.state === 'ground' && !walking && !anim.shotName && !brain.asleep && brain.taskName !== 'music' &&
    ['idle', 'sit', 'sit_floor', 'lean'].includes(anim.loopName);
  // the music just started and her ear is still deciding: a small gentle nod at once, then sway (calm), dance (beat) or stop (a voice)
  const deciding = musicOn && musicTier === 'none' && S.dance.listen && performance.now() - musicSince < EAR_DECIDES_MS;
  const want = musicOn && (musicTier === 'calm' || deciding) && S.dance.to_music && rest && !focusing ? 1 : 0;
  groove.w += Math.sign(want - groove.w) * Math.min(Math.abs(want - groove.w), dt / (want ? (deciding ? 0.8 : 2) : 1));
  if (groove.w <= 0) { groove.phase = 0; return null; }
  const bpm = musicBpm >= 60 && musicBpm <= 180 ? musicBpm : 0;
  groove.phase += dt * (bpm ? bpm / 120 : 1 / 3) * Math.PI * 2;
  groove.nod += ((musicTier === 'calm' ? 0 : 1) - groove.nod) * Math.min(1, dt / 1.5);    // (nod -> sway: eased, no snap)
  return { w: groove.w, phase: groove.phase, nod: groove.nod, sitting: anim.loopName !== 'idle' && anim.loopName !== 'lean' };
}

function yawFor(state, walking) {
  const f = body.facing;
  if (walking) return WALK_YAW * f;
  switch (state) {
    case 'climb':
      if (body.wall?.face) return Math.PI * (f < 0 ? -1 : 1);           // up or down a window's front: back to you
      return body.climbDir === 0 && body.wall?.peek ? 0 : 1.4 * f;   // side-on, facing the wall
    case 'pull': {
      // side-on until she stands up on the top, then she turns to you; from a front hang: back to you
      if (!body.pull?.side) return Math.PI * (f < 0 ? -1 : 1);
      return anim.loopName === 'crouch_up' ? 0.6 * f : 1.4 * f;
    }
    case 'air': return (body.jumping ? 0.6 : 0.35) * f;
    case 'held': return body.snap ? 0 : 0.25 * f;
    case 'fly': return (flyFast ? 1.25 : 0.45) * f;
    case 'hang': return body.hangSide ? 1.4 * f : Math.PI * (f < 0 ? -1 : 1);   // braced at a corner: side-on; else facing the window
  }
  if (anim.shotName === 'pull_up') return Math.PI * (f < 0 ? -1 : 1);
  // lying along the edge, not toward you (clips lying toward the camera say so with their own yaw)
  if (anim.loopName === 'sleep_lie' || anim.loopName === 'lie') return (anim.loop?.v?.yaw ?? (anim.loopName === 'lie' ? 0 : Math.PI / 2)) * (f < 0 ? -1 : 1);
  return 0;
}

// --- life layer: where she looks, how she sways, her face ---
const clampN = (v, a, b) => Math.max(a, Math.min(b, v));

// A point on screen as a direction from her head, relative to her facing.
function lookYawPitch(x, y) {
  const dx = x - headAt[0], dy = y - headAt[1], depth = H * 0.9;
  const yaw = Math.atan2(dx, depth) - anim.yaw;
  return { yaw: Math.atan2(Math.sin(yaw), Math.cos(yaw)), pitch: Math.atan2(dy, Math.hypot(dx, depth)) };
}
// Look target relative to her facing (radians; pitch > 0 is down) and its weight.
function lookTarget(now) {
  const L = LIFE, live = Math.min(1, L.liveliness);
  const off = { yaw: 0, pitch: 0, w: 0 };
  if (!live || brain.asleep || !headAt || body.state === 'climb' || body.state === 'hang' || body.state === 'pull') return off;
  const hl = hands.lookAt(now);                // your hand in hers: at it, at you, or (hmph) away
  const eager = { eyes: true, gain: follow.head, quick: follow.quick };       // (your cursor: her eyes at once, her head right after)
  if (hl) return hl.at ? { ...lookYawPitch(hl.at.x, hl.at.y), w: hl.w * live, ...eager } : { yaw: hl.yaw - (hands.away ? 0 : anim.yaw), pitch: hl.pitch, w: hl.w * live };
  if (gaze && now > gaze.until) gaze = null;
  if (gait.leads !== null) return { yaw: 1.15 * gait.dir - anim.yaw, pitch: 0.04, w: live, leads: gait.leads };    // about to walk: where she is going
  let w = { held: 0.7, air: 0.5, fly: 0.5 }[body.state] ?? (body.walkDir ? 0.4 : brain.pose === 'stand' ? 1 : 0.9);
  if (anim.shot) w *= anim.shotName === 'gesture' || anim.shotName === 'emote' ? 0.25 : 0.4;   // the clip moves her head
  const there = gaze?.point();
  if (there) return { ...lookYawPitch(...there), w: Math.max(w, 0.6) * live };       // (asked to: also while a clip plays)
  const recent = cursor && (now - cursor.t < 6000 || hovering);
  if (L.look_at_cursor && recent) {
    return { ...lookYawPitch(cursor.x, cursor.y), w: w * live, ...eager };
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

// Which way she stands while nothing else says so: toward your cursor, once it has stayed to one side (follow.js)
function followYaw(dt, now, walking) {
  const L = LIFE; follow.set(S.interact.follow_mouse ?? 0.5);
  const free = L.look_at_cursor && L.liveliness > 0 && body.state === 'ground' && brain.pose === 'stand' && !brain.asleep && !walking && !gait.mode && !body.ledSpeed && !big.on && !portraitOf && !press && !body.peek
    && (!brain.task || ['rest', 'stand', 'stroll', 'gesture', 'emote', 'react', 'holdhand'].includes(brain.taskName)) && (!anim.shot || ['gesture', 'emote', 'hover', 'shy', 'greet'].includes(anim.shotName));
  const at = hands.active ? hands.p : cursor && now - cursor.t < 6000 ? cursor : null;
  return follow.step(dt, at && !gaze && !hands.away && [at.x, at.y], headAt, H, free);
}

// Sway spring: her upper body lags behind sideways acceleration (2.6 Hz, damping 0.35). Returns the
// lean as small rotations in her own frame.
function swayStep(dt) {
  const px = body.x + body.lag[0], py = body.y + body.lag[1];
  const live = Math.min(1.5, LIFE.liveliness);
  if (sway.px === null || dt > 0.2 || !live || brain.asleep || body.state === 'climb' || body.state === 'hang' || body.state === 'pull' || body.state === 'held') {
    sway.px = px; sway.py = py; sway.vx = 0; sway.a = sway.aV = 0;
    return null;
  }
  const vx = dt > 0 ? (px - sway.px) / dt : 0;
  const prev = sway.vx;
  sway.vx += (vx - sway.vx) * Math.min(1, dt / 0.06);
  sway.px = px; sway.py = py;
  const ax = dt > 0 ? clampN((sway.vx - prev) / dt, -40 * H, 40 * H) * (gait.clipped ? 0.25 : 1) : 0;      // (a start clip leans by itself)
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
    case 'pull': f = { angry: 0.22 }; break;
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
  return feelings.face(f, performance.now(), live);
}

// What her hair and skirt lie on now (drape.js), in world metres: null, or { y, front, mid, face }.
const _dr = new THREE.Vector3();
function drapeOn() {
  const at = (b) => av.vrm.humanoid.getNormalizedBoneNode(b)?.getWorldPosition(_dr);
  if (body.state === 'hang' && !body.hangSide) {
    const k = at('leftMiddleProximal') || at('leftHand');
    return k && ledge.wH > 0.9 ? { y: (world.h - ledge.edge) / PPM, front: k.z - 0.03, mid: 0, face: true } : null;
  }
  const edge = (body.state === 'ground' && brain.seat === 'edge') || (body.state === 'held' && body.snap?.kind === 'sit');
  if (!edge && !(body.state === 'ground' && brain.seat)) return null;
  const mid = at('hips').z, y = (world.h - body.y - body.lag[1]) / PPM;
  if (!edge) return { y, front: Infinity, mid, face: false };
  return { y, front: mid + (Math.max(at('leftLowerLeg').z, at('rightLowerLeg').z) - mid) * 0.6, mid, face: false };
}

// Hair and clothes (springs.js) feel only part of her movement across the screen (Mate Engine's window moves, not the
// model, and it adds back 0.35 of the motion as a force); falling and flying keep more of it.
const prevRoot = new THREE.Vector3(), _hd = new THREE.Vector3();
let hairOf = null;                                     // the model whose hair this is
function springStep(dt, walking) {
  const p = av.root.position, sp = av.springs;
  const first = hairOf !== av;                         // her first frame: the way here from where a model is built is no movement
  if (first) { hairOf = av; prevRoot.copy(p); }
  _hd.subVectors(p, prevRoot);
  const felt = body.state === 'air' || body.state === 'fly' ? Math.max(0.7, LIFE.hair_motion) : LIFE.hair_motion;
  sp.upright = brain.pose === 'stand' && !brain.asleep && (body.state === 'ground' || body.state === 'air' || (body.state === 'held' && !body.snap)) && !/^(sit|sleep|lie|floor|stand_up)/.test(anim.shotName || anim.loopName || '');       // (springs.js, WHIP)
  sp.afloat = body.state === 'fly';                    // (springs.js, TUCK)
  sp.setLevel(body.state === 'fly' ? (anim.loopName === 'float' ? 2 : 1) : body.state === 'held' ? 3 : 0);
  if (first) {                                         // everything hangs still already when she is seen
    const t = performance.now(); av.root.updateMatrixWorld(true); sp.settle();
    if (av.asked) { send('evt', { kind: 'worn', ms: Math.round(performance.now() - av.asked), settle: Math.round(performance.now() - t) }); av.asked = 0; }
  }
  // (a change of size moves her only in metres, not on the screen; a jump across the screen: they feel none of it)
  sp.update(dt, _hd, clampN(felt, 0, 1), rescaled || _hd.length() > H / PPM,
    body.state === 'ground' && !walking && brain.pose === 'stand' && !brain.asleep && !big.on);
  prevRoot.copy(p); rescaled = false;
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

// --- her hands: the upper-body overlay (upper.js) and holding hands with the cursor (handhold.js) ---
// The pointer: the page's own events while it is over her, else (or if newer) Hyprland's position.
function pointer() {
  if (mouseAt && (!cursor || mouseAt[2] >= cursor.t)) return { x: mouseAt[0], y: mouseAt[1] };
  return cursor;
}
const upper = new UpperBody();
const hands = new HandHold({ av: () => av, anim: () => anim, body, brain: () => brain, upper, talk, settings: () => S, ppm: () => PPM, H: () => H, world,
  pointer, head: () => headAt, canStart: (active) => (active || (!press && !panel.hot)) && !hidden && !big.on && LIFE.liveliness > 0,
  mood, blush: (level, ms) => av.blush?.set(level, ms), log: (k, d) => send('evt', { kind: k, ...d }) });
brain.api.hands = hands;
const feelings = startFeelings({ act, anim: () => anim, body, brain: () => brain, hands, talk, settings: () => S, mood, blush: (level, ms) => av.blush?.set(level, ms), cursor: () => cursor, head: () => headAt, hips: () => hipsAt, H: () => H,
  hovering: () => hovering, busy: () => !!press || body.state === 'held' || hidden || paused || big.on || brain.asleep || panel.open || anim.shotName === 'intro' || !!armBench || LIFE.liveliness <= 0, log: (k, d) => send('evt', { kind: k, ...d }) });

// --- hanging: hands on the edge (ledge.js) ---
const hang = { t0: 0 };
const _gv = new THREE.Vector3();
// The tests' check: each drawn hand (raw bones, after everything) against where it should hold: how far its knuckles
// are from there (px), and how far to her own side of the middle of the grip they are (px; below 0: her hands are crossed).
function checkGrip() {
  const p = [];
  for (const side of ['left', 'right']) {
    const b = av.vrm.humanoid.getRawBoneNode(side + 'MiddleProximal') || av.vrm.humanoid.getRawBoneNode(side + 'Hand');
    if (!b) return;
    b.getWorldPosition(_gv); p.push([_gv.x * PPM, world.h - _gv.y * PPM, _gv.z * PPM]);
  }
  const [l, r] = p, y = ledge.edge, gaps = [l[1] - y + ledge.up.left * PPM, r[1] - y + ledge.up.right * PPM];
  const worst = Math.abs(gaps[0]) > Math.abs(gaps[1]) ? gaps[0] : gaps[1];
  if (stats.hangGap === undefined || Math.abs(worst) > Math.abs(stats.hangGap)) stats.hangGap = +worst.toFixed(1);
  const own = ((l[0] - r[0]) * Math.cos(anim.yaw) - (l[2] - r[2]) * Math.sin(anim.yaw)) / 2;
  if (stats.hangOwn === undefined || own < stats.hangOwn) stats.hangOwn = +own.toFixed(1);
  stats.hangEdge = ledge.edge; stats.hangHands = [l.slice(0, 2).map(Math.round), r.slice(0, 2).map(Math.round)];
}

// The tests' trace (tools/walktest.py): her walking, frame by frame, sent in parts.
let softTurn = false;
let slow = 1, trace = null, strip = null, armBench = null, film = null;
// test:arms, test:hands: her hands and a made-up cursor (armbench.js, handbench.js: `real`, with your own settings)
async function armTest(label, phases, real = false) {
  const { ArmBench } = await import('./armbench.js'), HandBench = real && (await import('./handbench.js')).HandBench, mouse = (type, x, y) => canvas.dispatchEvent(new MouseEvent(type, { clientX: x, clientY: y, button: 0, bubbles: true }));
  const was = { S, look: LIFE.look_at_cursor }, x0 = body.x, floor = world.h; let last = [0, 0];
  const done = (e) => { S = was.S; LIFE.look_at_cursor = was.look; armBench = null; cursor = null; hoverReactAt = 0; if (hands.active) hands.letGo(null); send('evt', { model: av.info?.name, ...e }); };
  armBench = new (real ? HandBench : ArmBench)({ yaw: () => [anim.yaw, body.state === 'ground' && !gait.mode && !anim.shotName?.startsWith('land'), (anim.look.ey ?? 0) + anim.yaw, anim.look.yaw + anim.yaw], av, H, ppm: PPM, chest: () => [hipsAt[0], hipsAt[1] - H * 0.16], head: () => headAt, hand: (s) => hands.knucklePx(s),
    cursor: (x, y) => { last = [x, y]; cursor = { x, y, t: performance.now() }; mouse('mousemove', x, y); }, press: (x, y) => { last = [x, y]; mouse('mousedown', x, y); if (press) press.t -= 1000; }, release: () => mouse('mouseup', ...last), clip: () => anim.shotName || `${anim.loopName} ${hands.active ? hands.state : ''}`,
    only: (look, hold, pats) => { LIFE.look_at_cursor = look; S = { ...was.S, interact: { ...was.S.interact, hand_holding: hold, head_pat: pats, shy_hover: pats, window_sit_drag: false, edge_hide_drag: false, random_messages: false } }; },
    settle: () => { if (hands.active) hands.letGo(null); hands.coolUntil = 0; hands.armed = true; cursor = null; mouseAt = null; hovering = false; hoverReactAt = real ? performance.now() + 60000 : 0; brain.holdUntil = performance.now() + 60000; if (body.state !== 'ground' || (real && Math.abs(body.x - x0) > 2)) { body.place(x0, floor); body.state = 'ground'; body.platform = 'floor'; } },
    canvas: () => [canvas, ...canvasAt, CW / canvas.width], state: () => (hands.active ? `${hands.side} ${hands.state}` : body.walkDir ? 'walks' : '-'), look: () => [headYaw() + (av.vrm.lookAt?.yaw ?? 0) / 57.3, headYaw(), anim.yaw], picture: (data, n) => send('picture', { data, n }),
    done: (res, img, more) => { done({ kind: real ? 'hands' : 'arms', res, ...more }); if (img) send('picture', { data: img }); } }, label, phases);
}
const headYaw = () => { const d = av.vrm.humanoid.getNormalizedBoneNode('head').getWorldDirection(_gv), m = av.vrm.meta?.metaVersion === '0' ? -1 : 1; return Math.atan2(d.x * m, d.z * m); };
function stripStep(dt, cx, cy) {
  const s = strip, w = Math.round(H * 1.1), hh = Math.round(H * 1.25), cols = 10, k = canvas.width / CW;
  s.t += dt; if (s.t < s.i * s.every) return;
  if (!s.c) { s.c = document.createElement('canvas'); s.c.width = w * cols; s.c.height = hh * Math.ceil(s.n / cols); s.g = s.c.getContext('2d'); s.g.fillStyle = '#30353c'; s.g.fillRect(0, 0, s.c.width, s.c.height); s.g.font = '11px sans-serif'; }
  const x = (s.i % cols) * w, y = Math.floor(s.i / cols) * hh, off = body.state === 'held' || body.state === 'hang' || body.state === 'pull', X = off && hipsAt ? hipsAt[0] : body.x, Y = off && hipsAt ? hipsAt[1] + H * 0.5 : body.y, sx = X - w / 2 - cx, sy = Y - H * 1.15 - cy;
  s.g.save(); s.g.beginPath(); s.g.rect(x, y, w - 1, hh - 1); s.g.clip();
  s.g.drawImage(canvas, x - sx, y - sy, canvas.width / k, canvas.height / k);
  s.g.fillStyle = '#667'; s.g.fillRect(x, y + H * 1.15, w, 1);
  for (let g = Math.ceil((body.x - w / 2) / 20) * 20; g < body.x + w / 2; g += 20) s.g.fillRect(x + g - body.x + w / 2, y + H * 1.15, 1, 5);      // the floor, a mark every 20 px
  s.g.fillStyle = '#fff'; s.g.fillText(`${s.t.toFixed(2)} ${gait.mode || anim.loopName}`, x + 4, y + 12);
  s.g.restore();
  if (++s.i >= s.n) { send('picture', { data: s.c.toDataURL('image/png'), w: s.c.width, h: s.c.height }); strip = null; }
}
function traceStep(dt) {
  trace.t += dt; trace.left -= dt;
  const la = av.vrm.lookAt, r2 = (x) => Math.round(x * 100) / 100, hd = av.vrm.humanoid.getNormalizedBoneNode('head').getWorldDirection(_gv), m = av.vrm.meta?.metaVersion === '0' ? -1 : 1;
  const q = av.vrm.humanoid.getNormalizedBoneNode('hips').getWorldPosition(_hd);
  trace.rows.push([+trace.t.toFixed(4), r2(body.x), r2(body.vx), +anim.yaw.toFixed(4), gait.mode, anim.loopName, +(anim.loop?.action.time ?? 0).toFixed(3), r2(la?.yaw ?? 0), +Math.atan2(hd.x * m, hd.z * m).toFixed(3),
    r2(world.h - q.y * PPM), solePoints(av.vrm).map((p) => [r2(p.x * PPM), r2(world.h - p.y * PPM)]), body.walkTarget === null ? null : r2(body.walkTarget), +(anim.loop?.w ?? 0).toFixed(3)]);
  if (trace.rows.length >= 120 || trace.left <= 0) { send('evt', { kind: 'trace', rows: trace.rows, done: trace.left <= 0, ppm: PPM, y: body.y }); trace.rows = []; if (trace.left <= 0) trace = null; }
}

// The tests' check: the part of her that is held (soles; seat: the height of her hips and where her body is, for her hips
// sway in some clips; hanging: her knuckles) against the point that holds her, as % of her height, taken from where the canvas really is on the page. Its spread must not grow while her size changes.
function checkHold() {
  const hangs = body.state === 'hang' && ledge.wH > 0.99;
  if (!hangs && (body.state !== 'ground' || body.walkDir || body.lag[0] || body.lag[1])) return;
  let n = 0; _hd.set(0, 0, 0); let low = Infinity;
  for (const b of hangs ? ['leftMiddleProximal', 'rightMiddleProximal'] : brain.seat ? ['hips'] : ['leftFoot', 'rightFoot']) {
    const k = av.vrm.humanoid.getRawBoneNode(b); if (!k) return;
    k.getWorldPosition(_gv); _hd.add(_gv); low = Math.min(low, _gv.y); n++;
  }
  const [, tx, ty] = /translate\((\S+)px, (\S+)px\)/.exec(canvas.style.transform).map(Number), hp = holdPoint();
  const x = tx + ((brain.seat && !hangs ? av.root.position.x : _hd.x / n) - cam.position.x - cam.left) / (cam.right - cam.left) * parseFloat(canvas.style.width);
  const y = ty + (cam.position.y + cam.top - (brain.seat || hangs ? _hd.y / n : low)) / (cam.top - cam.bottom) * parseFloat(canvas.style.height);
  const v = [(x - hp[0]) / H * 100, (y - hp[1]) / H * 100], h = stats.hold ||= [v[0], v[0], v[1], v[1]];
  h[0] = Math.min(h[0], v[0]); h[1] = Math.max(h[1], v[0]); h[2] = Math.min(h[2], v[1]); h[3] = Math.max(h[3], v[1]);
}

// Climbing: move her sideways so the part of her that reaches furthest toward the wall (hands, knees, feet,
// head: whatever this clip and model put there) touches the wall's edge (the screen side or the window
// side): never past it, never floating off it. Blended with the climb loop's weight.
const climb = { w: 0, edge: 0, dir: 1 };
function pinClimb(dt) {
  if (body.state === 'climb' && body.wall && !body.wall.face) { climb.edge = body.wall.edge ?? body.wall.x; climb.dir = climb.edge < body.x ? -1 : 1; }
  const target = body.state === 'climb' && !body.wall?.face && body.climbDir !== 0 ? Math.min(1, anim.loop?.w ?? 1) : 0;
  // (a critically damped spring: the correction starts and stops moving gently)
  climb.v = (climb.v || 0) + (169 * (target - climb.w) - 26 * (climb.v || 0)) * Math.min(dt, 0.05);
  climb.w = Math.max(0, Math.min(1, climb.w + climb.v * Math.min(dt, 0.05)));
  if (climb.w < 0.01 && target === 0) { climb.w = 0; climb.v = 0; return 0; }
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
  if (body.state !== 'hang' || body.hangSide) { hang.t0 = 0; return 0; }     // braced (feet on the wall): no swing
  if (!hang.t0) hang.t0 = now;
  const live = Math.max(0.3, Math.min(1, LIFE?.liveliness ?? 1));
  const t = (now - hang.t0) / 1000, ramp = Math.min(1, t / 2);
  return 0.035 * live * ramp * Math.sin(t * 2 * Math.PI / 3.4) * ledge.wH;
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
  const rawDt = (now - lastFrame) / 1000 * slow;
  lastFrame = now;
  if (rescaled) { hipTrail.length = 0; prevBone.clear(); }      // another size is no pop
  if ((paused && drawn && !(buf.due && now >= buf.due)) || hidden) { sched.set('none', 0); return; }
  if (back) { if (now - back.since < 3000) { sched.set('timer', 20); return; } back = null; }
  const dt = Math.min(rawDt, 0.25);

  resizeStep(dt, now);
  patStep(now);
  if ((anim.shotName === 'dance' || anim.loopName === 'dance') && now > sparkAt) { sparkle(3); sparkAt = now + 1400 + Math.random() * 800; }
  anim.talking = talk.update(now, talkState(), S.interact);
  for (let i = moods.length - 1; i >= 0; i--) if (now >= moods[i].at) { anim.setExpression(moods[i].name, moods[i].value); moods.splice(i, 1); }

  // brain + physics (fixed substeps so a long timer frame stays stable)
  if (big.on) brain.idleSince = now;
  else if (anim.shotName !== 'intro') brain.update(now); else brain.idleSince = now;     // the intro isn't idle time
  const wasState = body.state;
  let left = big.on ? 0 : Math.min(rawDt, 0.1);
  gait.step(left);
  while (left > 1e-6) { const h = Math.min(left, 1 / 120); body.step(h); left -= h; }
  ledge.tick(dt);
  // climbing down: at the pace of the clip she climbs down with
  if (body.state === 'climb' && body.climbDir > 0) body.climbDownSpeed = body.wall?.mode !== 'slide' && anim.has('climb_down') ? body.climbDownSpeedClip : body.climbSpeed;
  snapCheck(now);
  for (const ev of body.events) onBodyEvent(ev);
  body.events.length = 0;
  // tell the host what she is attached to (it polls window geometry faster while that is a floating window)
  const att = body.state === 'fly' ? body.fly?.platform ?? null : ['ground', 'hang', 'climb', 'pull'].includes(body.state) ? body.platform : null;
  if (att !== attachedTo) { attachedTo = att; send('attach', { platform: att, state: body.state }); }

  // holding hands: where her hand goes, and walking along with you (before the walk loop is picked)
  hands.update(dt, now);

  // animation
  const walking = body.state === 'ground' && (body.walkDir !== 0 || Math.abs(body.vx) > 25);
  const loop = loopFor(walking);
  const sleepy = loop.startsWith('sleep_') || anim.loopName?.startsWith('sleep_');
  // Mate Engine's drag blends: 0.25 s into the drag clip and 0.25 s back out
  // interrupted (grabbed, or falling out of whatever she did): dead blending, not a cross-fade
  const dead = loop === 'held' ? 0.35 : loop === 'fall' ? 0.3 : 0;
  if (walking && loop === gait.loop) gait.play(anim);
  else anim.play(loop, body.state === 'pull' ? ledge.fadeFor('pull') : loop === 'held' || wasState === 'held' ? 0.25 : sleepy ? 1.6 : loop === 'walk' || WALKS.has(anim.loopName) ? 0.25 :
    loop === 'dance' ? 0.5 : anim.loopName === 'dance' ? 1.0 : 0.3, { hold: ledge.holdStep, dead });   // dance: Mate Engine's 0.5 s in, 1 s out
  if (anim.loopName === 'walk' && anim.loop.v !== walkV) { walkV = anim.loop.v; applyMetrics(); }   // another walk, another pace
  dragSwingStep(dt);
  const sw = swayStep(dt);
  const face = faceFor(walking), fk = JSON.stringify(face);
  if (fk !== faceKey) { faceKey = fk; anim.setFace(face); }
  cutStep(dt);
  // following your hand her body turns slowly, and back again (a walk of her own: gait.js); sliding on as she lands is no walk to turn for
  const slid = walking && !body.walkDir && !!anim.shotName?.startsWith('land'), side = followYaw(dt, now, walking), yawTo = yawFor(body.state, walking && !slid) || side;
  if (body.ledSpeed) softTurn = true; else if (gait.mode || body.state !== 'ground' || Math.abs(yawTo - anim.yaw) < 0.01) softTurn = false;
  if (follow.turning && Math.abs(yawTo - anim.yaw) < 0.01 && Math.abs(anim.yawV) < 0.02) follow.turning = false;
  anim.update(dt, { swing: 0, yaw: yawTo, yawSet: gait.yaw, yawRate: sleepy ? 1.8 : softTurn ? 2.4 : follow.turning && !walking && ['ground', 'held'].includes(body.state) ? follow.rate : 7, breathe: true, sleepy: brain.asleep && !brain.sleepPose, tired: now < tired.until && !brain.asleep ? tired.level : 0,
    sway: sw, swayHips: body.state === 'air' || body.state === 'fly', look: lookTarget(now), groove: grooveStep(dt, walking) });

  // place the model; world position follows the screen so spring bones feel the motion
  const seated = (body.state === 'ground' && (brain.seat === 'edge' || anim.shotName === 'stand_up')) || (body.state === 'held' && body.snap?.kind === 'sit');
  const drop = (seated ? anim.seatDrop() : 0) * PPM + (body.state === 'ground' ? anim.floorGap() * PPM : 0);
  const bob = body.state === 'fly' && !body.fly?.moving ? Math.sin(now / 1000 * 2.2) * H * 0.02 : 0;
  let dx = body.x + body.lag[0], dy = body.y + body.lag[1] + drop + bob;
  let wx = dx / PPM, wy = (world.h - dy) / PPM;
  av.root.position.set(wx, wy, 0);
  av.root.rotation.y = anim.yaw;
  // seated on an edge: her legs (knees together, small kicks, ankles crossing now and then), over the clip's
  sitLegs.update(dt, av.vrm, edgeSitWeight(), LIFE?.liveliness ?? 1);
  // leaning on an edge: her whole body tilts about her feet toward it; flying: she leans into the flight
  const leanTo = brain.pose === 'lean' && body.state === 'ground' ? -brain.leanDir * 0.15 : flightLean(dt);
  leanRoll += (leanTo - leanRoll) * Math.min(1, dt * 3);
  if (Math.abs(leanRoll - leanTo) < 1e-3) leanRoll = leanTo;
  av.root.rotation.z = leanRoll + hangSwing(now, dt) + drag.swing;
  // hanging and pulling up: her hands on the edge, then her feet on the top (ledge.js; measured from this
  // frame's pose, so it fits every model and clip)
  const pin = ledge.update(dt, dx, dy);
  if (pin) { dx += pin[0]; dy += pin[1]; wx = dx / PPM; wy = (world.h - dy) / PPM; av.root.position.set(wx, wy, 0); }
  // climbing: her hands on the wall's edge (the screen side or the window side), not past it
  const cpin = pinClimb(dt);
  if (cpin) { dx += cpin; wx = dx / PPM; av.root.position.set(wx, wy, 0); }
  // dragged: the spot you grabbed stays exactly under the cursor, whatever the clip and the swing do
  const dpin = pinGrab(dx, dy);
  if (dpin) { dx += dpin[0]; dy += dpin[1]; wx = dx / PPM; wy = (world.h - dy) / PPM; av.root.position.set(wx, wy, 0); }
  // her arms and spine, where something asks for them (holding hands); not while she hangs, climbs, flies, falls
  upper.allowed = body.state === 'ground' && !brain.asleep && !big.on;
  upper.update(dt, av, anim);
  // no forearm or hand in her own body, whoever posed them (not where ledge.js or a seat has her hands)
  upper.guard(dt, av, ['ground', 'held', 'air', 'fly'].includes(body.state) && !brain.seat && !body.snap && !brain.asleep && !['lean', 'peek'].includes(brain.pose));
  ledge.handsIK();
  av.blush?.update(dt, now);
  const lies = drapeOn();
  av.drape.update(dt, lies);
  av.vrm.update(Math.min(dt, 1 / 30));
  springStep(dt, walking);
  av.root.updateMatrixWorld(true);
  if (!armBench?.how) armBench?.step(dt);
  if (ledge.wH > 0.99 && body.state === 'hang') checkGrip();
  if (S.debug?.jumps && lies) { const [d, n] = av.drape.inside(lies); stats.drape = [Math.round(d * PPM), n]; } else stats.drape = null;

  fitCanvas();
  if (portraitOf && !big.on) portrait(now);
  if (big.on) bigFrame(dt);
  else {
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
  if (S.debug?.jumps) checkHold();
  if (trace) traceStep(rawDt);
  if (strip) stripStep(rawDt, cx, cy);
  if (armBench?.how) armBench.step(dt);
  film?.(now, cx, cy, CW, CH);
  // behind an edge (peeking): hide the part of her past it
  const ck = brain.clip ? `${brain.clip.hide < 0 ? Math.max(0, Math.round(brain.clip.x - cx)) + 'L' : Math.max(0, Math.round(cx + CW - brain.clip.x)) + 'R'}` : '';
  if (ck !== clipKey) {
    clipKey = ck;
    canvas.style.clipPath = !ck ? '' : brain.clip.hide < 0 ? `inset(0 0 0 ${parseInt(ck)}px)` : `inset(0 ${parseInt(ck)}px 0 0)`;
  }
  updateRect(box, dy, cx, cy);
  if (pictureWanted) takePicture();
  updateBubble(box);
  if (!hud.hidden) hud.style.transform = `translate(${Math.max(0, box.x1)}px, ${Math.max(0, box.y1 - 18)}px)`;
  }
  drawn = true;

  feelings.tick(now);                             // the cursor rests on her (feelings.js)

  // A release we never saw (shouldn't happen with Wayland's implicit grab): don't stay "pressed" forever.
  if (press && now - lastMouse > (body.state === 'held' ? 8000 : 2000)) endPress(false);

  // --- frame policy ---
  const shot = anim.shotName;
  const moving = body.moving || drag.swing !== 0 || sway.a !== 0 || press !== null;
  if (moving || anim.busy || hovering) lastActivity = now;      // a task that is only waiting is not activity
  const R = S.render, idleFor = now - lastActivity;
  const alive = LIFE.liveliness > 0 && !brain.asleep;     // life layer on: no rest, the idle keeps going
  let kind = 'timer', fps, wait = Infinity;
  if (big.on) {
    kind = 'raf'; fps = R.fps_big;                  // Big Screen / screen saver: the whole screen, smooth
  } else if (body.state === 'held') {
    kind = 'raf'; fps = R.fps_drag;                 // dragged: as fast as the cursor (the display rate)
  } else if (body.state === 'air' || body.state === 'pull' || body.lag[0] || body.lag[1] || drag.swing !== 0 || ACTIVE_SHOTS.has(shot) || gait.clipped || sizeTarget || talk.talking || upper.active) {
    kind = 'raf'; fps = R.fps_active;
  } else if (walking || body.state === 'climb' || body.state === 'fly' || anim.fading || shot || sway.a !== 0 || anim.loopName === 'dance') {
    kind = 'raf'; fps = shot === 'gesture' ? R.fps_gesture : R.fps_walk;
  } else if (body.state === 'hang') {
    kind = 'raf'; fps = R.fps_gesture;
  } else if (anim.busy || anim.blinking || hands.active || av.blush?.busy || idleFor < R.settle * 1000) {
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
  if (alive && LIFE.look_at_cursor && cursor && headAt && body.state !== 'climb' && body.state !== 'hang' && body.state !== 'pull') {
    const near = Math.hypot(cursor.x - headAt[0], cursor.y - headAt[1]) < H * 1.5;
    if (hovering || follow.turning || now - cursor.t < 900 || (near && now - cursor.t < 2500)) {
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
    if (!ev.soft && !ev.low && ev.impact > 450) send('sound', { kind: ev.impact > 1100 ? 'landing_hard' : 'landing' });
    if (!ev.soft && !ev.low && ev.impact > 250 && brain.pose === 'stand') {
      const hard = ev.impact > 1100 && anim.has('land_hard');
      anim.once(hard ? 'land_hard' : 'land', { fade: ev.slid ? 0.16 : 0.05, fadeOut: hard ? 0.5 : 0.35 });
      if (hard) mood('surprised', 0.7, 900, 0);
    }
    mood('surprised', 0);
    if (ev.flew && brain.pose === 'stand' && anim.has('fly_land')) anim.once('fly_land', { fade: 0.25, fadeOut: 0.4 });
  } else if (ev.kind === 'regrip') {
    mood('surprised', 0.6, 1000, 0);                    // her hands had to move to another edge
  } else if (ev.kind === 'bounce') {
    anim.once('land', { fade: 0.05, fadeOut: 0.2 });
  } else if (ev.kind === 'hit') {                       // a screen edge (wall, ceiling) hit hard: the hard landing's sound and cooldown
    if (ev.impact > 1100) send('sound', { kind: 'landing_hard' });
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
// An interruption (motion.js play/once with `dead`): the worst pop of her pose in the 0.5 s after it (tools/blendtest.py).
let cutLog = null;
function cutStep(dt) {
  if (!cutLog) return;
  cutLog.t += dt;
  if (cutLog.t > 0.5 || (cutLog.to === 'fall' && body.state === 'ground')) { send('evt', { kind: 'interrupted', ...cutLog, t: undefined }); cutLog = null; }
}
let motionPx = 0;
const hipTrail = [];                          // her drawn hips, last 4 frames (stats.hipJump: the worst pop)
function boneBox(dx, dy, wx, wy, dt) {
  let x1 = Infinity, y1 = Infinity, x2 = -Infinity, y2 = -Infinity, move = 0;
  for (const b of BOUND_BONES) {
    const n = av.vrm.humanoid.getRawBoneNode(b); if (!n) continue;
    n.getWorldPosition(wp);
    const sx = dx + (wp.x - wx) * PPM, sy = dy - (wp.y - wy) * PPM;
    const rx = sx - dx, ry = sy - dy, pv = prevBone.get(b);
    if (pv) {
      const d = Math.hypot(rx - pv[0], ry - pv[1]); if (d > move) move = d;
      // a pop in her pose: the same measure as hipJump (below), for every one of these bones against her body
      if (dt < 0.05 && pv.length === 6) {
        const j = Math.hypot((pv[0] - pv[2]) - ((pv[2] - pv[4]) + (rx - pv[0])) / 2, (pv[1] - pv[3]) - ((pv[3] - pv[5]) + (ry - pv[1])) / 2);
        if (j > (stats.boneJump || 0)) { stats.boneJump = +j.toFixed(1); stats.boneJumpAt = b; }
        if (cutLog && j > cutLog.px) { cutLog.px = +j.toFixed(1); cutLog.bone = b; cutLog.at = +cutLog.t.toFixed(2); }
      }
      pv.unshift(rx, ry); pv.length = Math.min(pv.length, 6);
    } else prevBone.set(b, [rx, ry]);
    if (sx < x1) x1 = sx; if (sx > x2) x2 = sx; if (sy < y1) y1 = sy; if (sy > y2) y2 = sy;
    if (b === 'head') { const ht = av.headTop * PPM * headScale(), top = sy - ht; if (top < y1) y1 = top; headAt = [sx, sy - ht * 0.45]; }
    else if (b === 'hips') hipsAt = [sx, sy];
  }
  if (hipsAt) {
    // a pop: one frame's step that the frames before and after don't share (|v2 - (v1 + v3) / 2|, px); smooth
    // motion, even fast or speeding up, scores near 0. Reported for the frame in the middle, one frame late.
    hipTrail.push(hipsAt); if (hipTrail.length > 4) hipTrail.shift();
    if (hipTrail.length === 4 && dt < 0.05) {
      const [a, b2, c, d4] = hipTrail;
      const j = Math.hypot((c[0] - b2[0]) - ((b2[0] - a[0]) + (d4[0] - c[0])) / 2, (c[1] - b2[1]) - ((b2[1] - a[1]) + (d4[1] - c[1])) / 2);
      if (j > (stats.hipJump || 0)) stats.hipJump = +j.toFixed(1);
      if (S.debug?.jumps && j > (body.H || 200) * 0.04)
        send('evt', { kind: 'hipjump', px: +j.toFixed(1), state: body.state, loop: anim.loopName, shot: anim.shot?.name,
                      layers: anim.layers.map((l) => `${l.name}:${l.w.toFixed(2)}`), wH: +ledge.wH.toFixed(2), wF: +ledge.wF.toFixed(2),
                      lag: body.lag.map(Math.round), hips: hipsAt.map(Math.round) });
    }
  }
  motionPx = dt > 0 ? move / dt : 0;
  return { x1, y1, x2, y2 };
}

// Keep the canvas still while her box stays well inside it; re-centre it on her when she nears an edge.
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
  if (talk?.visible) { bubbleText = ''; talk.place(headAt, b, world.w, world.top ?? 0, [panel.rect(), chat?.rect()].filter(Boolean), world.h); return; }
  const want = brain.asleep && anim.eyes > 0.9 ? ['z', 'z z', 'z z Z'][Math.floor(performance.now() / 1500) % 3] : '';
  if (want !== bubbleText) { bubbleText = want; bubble.textContent = want; bubble.hidden = !want; }
  if (want) bubble.style.transform = `translate(${Math.round(b.x2 - H * 0.05)}px, ${Math.round(b.y1 - H * 0.02)}px)`;
}

// What she is doing, for the speech bubbles (talk.js): held, window_sit, sit, dance, or null.
function talkState() {
  if (brain.asleep || !LIFE.liveliness || big.on) return null;
  if (body.state === 'held') return body.snap?.kind === 'sit' ? 'window_sit' : 'held';
  if (anim.shotName === 'dance' || anim.loopName === 'dance') return 'dance';
  if (body.state !== 'ground') return null;
  if (brain.seat === 'edge') return body.platform === 'floor' ? 'sit' : 'window_sit';
  if (brain.seat === 'floor' || brain.seat === 'lie') return body.platform === 'floor' ? 'sit' : 'window_sit';
  return null;
}

// "Take a picture of her" (tray / right-click): the canvas copied right after it was drawn (the WebGL picture
// is only readable in the same task), cropped to her silhouette, as a transparent PNG; the host saves it to
// Pictures/Alice.
let pictureWanted = false;
function takePicture() {
  pictureWanted = false;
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
let portraitOf = null, portraitAt = 0;
function portrait(now) {
  const calm = body.state === 'ground' && !brain.asleep && !anim.fading && Math.abs(anim.yaw) < 0.2 && !anim.blinking && panel.rel(wearing) === portraitOf && now - portraitAt > 1200;
  if (!calm) return;
  const path = portraitOf; portraitOf = null;
  const p = av.vrm.humanoid.getNormalizedBoneNode('head').getWorldPosition(new THREE.Vector3());
  const W = canvas.width, Hc = canvas.height, n = Math.min(W, Hc), half = Math.max(0.13, av.headTop * 0.85) * headScale() / n, N = 192;
  const was = [cam.left, cam.right, cam.top, cam.bottom, cam.position.clone()];
  [cam.left, cam.right, cam.top, cam.bottom] = [-W * half, W * half, Hc * half, -Hc * half]; cam.updateProjectionMatrix();
  cam.position.set(p.x, p.y + av.headTop * 0.36 * headScale(), 5);
  renderer.render(scene, cam);
  const c = document.createElement('canvas'); c.width = c.height = N;
  const g = c.getContext('2d'); g.imageSmoothingQuality = 'high';
  g.drawImage(canvas, (W - n) / 2, (Hc - n) / 2, n, n, 0, 0, N, N);
  [cam.left, cam.right, cam.top, cam.bottom] = was; cam.position.copy(was[4]); cam.updateProjectionMatrix();
  send('portrait', { path, data: c.toDataURL('image/png') });
}

// Do her skirt and her long hair hang where they should (./alice check)? Looked at once a second, only while she has stood still for STILL
// seconds: not while she walks, sits, is held, flies, turns, gestures or has your hand. bad: how many looks in a row were wrong.
const STILL = 4, cloth = { of: null, since: 0, at: [0, 0], skirt: null, hair: null, bad: 0 };
function clothCheck(now = performance.now()) {
  if (cloth.of !== av) Object.assign(cloth, { of: av, since: now, skirt: null, hair: null, bad: 0 });
  const quiet = stats.frames && body.state === 'ground' && brain.pose === 'stand' && !brain.asleep && !body.walkDir && !gait.mode && !press && !hands.active && !upper.active && !anim.shot && !anim.fading && !big.on && !armBench
    && Math.abs(anim.yaw) < 0.3 && Math.hypot(body.x - cloth.at[0], body.y - cloth.at[1]) < 2;
  cloth.at = [body.x, body.y];
  if (!quiet) cloth.since = now;
  else if (now - cloth.since > STILL * 1000) { Object.assign(cloth, askew(av)); cloth.bad = cloth.skirt > ASKEW.skirt || cloth.hair > ASKEW.hair ? cloth.bad + 1 : 0; }
  return cloth.skirt === null && cloth.hair === null ? null : { skirt: cloth.skirt, hair: cloth.hair, bad: cloth.bad };
}

// --- stats, once a second (no rendering of its own) ---
setInterval(() => {
  // a bubble times out (or a new line starts) even while she draws no frames
  if (talk && (talk.visible || talk.state) && talk.update(performance.now(), talk.state, S.interact)) sched.wake();
  const s = stats.intervals.slice().sort((a, b) => a - b), j = stats.js.slice().sort((a, b) => a - b);
  const q = (arr, p) => (arr.length ? +arr[Math.min(arr.length - 1, Math.floor(p * arr.length))].toFixed(2) : 0);
  const expected = stats.lastKind === 'raf' ? 1000 / sched.effective(stats.lastFps) : 0;
  const st = { fps: stats.frames, mode: stats.lastPlan, modes: stats.modes, rafHz: Math.round(sched.rafHz),
    p50: q(s, 0.5), p99: q(s, 0.99), late: expected ? s.filter((x) => x > expected * 1.5).length : 0,
    timerLate: sched.lateMs ? q(sched.lateMs.sort((a, b) => a - b), 0.5) : 0, jsMsP50: q(j, 0.5), calls: renderer.info.render.calls,
    state: body.state, loop: anim.loopName, shot: anim.shotName, task: brain.taskName, pose: brain.pose, asleep: brain.asleep,
    energy: +brain.energy.toFixed(2), boredom: +brain.boredom.toFixed(2), screencast,
    clip: anim.loop?.v?.file?.split('/').pop() ?? null, lastShot: anim.lastShot ?? null, look: [+anim.look.yaw.toFixed(2), +anim.look.pitch.toFixed(2), +anim.look.w.toFixed(2)],
    hips: hipsAt && hipsAt.map(Math.round), snap: body.snap?.kind ?? null, hand: hands.active ? hands.state : null, handSide: hands.active ? hands.side : null, handGap: hands.gap === null ? null : Math.round(hands.gap), led: Math.round(body.ledSpeed || 0), blush: +(av.blush?.level ?? 0).toFixed(2),
    hands: av ? ['leftHand', 'rightHand'].map((b) => { const n = av.vrm.humanoid.getNormalizedBoneNode(b); return n ? screenOf(n, [0, 0]).map(Math.round) : null; }) : null,
    bubble: talk?.visible ? (talk.own ? '(private)' : talk.text) : null, tired: +anim.extra.tired.toFixed(2), groove: +anim.extra.groove.toFixed(2), music: musicOn ? musicTier : null, sway: stats.swayMax, hangGap: stats.hangGap ?? null, hangOwn: stats.hangOwn ?? null, hangEdge: stats.hangEdge ?? null, hangHands: stats.hangHands ?? null,
    hangReach: body.state === 'hang' ? Math.round(body.hangReach) : null, hangSide: body.hangSide, pull: body.pull?.kind ?? null,
    climbMode: body.wall?.mode ?? null, climbDir: body.state === 'climb' ? body.climbDir : null, face: faceKey, faceDir: faceDir(), head: headAt && headAt.map(Math.round), box: [rect.x, rect.y, rect.width, rect.height].map(Math.round) };
  st.cloth = clothCheck(); st.platform = body.platform; st.hipJump = stats.hipJump ?? 0; st.boneJump = stats.boneJump ?? 0; st.boneJumpAt = stats.boneJumpAt; st.drape = stats.drape ?? null; st.whip = av.springs?.whips ? +(av.springs.capped ?? 1).toFixed(2) : null; st.sitLegs = +sitLegs.w.toFixed(2);
  st.at = [Math.round(body.x), Math.round(body.y)]; st.height = S.avatar.height; st.buffers = buf.made; st.hold = stats.hold?.map((x) => +x.toFixed(2)) ?? null; stats.hold = undefined;
  stats.swayMax = 0; stats.hangGap = stats.hangOwn = stats.hangHands = undefined; stats.hipJump = stats.boneJump = 0; stats.boneJumpAt = undefined;
  if (stats.frames || S.debug.hud) send('stats', st);
  react.tick();
  panel.live(stats.frames ? st : null); panel.follow();
  if (!hud.hidden) hud.textContent = `${st.mode} fps ${st.fps} p99 ${st.p99} js ${st.jsMsP50}ms ${body.state}/${anim.loopName} ${brain.taskName}`;
  sched.lateMs = []; stats.frames = 0; stats.intervals = []; stats.js = []; stats.modes = {};
}, 1000);

chat = startChat({ act, settings: () => S, box: () => rect, world, held: () => press !== null || body.state === 'held', left: pointerLeft, talk,
  stay: (ms) => { brain.next = performance.now() + ms; sched.wake(); } });      // she has time for you: for so long nothing of her own
brain.api.life = startLife({ act, chat, talk, likes: feelings.likes, brain: () => brain, settings: () => S, focus: () => focusing || S.awareness.strength === 'focus', log: (k, d) => send('evt', { kind: k, ...d }) });      // her own plans
hud.hidden = !S.debug.hud;
send('ready', { w: innerWidth, h: innerHeight, dpr: devicePixelRatio });
sched.wake();
