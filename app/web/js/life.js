// Her own life (round 4.1b): plays the plans her mind makes (app/alice/mind/life.py): a mood and 4-6 moves, each when the one before
// has ended, with a breath between them. The next plan is asked for while the last move still plays. No plan (slow, offline, used up,
// switched off): brain.js chooses as it always did, so she never stands and waits for one.
//
// What you do comes first: an order, the chat, being dragged or your hand end a move as before; afterwards the plan goes on.
// brain.js asks here: take() when she is free, pause() how long until then, did() what she started, again() did she just do that.
import { send, on } from './bridge.js';

const QUIET = new Set(['sit', 'sitfloor', 'dangle', 'lie', 'lean', 'stand', 'rest', 'visit', 'stay_seated', 'perch']);
const SMALL = new Set(['look', 'rest', 'stand', 'wake', 'land', 'wall', 'ledge', 'pulling', 'perch', 'stay_seated', 'music']);
const BIG = ['jump', 'climb', 'fly', 'visit', 'hang'];
const KEPT = 8;

// c: { act, talk, brain(), settings(), chat: { cannot, bodyNow, allowed }, focus(): a focus session or the strength Focus, log(kind, data) }
export function startLife(c) {
  const { act, chat } = c, last = [];
  let plan = null, i = 0, next = null, retryAt = 0, waiting = -1e9, away = false, lookedAt = -1e9, activity = 0.5;
  const enabled = () => (c.settings().mind?.own_life ?? 0) > 0;

  function ask(event = false) {
    const now = performance.now(), br = c.brain();
    if (!enabled() || away || br.asleep || br.focus || (!event && (now < retryAt || next || now - waiting < 45000))) return;
    waiting = now;
    send('mind', { what: 'life', last, doing: event || null, body: chat.bodyNow() });
  }
  function face() {
    const m = plan.mood;
    if (m && m !== 'neutral') act.set_mood(m, m === 'surprised' ? { level: 0.6, seconds: 3 } : { level: 0.4, seconds: 60 }, 'life');
  }
  // her quiet move ends early (she gets up as she always does), unless you asked for it
  let hurrying = 0;
  function hurry(tries = 40) {
    const br = c.brain(), now = performance.now();
    clearTimeout(hurrying);
    if (br.task && QUIET.has(br.taskName) && !br.wait?.at && tries > 0) hurrying = setTimeout(() => { if ((plan && i < plan.steps.length) || next) hurry(tries - 1); }, 1000);      // (still on her way there)
    if (br.task && !br.asleep && QUIET.has(br.taskName) && !['you', 'mind'].includes(br.taskBy) && br.wait?.at > now + 1500) br.wait.at = now + 600;
    if (!br.task) br.next = Math.min(br.next, now + 400);
  }
  // something happened: what she does for herself ends softly now, not when its clip is over. Not a climb, a jump or a flight: there she only looks
  const ENDS = new Set(['gesture', 'emote', 'stroll', 'greet', 'react', 'dance', 'rest', 'stand', 'lean', 'peek']);
  function letGo() {
    const br = c.brain(), body = br.api.body, now = performance.now();
    if (br.asleep || ['you', 'mind'].includes(br.taskBy) && br.task || br.api.hands?.active) return;
    if (br.task && ENDS.has(br.taskName) && body.state === 'ground') { br.api.anim.endShot(0.35); br.abort('something happened'); }
    else if (br.task && QUIET.has(br.taskName) && br.wait?.at) br.wait.at = now;             // (seated: she gets up)
    if (!br.task) br.next = now + 60;
  }
  // in a long quiet moment she looks round now and then: at you, at your window, to a side
  let glancing = 0;
  function glances(s) {
    clearTimeout(glancing);
    if (!QUIET.has(s.do) || !(s.options.seconds > 14)) return;
    const again = () => { glancing = setTimeout(() => {
      const br = c.brain();
      if (br.taskName !== s.do || br.asleep || away) return;
      const at = ['you', 'you', 'left', 'right', 'up', 'active'][Math.floor(Math.random() * 6)];
      act.do('look', { at: at === 'active' && !br.surface('active') ? 'you' : at, seconds: 2 + Math.random() * 2 }, 'life'); again();
    }, 6000 + Math.random() * 7000); };
    again();
  }
  const calm = () => { c.talk.gap = enabled() ? [60, 150] : [5, 10]; };      // with a life of her own the ready-made lines come rarely (talk.js)
  calm(); on('settings', () => setTimeout(calm, 500));
  const life = {
    get on() { return enabled(); },
    likes: (what) => c.likes?.(what) ?? 1,          // (her mood: feelings.js)
    last,
    did(what) { if (!SMALL.has(what)) { last.push(what); if (last.length > KEPT) last.shift(); } },
    again(what) { const k = last.lastIndexOf(what); return k < 0 ? 1 : [0.1, 0.25, 0.5][last.length - 1 - k] ?? 1; },
    // ms until the next move; null: brain.js's own pause
    pause() { return enabled() && ((plan && i < plan.steps.length) || next) ? (BIG.includes(last.at(-1)) ? 60000 + Math.random() * 30000 : (14000 + Math.random() * 16000) * (1.5 - activity)) : null; },
    // the next move of the plan, or null: she chooses herself
    take() {
      if (!enabled() || c.brain().focus) return null;
      if (away) return null;                       // nobody there: wants.js, and she asks for nothing
      if (!plan || i >= plan.steps.length) { plan = next; next = null; i = 0; if (plan) c.log('life', { plan: plan.steps.map((s) => s.do), mood: plan.mood }); }
      while (plan && i < plan.steps.length) {
        const s = plan.steps[i], n = i++;
        let no = !chat.allowed(s.do) ? 'switched off' : chat.cannot(s.do, s.options);
        if (no && BIG.includes(s.do)) {               // she wanted to go somewhere: another way that works from here
          const other = BIG.find((a) => a !== s.do && last[last.length - 1] !== a && !plan.steps.slice(i).some((x) => x.do === a) && chat.allowed(a) && !chat.cannot(a));
          if (other) { c.log('life', { instead: s.do, now: other }); s.do = other; s.options = {}; no = null; }
        }
        // no steps to nowhere; a gesture or something cute only with a line or a feeling to go with it; one big move in a plan
        if (!no && s.do === 'stroll') no = 'a walk to nowhere';
        if (!no && ['gesture', 'emote'].includes(s.do) && !plan.say && ['neutral', 'relaxed', undefined, null].includes(plan.mood)) no = 'no reason for it';
        if (!no && BIG.includes(s.do) && s.do !== 'visit') { if (plan.big) no = 'one big move is enough'; else plan.big = true; }
        if (n >= plan.steps.length - 1) ask();
        if (no) { c.log('life', { skipped: s.do, why: no }); continue; }
        face();
        if (plan.say && n >= plan.say_at) {
          if (c.settings().interact.random_messages !== false && !c.focus()) act.do('say', { text: plan.say.en || plan.say.ja, ja: plan.say.ja, how: plan.say.how }, 'life');
          plan.say = null;
        }
        c.log('life', { step: s.do, n: n + 1, of: plan.steps.length });
        glances(s);
        if (s.do !== 'look') return { what: s.do, options: s.options, why: plan.mood || '' };
        act.do('look', { at: s.options.at === 'active' && !c.brain().surface('active') ? 'you' : s.options.at, seconds: 4 }, 'life');
        return { what: 'stand', options: { seconds: 4 }, why: 'she looks at something' };
      }
      plan = null; ask();
      return null;
    },
  };
  on('life', (m) => {
    if (m.soft && ((plan && i < plan.steps.length) || next)) return;      // (you two have talked: what she had planned goes on)
    if (m.ask || m.answer) {                                  // something happened: her body answers it at once, her mind plans what comes after
      if (away || c.brain().asleep || c.brain().focus) return;
      const a = m.answer === 'greet' ? null : m.answer, more = { visit: { seconds: 40 }, gesture: { clip: 'Yawn (Mixamo)' } }[a] || {};       // (you are back: wants.js greets; late or early: a yawn)
      if (a && last[last.length - 1] !== a && c.brain().requested?.what !== a && !(a === 'dance' && c.brain().music) && chat.allowed(a) && !chat.cannot(a)) {
        plan = { mood: a === 'gesture' ? 'relaxed' : 'happy', say: null, steps: [{ do: a, options: more }] }; i = 0; next = null; c.log('life', { answer: a }); letGo(); if (m.ask) ask(a);
      } else { if (a === 'dance' && c.brain().music) letGo(); if (m.ask) ask('look'); }        // (the music itself makes her dance)
      return;
    }
    waiting = -1e9;
    if (!m.plan) { retryAt = performance.now() + (m.again || 60) * 1000; return; }
    activity = m.activity ?? 0.5; next = m.plan; retryAt = 0;
    if (!plan) hurry();                           // (she was passing the time by herself: a long sit ends now)
  });
  on('sense', (m) => {
    if (!enabled()) return;
    const e = m.event, br = c.brain(), body = br.api.body, now = performance.now();
    if (e.what === 'away') {
      away = !!e.value;
      if (away) { plan = next = null; return; }
      hurry();                                    // (how she greets you: wants.js)
    } else if (e.what === 'app' && e.value && !m.quiet && now - lookedAt > 15000 && !br.asleep && br.surface('active')) {     // another app: a glance at its window
      lookedAt = now; act.do('look', { at: 'active', seconds: 2.5 }, 'life');
    }
  });
  return life;
}
