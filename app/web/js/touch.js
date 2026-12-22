// Your mouse on her: hover, poke, head pat, drag and throw, the wheel; where she snaps while dragged; sparkles.
import * as THREE from 'three';
import { send } from './bridge.js';
import { G, pokes } from './state.js';
import { big, headScale, layout } from './stage.js';
import { applyMetrics } from './wear.js';
import { mood } from './face.js';
import { RING_GUARD_MS } from './signals.js';
import { clampN } from './look.js';

// --- input: drag, throw, poke, hover ---
G.press = null;                             // {x, y, t} while the button is down on her
export let lastMouse = 0;                            // time of the last mouse event (stale-press guard)
const inBody = (x, y) => x >= G.rect.x && x <= G.rect.x + G.rect.width && y >= G.rect.y && y <= G.rect.y + G.rect.height;
// --- head pat: rub the cursor over her head, no click (Mate Engine's rule) ---
// Over her head (a circle round the head bone), either circling it (540 degrees in all) or wiggling across it
// (150 px of back and forth with 3+ turns); a pause of 0.6 s or leaving the head starts the count again.
// While you keep rubbing she keeps laughing; 0.5 s cooldown between pats.
const pat = { ang: 0, lastAng: null, wig: 0, dir: 0, turns: 0, lastX: null, lastT: 0, until: 0, cool: 0 };
function patReset() { pat.ang = 0; pat.lastAng = null; pat.wig = 0; pat.dir = 0; pat.turns = 0; pat.lastX = null; }
function patTrack(x, y, now) {
  if (!G.S.interact.head_pat || !G.headAt) return;
  const r = Math.hypot(x - G.headAt[0], y - G.headAt[1]), R = 0.16 * G.PPM * headScale();
  if (r > R || now - pat.lastT > 600) patReset();
  if (r > R) return;
  pat.lastT = now;
  if (r > 6) {
    const a = Math.atan2(y - G.headAt[1], x - G.headAt[0]);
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
    if (now > G.sparkAt) { sparkle(5, '♡♡✦', 0.3); G.sparkAt = now + 900; }
    pat.until = now + 1200; pat.cool = now + 500;
    pat.ang = 0; pat.wig = 0; pat.turns = 0;
    G.sched.wake();
  }
}
// In the frame: while being patted she laughs (the whole body when she stands idle, a smile otherwise).
export function patStep(now) {
  if (!pat.until || now > pat.until) return;
  mood('happy', 1, 1500, 0); mood('surprised', 0);
  const idle = G.body.state === 'ground' && G.brain.pose === 'stand' && !G.body.walkDir && !G.brain.asleep;
  if (idle && G.anim.has('headpat') && G.anim.shotName !== 'headpat') {
    if (G.brain.task) G.brain.abort('headpat');
    G.anim.once('headpat', { dead: 0.35, fade: 0.25, fadeOut: 1.0 });          // Mate Engine: 0.25 s in, 1 s out
    G.brain.onEvent({ kind: 'poke', head: true });                  // a pat counts as attention, like a poke
  }
}

// Sparkles round her (chibi toggle, head pat, dancing; Mate Engine's particles, much simpler): CSS-animated
// spans that the compositor moves by itself (no frames of ours), removed when their animation ends.
const SPARK_COLOURS = ['#fff6b0', '#ffd1f0', '#c9f1ff', '#ffffff'];
export function sparkle(n = 14, chars = '✦✦✧', area = 0.85) {
  if (!G.S.avatar.particles || !G.rect.width || G.hidden) return;
  for (let i = 0; i < n; i++) {
    const s = document.createElement('span');
    s.className = 'spark'; s.textContent = chars[Math.floor(Math.random() * chars.length)];
    s.style.left = Math.round(G.rect.x + Math.random() * G.rect.width) + 'px';
    s.style.top = Math.round(G.rect.y + Math.random() * G.rect.height * area) + 'px';
    s.style.setProperty('--dx', Math.round((Math.random() - 0.5) * 60) + 'px');
    s.style.setProperty('--dy', Math.round(-20 - Math.random() * 50) + 'px');
    s.style.animationDelay = (Math.random() * 0.6).toFixed(2) + 's';
    s.style.fontSize = Math.round(10 + Math.random() * 10) + 'px';
    s.style.color = SPARK_COLOURS[Math.floor(Math.random() * SPARK_COLOURS.length)];
    s.addEventListener('animationend', () => s.remove());
    document.body.appendChild(s);
  }
}
G.sparkAt = 0;

