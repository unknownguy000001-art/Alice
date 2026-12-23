// Which clip fits what her body does, which way she stands, and the small corrections on top (seat, wall, flight, hair and cloth).
import * as THREE from 'three';
import { send } from './bridge.js';
import { G, _gv } from './state.js';
import { SitLegs } from './legs.js';
import { WALK_YAW } from './gait.js';
import { big } from './stage.js';
import { BOUND_BONES } from './stats.js';
import { clampN } from './look.js';

// How much her legs are posed by legs.js: seated on an edge (legs over the front), by the sit loop's weight;
// a seated gesture keeps it; standing up lets go.
export const sitLegs = new SitLegs();
export function edgeSitWeight() {
  if (G.S.avatar?.sit_legs === false) return 0;
  const edge = (G.body.state === 'ground' && G.brain.seat === 'edge') || (G.body.state === 'held' && G.body.snap?.kind === 'sit');
  if (!edge || G.anim.shotName === 'stand_up' || G.anim.shotName === 'sit_down') return 0;
  // (all sit layers: when the idle cycling swaps sit clips, the old one fades out as the new one fades in)
  let w = 0;
  for (const x of G.anim.layers) if (!x.once && (x.name === 'sit' || x.name === 'sit_m')) w += x.w;
  return Math.min(1, w);
}
export const WALKS = new Set(['walk', 'turn_left', 'turn_right', 'start_walk', 'stop_walk']);
export const ACTIVE_SHOTS = new Set(['land', 'land_hard', 'poke', 'poke_annoyed', 'headpat', 'crouch', 'fly_land', 'dance', 'intro']);

// The animation loop for what her body and brain are doing.
export function loopFor(walking) {
  if (big.on) return big.saver ? (G.anim.has('saver') ? 'saver' : 'idle') : (G.anim.has('big') ? 'big' : 'idle');
  switch (G.body.state) {
    case 'held':
      if (G.body.snap?.kind === 'sit' && G.anim.has('sit')) return 'sit';
      if (G.body.snap?.kind === 'hide') return G.body.snap.side < 0 ? 'peek_left' : 'peek_right';
      return 'held';
    case 'fly': {
      // the flying clip for the whole flight; floating while she hovers and on the last stretch down onto a
      // platform (the float settles into the landing clip). One switch each way, no flipping in between.
      const f = G.body.fly;
      if (f?.upright) { G.flyFast = false; return 'idle'; }              // (parts/control.js: straight up and down, standing in the air)
      const landing = f?.moving && f.platform && f.L - f.s < G.H * 0.9;
      G.flyFast = G.anim.has('fly') && !!f?.moving && !landing;
      return G.flyFast ? 'fly' : 'float';
    }
    case 'climb':
      if (G.body.climbDir === 0 && G.body.wall?.peek) return G.body.wall.peek < 0 ? 'peek_left' : 'peek_right';
      return G.ledge.loopFor('climb') || 'climb';
    case 'hang': return G.ledge.loopFor('hang');
    case 'pull': return G.ledge.loopFor('pull');
    case 'air': return G.body.jumping ? 'jump' : 'fall';
  }
  if (walking) return G.gait.loop || 'walk';
  if (G.brain.asleep && G.brain.sleepPose && G.brain.pose === 'sit_floor') return G.brain.sleepPose;
  if (G.brain.asleep && G.brain.pose === 'lie') return G.anim.has('sleep_lie') ? 'sleep_lie' : 'lie';
  switch (G.brain.pose) {
    case 'stand': return 'idle';
    case 'lean': return G.anim.has('lean') ? 'lean' : 'idle';
    case 'peek': return G.brain.peekDir > 0 ? 'peek_left' : 'peek_right';
    default: return G.brain.pose;
  }
}

