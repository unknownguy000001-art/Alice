// Numbers about her, once a second, for ./alice check and the tests: pops in her pose, cloth, frame rate.
import * as THREE from 'three';
import { send } from './bridge.js';
import { G, hud } from './state.js';
import { askew, ASKEW } from './hangs.js';
import { renderer, big, headScale, buf } from './stage.js';
import { sitLegs } from './pose.js';
import { screenOf } from './touch.js';

export const stats = { frames: 0, intervals: [], js: [], modes: {}, lastPlan: '' };
const wp = new THREE.Vector3();
export const BOUND_BONES = ['head', 'neck', 'hips', 'leftHand', 'rightHand', 'leftLowerArm', 'rightLowerArm',
  'leftFoot', 'rightFoot', 'leftLowerLeg', 'rightLowerLeg', 'leftUpperArm', 'rightUpperArm'];

// Where her face points on screen: [x (+ right), y (+ up)] of the head's forward vector (tests).
const _fq = new THREE.Quaternion(), _fv = new THREE.Vector3();
function faceDir() {
  const n = G.av?.vrm.humanoid.getNormalizedBoneNode('head'); if (!n) return null;
  n.getWorldQuaternion(_fq);
  _fv.set(0, 0, G.av.vrm.meta?.metaVersion === '0' ? -1 : 1).applyQuaternion(_fq);   // VRM 0 faces -Z in its own space
  return [+_fv.x.toFixed(2), +_fv.y.toFixed(2)];
}

// Her posed body (bones + head top) in screen px.
// Also measures how far her bones moved on screen since the last frame, relative to her body position
// (motionPx: px/s of the fastest bone), which sets the frame rate of the moving idle.
export const prevBone = new Map();
// An interruption (motion.js play/once with `dead`): the worst pop of her pose in the 0.5 s after it (tools/blendtest.py).
G.cutLog = null;
export function cutStep(dt) {
  if (!G.cutLog) return;
  G.cutLog.t += dt;
  if (G.cutLog.t > 0.5 || (G.cutLog.to === 'fall' && G.body.state === 'ground')) { send('evt', { kind: 'interrupted', ...G.cutLog, t: undefined }); G.cutLog = null; }
}
export let motionPx = 0;
export const hipTrail = [];                          // her drawn hips, last 4 frames (stats.hipJump: the worst pop)
export function boneBox(dx, dy, wx, wy, dt) {
  let x1 = Infinity, y1 = Infinity, x2 = -Infinity, y2 = -Infinity, move = 0;
  for (const b of BOUND_BONES) {
    const n = G.av.vrm.humanoid.getRawBoneNode(b); if (!n) continue;
    n.getWorldPosition(wp);
    const sx = dx + (wp.x - wx) * G.PPM, sy = dy - (wp.y - wy) * G.PPM;
    const rx = sx - dx, ry = sy - dy, pv = prevBone.get(b);
    if (pv) {
      const d = Math.hypot(rx - pv[0], ry - pv[1]); if (d > move) move = d;
      // a pop in her pose: the same measure as hipJump (below), for every one of these bones against her body
      if (dt < 0.05 && pv.length === 6) {
        const j = Math.hypot((pv[0] - pv[2]) - ((pv[2] - pv[4]) + (rx - pv[0])) / 2, (pv[1] - pv[3]) - ((pv[3] - pv[5]) + (ry - pv[1])) / 2);
        if (j > (stats.boneJump || 0)) { stats.boneJump = +j.toFixed(1); stats.boneJumpAt = b; }
        if (G.cutLog && j > G.cutLog.px) { G.cutLog.px = +j.toFixed(1); G.cutLog.bone = b; G.cutLog.at = +G.cutLog.t.toFixed(2); }
      }
      pv.unshift(rx, ry); pv.length = Math.min(pv.length, 6);
    } else prevBone.set(b, [rx, ry]);
    if (sx < x1) x1 = sx; if (sx > x2) x2 = sx; if (sy < y1) y1 = sy; if (sy > y2) y2 = sy;
    if (b === 'head') { const ht = G.av.headTop * G.PPM * headScale(), top = sy - ht; if (top < y1) y1 = top; G.headAt = [sx, sy - ht * 0.45]; }
    else if (b === 'hips') G.hipsAt = [sx, sy];
  }
  if (G.hipsAt) {
    // a pop: one frame's step that the frames before and after don't share (|v2 - (v1 + v3) / 2|, px); smooth
    // motion, even fast or speeding up, scores near 0. Reported for the frame in the middle, one frame late.
    hipTrail.push(G.hipsAt); if (hipTrail.length > 4) hipTrail.shift();
    if (hipTrail.length === 4 && dt < 0.05) {
      const [a, b2, c, d4] = hipTrail;
      const j = Math.hypot((c[0] - b2[0]) - ((b2[0] - a[0]) + (d4[0] - c[0])) / 2, (c[1] - b2[1]) - ((b2[1] - a[1]) + (d4[1] - c[1])) / 2);
      if (j > (stats.hipJump || 0)) stats.hipJump = +j.toFixed(1);
      if (G.S.debug?.jumps && j > (G.body.H || 200) * 0.04)
        send('evt', { kind: 'hipjump', px: +j.toFixed(1), state: G.body.state, loop: G.anim.loopName, shot: G.anim.shot?.name,
                      layers: G.anim.layers.map((l) => `${l.name}:${l.w.toFixed(2)}`), wH: +G.ledge.wH.toFixed(2), wF: +G.ledge.wF.toFixed(2),
                      lag: G.body.lag.map(Math.round), hips: G.hipsAt.map(Math.round) });
    }
  }
  motionPx = dt > 0 ? move / dt : 0;
  return { x1, y1, x2, y2 };
}