// Mouse wheel over her: bigger / smaller, 10% a notch (Mate Engine's avatar size), eased; saved when you stop.
export let sizeTarget = 0, sizeSaveAt = 0;
export function resizeStep(dt, now) {
  if (!sizeTarget) return;
  const cur = G.S.avatar.height;
  if (Math.abs(sizeTarget - cur) < 0.6) {
    if (cur !== sizeTarget) { G.S.avatar.height = sizeTarget; layout(true); G.body.configure(G.S, G.H); applyMetrics(); }
    if (!sizeSaveAt) sizeSaveAt = now + 800;
    if (now >= sizeSaveAt) { send('set', { section: 'avatar', key: 'height', value: sizeTarget }); sizeTarget = 0; sizeSaveAt = 0; }
    return;
  }
  sizeSaveAt = 0;
  G.S.avatar.height = Math.round(cur + (sizeTarget - cur) * Math.min(1, dt * 10)) || sizeTarget;
  if (Math.abs(G.S.avatar.height - cur) < 1) G.S.avatar.height = sizeTarget;
  layout(true); G.body.configure(G.S, G.H); applyMetrics();
}
export function endPress(poke) {
  if (!G.press) return;
  const at = G.press;
  G.press = null;
  if (G.body.state === 'held') {
    // she is drawn where the grab pin put her: start the fall from there (no jump on release)
    G.body.x += drag.pin[0]; G.body.y += drag.pin[1]; drag.pin = [0, 0]; drag.bone = null;
    G.body.release();
    const sp = Math.hypot(G.body.vx, G.body.vy);
    send('evt', { kind: 'dragend', vx: Math.round(G.body.vx), vy: Math.round(G.body.vy) });
    mood('happy', 0); mood('surprised', sp > 600 ? 0.8 : 0.3);
  } else if (poke && G.ringing && G.ringing.what !== 'focus_back' && performance.now() - G.ringing.since > RING_GUARD_MS) {
    send('dismiss', {});                            // one click on her while it rings: it stops (instead of a poke)
  } else if (poke) {
    // A click without a drag: poke. She reacts where she stands; no hop (a hop made her land, and the
    // landing clip replaced the reaction). On the head it is a pat: she laughs / smiles instead.
    const wasAsleep = G.brain.asleep;
    const onHead = at.y < G.rect.y + G.rect.height * 0.24;
    send('evt', { kind: 'poke', asleep: wasAsleep, head: onHead }); send('sound', { kind: onHead ? 'head_pat' : 'poke' });
    G.brain.onEvent({ kind: 'poke', head: onHead });
    const now = performance.now();
    pokes.push(now); while (pokes.length && now - pokes[0] > 6000) pokes.shift();
    const annoyed = !wasAsleep && !onHead && pokes.length >= 3 && G.anim.has('poke_annoyed');
    if (G.body.state === 'ground' && G.brain.pose === 'stand' && !wasAsleep) {
      if (annoyed) { G.anim.once('poke_annoyed', { dead: 0.25, fade: 0.15, fadeOut: 0.5 }); pokes.length = 0; }
      else G.anim.once(onHead && G.anim.has('headpat') ? 'headpat' : 'poke', { dead: 0.25, fade: 0.15, fadeOut: 0.5 });
    } else if (G.body.state === 'hang') G.anim.once('poke', { fade: 0.12 });
    else if (G.body.state === 'ground' && G.brain.pose === 'sit' && !wasAsleep && !annoyed && G.anim.has('sit_gesture') && !G.anim.shot) {
      G.anim.once('sit_gesture', { fade: 0.3, fadeOut: 0.6 });
    }
    if (annoyed) { mood('angry', 0.7, 2200, 0); mood('surprised', 0); }
    else if (onHead && !wasAsleep) { mood('happy', 1, 2500, 0); mood('surprised', 0); }
    else mood('surprised', 1, wasAsleep ? 1500 : 900, 0);
  }
  G.sched.wake();
}
export function pointerLeft() { G.mouseAt = null; if (G.hovering && G.body.state !== 'held') { G.hovering = false; mood('happy', 0); G.sched.wake(); } }