export function yawFor(state, walking) {
  const f = G.body.facing;
  if (G.corner?.yaw != null) return G.corner.yaw;          // (parts/corner.js: she sits with her back to you)
  if (walking) return WALK_YAW * f;
  switch (state) {
    case 'climb':
      if (G.body.wall?.face) return Math.PI * (f < 0 ? -1 : 1);           // up or down a window's front: back to you
      return G.body.climbDir === 0 && G.body.wall?.peek ? 0 : 1.4 * f;   // side-on, facing the wall
    case 'pull': {
      // side-on until she stands up on the top, then she turns to you; from a front hang: back to you
      if (!G.body.pull?.side) return Math.PI * (f < 0 ? -1 : 1);
      return G.anim.loopName === 'crouch_up' ? 0.6 * f : 1.4 * f;
    }
    case 'air': return (G.body.jumping ? 0.6 : 0.35) * f;
    case 'held': return G.body.snap ? 0 : 0.25 * f;
    case 'fly': return G.body.fly?.upright ? 0 : (G.flyFast ? 1.25 : 0.45) * f;
    case 'hang': return G.body.hangSide ? 1.4 * f : Math.PI * (f < 0 ? -1 : 1);   // braced at a corner: side-on; else facing the window
  }
  if (G.anim.shotName === 'pull_up') return Math.PI * (f < 0 ? -1 : 1);
  // lying along the edge, not toward you (clips lying toward the camera say so with their own yaw)
  if (G.anim.loopName === 'sleep_lie' || G.anim.loopName === 'lie') return (G.anim.loop?.v?.yaw ?? (G.anim.loopName === 'lie' ? 0 : Math.PI / 2)) * (f < 0 ? -1 : 1);
  return 0;
}

// What her hair and skirt lie on now (drape.js), in world metres: null, or { y, front, mid, face }.
const _dr = new THREE.Vector3();
export function drapeOn() {
  if (G.corner?.lies) return G.corner.lies;                // on her bed or chair
  const at = (b) => G.av.vrm.humanoid.getNormalizedBoneNode(b)?.getWorldPosition(_dr);
  if (G.body.state === 'hang' && !G.body.hangSide) {
    const k = at('leftMiddleProximal') || at('leftHand');
    return k && G.ledge.wH > 0.9 ? { y: (G.world.h - G.ledge.edge) / G.PPM, front: k.z - 0.03, mid: 0, face: true } : null;
  }
  const edge = (G.body.state === 'ground' && G.brain.seat === 'edge') || (G.body.state === 'held' && G.body.snap?.kind === 'sit');
  if (!edge && !(G.body.state === 'ground' && G.brain.seat)) return null;
  const mid = at('hips').z, y = (G.world.h - G.body.y - G.body.lag[1]) / G.PPM;
  if (!edge) return { y, front: Infinity, mid, face: false };
  return { y, front: mid + (Math.max(at('leftLowerLeg').z, at('rightLowerLeg').z) - mid) * 0.6, mid, face: false };
}

// Hair and clothes (springs.js) feel only part of her movement across the screen (Mate Engine's window moves, not the
// model, and it adds back 0.35 of the motion as a force); falling and flying keep more of it.
export const prevRoot = new THREE.Vector3(), _hd = new THREE.Vector3();
const prevHips = new THREE.Vector3(), _hp = new THREE.Vector3();
G.hairOf = null;                                     // the model whose hair this is
export function springStep(dt, walking) {
  const p = G.av.root.position, sp = G.av.springs;
  const first = G.hairOf !== G.av;                         // her first frame: the way here from where a model is built is no movement
  if (first) { G.hairOf = G.av; prevRoot.copy(p); }
  // (pulling herself up, hanging, climbing: her hands hold her, and where her feet would stand jumps about from clip to clip: how her hips move counts)
  const held = ['pull', 'hang', 'climb'].includes(G.body.state); G.av.vrm.humanoid.getNormalizedBoneNode('hips').getWorldPosition(_hp); if (first) prevHips.copy(_hp);
  if (held || G.hung) _hd.subVectors(_hp, prevHips); else _hd.subVectors(p, prevRoot); G.hung = held; prevHips.copy(_hp);
  const felt = G.body.state === 'air' || G.body.state === 'fly' ? Math.max(0.7, G.LIFE.hair_motion) : G.LIFE.hair_motion;
  sp.upright = G.brain.pose === 'stand' && !G.brain.asleep && (G.body.state === 'ground' || G.body.state === 'pull' || G.body.state === 'air' || (G.body.state === 'held' && !G.body.snap)) && !/^(sit|sleep|lie|floor|stand_up)/.test(G.anim.shotName || G.anim.loopName || '');       // (springs.js, WHIP)
  sp.afloat = !/^(walk|start|stop|turn)/.test(G.anim.loopName || '') || G.body.state !== 'ground';                    // (springs.js, TUCK)
  sp.seated = (G.body.state === 'ground' && !!G.brain.seat) || (G.body.state === 'held' && G.body.snap?.kind === 'sit');
  sp.setLevel(G.body.state === 'fly' ? (G.anim.loopName === 'float' ? 2 : 1) : G.body.state === 'held' ? 3 : 0);
  if (first) {                                         // everything hangs still already when she is seen
    const t = performance.now(); G.av.root.updateMatrixWorld(true); sp.settle();
    if (G.av.asked) { send('evt', { kind: 'worn', ms: Math.round(performance.now() - G.av.asked), settle: Math.round(performance.now() - t) }); G.av.asked = 0; }
  }
  // (a change of size moves her only in metres, not on the screen; a jump across the screen: they feel none of it)
  sp.update(dt, _hd, clampN(felt, 0, 1), G.rescaled || _hd.length() > G.H / G.PPM,
    G.body.state === 'ground' && !walking && G.brain.pose === 'stand' && !G.brain.asleep && !big.on);
  prevRoot.copy(p); G.rescaled = false;
}

