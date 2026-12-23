// Where she looks and how she sways: your cursor, a place, glances, following with her body, the lag of her upper body, calm music.
import { G, _gv } from './state.js';
import { big } from './stage.js';

const glance = { at: 0, yaw: 0, pitch: 0, w: 0 };
export const sway = { px: null, py: 0, vx: 0, vy: 0, a: 0, aV: 0 };
// act.js: look at something for a moment: the cursor, you, a side of the screen, or a place her brain knows by name
let spoke = false; const at0 = () => G.headAt && [G.headAt[0], G.headAt[1]];
let gaze = null;                              // { point() -> [x, y] on the screen, until }
export function lookThere(at, ms) {
  const side = { you: [0, 0], left: [-2, 0], right: [2, 0], up: [0, -1.2], down: [0, 0.9] }[at];
  // a corner or edge of the screen (where Noctalia shows notifications: 'top_right', 'bottom_center', ...)
  const corner = /^(top|bottom|center)_(left|right|center)$/.exec(at);
  const window = /^0x[0-9a-f]+$/i.test(at);           // (a window that has just opened: her world may not have it yet)
  if (!side && !corner && !window && !(at === 'cursor' ? G.cursor : G.brain.surface(at))) return false;
  const place = () => { const p = G.brain.surface(at); return p && [(p.x1 + p.x2) / 2, p.y]; };
  const screen = () => [{ left: 0.08, center: 0.5, right: 0.92 }[corner[2]] * G.world.w,
    corner[1] === 'top' ? (G.world.top ?? 0) + 40 : corner[1] === 'bottom' ? G.world.h - 40 : G.world.h / 2];
  gaze = { until: performance.now() + ms, point: side ? () => [G.headAt[0] + side[0] * G.H, G.headAt[1] + side[1] * G.H] : corner ? screen : at === 'cursor' ? () => [G.cursor.x, G.cursor.y] : place };
  if (at !== 'you') { gaze.back = 1400; G.anim.notice(); }            // (then back to you: did you see that?)
  G.lastActivity = performance.now(); G.sched.wake();
  return true;
}
const groove = { w: 0, phase: 0, nod: 0 };            // the sway to calm music (an overlay on her idle or sitting clip)
const EAR_DECIDES_MS = 5500;

// Calm music ([dance] listen, the tier "calm"): she sways from side to side and nods a little, standing or sitting, at rest
// only (not walking, not in a clip of its own, not asleep). Fades in over 2 s and out over 1 s. One sway = two beats when
// the music has a tempo, else 3 s.
export function grooveStep(dt, walking) {
  const rest = G.body.state === 'ground' && !walking && !G.anim.shotName && !G.brain.asleep && G.brain.taskName !== 'music' &&
    ['idle', 'sit', 'sit_floor', 'lean'].includes(G.anim.loopName);
  // the music just started and her ear is still deciding: a small gentle nod at once, then sway (calm), dance (beat) or stop (a voice)
  const deciding = G.musicOn && G.musicTier === 'none' && G.S.dance.listen && performance.now() - G.musicSince < EAR_DECIDES_MS;
  const want = G.musicOn && (G.musicTier === 'calm' || deciding) && G.S.dance.to_music && rest && !G.focusing ? 1 : 0;
  groove.w += Math.sign(want - groove.w) * Math.min(Math.abs(want - groove.w), dt / (want ? (deciding ? 0.8 : 2) : 1));
  if (groove.w <= 0) { groove.phase = 0; return null; }
  const bpm = G.musicBpm >= 60 && G.musicBpm <= 180 ? G.musicBpm : 0;
  groove.phase += dt * (bpm ? bpm / 120 : 1 / 3) * Math.PI * 2;
  groove.nod += ((G.musicTier === 'calm' ? 0 : 1) - groove.nod) * Math.min(1, dt / 1.5);    // (nod -> sway: eased, no snap)
  return { w: groove.w, phase: groove.phase, nod: groove.nod, sitting: G.anim.loopName !== 'idle' && G.anim.loopName !== 'lean' };
}

// --- life layer: where she looks, how she sways, her face ---
export const clampN = (v, a, b) => Math.max(a, Math.min(b, v));

