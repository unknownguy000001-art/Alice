// The day's surprise (app/alice/parts/days.py): she carries it in, holds it out, it unfolds beside her, and she waits for what you say, a bit
// embarrassed. Also what her body does when you ignore her for long (mind/first.py: three wishes, then she sulks), and her habit of the week.
// (js/parts.js says how a part works.) What the model made is only ever text, or a picture put together from ours (art()): never markup.
import { send, on } from '../bridge.js';
import * as THREE from 'three';

const CSS = `
.day-hand { position: fixed; left: 0; top: 0; z-index: 4; pointer-events: none; will-change: transform; filter: drop-shadow(0 2px 3px #0005); }
.day-card { position: fixed; left: 0; top: 0; z-index: 5; width: 316px; box-sizing: border-box; padding: 26px 22px 16px; color: #2b2833; background: #fffaf0; border-radius: 3px 3px 14px 3px;
  box-shadow: 0 1px 2px #0004, 0 12px 28px #0006; font: 500 22px/1.22 Caveat, Yomogi, cursive; transform-origin: 50% 60%; }
.day-card[hidden] { display: none; }
.day-card::before { content: ""; position: absolute; left: 50%; top: -11px; width: 86px; height: 23px; margin-left: -43px; background: #b9a3e3c0; transform: rotate(-2deg); box-shadow: 0 1px 2px #0002; }
.day-card.note, .day-card.mission, .day-card.mission_ask { background: repeating-linear-gradient(#fffaf0 0 27px, #cfd6ea 27px 28px); line-height: 28px; padding-top: 28px; }
.day-card.mission::before, .day-card.mission_ask::before { background: #d8455ab8; }
.day-card.story { background: #f6ecd8; }
.day-card h2 { margin: 0 0 6px; font: 700 27px/1.1 Caveat, Yomogi, cursive; }
.day-card.note h2, .day-card.mission h2, .day-card.mission_ask h2 { line-height: 28px; margin: 0; color: #d8455a; }
.day-card p { margin: 0; white-space: pre-line; overflow-wrap: anywhere; }
.day-card .ja { font: 400 16px/28px Yomogi, sans-serif; color: #7a6d9c; text-align: right; }
.day-card svg { display: block; margin: 0 auto 4px; }
.day-card.drawing { background: #fff; padding: 22px 16px 14px; }
.day-card.drawing p, .day-card.gift p { text-align: center; }
.day-card.gift p { font-size: 22px; }
.day-card.gift .tag { display: inline-block; padding: 1px 12px 2px; background: #b9a3e3; color: #fff; border-radius: 12px; font-size: 19px; }
.day-card.story p { font-size: 21px; opacity: 0; transition: opacity 0.5s; margin-bottom: 6px; }
.day-card.story p.read { opacity: 0.62; }
.day-card.story p.now { opacity: 1; }
.day-card footer { display: flex; flex-wrap: wrap; gap: 8px; justify-content: center; margin-top: 12px; line-height: 1.1; }
.day-card button { font: 700 20px/1.1 Caveat, Yomogi, cursive; color: #2b2833; background: #ffffffb0; border: 1.6px solid #2b2833; border-radius: 15px 12px 16px 11px; padding: 5px 14px 6px; cursor: pointer; }
.day-card button:hover { background: #2b2833; color: #fff; }
.day-card button.yes { border-color: #d8455a; color: #d8455a; }
.day-card button.yes:hover { background: #d8455a; color: #fff; }
.day-card.quiz footer { flex-direction: column; }
.day-card button.right { background: #7dbb7a; border-color: #5d9a5c; color: #fff; }
.day-card button.wrong { opacity: 0.45; text-decoration: line-through; }`;
const INK = '#2b2833', LILAC = '#b9a3e3', RED = '#d8455a';
// what she has in her hands before you see what it is
const HELD = {
  letter: [['box', 50, 50, 90, 60, '#fffaf0'], ['triangle', 50, 37, 90, 34, '#efe4f8', 180], ['heart', 50, 50, 19, 18, RED]],
  box: [['box', 50, 60, 74, 62, LILAC], ['box', 50, 32, 84, 18, '#cbb9ef'], ['box', 50, 56, 11, 72, RED], ['heart', 40, 17, 22, 18, RED, -52], ['heart', 60, 17, 22, 18, RED, 52]],
  book: [['box', 50, 50, 92, 66, '#6f5aa8'], ['box', 27, 48, 40, 58, '#fffaf0'], ['box', 73, 48, 40, 58, '#fffaf0'], ['line', 50, 20, 0, 58, '#cfc4e6'], ['star', 50, 86, 9, 9, '#f3c74f']],
  sheet: [['box', 50, 50, 66, 84, '#ffffff'], ['curve', 50, 40, 34, 10, LILAC], ['curve', 50, 58, 30, -8, RED], ['line', 32, 72, 34, 0, '#cfd6ea']],
};
const HOLDS = { gift: 'box', story: 'book', drawing: 'sheet' };
const TITLE = { mission: 'Mission of the day', mission_ask: 'Mission check', habit: 'Announcement', question: 'I want to know', quiz: 'Quiz!' };
const STAYS_MS = 5 * 60000, WAITS_MS = 75000;     // the card, if you don't touch it; she beside it
// what her body does about a wish: [face, act.js action, clip]
const WISH = {
  pat: [['shy', 'emote', 'Hands on her cheeks (CC0)'], ['pout', 'gesture', 'Sad, pouting (Mixamo)'], ['crying', 'gesture', 'Calls out (Quaternius)']],
  attention: [['teasing', 'gesture', 'Over her shoulder (Mixamo)'], ['pout', 'gesture', 'Small shrug (Mixamo)'], ['crying', 'gesture', 'Sad, pouting (Mixamo)']],
  break: [['worried', 'gesture', 'Stretches her arms (Mixamo)'], ['pout', 'gesture', 'Hand on her cheek (CC0)'], ['angry', 'gesture', 'Calls out (Quaternius)']],
};

