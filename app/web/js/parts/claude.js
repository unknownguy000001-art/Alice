// What Claude Code is doing, and what she does meanwhile (app/alice/parts/claude.py; docs/screen.md): you ask it something: she looks at the terminal
// and settles on it. It works: she waits, more and more bored. It needs you: she waves and calls. Done: she jumps and tells you how long it took.
// Also the frame of her reactions to your screen (react.js, screen.js): they need one, and this part has it.
import { on } from '../bridge.js';
import { screenBody, fingers, windowOf } from '../screen.js';

const HOLD_MS = 8 * 60000, BACK_MS = 6 * 60000, STAY_MS = 100000;       // she waits like this for so long; then lives on, and comes back to look every so often, for so long
// her waiting: what she does and for how many seconds. Seated she swings her legs by herself (legs.js)
const ROUND = [['sit', 15], ['gesture', 0, 'Small shrug (Mixamo)'], ['sit', 24], ['gesture', 0, 'Yawn (Mixamo)'], ['lie', 40], ['gesture', 0, 'Hand on her cheek (CC0)'], ['sit', 45], ['gesture', 0, 'Yawn (Mixamo)'], ['lie', 45], ['gesture', 0, 'Stretches her arms (Mixamo)'],
  ['sit', 40], ['gesture', 0, 'Thinking (Mixamo)']];

export function start(G) {
  const R = G.react; Object.assign(R.c, screenBody());
  let job = null, step = 0, next = 0, bit = 0, sigh = 0, live = false;
  const quiet = (m) => m.call || R.c.fullscreen();
  const show = (card, now, keep) => card && R.play({ apart: true, ...card }, now, keep);

  on('claude', (m) => {
    const now = performance.now(); G.sched.wake();
    if (m.state === 'working') {
      job = { at: m.at, since: now, there: false }; step = 0; next = now + (m.fresh ? 2600 : 500); bit = now + 9000;
      if (m.fresh && !quiet(m)) show({ kind: 'claude_start', face: 'teasing', move: 'stay', at: m.at, ...(m.card || {}) }, now, 4000);
    } else if (m.state === 'bored') {
      if (job && m.card && !quiet(m) && !G.focusing && !G.brain.asleep) show({ ...m.card, at: null }, now, 20000);
    } else if (m.state === 'needs') {
      if (job) job.held = true;
      show({ ...m.card, at: null, urgent: true, move: m.again ? 'clip:gesture:Calls out (Quaternius)' : 'clip:greet:' }, now, 60000);
    } else if (m.state === 'done') {
      job = null;
      show({ ...m.card, at: null, urgent: true, move: 'clip:emote:Clap and jump (CC0)' }, now, 60000);
    } else if (m.state === 'free') { R.scrLast = -1e9; R.kinds.clear(); }        // (tests)
    else job = null;
  });

  // she waits: one thing after the other, each when the one before has ended
  function wait(now) {
    const t = now - job.since, br = G.brain;
    if (t > HOLD_MS && (t - HOLD_MS) % BACK_MS > STAY_MS) { job.there = false; return; }        // (her own life goes on)
    if (job.held || G.focusing || br.asleep || G.panel.open || G.paused || G.hidden || R.steps.length || !R.c.free()) return;
    if (now < next) { br.next = Math.max(br.next, next + 200); return; }
    br.next = Math.max(br.next, now + 3000);                                   // (no idea of her own in between)
    if (br.task || br.requested) {
      if (br.taskBy !== 'wait' && !(['rest', 'stand', 'stroll', 'gesture', 'emote', 'lean', 'peek', 'sit', 'sitfloor', 'dangle'].includes(br.taskName) && !['you', 'sense', 'mind'].includes(br.taskBy))) return;
      if (br.taskBy === 'wait' || br.requested) { bits(now); return; }
    }
    const p = job.at && windowOf(job.at) && br.surface(job.at);
    if (p && G.body.fits(p, 'sit') && G.body.platform !== p.id && !job.tried) { job.tried = true; G.act.do('go_to', { surface: job.at }, 'wait'); return; }
    if (G.body.platform !== 'floor') job.tried = false;                        // (moved away by you, say: she goes back once)
    const [what, seconds, clip] = ROUND[step++ % ROUND.length];
    next = now + 700;
    if (what === 'gesture') G.act.do('gesture', { clip }, 'wait');
    else if (what === 'lie' && !(G.body.platform !== 'floor' && G.body.fits(G.body.plat(G.body.platform), 'lie') && G.anim.has('lie'))) G.act.do(G.body.platform === 'floor' ? 'sitfloor' : 'sit', { seconds }, 'wait');
    else if (what === 'sit' && G.body.platform === 'floor') br.request('watch', { at: job.at, sit: true, seconds }, 'wait');
    else G.act.do(what, { seconds }, 'wait');
  }
  // small things in a long wait: a look at the terminal, a look at you, a sigh
  function bits(now) {
    if (now < bit) return;
    bit = now + 5000 + Math.random() * 4000;
    const r = Math.random();
    if (r < 0.4 && windowOf(job.at)) G.act.do('look', { at: job.at, seconds: 3 }, 'wait');
    else if (r < 0.7) { G.act.do('look', { at: 'you', seconds: 3 }, 'wait'); R.face('pout', 5); }
    else { sigh = now + 1700; R.face('bored', 7); G.act.do('look', { at: 'down', seconds: 1.8 }, 'wait'); }
  }

  return {
    before(_dt, now) {
      live = R.frame(now);
      if (sigh && !R.lean && !G.hands.active) { if (now < sigh) G.upper.lean({ x: 0.22 }); else { sigh = 0; G.upper.lean({}); } live = true; }
      if (job) wait(now);
    },
    after() { fingers(); },
    busy: () => live,
  };
}
