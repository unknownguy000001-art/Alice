// Her face: moods that events set for a while, and the light face that goes with what she is doing.
import { G } from './state.js';

export const moods = [];                            // [{at, name, value}] expression changes scheduled ahead
export let tired = { level: 0, until: 0 };          // the mood 'tired': no expression of its own (motion.js: eyes, head)
export function mood(name, value, holdMs = 0, after = 0) {
  if (name === 'tired') { tired = { level: value, until: holdMs ? performance.now() + holdMs : Infinity }; return; }
  G.anim.setExpression(name, value);
  if (holdMs) moods.push({ at: performance.now() + holdMs, name, value: after });
}

// Face layer: expression levels that go with what she is doing (moods from events add on top).
export function faceFor(walking) {
  if (G.brain.asleep) return {};
  let f;
  switch (G.body.state) {
    case 'held': f = { surprised: 0.2, happy: 0.2 }; break;
    case 'fly': f = { happy: 0.45 }; break;
    case 'climb': f = { angry: 0.15 }; break;
    case 'pull': f = { angry: 0.22 }; break;
    case 'hang': f = { surprised: 0.15, angry: 0.1 }; break;
    case 'air': f = { happy: 0.2 }; break;
    default:
      if (walking) f = { happy: 0.15 };
      else if (G.brain.pose === 'peek') f = { happy: 0.35 };
      else if (G.brain.pose === 'lie') f = { happy: 0.2, relaxed: 0.2 };
      else if (G.brain.pose !== 'stand') f = { relaxed: 0.25 };
      else if (G.brain.energy < 0.3) f = { relaxed: 0.3 };
      else if (G.brain.boredom > 0.7) f = { sad: 0.12 };
      else f = { happy: 0.08 };
  }
  const live = Math.min(1, G.LIFE.liveliness);
  for (const k in f) f[k] *= live;
  return G.feelings.face(f, performance.now(), live);
}