// --- dragging ---
// The body part you grabbed (the bone nearest to where you pressed, and your offset from it) stays exactly
// under the cursor: after each frame's pose and swing, she is moved so that point is at the cursor. Her
// body swings about it like a pendulum: a critically damped spring (no overshoot, so she settles without
// bouncing back and forth) toward a lean against the cursor's filtered sideways speed (Mate Engine: 1° per
// px/frame at 60 fps; capped at 34°).
const GRAB_BONES = ['head', 'neck', 'upperChest', 'chest', 'spine', 'hips', 'leftUpperArm', 'rightUpperArm',
  'leftLowerArm', 'rightLowerArm', 'leftHand', 'rightHand', 'leftUpperLeg', 'rightUpperLeg', 'leftLowerLeg',
  'rightLowerLeg', 'leftFoot', 'rightFoot'];
export const drag = { bone: null, off: [0, 0], pin: [0, 0], vx: 0, swing: 0, swingV: 0, sign: -1 };
const _dv = new THREE.Vector3();
export function screenOf(n, out) { n.getWorldPosition(_dv); out[0] = _dv.x * G.PPM; out[1] = G.world.h - _dv.y * G.PPM; return out; }
export function pickGrab(x, y) {
  drag.bone = null; drag.off = [0, 0]; drag.pin = [0, 0];
  if (!G.av) return;
  G.av.root.updateMatrixWorld(true);
  let bd = Infinity; const p = [0, 0];
  for (const b of GRAB_BONES) {
    const n = G.av.vrm.humanoid.getNormalizedBoneNode(b); if (!n) continue;
    screenOf(n, p);
    const d = Math.hypot(p[0] - x, p[1] - y);
    if (d < bd) { bd = d; drag.bone = n; drag.off = [x - p[0], y - p[1]]; }
  }
  // held above her middle, the body hangs below the hand and trails behind; held by the legs, the reverse
  const hips = G.av.vrm.humanoid.getNormalizedBoneNode('hips');
  drag.sign = hips && y > screenOf(hips, p)[1] ? 1 : -1;
}
export function pinGrab(dx, dy) {
  if (G.body.state !== 'held' || !drag.bone || G.body.snap) { drag.pin = [0, 0]; return null; }
  G.av.root.updateMatrixWorld(true);
  const p = screenOf(drag.bone, [0, 0]);
  const cx = G.body.x + G.body.grab[0], cy = G.body.y + G.body.grab[1];        // the cursor
  const ex = cx - (p[0] + drag.off[0]), ey = cy - (p[1] + drag.off[1]);
  drag.pin = [dx + ex - G.body.x, dy + ey - G.body.y];
  return [ex, ey];
}
const DRAG_LEAN = Math.PI / 180 / 60;            // rad per px/s
export function dragSwingStep(dt) {
  const held = G.body.state === 'held';
  const rvx = (G.body.x - G.prevX) / Math.max(dt, 1e-3); G.prevX = G.body.x;
  drag.vx += ((held ? rvx : 0) - drag.vx) * (1 - Math.exp(-dt / 0.08));
  const target = held && !G.body.snap ? clampN(drag.sign * drag.vx * DRAG_LEAN, -0.6, 0.6) : 0;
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
export function snapCheck(now) {
  if (G.body.state !== 'held' || G.body.snap || !G.hipsAt || !G.body.cursor) return;
  if (now - G.body.heldAt < 500 || now - (G.body.unsnapAt || 0) < 275) return;
  if (Math.hypot(G.body.cursor[0] - G.body.press[0], G.body.cursor[1] - G.body.press[1]) < 10) return;
  if (G.S.interact.window_sit_drag && G.anim.has('sit')) {
    for (const p of G.body.plats.values()) {
      if (p.floor || p.ledge || !G.body.fits(p, 'sit')) continue;
      // Mate Engine's probe: 130 px (physical) round a point just under her hips, i.e. about 0.4 of her height
      if (G.hipsAt[0] < p.x1 + G.H * 0.12 || G.hipsAt[0] > p.x2 - G.H * 0.12 || G.hipsAt[1] < p.y - G.H * 0.3 || G.hipsAt[1] > p.y + G.H * 0.15) continue;
      G.body.snapSit(p, G.hipsAt[0]);
      mood('happy', 0.6, 1500, 0.2);
      return;
    }
  }
  if (G.S.interact.edge_hide_drag && G.anim.has('peek_left') && G.anim.has('peek_right')) {
    for (const side of [-1, 1]) {
      const n = G.av.vrm.humanoid.getNormalizedBoneNode(side < 0 ? 'leftHand' : 'rightHand');
      const m = G.av.vrm.humanoid.getNormalizedBoneNode(side < 0 ? 'rightHand' : 'leftHand');
      const xs = [n, m].filter(Boolean).map((b) => screenOf(b, [0, 0])[0]);
      const edge = side < 0 ? 0 : G.world.w;
      if (!xs.some((x) => Math.abs(x - edge) <= 12 || (side < 0 ? x < 0 : x > edge))) continue;
      // where the floor peek puts her: her head just past the edge
      const lean = (G.anim.metrics.peekLean?.[side < 0 ? 'left' : 'right'] || 0.25) * G.PPM;
      G.body.snapHide(side, edge - side * (G.H * 0.07 - lean));
      mood('happy', 0.5, 1500, 0);
      return;
    }
  }
}

export function startTouch() {
  addEventListener('mousemove', (e) => {
    if (G.panel.owns(e) && !G.press && G.body.state !== 'held') { pointerLeft(); return; }      // on the settings panel, not on her
    const x = e.clientX, y = e.clientY, inside = inBody(x, y);
    lastMouse = performance.now();
    G.mouseAt = inside ? [x, y, lastMouse] : null;
    if (inside && !G.press) patTrack(x, y, lastMouse);
    if (G.S.debug.log_mouse) send('evt', { kind: 'mousemove', x, y, inBody: inside });
    if (G.press && G.body.state !== 'held' && !big.on && (Math.hypot(x - G.press.x, y - G.press.y) > 6 || performance.now() - G.press.t > 220)) {
      if (G.anim.shotName === 'intro') G.anim.endShot(0.25);
      G.body.grabAt(G.press.x, G.press.y);
      pickGrab(G.press.x, G.press.y);
      G.brain.onEvent({ kind: 'dragstart' });
      send('evt', { kind: 'dragstart' }); send('sound', { kind: 'picked_up' });
      mood('surprised', 0.35); mood('happy', 0.3);
    }
    if (G.body.state === 'held') { G.body.dragTo(x, y); G.sched.wake(); }
    if (inside !== G.hovering) {
      G.hovering = inside; mood('happy', inside && !G.brain.asleep ? 0.45 : 0); G.sched.wake();
      // (the wave when you come back is a reaction now: [welcome_back] in reactions.toml, from the away sense)
    }
  });
  addEventListener('mousedown', (e) => {
    const x = e.clientX, y = e.clientY, inside = inBody(x, y) && !G.panel.owns(e);
    send('evt', { kind: 'mousedown', x, y, inBody: inside, button: e.button, panel: G.panel.owns(e) });
    if (!inside || e.button !== 0) return;
    G.press = { x, y, t: performance.now() }; lastMouse = G.press.t;
  });
  addEventListener('mouseup', () => endPress(true));
  // Right-click on her: the menu (the host shows the tray's menu as a popover there); never WebKit's own menu.
  addEventListener('contextmenu', (e) => {
    e.preventDefault();
    if (inBody(e.clientX, e.clientY) && !G.panel.owns(e) && G.body.state !== 'held') send('menu', { x: Math.round(e.clientX), y: Math.round(e.clientY) });
  });
  addEventListener('wheel', (e) => {
    if (!G.S.interact.scroll_resize || G.panel.owns(e) || !inBody(e.clientX, e.clientY) || G.body.state === 'held') return;
    e.preventDefault();
    sizeTarget = Math.round(Math.max(80, Math.min(600, (sizeTarget || G.S.avatar.height) * Math.pow(1.1, -Math.sign(e.deltaY)))));
    G.sched.wake();
  }, { passive: false });
  document.documentElement.addEventListener('mouseleave', pointerLeft);
  addEventListener('mouseout', (e) => { if (!e.relatedTarget) pointerLeft(); });
}