// A point on screen as a direction from her head, relative to her facing.
function lookYawPitch(x, y) {
  const dx = x - G.headAt[0], dy = y - G.headAt[1], depth = G.H * 0.9;
  const yaw = Math.atan2(dx, depth) - G.anim.yaw;
  return { yaw: Math.atan2(Math.sin(yaw), Math.cos(yaw)), pitch: Math.atan2(dy, Math.hypot(dx, depth)) };
}
// Look target relative to her facing (radians; pitch > 0 is down) and its weight.
export function lookTarget(now) {
  const L = G.LIFE, live = Math.min(1, L.liveliness);
  const off = { yaw: 0, pitch: 0, w: 0 };
  if (!live || G.brain.asleep || G.corner?.aside || !G.headAt || G.body.state === 'climb' || G.body.state === 'hang' || G.body.state === 'pull') return off;
  const hl = G.hands.lookAt(now);                // your hand in hers: at it, at you, or (hmph) away
  const eager = { eyes: true, gain: G.follow.head, quick: G.follow.quick };       // (your cursor: her eyes at once, her head right after)
  if (hl) return hl.at ? { ...lookYawPitch(hl.at.x, hl.at.y), w: hl.w * live, ...eager } : { yaw: hl.yaw - (G.hands.away ? 0 : G.anim.yaw), pitch: hl.pitch, w: hl.w * live };
  if (gaze && now > gaze.until) gaze = gaze.back && at0() ? { until: now + gaze.back, point: at0 } : null;
  if (spoke && !G.anim.talking && !G.anim.lips && !gaze) gaze = { until: now + 1800, point: at0 };             // a line said: a longer look at you
  spoke = G.anim.talking || !!G.anim.lips;
  if (G.gait.leads !== null) return { yaw: 1.15 * G.gait.dir - G.anim.yaw, pitch: 0.04, w: live, leads: G.gait.leads };    // about to walk: where she is going
  let w = { held: 0.7, air: 0.5, fly: 0.5 }[G.body.state] ?? (G.body.walkDir ? 0.4 : G.brain.pose === 'stand' ? 1 : 0.9);
  if (G.anim.shot) w *= G.anim.shotName === 'gesture' || G.anim.shotName === 'emote' ? 0.25 : 0.4;   // the clip moves her head
  const there = gaze?.point();
  if (there) return { ...lookYawPitch(...there), w: Math.max(w, 0.6) * live };       // (asked to: also while a clip plays)
  const recent = G.cursor && (now - G.cursor.t < 6000 || G.hovering);
  if (L.look_at_cursor && recent) {
    return { ...lookYawPitch(G.cursor.x, G.cursor.y), w: w * live, ...eager };
  }
  if (!L.glances || G.body.state !== 'ground') return off;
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
export function followYaw(dt, now, walking) {
  const L = G.LIFE; G.follow.set(G.S.interact.follow_mouse ?? 0.5);
  const free = L.look_at_cursor && L.liveliness > 0 && G.body.state === 'ground' && G.brain.pose === 'stand' && !G.brain.asleep && !walking && !G.gait.mode && !G.body.ledSpeed && !big.on && !G.portraitOf && !G.press && !G.body.peek
    && (!G.brain.task || ['rest', 'stand', 'stroll', 'gesture', 'emote', 'react', 'holdhand'].includes(G.brain.taskName)) && (!G.anim.shot || ['gesture', 'emote', 'hover', 'shy', 'greet'].includes(G.anim.shotName));
  const at = G.hands.active ? G.hands.p : G.cursor && now - G.cursor.t < 6000 ? G.cursor : null;
  const yaw = G.follow.step(dt, at && !gaze && !G.hands.away && [at.x, at.y], G.headAt, G.H, free);
  return G.anim.shotName === 'greet' ? besideFace(yaw) : yaw;
}
const waving = { shot: null, up: [false, false] };
// Waving, she doesn't turn so far that the arm she waves with comes before her face: to that arm's side as far as she likes, not to the other.
function besideFace(yaw) {
  const h = G.av.vrm.humanoid, head = h.getRawBoneNode('head')?.getWorldPosition(_gv).y ?? 0;
  if (waving.shot !== G.anim.shot) { waving.shot = G.anim.shot; waving.up = [false, false]; }
  const up = waving.up; ['leftHand', 'rightHand'].forEach((b, i) => { up[i] ||= (h.getRawBoneNode(b)?.getWorldPosition(_gv).y ?? 0) > head - 0.14 * G.av.height; });
  const to = Math.max(up[0] ? -0.04 : -9, Math.min(up[1] ? 0.04 : 9, yaw));
  if (to !== yaw) G.follow.turning = true;               // (and back to your cursor as softly, once her arm is down)
  return to;
}

// Sway spring: her upper body lags behind sideways acceleration (2.6 Hz, damping 0.35). Returns the
// lean as small rotations in her own frame.
export function swayStep(dt) {
  const px = G.body.x + G.body.lag[0], py = G.body.y + G.body.lag[1];
  const live = Math.min(1.5, G.LIFE.liveliness);
  if (sway.px === null || dt > 0.2 || !live || G.brain.asleep || G.body.state === 'climb' || G.body.state === 'hang' || G.body.state === 'pull' || G.body.state === 'held') {
    sway.px = px; sway.py = py; sway.vx = 0; sway.a = sway.aV = 0;
    return null;
  }
  const vx = dt > 0 ? (px - sway.px) / dt : 0;
  const prev = sway.vx;
  sway.vx += (vx - sway.vx) * Math.min(1, dt / 0.06);
  sway.px = px; sway.py = py;
  const ax = dt > 0 ? clampN((sway.vx - prev) / dt, -40 * G.H, 40 * G.H) * (G.gait.clipped ? 0.25 : 1) : 0;      // (a start clip leans by itself)
  const om = 2 * Math.PI * 2.6, c = 2 * 0.35 * om, gain = 5 * live;
  for (let h = dt; h > 1e-6; h -= 1 / 120) {
    const k = Math.min(h, 1 / 120);
    sway.aV += (-om * om * sway.a - c * sway.aV + gain * ax / G.H) * k;
    sway.a = clampN(sway.a + sway.aV * k, -0.44, 0.44);
  }
  if (Math.abs(sway.a) < 1e-3 && Math.abs(sway.aV) < 1e-2) { sway.a = sway.aV = 0; return null; }
  // a lean about the screen's z axis, seen from her (turned by anim.yaw)
  return { x: clampN(-sway.a * Math.sin(G.anim.yaw), -0.21, 0.21), z: sway.a * Math.cos(G.anim.yaw) };
}

// --- her hands: the upper-body overlay (upper.js) and holding hands with the cursor (handhold.js) ---
// The pointer: the page's own events while it is over her, else (or if newer) Hyprland's position.
export function pointer() {
  if (G.mouseAt && (!G.cursor || G.mouseAt[2] >= G.cursor.t)) return { x: G.mouseAt[0], y: G.mouseAt[1] };
  return G.cursor;
}
export const headYaw = () => { const d = G.av.vrm.humanoid.getNormalizedBoneNode('head').getWorldDirection(_gv), m = G.av.vrm.meta?.metaVersion === '0' ? -1 : 1; return Math.atan2(d.x * m, d.z * m); };