// --- hanging: hands on the edge (ledge.js) ---
const hang = { t0: 0 };

// The tests' trace (tools/walktest.py): her walking, frame by frame, sent in parts.
G.softTurn = false;

// Climbing: move her sideways so the part of her that reaches furthest toward the wall (hands, knees, feet,
// head: whatever this clip and model put there) touches the wall's edge (the screen side or the window
// side): never past it, never floating off it. Blended with the climb loop's weight.
const climb = { w: 0, edge: 0, dir: 1 };
export function pinClimb(dt) {
  if (G.body.state === 'climb' && G.body.wall && !G.body.wall.face) { climb.edge = G.body.wall.edge ?? G.body.wall.x; climb.dir = climb.edge < G.body.x ? -1 : 1; }
  const target = G.body.state === 'climb' && !G.body.wall?.face && G.body.climbDir !== 0 ? Math.min(1, G.anim.loop?.w ?? 1) : 0;
  // (a critically damped spring: the correction starts and stops moving gently)
  climb.v = (climb.v || 0) + (169 * (target - climb.w) - 26 * (climb.v || 0)) * Math.min(dt, 0.05);
  climb.w = Math.max(0, Math.min(1, climb.w + climb.v * Math.min(dt, 0.05)));
  if (climb.w < 0.01 && target === 0) { climb.w = 0; climb.v = 0; return 0; }
  G.av.root.updateMatrixWorld(true);
  let ext = null;
  for (const b of BOUND_BONES) {
    const n = G.av.vrm.humanoid.getNormalizedBoneNode(b); if (!n) continue;
    n.getWorldPosition(_gv); const x = _gv.x * G.PPM;
    if (ext === null || (climb.dir < 0 ? x < ext : x > ext)) ext = x;
  }
  if (ext === null) return 0;
  // a hand-width of margin: the bones are joint centres, the skin reaches a little further
  return (climb.edge - climb.dir * G.H * 0.03 - ext) * climb.w;
}

// A calm hang: a slow, small pendulum sway about her hands (pinHands keeps them on the edge).
export function hangSwing(now, dt) {
  if (G.body.state !== 'hang' || G.body.hangSide) { hang.t0 = 0; return 0; }     // braced (feet on the wall): no swing
  if (!hang.t0) hang.t0 = now;
  const live = Math.max(0.3, Math.min(1, G.LIFE?.liveliness ?? 1));
  const t = (now - hang.t0) / 1000, ramp = Math.min(1, t / 2);
  return 0.035 * live * ramp * Math.sin(t * 2 * Math.PI / 3.4) * G.ledge.wH;
}

// Flying: lean into the flight: forward with speed, more when diving, less (or back) when climbing.
// leanRoll eases toward it, so turns stay smooth.
export function flightLean() {
  if (G.body.state !== 'fly' || !G.body.fly?.moving || G.body.fly.upright) return 0;
  const sp = G.S.behavior.fly_speed || 160;
  const th = clampN((Math.abs(G.body.vx) * 0.22 + G.body.vy * 0.3) / sp, -0.3, 0.45);
  return -G.body.facing * th;
}
