// Her face: moods that events set for a while, and the light face that goes with what she is doing.
import { G } from './state.js';

export const moods = [];                            // [{at, name, value}] expression changes scheduled ahead
export let tired = { level: 0, until: 0 };          // the mood 'tired': also her head droops (motion.js)
const droop = (level, ms) => { tired = { level, until: ms ? performance.now() + ms : Infinity }; };
// What an event does to her face. The newest word on a face counts: what was planned for it before is off.
export function mood(name, value, holdMs = 0, after = 0) {
  if (name === 'tired') { droop(value, holdMs); name = 'sleepy'; }
  for (let i = moods.length - 1; i >= 0; i--) if (moods[i].name === name) moods.splice(i, 1);
  G.anim.setExpression(name, value);
  if (holdMs) moods.push({ at: performance.now() + holdMs, name, value: after });
}
// A mood somebody sets (act.js: you, her mind, a reaction): over the idle's own face and whatever an event left there.
export function setMood(name, value, ms) {
  if (name !== 'tired') droop(0, 1);
  for (const n in G.anim.moods) mood(n, 0);
  if (!G.hands.active) G.av.blush?.set(0);             // (also a blush from a pat; the face brings its own)
  if (name === 'tired') { droop(value, ms); name = 'sleepy'; }
  G.anim.setMood(name === 'neutral' ? null : name, value, ms / 1000);
  G.lastActivity = performance.now(); G.sched.wake();
}

// Face layer: expression levels that go with what she is doing (moods from events add on top).
export function faceFor(walking) {
  if (G.av.vrm.face) G.av.vrm.face.px = G.PPM;
  if (G.brain.asleep) return {};
  let f;
  switch (G.body.state) {
    case 'held': f = { surprised: 0.3 }; break;
    case 'fly': f = { happy: 0.45 }; break;
    case 'climb': f = { pout: 0.15 }; break;
    case 'pull': f = { angry: 0.22 }; break;
    case 'hang': f = { worried: 0.2 }; break;
    case 'air': f = { happy: 0.2 }; break;
    default:
      if (walking) f = { happy: 0.15 };
      else if (G.brain.pose === 'peek') f = { happy: 0.35 };
      else if (G.brain.pose === 'lie') f = { relaxed: 0.35 };
      else if (G.brain.pose !== 'stand') f = { relaxed: 0.25 };
      else if (G.brain.energy < 0.3) f = { sleepy: 0.3 };
      else if (G.brain.boredom > 0.7) f = { bored: 0.4 };
      else f = { happy: 0.25 };
  }
  const live = Math.min(1, G.LIFE.liveliness);
  for (const k in f) f[k] *= live;
  return G.feelings.face(f, performance.now(), live);
}
