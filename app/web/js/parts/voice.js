// How she sounds: her Japanese voice (made and played by the host, app/alice/parts/voice.py), the start of its subtitle, and her lips.
// (js/parts.js says how a part works.) talk.js asks G.voice.say(line) and is told when the sound starts.
import { send, on } from '../bridge.js';

const SHAPES = ['aa', 'ih', 'ou', 'ee', 'oh'];
const OPENS = 0.045, CLOSES = 0.075;              // seconds in which her mouth gets most of the way to a shape, and shut
const EARLY = 0.03;                               // a mouth moves a little before the sound

export function start(G) {
  let id = 0, waits = 0, piece = null, mouth = null, owned = false;     // piece: { t0, end, lips, i, last }
  const say = ({ ja, how }) => {
    if (!ja || !G.S.voice?.on) return 0;
    waits = ++id;
    send('voice', { what: 'say', id, ja, how });
    return id;
  };
  const stop = () => { if (piece || waits) send('voice', { what: 'stop' }); piece = null; waits = 0; };
  G.voice = { say, stop, get speaking() { return !!piece; } };
  G.talk.voice = G.voice;

  on('voice', (m) => {
    if (m.what === 'silent') { if (m.id === waits) waits = 0; G.talk.silent(m.id); }
    if (m.what !== 'start') return;
    if (m.id === waits) waits = 0;
    const t0 = performance.now() + (m.after - EARLY) * 1000;
    piece = { t0, end: t0 + (m.seconds + 0.12) * 1000, lips: m.lips || [], i: -1, last: m.last };
    G.talk.sounds(m.id, m.seconds, m.last);
    G.sched.wake();
  });

  // her mouth, every frame: toward the shape of this moment, quickly open, a little softer shut
  function lips(dt, now) {
    if (piece && now > piece.end) piece = null;
    if (!piece && !mouth) return null;
    mouth ??= { aa: 0, ih: 0, ou: 0, ee: 0, oh: 0 };
    let want = null;
    if (piece) {
      const t = (now - piece.t0) / 1000, L = piece.lips;
      while (piece.i + 1 < L.length && L[piece.i + 1][0] <= t) piece.i++;
      want = L[piece.i];
    }
    let most = 0;
    for (const s of SHAPES) {
      const to = want && want[1] === s ? want[2] : 0;
      mouth[s] += (to - mouth[s]) * (1 - Math.exp(-dt / (to > mouth[s] ? OPENS : CLOSES)));
      most = Math.max(most, mouth[s]);
    }
    if (!piece && most < 0.01) mouth = null;
    return mouth;
  }
  return {
    // motion.js puts G.anim.lips on her face; one that doesn't know it yet (it has no `lips` of its own): it happens here
    after(dt, now) {
      const a = G.anim; if (!('lips' in a)) a.lipsHere = true;
      const l = a.lips = lips(dt, now), em = G.av?.vrm?.expressionManager;
      if (a.lipsHere && em && (l || owned)) for (const s of SHAPES) em.setValue(s, (l?.[s] ?? 0) * 0.8);
      owned = !!l;
    },
    busy: () => !!piece || !!mouth,
  };
}
