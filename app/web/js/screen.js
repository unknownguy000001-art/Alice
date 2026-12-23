// What her body can do about a window on your screen, for react.js: point at it, lean in to see, know where it is and whether she is free.
import { G } from './state.js';
import { send } from './bridge.js';
import { mood } from './face.js';
import { poseFingers } from './ik.js';
import * as THREE from 'three';

const _sh = new THREE.Vector3(), _goal = new THREE.Vector3();
const MOVES = new Set(['rest', 'stand', 'stroll', 'gesture', 'emote', 'greet', 'sit', 'sitfloor', 'dangle', 'lean', 'lie', 'peek', 'visit', 'stay_seated', 'music', 'dance', 'go_to', 'perch', 'watch', 'close', 'nudge', 'high', 'aside']);
let side = null, leaning = false;

export const windowOf = (at) => (G.world.windows || []).find((w) => w.id === at) || null;
// the middle of a window on the screen, a little above it (where one looks)
function middle(at) {
  const w = windowOf(at) || (at === 'active' && windowOf(G.brain.surface('active')?.win ?? G.brain.surface('active')?.id));
  return w ? [w.x + w.w / 2, w.y + w.h * 0.42] : null;
}

export function screenBody() {
  // Over to a window she can't sit on (tiled, up to the bar): in front of it, there she sits down on the bottom edge and watches it, or stays standing
  G.brain.do_watch = function* (_f, o) {
    const b = this.api.body, w = windowOf(o.at);
    if (b.platform !== 'floor') yield* this.do_go_to(true, { surface: 'floor' });
    if (b.state !== 'ground') return;
    if (o.away) {                                // sulking: off she goes, away from it, and sits down there
      const from = w ? w.x + w.w / 2 : b.x, room = (d) => b.room(d);
      let d = b.x < from ? -1 : 1; if (room(d) < b.H * 1.2) d = -d;
      yield* this.walkTo(b.x + d * Math.min(room(d), b.H * 2.4));
      this.api.act.do('look', { at: d < 0 ? 'left' : 'right', seconds: 12 }, 'sense');
      yield* this.do_sitfloor(); return;
    }
    if (w) {
      const near = Math.max(w.x + b.H * 0.35, Math.min(w.x + w.w - b.H * 0.35, b.x)), mid = w.x + w.w / 2;
      const x = o.sit ? mid + Math.sign(near - mid) * Math.min(Math.abs(near - mid), w.w * 0.18) : near;       // (to watch: near its middle; to point: just into it)
      if (Math.abs(x - b.x) > b.H * 0.25) yield* this.walkTo(Math.max(b.halfWidth, Math.min(b.world.w - b.halfWidth, x)));
    }
    if (o.at) this.api.act.do('look', { at: windowOf(o.at) ? o.at : 'you', seconds: 4 }, 'sense');
    if (!o.sit) { yield (o.seconds ?? 4) * 1000; return; }
    yield* this.sitDown(true);
    yield (o.seconds ?? 22) * 1000;
    if (this.taskBy !== 'wait') yield* this.getUp();
  };
  return {
    mood, blush: (level, ms) => G.av.blush?.set(level, ms),
    fullscreen: () => !!G.world.fullscreen?.length,
    place: (at) => at === 'active' ? !!G.brain.surface('active') : !!windowOf(at),
    // how far to the right of her a window is that she can sit on; null: she can't get there
    where: (at) => { const p = at && G.brain.surface(at); return p && p.active && G.body.fits(p, 'sit') ? (p.x1 + p.x2) / 2 - G.body.x : null; },
    watch: (at, o) => G.brain.request('watch', { at, ...o }, 'sense'),
    // may she do something else now? Not in the air, not while she does what you asked for, or holds your hand
    free: () => G.body.state === 'ground' && !G.hands.active && !G.brain.asleep && !G.press && !(G.brain.task && (!MOVES.has(G.brain.taskName) || G.brain.taskBy === 'you' && !['rest', 'stand'].includes(G.brain.taskName))),
    say: (line) => {
      // { en, ja, how }: also a plain text for a talk.js that knows only those
      const t = Object.assign(new String(G.S.interact?.message_language === 'ja' ? line.ja : line.en), line);
      G.talk.say(t, performance.now(), { firm: true }); G.sched.wake();
    },
    shown: (card) => send('shown', { kind: card.kind, n: card.n }),
    // her arm toward it, with a pointing finger (fingers(), after her arms are posed). False: she can't now
    point(arm) {
      const ok = arm && G.body.state === 'ground' && !G.hands.active && !G.brain.asleep && ['stand', 'sit', 'sit_floor'].includes(G.brain.pose) && !G.brain.peekDir;
      const at = ok && middle(arm.at);
      if (at && G.body.walkTarget !== null) arm.until = Math.max(arm.until, performance.now() + 2200);       // (still on her way: she points until she is there and a moment more)
      if (!at || !G.headAt) { if (side) { G.upper.drop(side); side = null; } return false; }
      const dx = at[0] - G.body.x, dy = at[1] - (G.headAt[1] + G.H * 0.12), d = Math.hypot(dx, dy) || 1;
      side ||= dx * Math.cos(G.anim.yaw) >= 0 ? 'left' : 'right';
      const L = G.upper.shoulder(G.av, side, _sh), own = side === 'left' ? 1 : -1;
      // toward the window as you see it, a little toward you, and never across her own face
      let x = dx / d, y = -dy / d; if (x * own < 0.35) x = 0.35 * own;
      _goal.set(x, Math.max(-0.35, y), 0.35).normalize().multiplyScalar(L * 0.95).add(_sh);
      G.upper.reach(side, _goal, { curl: 0.05, follow: 9 });
      return true;
    },
    leanTo(l) {
      if (G.hands.active) return;
      const at = l && middle(l.at), dx = at ? at[0] - G.body.x : 0;
      if (l) { G.upper.lean({ x: 0.3, z: -0.1 * Math.sign(dx) * Math.min(1, Math.abs(dx) / G.H) }); leaning = true; } else if (leaning) { G.upper.lean({}); leaning = false; }
    },
  };
}

// after her arms are posed: the pointing hand is a fist with the first finger out
const REST = new THREE.Quaternion();
export function fingers() {
  if (!side) return;
  const w = G.upper.weight(side), h = G.av.vrm.humanoid; if (w < 0.05) return;
  const kept = ['Proximal', 'Intermediate', 'Distal'].map((s) => h.getNormalizedBoneNode(side + 'Index' + s)).filter(Boolean);
  poseFingers(h, side, 1.15, w, G.av.vrm.meta?.metaVersion === '0');
  for (const b of kept) b.quaternion.slerp(REST, w);
}