// Do her skirt and her long hair hang where they should (./alice check)? Looked at once a second, only while she has stood still for STILL
// seconds: not while she walks, sits, is held, flies, turns, gestures or has your hand. bad: how many looks in a row were wrong.
const STILL = 4, cloth = { of: null, since: 0, at: [0, 0], skirt: null, hair: null, bad: 0 };
function clothCheck(now = performance.now()) {
  if (cloth.of !== G.av) Object.assign(cloth, { of: G.av, since: now, skirt: null, hair: null, bad: 0 });
  const quiet = stats.frames && G.body.state === 'ground' && G.brain.pose === 'stand' && !G.brain.asleep && !G.body.walkDir && !G.gait.mode && !G.press && !G.hands.active && !G.upper.active && !G.anim.shot && !G.anim.fading && !big.on && !G.armBench
    && Math.abs(G.anim.yaw) < 0.3 && Math.hypot(G.body.x - cloth.at[0], G.body.y - cloth.at[1]) < 2;
  cloth.at = [G.body.x, G.body.y];
  if (!quiet) cloth.since = now;
  else if (now - cloth.since > STILL * 1000) { Object.assign(cloth, askew(G.av)); cloth.bad = cloth.skirt > ASKEW.skirt || cloth.hair > ASKEW.hair ? cloth.bad + 1 : 0; }
  return cloth.skirt === null && cloth.hair === null ? null : { skirt: cloth.skirt, hair: cloth.hair, bad: cloth.bad };
}