// shapes on a sheet of 100 x 100 (days.json: art, gifts, motifs) as a picture
const NS = 'http://www.w3.org/2000/svg';
const el = (tag, attrs = {}) => { const n = document.createElementNS(NS, tag); for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v); return n; };
const STAR = [...Array(10)].map((_, i) => { const a = -Math.PI / 2 + i * Math.PI / 5, r = i % 2 ? 0.22 : 0.5; return `${(Math.cos(a) * r).toFixed(3)},${(Math.sin(a) * r).toFixed(3)}`; }).join(' ');
export function art(shapes, size, crayon = false) {
  const svg = el('svg', { viewBox: '0 0 100 100', width: size, height: size }), g = el('g');
  if (crayon) {                                    // (a hand that is not quite steady, and wax that doesn't cover everything)
    const f = el('filter', { id: 'day-crayon', x: '-5%', y: '-5%', width: '110%', height: '110%' });
    f.append(el('feTurbulence', { type: 'fractalNoise', baseFrequency: 0.09, numOctaves: 2, seed: 4, result: 'n' }), el('feDisplacementMap', { in: 'SourceGraphic', in2: 'n', scale: 3.2, result: 'd' }),
      el('feTurbulence', { type: 'fractalNoise', baseFrequency: 0.9, numOctaves: 1, seed: 9, result: 'w' }), el('feColorMatrix', { in: 'w', type: 'matrix', values: '0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0 0 0 -5 3.9', result: 'm' }), el('feComposite', { in: 'd', in2: 'm', operator: 'in' }));
    svg.append(f); g.setAttribute('filter', 'url(#day-crayon)');
  }
  for (const [what, ...rest] of shapes || []) {
    const [x, y, w, h] = rest.map(Number), color = /^#[0-9a-f]{6}$/i.test(rest[4]) ? rest[4] : INK, turn = Number(rest[5]) || 0;
    if (![x, y, w, h].every(Number.isFinite)) continue;
    const W = Math.abs(w), H = Math.abs(h), edge = { stroke: INK, 'stroke-opacity': 0.28, 'stroke-width': 1 }, at = { transform: `translate(${x} ${y}) rotate(${turn})` };
    const unit = { transform: `translate(${x} ${y}) rotate(${turn}) scale(${W || 1} ${H || 1})`, fill: color, stroke: INK, 'stroke-opacity': 0.28, 'stroke-width': 1, 'vector-effect': 'non-scaling-stroke' };
    if (what === 'circle') g.append(el('ellipse', { ...at, ...(W > 6 ? edge : {}), rx: W / 2, ry: H / 2, fill: color }));
    else if (what === 'box') g.append(el('rect', { ...at, ...edge, x: -W / 2, y: -H / 2, width: W, height: H, rx: Math.min(4, W / 5, H / 5), fill: color }));
    else if (what === 'triangle') g.append(el('polygon', { ...unit, points: '0,-0.5 0.5,0.5 -0.5,0.5' }));
    else if (what === 'star') g.append(el('polygon', { ...unit, points: STAR }));
    else if (what === 'heart') g.append(el('path', { ...unit, d: 'M0 0.5 C-0.7 0 -0.5 -0.5 -0.22 -0.5 C-0.08 -0.5 0 -0.4 0 -0.28 C0 -0.4 0.08 -0.5 0.22 -0.5 C0.5 -0.5 0.7 0 0 0.5Z' }));
    else if (what === 'line') g.append(el('line', { x1: x, y1: y, x2: x + w, y2: y + h, stroke: color, 'stroke-width': 2.4, 'stroke-linecap': 'round' }));
    else if (what === 'curve') g.append(el('path', { d: `M${x - W / 2} ${y} Q${x} ${y + h * 2} ${x + W / 2} ${y}`, stroke: color, 'stroke-width': 2, 'stroke-linecap': 'round', fill: 'none' }));
  }
  svg.append(g);
  return svg;
}

