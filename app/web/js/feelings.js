// What she shows of how she feels (Phase 4): her mood (app/alice/mind/pad.py), a light face under all others and what she likes to do;
// and her reaction to your cursor resting on her. It only calls things that are there already:
// act.js for looks, faces and lines, clips of animations.json, her blush. The hand holding (handhold.js) goes on after it.
//
// The cursor on her: at 0.1 s she notices (eyes on it, a small start), at 0.4 s she shows it: on her face or chest shy, with a blush;
// elsewhere pleased; the fourth time within a minute she has had enough. Standing with nothing important to do she plays a clip and
// breaks off what she does; sitting, leaning, lying: her face, her eyes, sometimes a line.
import { on } from './bridge.js';

const MAY_STOP = new Set(['rest', 'stand', 'stroll', 'gesture', 'emote', 'look', 'react']);

// c: { act, anim(), body, brain(), hands, talk, settings(), blush(level, ms), mood(name, level, ms, after), cursor(), head(), hips(), H(), hovering(), busy() held, hidden, asleep, ..., log }
// a mood that lasts (pad.py KINDS) -> her face and how much of it
const STANDS = { annoyed: ['pout', 0.7], hurt: ['sad', 0.7], down: ['sad', 0.4], thrilled: ['happy', 0.75], glad: ['happy', 0.5], flustered: ['shy', 0.45], restless: ['bored', 0.35], drowsy: ['sleepy', 0.5] };

export function startFeelings(c) {
  const hover = { since: 0, stage: 0, times: [], full: -1e9, said: -1e9 };

  let mood = { mood: 'usual', face: null, level: 0, likes: {} }, level = 0, was = null, last = 0;
  on('feel', (m) => { mood = m; });

  function zone(p) {
    const h = c.head(), m = c.hips(), H = c.H();
    if (h && Math.hypot(p.x - h[0], p.y - h[1]) < H * 0.13) return 'face';
    if (h && m && Math.abs(p.x - (h[0] + m[0]) / 2) < H * 0.13 && p.y > h[1] && p.y < m[1] + H * 0.08) return 'body';
    return 'near';
  }
  function notice(now) {
    const p = c.cursor(), { hands } = c;
    hover.times = [...hover.times.filter((t) => now - t < 60000), now];
    c.act.do('look', { at: p ? 'cursor' : 'you', seconds: 1 }, 'hover');
    c.mood('surprised', 0.55, 450, 0);
    // (she reacts first; stay, and she takes your hand. Right at her hand she takes it at once)
    const near = p && ['left', 'right'].some((s) => { const k = hands.knucklePx(s); return k && Math.hypot(p.x - k[0], p.y - k[1]) < 26; });
    if (!near && !hands.active) hands.coolUntil = Math.max(hands.coolUntil, now + 1900);
  }
  function show(now) {
    const br = c.brain(), a = c.anim(), { act, body } = c, S = c.settings().interact, p = c.cursor(), at = p ? zone(p) : 'near';
    const enough = hover.times.length >= 4, how = enough ? 'enough' : at !== 'near' && S.shy_hover ? 'shy' : 'pleased';
    const stands = body.state === 'ground' && br.pose === 'stand' && (!br.task || MAY_STOP.has(br.taskName)) && (!a.shot || ['gesture', 'emote'].includes(a.shotName)) && !c.hands.active;
    act.do('look', { at: 'you', seconds: 3 }, 'hover');
    if (how === 'enough') { c.mood('happy', 0); c.mood('pout', 0.9, 2600, 0); hover.times = []; }
    else if (how === 'shy') { c.blush(0.8, 3500); c.mood('shy', 0.9, 3200, 0); }
    else c.mood('happy', 0.85, 2600, 0.3);
    const clip = { enough: 'poke_annoyed', shy: 'shy', pleased: 'hover' }[how];
    let plays = null;
    if (stands && a.has(clip)) {
      if (br.task) br.abort('hover');
      a.once(clip, { dead: 0.25, fade: 0.25, fadeOut: 0.6 }); plays = clip;
      br.next = Math.max(br.next, now + 3000);
    } else if (br.pose === 'sit' && body.state === 'ground' && !a.shot && how !== 'enough' && a.has('sit_gesture')) { a.once('sit_gesture', { fade: 0.3, fadeOut: 0.6 }); plays = 'sit_gesture'; }
    const line = S.random_messages !== false && !c.talk.visible && now - hover.said > 20000 && (enough || Math.random() < 0.75);
    if (line) { hover.said = now; act.do('say', { line: enough ? 'hover_enough' : 'hover' }, 'hover'); }
    hover.full = now;
    c.log('hover', { how, at, clip: plays, line });
  }
  return {
    get mood() { return mood.mood; },
    // how much more or less she likes a move now (brain.js, through life.js)
    likes: (what) => mood.likes?.[what] ?? 1,
    // her standing mood in her face: it comes and goes within some seconds, and is there to be seen, under moods that are set and events;
    // what she is doing shows only where it is stronger. f: the levels that go with what she is doing (face.js, faceFor)
    face(f, now, live) {
      const dt = Math.min(1, (now - last) / 1000), [name, much] = STANDS[mood.mood] || [mood.face, mood.level]; last = now;
      if (name !== was && level < 0.03) was = name;
      c.anim().mood = name;                                          // (which way of standing fits: motion.js, odds)
      const want = name && name === was ? much * live : 0;
      level += (want - level) * (1 - Math.exp(-dt / 0.8));
      const v = Math.round(level * 25) / 25;
      return was && v >= 0.04 && Object.values(f).every((x) => x <= v) ? { [was]: v } : f;
    },
    // each frame
    tick(now) {
      if (!c.hovering()) { hover.since = hover.stage = 0; return; }
      if (c.busy()) { hover.since = now; return; }
      hover.since ||= now;
      if (hover.stage === 0 && now - hover.since > 100) { hover.stage = 1; notice(now); }
      else if (hover.stage === 1 && now - hover.since > 420) { hover.stage = 2; if (now - hover.full > 6000) show(now); }
    },
  };
}