export function startStats() {
  // --- stats, once a second (no rendering of its own) ---
  setInterval(() => {
    // a bubble times out (or a new line starts) even while she draws no frames
    if (G.talk && (G.talk.visible || G.talk.state) && G.talk.update(performance.now(), G.talk.state, G.S.interact)) G.sched.wake();
    const s = stats.intervals.slice().sort((a, b) => a - b), j = stats.js.slice().sort((a, b) => a - b);
    const q = (arr, p) => (arr.length ? +arr[Math.min(arr.length - 1, Math.floor(p * arr.length))].toFixed(2) : 0);
    const expected = stats.lastKind === 'raf' ? 1000 / G.sched.effective(stats.lastFps) : 0;
    const st = { fps: stats.frames, mode: stats.lastPlan, modes: stats.modes, rafHz: Math.round(G.sched.rafHz),
      p50: q(s, 0.5), p99: q(s, 0.99), late: expected ? s.filter((x) => x > expected * 1.5).length : 0,
      timerLate: G.sched.lateMs ? q(G.sched.lateMs.sort((a, b) => a - b), 0.5) : 0, jsMsP50: q(j, 0.5), calls: renderer.info.render.calls,
      state: G.body.state, loop: G.anim.loopName, shot: G.anim.shotName, task: G.brain.taskName, pose: G.brain.pose, asleep: G.brain.asleep,
      energy: +G.brain.energy.toFixed(2), boredom: +G.brain.boredom.toFixed(2), screencast: G.screencast,
      clip: G.anim.loop?.v?.file?.split('/').pop() ?? null, lastShot: G.anim.lastShot ?? null, look: [+G.anim.look.yaw.toFixed(2), +G.anim.look.pitch.toFixed(2), +G.anim.look.w.toFixed(2)],
      hips: G.hipsAt && G.hipsAt.map(Math.round), snap: G.body.snap?.kind ?? null, hand: G.hands.active ? G.hands.state : null, handSide: G.hands.active ? G.hands.side : null, handGap: G.hands.gap === null ? null : Math.round(G.hands.gap), led: Math.round(G.body.ledSpeed || 0), blush: +(G.av.blush?.level ?? 0).toFixed(2),
      hands: G.av ? ['leftHand', 'rightHand'].map((b) => { const n = G.av.vrm.humanoid.getNormalizedBoneNode(b); return n ? screenOf(n, [0, 0]).map(Math.round) : null; }) : null,
      bubble: G.talk?.visible ? (G.talk.own ? '(private)' : G.talk.text) : null, tired: +G.anim.extra.tired.toFixed(2), groove: +G.anim.extra.groove.toFixed(2), music: G.musicOn ? G.musicTier : null, sway: stats.swayMax, hangGap: stats.hangGap ?? null, hangOwn: stats.hangOwn ?? null, hangEdge: stats.hangEdge ?? null, hangHands: stats.hangHands ?? null,
      hangReach: G.body.state === 'hang' ? Math.round(G.body.hangReach) : null, hangSide: G.body.hangSide, pull: G.body.pull?.kind ?? null,
      climbMode: G.body.wall?.mode ?? null, climbDir: G.body.state === 'climb' ? G.body.climbDir : null, face: G.faceKey, faceDir: faceDir(), head: G.headAt && G.headAt.map(Math.round), box: [G.rect.x, G.rect.y, G.rect.width, G.rect.height].map(Math.round) };
    st.cloth = clothCheck(); st.platform = G.body.platform; st.hipJump = stats.hipJump ?? 0; st.boneJump = stats.boneJump ?? 0; st.boneJumpAt = stats.boneJumpAt; st.drape = stats.drape ?? null; st.whip = G.av.springs?.whips ? +(G.av.springs.capped ?? 1).toFixed(2) : null; st.sitLegs = +sitLegs.w.toFixed(2);
    st.at = [Math.round(G.body.x), Math.round(G.body.y)]; st.height = G.S.avatar.height; st.buffers = buf.made; st.hold = stats.hold?.map((x) => +x.toFixed(2)) ?? null; stats.hold = undefined;
    stats.swayMax = 0; stats.hangGap = stats.hangOwn = stats.hangHands = undefined; stats.hipJump = stats.boneJump = 0; stats.boneJumpAt = undefined;
    if (stats.frames || G.S.debug.hud) send('stats', st);
    G.react.tick();
    G.panel.live(stats.frames ? st : null); G.panel.follow();
    if (!hud.hidden) hud.textContent = `${st.mode} fps ${st.fps} p99 ${st.p99} js ${st.jsMsP50}ms ${G.body.state}/${G.anim.loopName} ${G.brain.taskName}`;
    G.sched.lateMs = []; stats.frames = 0; stats.intervals = []; stats.js = []; stats.modes = {};
  }, 1000);
}