export function start(G) {
  let job = null, wish = null, sulk = 0, sulkFace = 0, styled = false;
  const _a = new THREE.Vector3(), _b = new THREE.Vector3(), _g = new THREE.Vector3();
  const free = () => (G.react.c.free?.() ?? true) && !G.panel.open && !G.hidden && !G.paused && !document.querySelector('#chat textarea')?.value;
  const say = (line) => { if (line) { G.talk.say(line, performance.now(), { firm: true, own: true }); G.sched.wake(); } };
  const face = (name, seconds = 6, level = 0.9) => G.act.set_mood(name, { level, seconds }, 'days');
  const make = (tag, cls = '', text = '') => { const n = document.createElement(tag); n.className = cls; n.textContent = text; return n; };

  function style() {
    if (styled) return;
    styled = true;
    const s = new CSSStyleSheet(); s.replaceSync(CSS); document.adoptedStyleSheets = [...document.adoptedStyleSheets, s];
    for (const [name, file, o] of [['Caveat', 'Caveat', { weight: '400 700' }], ['Yomogi', 'Yomogi-ja', {}]]) new FontFace(name, `url(fonts/${file}.woff2)`, o).load().then((f) => document.fonts.add(f), (e) => send('error', { where: 'days font', msg: String(e) }));
  }

  // --- the card ---
  function build(c) {
    const card = make('div', `day-card ${c.kind}`), foot = make('footer'), add = (...n) => card.append(...n);
    const button = (text, how, cls = '') => { const b = make('button', cls, text); b.addEventListener('click', () => react(how, b)); foot.append(b); return b; };
    if (TITLE[c.kind]) add(make('h2', '', TITLE[c.kind]));
    if (c.kind === 'story') add(make('h2', '', c.title), ...c.sentences.map((s) => make('p', '', s.en)));
    else if (c.kind === 'drawing') add(art(c.art, 244, true), make('p', '', c.caption));
    else if (c.kind === 'gift') { add(art(c.art, 150)); const p = make('p'); p.append(make('span', 'tag', c.item)); add(p, make('p', '', c.why)); }
    else add(make('p', '', c.kind === 'question' ? c.line.en : c.text));
    if (c.text_ja) add(make('p', 'ja', c.text_ja));
    if (c.kind === 'mission') { button("I'll do it", 'yes', 'yes'); button('No way', 'no'); }
    else if (c.kind === 'mission_ask') { button('Done!', 'done', 'yes'); button('Um... no', 'missed'); }
    else if (c.kind === 'question') { button('Answer her', 'answer', 'yes'); button('Later', 'closed'); }
    else if (c.kind === 'quiz') c.options.forEach((o, i) => button(o, i === c.right ? 'right' : 'wrong'));
    else { button('♥ Keep it', 'kept', 'yes'); button('Close', 'closed'); }
    add(foot);
    // what happens on the card is not on her
    for (const type of ['mousedown', 'mousemove', 'mouseup', 'contextmenu', 'wheel']) card.addEventListener(type, (e) => { if (!G.press) { if (type === 'contextmenu') e.preventDefault(); e.stopPropagation(); } }, { passive: type !== 'contextmenu' });
    return card;
  }
  const tell = () => { G.cardAt = job?.card && !job.card.hidden ? job.at : null; send('days', { what: 'rect', rect: G.cardAt }); };
  // where the card goes: beside her, where there is more room, and never over the chat box (then beside, above or below that one)
  const over = (x, y, w, h, r, m) => Math.max(0, Math.min(x + w, r.x + r.width + m) - Math.max(x, r.x - m)) * Math.max(0, Math.min(y + h, r.y + r.height + m) - Math.max(y, r.y - m));
  const GAP = 12;                                  // (it lies a little crooked)
  function spot(w, h) {
    const H = G.H, W = G.world.w, b = G.body, chat = G.chat?.rect(), her = { x: b.x - H * 0.24, y: b.y - H, width: H * 0.48, height: H };
    const keepX = (x) => Math.round(Math.max(10, Math.min(W - w - 10, x))), keepY = (y) => Math.round(Math.max((G.world.top || 0) + 16, Math.min(G.world.h - h - 14, y)));
    const side = W - b.x > b.x ? 1 : -1, y0 = keepY(b.y - H * 0.55 - h * 0.5), xs = [b.x + H * 0.36, b.x - H * 0.36 - w], ys = [y0];
    if (side < 0) xs.reverse();
    if (chat) { xs.push(chat.x + chat.width + GAP + 2, chat.x - GAP - 2 - w); ys.push(keepY(chat.y - GAP - 2 - h), keepY(chat.y + chat.height + GAP + 2)); }
    let best = null;
    for (const [i, x0] of xs.entries()) for (const y of ys) {
      const x = keepX(x0), cost = (chat ? over(x, y, w, h, chat, GAP) * 1000 : 0) + over(x, y, w, h, her, 0) * 0.2 + Math.abs(x + w / 2 - b.x) + Math.abs(y - y0) + i;
      if (!best || cost < best.cost) best = { x, y, cost };
    }
    return best;
  }
  // out of her hands, unfolding, to its place
  function open() {
    if (!job || job.card) return;
    const c = job.card = build(job.c), H = G.H, b = G.body;
    document.body.append(c);
    const w = c.offsetWidth, h = c.offsetHeight, from = job.hand || [b.x, b.y - H * 0.65], { x, y } = spot(w, h), right = x + w / 2 > b.x ? 1 : -1;
    job.at = { x, y, width: w, height: h }; job.tilt = right * 1.6; job.opened = performance.now();
    c.style.transform = `translate(${x}px, ${y}px) rotate(${job.tilt}deg)`;
    c.animate([{ transform: `translate(${from[0] - w / 2}px, ${from[1] - h / 2}px) scale(0.16) rotate(${-right * 9}deg)`, opacity: 0.6 }, { opacity: 1, offset: 0.35 }, { transform: `translate(${x}px, ${y}px) rotate(${job.tilt}deg)`, opacity: 1 }], { duration: 620, easing: 'cubic-bezier(.2,.9,.25,1.12)' });
    tell();
  }
  // the chat box has opened, grown or been pulled onto it, or she has walked behind it and stands there: it slides out of the way
  function dodge(now) {
    const j = job, chat = G.chat?.rect(), b = G.body, H = G.H;
    if (now < (j.dodged || 0) + 300 || now - j.opened < 650) return;
    const still = b.state === 'ground' && Math.abs(b.x - (j.herX ?? b.x)) < 3; j.dodged = now; j.herX = b.x;
    const { x, y, width: w, height: h } = j.at, her = { x: b.x - H * 0.2, y: b.y - H, width: H * 0.4, height: H };
    const bad = (px, py) => (chat ? over(px, py, w, h, chat, 6) * 10 : 0) + (still ? over(px, py, w, h, her, 0) : 0), was = bad(x, y);
    if (was < H * H * 0.03) return;                // (a hand behind its edge is fine)
    const to = spot(w, h);
    if (bad(to.x, to.y) > was * 0.5) return;
    const at = (p) => `translate(${p.x}px, ${p.y}px) rotate(${j.tilt}deg)`;
    j.card.style.transform = at(to); j.card.animate([{ transform: at({ x, y }) }, { transform: at(to) }], { duration: 260, easing: 'ease-out' });
    j.at = { ...j.at, x: to.x, y: to.y }; tell();
  }
  function fold() {                                // back to her, and gone
    const j = job; if (!j) return;
    job = null; drop(j);
    if (j.card) {
      const { x, y, width: w, height: h } = j.at, to = [G.body.x - w / 2, G.body.y - G.H * 0.62 - h / 2];
      const a = j.card.animate([{ transform: `translate(${x}px, ${y}px) rotate(${j.tilt}deg)`, opacity: 1 }, { transform: `translate(${to[0]}px, ${to[1]}px) scale(0.12)`, opacity: 0 }], { duration: 420, easing: 'ease-in', fill: 'forwards' });
      a.onfinish = a.oncancel = () => j.card.remove();
    }
    tell(); send('days', { what: 'closed', id: j.id });
  }
  function drop(j) { if (j.carry) { j.carry = false; G.upper.drop(); } j.held?.remove(); j.held = null; }

  // what you say to it
  function react(how, b) {
    const j = job; if (!j || j.answer) return;
    j.answer = how;
    send('days', { what: 'reacted', how });
    const L = j.lines, line = { kept: L.kept, closed: j.c.kind === 'question' ? null : L.closed, yes: L.mission_yes, no: L.mission_no, done: L.mission_done, missed: L.mission_missed, right: L.right, wrong: L.wrong }[how];
    const [f, clip] = { kept: ['shy', 'emote:Hands on her cheeks (CC0)'], yes: ['smug', 'emote:Thumbs up (Quaternius)'], no: ['pout'], done: ['happy', 'emote:Clap and jump (CC0)'], missed: ['teasing'], right: ['love', 'emote:Small heart (CC0)'], wrong: ['teasing', 'emote:Happy (Sachi, CC0)'], answer: ['happy'] }[how] || ['neutral'];
    if (how === 'right' || how === 'wrong') { for (const x of j.card.querySelectorAll('button')) x.classList.add(x === b ? how : [...j.card.querySelectorAll('button')].indexOf(x) === j.c.right ? 'right' : 'gone'); }
    G.act.do('look', { at: 'you', seconds: 6 }, 'days');
    face(f, 9); say(line);
    j.after = clip; j.foldAt = performance.now() + (how === 'closed' || how === 'answer' ? 60 : how === 'right' || how === 'wrong' ? 3800 : 1500);
    if (j.c.kind === 'mission' && how === 'yes' && /stretch/i.test(j.c.text)) j.after = 'gesture:Stretches her arms (Mixamo)';       // (she said she does it with you)
    G.sched.wake();
  }

  // --- her body: she brings it ---
  G.brain.do_present = function* () {
    const j = job, b = this.api.body, H = b.H; if (!j) return;
    const until = (f, timeout) => ({ until: f, timeout }), quietNow = () => !G.talk.talking;
    style(); this.api.anim.shot && this.api.anim.endShot(0.4);
    j.held = make('div', 'day-hand'); j.held.append(art(HELD[HOLDS[j.c.kind] || 'letter'], Math.round(H * 0.24))); j.held.hidden = true; document.body.append(j.held);
    j.carry = true; j.up = 0;
    face('shy', 14, 0.7); G.act.do('look', { at: 'down', seconds: 1.6 }, 'days');
    yield 1100;
    const mid = G.world.w / 2 - b.x, far = Math.min(Math.abs(mid), H * 2.2);
    if (far > H * 0.7 && b.room(Math.sign(mid)) > H * 0.5) { yield* this.walkTo(b.x + Math.sign(mid) * Math.min(far, b.room(Math.sign(mid)))); yield 350; }
    G.act.do('look', { at: 'you', seconds: 7 }, 'days'); j.up = 1;
    say(j.c.line); send('days', { what: 'shown' }); j.shown = true;
    yield 1700; yield until(quietNow, 6000);
    if (job !== j) return;                         // (another one came in between)
    open();
    if (j.c.kind === 'story') {
      j.up = 0; yield 700;
      const ps = [...j.card.querySelectorAll('p')];
      for (let i = 0; i < ps.length && job === j && !j.answer; i++) {
        ps[i - 1]?.classList.replace('now', 'read'); ps[i].classList.add('now');
        G.act.do('look', { at: i % 2 ? 'you' : 'down', seconds: 3 }, 'days'); say(j.c.sentences[i]);
        yield 1500; yield until(() => quietNow() || j.answer, 9000); yield 450;
      }
      if (!j.answer) face('shy', 8);
    }
    drop(j);
    // she waits for your word: looks at it, at you, away; and can't stand it for long
    const t0 = performance.now(); let n = 0;
    while (job === j && !j.answer && performance.now() - t0 < WAITS_MS) {
      const right = j.at.x > b.x;
      G.act.do('look', { at: ['you', right ? 'right' : 'left', 'you', 'down'][n % 4], seconds: 3 }, 'days');
      if (n === 1) yield* this.playOnce('emote', { fade: 0.4, fadeOut: 0.6, match: 'Hands on her cheeks (CC0)' });
      if (n === 5) { face('pout', 9); say(j.lines.waiting); }
      n++;
      yield until(() => job !== j || j.answer, 3600);
    }
    if (j.after) {
      const [what, clip] = j.after.split(':'); yield 500;
      if (this.api.anim.has(what)) yield* this.playOnce(what, { fade: 0.35, fadeOut: 0.6, match: clip });
    } else yield 1500;
  };

  // --- from the host ---
  on('days', (m) => {
    const now = performance.now(); G.sched.wake();
    if (m.what === 'surprise') { if (job) fold(); job = { id: m.id, c: m.card, lines: m.lines || {}, since: now, last: now + 15000 }; }
    else if (m.what === 'want') wish = { ...m, until: now + 14000 };
    else if (m.what === 'made_up') { const was = sulk; sulk = 0; wish = null; if (m.line) { face(was ? 'shy' : 'happy', 8); say(m.line); } else G.act.set_mood('neutral', {}, 'days'); }
    else if (m.what === 'habit' && free()) {
      if (m.line) { say(m.line); return; }
      const [what, clip] = m.clip.split(':'); face(m.face, 5); G.act.do(what, { clip }, 'days');
    }
  });
  on('command', (m) => { if (!job?.card || !['hidden', 'shown'].includes(m.name)) return; job.card.hidden = m.name === 'hidden'; tell(); });

  function wanted(now) {
    const { kind, step, line } = wish;
    if (!free() || G.talk.talking || job) { if (now > wish.until) wish = null; return; }
    const w = wish; wish = null;
    G.act.do('look', { at: 'you', seconds: 5 }, 'days');
    if (kind === 'over') { face('relaxed', 6); say(line); }
    else if (step > 3) {                           // that's it: she goes off, sits down with her back to you, and stays offended
      sulk = now + w.seconds * 1000; sulkFace = 0; face('angry', 3); say(line);
      if (G.brain.do_watch) G.brain.request('watch', { at: 'active', away: true, seconds: 60 }, 'days'); else G.act.do('sitfloor', { seconds: 120 }, 'days');
    } else {
      const [f, what, clip] = (WISH[kind] || WISH.attention)[step - 1] || WISH.attention[0];
      face(f, 8); say(line); G.act.do(what, { clip }, 'days');
    }
    send('days', { what: 'wanted', kind, step });
  }

  return {
    before(_dt, now) {
      if (wish) wanted(now);
      if (sulk) { if (now > sulk) sulk = 0; else if (now > sulkFace && !G.talk.talking) { sulkFace = now + 14000; face('pout', 15, 0.85); } }
      const j = job; if (!j) return;
      if (j.card && !j.card.hidden) dodge(now);
      if (!j.began) {
        if (free() && !G.talk.talking && G.anim.shotName !== 'intro') { j.began = now; G.brain.request('present', {}, 'days'); }
        else if (now > j.last) { job = null; send('days', { what: 'busy', id: j.id }); }
        return;
      }
      const mine = G.brain.taskName === 'present' && !!G.brain.task || G.brain.requested?.what === 'present';
      if (!mine && !j.card) {                        // (you picked her up, say: then it is simply there; before she could begin: later)
        if (now - j.began < 500) return;
        if (!j.shown) { say(j.c.line); send('days', { what: 'shown' }); j.shown = true; }
        style(); open(); drop(j);
      } else if (!mine) { drop(j); if (j.c.kind === 'story') for (const p of j.card.querySelectorAll('p')) p.classList.add('now'); }
      if (j.foldAt && now > j.foldAt || j.card && !j.answer && now - j.opened > STAYS_MS) { if (!j.answer) send('days', { what: 'reacted', how: 'ignored' }); fold(); return; }
      if (j.carry && G.av) {                         // both hands in front of her; held out to you: higher and further
        const h = G.av.height, up = j.up ? 0.64 : 0.6, out = j.up ? 0.25 : 0.17;
        for (const [side, s] of [['left', 1], ['right', -1]]) { _g.set(s * 0.055 * h, up * h, out * h).applyQuaternion(G.av.root.quaternion).add(G.av.root.position); G.upper.reach(side, _g, { curl: 0.45, follow: 20 }); }
      }
    },
    after() {
      const j = job; if (!j?.held || !G.av) return;
      const w = Math.min(G.upper.weight('left'), G.upper.weight('right')); j.held.hidden = w < 0.45; if (j.held.hidden || j.card && j.c.kind !== 'story') { j.held.hidden = true; return; }
      G.upper.knuckle(G.av, 'left').getWorldPosition(_a); G.upper.knuckle(G.av, 'right').getWorldPosition(_b); _a.add(_b).multiplyScalar(0.5);
      const s = Math.round(G.H * 0.24), x = _a.x * G.PPM, y = G.world.h - _a.y * G.PPM - s * 0.16, thin = Math.max(0.45, Math.abs(Math.cos(G.anim.yaw)));
      j.hand = [x, y];
      j.held.style.transform = `translate(${(x - s / 2).toFixed(1)}px, ${(y - s / 2).toFixed(1)}px) scale(${(thin * Math.min(1, (w - 0.45) * 2.5)).toFixed(3)}, ${Math.min(1, (w - 0.45) * 2.5).toFixed(3)})`;
    },
    busy: () => !!job && (job.carry || !job.card || !!job.foldAt || performance.now() - job.opened < 900),
  };
}
