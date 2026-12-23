// The chat box: you type to her, she answers (Phase 4, host side: app/alice/mind/). It shows texts and passes orders to
// act.js; it decides nothing. While it is closed it costs nothing, and nothing in it is animated.
import { send, on } from './bridge.js';
import { ACTIONS, VALUES, MOODS } from './act.js';

const CSS = `
#chat { --acc: hsl(var(--h) calc(78% * var(--s)) 70%); --bg: hsl(calc(var(--h) - 50) calc(22% * var(--s)) 12%); --bg2: hsl(calc(var(--h) - 50) calc(20% * var(--s)) 18%);
  --line: hsl(calc(var(--h) - 50) calc(18% * var(--s)) 27%); --ink: hsl(calc(var(--h) - 50) calc(30% * var(--s)) 94%); --dim: hsl(calc(var(--h) - 50) calc(14% * var(--s)) 69%);
  position: fixed; left: 0; top: 0; z-index: 6; width: 320px; box-sizing: border-box; contain: layout; display: flex; flex-direction: column; color: var(--ink); background: var(--bg);
  border: 1px solid var(--line); border-radius: 16px; box-shadow: 0 8px 22px #0007; font: 13px/1.4 system-ui, "Noto Sans", "Noto Sans CJK JP", sans-serif; overflow: hidden; }
#chat.light { --acc: hsl(var(--h) calc(62% * var(--s)) 46%); --bg: hsl(calc(var(--h) - 30) calc(45% * var(--s)) 98%); --bg2: hsl(calc(var(--h) - 30) calc(40% * var(--s)) 93%);
  --line: hsl(calc(var(--h) - 30) calc(28% * var(--s)) 85%); --ink: hsl(calc(var(--h) - 50) calc(26% * var(--s)) 17%); --dim: hsl(calc(var(--h) - 50) calc(12% * var(--s)) 40%); }
#chat[hidden] { display: none; }
#chat header { display: flex; align-items: center; gap: 4px; padding: 8px 8px 8px 14px; cursor: grab; border-bottom: 1px solid var(--line); }
#chat header span { flex: 1; min-width: 0; color: var(--dim); font-size: 11.5px; font-variant-numeric: tabular-nums; line-height: 1.3; }
#chat button { font: inherit; font-size: 11.5px; color: var(--dim); background: none; border: 0; padding: 3px 7px; border-radius: 7px; cursor: pointer; }
#chat button:hover { color: var(--ink); background: var(--bg2); }
#chat .log { max-height: 260px; overflow-y: auto; padding: 10px 12px; display: flex; flex-direction: column; gap: 6px; scrollbar-width: thin; }
#chat .log:empty { display: none; }
#chat .log p { margin: 0; padding: 6px 10px; border-radius: 12px; max-width: 85%; white-space: pre-wrap; overflow-wrap: anywhere; -webkit-user-select: text; user-select: text; cursor: text; }
#chat .log[hidden] { display: none; }
#chat .book div { display: flex; gap: 4px; align-items: flex-start; }
#chat .book div p { flex: 1; min-width: 0; max-width: none; padding: 4px 8px; border: 1px solid transparent; outline: none; }
#chat .book div p:focus { border-color: var(--acc); background: var(--bg2); }
#chat .log p.day { padding: 4px 8px 0; color: var(--acc); font-size: 11.5px; }
#chat .book .page p { font: 400 18px/1.25 Caveat, cursive; }
#chat .you { align-self: flex-end; background: var(--bg2); }
#chat .she { align-self: flex-start; border: 1px solid var(--line); }
#chat .she .ja { display: block; color: var(--dim); font-size: 12px; }
#chat .log p.note { align-self: center; max-width: 100%; padding: 2px 6px; color: var(--dim); font-size: 11.5px; text-align: center; }
#chat textarea { font: inherit; color: inherit; background: var(--bg2); border: 1px solid var(--line); border-radius: 10px; margin: 10px; padding: 7px 10px; height: 34px; box-sizing: border-box;
  resize: none; outline: none; -webkit-user-select: text; user-select: text; }
#chat textarea:focus { border-color: var(--acc); }
#chat textarea::placeholder { color: var(--dim); }`;
const KEEP = 60, W = 320, AFTER_MS = 6000, THINKS_MS = 1500, TYPING_MS = 9000;       // after her answer she waits so long for your next one, then her own life goes on
const HMM = { en: 'Hmm…', ja: 'んー…', how: 'thinking, drawn out' };        // (as in days.json, so the voice has it ready)
const STAYS = new Set(['sit', 'sitfloor', 'dangle', 'lie', 'lean', 'stand', 'visit', 'peek']);      // moves that last: in a talk not for minutes

// c: { act, settings(), box(): her rect, world, held(): is she being dragged, left(): the pointer is not on her, talk, stay(ms): nothing of her own for so long }
export function startChat(c) {
  const el = document.createElement('div'), make = (tag, cls = '', text = '') => { const n = document.createElement(tag); n.className = cls; n.textContent = text; return n; };
  el.id = 'chat'; el.hidden = true;
  const head = make('header'), info = make('span'), fresh = make('button', '', 'New'), mem = make('button', '', 'Memory'), dia = make('button', '', 'Diary'), close = make('button', '', 'Close');
  const log = make('div', 'log'), field = make('textarea'), wait = make('p', 'note', '...');
  fresh.title = 'A new conversation. What she remembers about you stays'; mem.title = 'What she remembers about you: change it, delete it'; dia.title = 'Her diary. She would rather you didn\'t'; field.maxLength = 1000; field.placeholder = 'Say something to her (Enter sends)';
  const book = make('div', 'log book'); book.hidden = true;
  head.append(info, fresh, mem, dia, close); el.append(head, book, log, field);
  let at = [0, 0], moved = null, styled = false, thinks = 0, typed = -1e9, thinking = false, settle = 0, pulled = false;

  const rect = () => (el.hidden ? null : { x: at[0], y: at[1], width: el.offsetWidth, height: el.offsetHeight });
  const tellRect = () => send('mind', { what: 'rect', rect: rect() });
  const put = (x, y) => {
    const w = c.world, h = el.offsetHeight;
    at = [Math.round(Math.max(8, Math.min(w.w - W - 8, x))), Math.round(Math.max((w.top || 0) + 8, Math.min(w.h - h - 8, y)))];
    el.style.transform = `translate(${at[0]}px, ${at[1]}px)`;
    tellRect();
  };
  const beside = (b) => { const right = b.x + b.width + 12; pulled = false; put(right + W + 8 <= c.world.w ? right : b.x - W - 12, b.y + b.height * 0.35); };
  function show() {
    if (!styled) { const s = new CSSStyleSheet(); s.replaceSync(CSS); document.adoptedStyleSheets = [...document.adoptedStyleSheets, s]; document.body.append(el); styled = true; }
    const p = c.settings().panel, b = c.box();
    el.style.setProperty('--h', p.hue); el.style.setProperty('--s', p.saturation); el.classList.toggle('light', p.theme === 'light');
    if (el.hidden) {
      el.hidden = false;
      beside(b); clearInterval(settle);
      const until = performance.now() + 6000;      // (she was on her way: once she stands, the box is beside her and not on her)
      let last = b.x;
      settle = setInterval(() => {
        const h = c.box(), still = Math.abs(h.x - last) < 6; last = h.x;
        if (el.hidden || pulled || performance.now() > until) { clearInterval(settle); return; }
        if (still && Math.min(at[0] + W, h.x + h.width) - Math.max(at[0], h.x) > 14 && at[1] < h.y + h.height) {
          const was = el.style.transform; beside(h);
          el.animate([{ transform: was }, { transform: el.style.transform }], { duration: 240, easing: 'ease-out' });
        }
      }, 400);
    }
    field.focus();
  }
  function hide() { if (!el.hidden) { el.hidden = true; field.blur(); tellRect(); } }
  function add(who, text, ja = '') {
    const p = make('p', who, text);
    if (ja && ja !== text) p.prepend(make('span', 'ja', ja));
    if (wait.parentNode) wait.before(p); else log.append(p);
    while (log.children.length > KEEP) log.firstChild.remove();
    log.scrollTop = log.scrollHeight;
  }
  // --- what her body can do right now (read from brain.js, the same looks it takes before it starts a move) ---
  // null: she can; else why not
  function cannot(what, o = {}) {
    const br = c.act.c.brain(), b = br.api.body, anim = br.api.anim, on = b.plat(b.platform), up = !!on && !on.floor, B = br.B;
    const at = (name) => (name ? br.surface(name) : null), dir = { left: -1, right: 1 }[o.dir];
    if (o.to && !at(o.to)) return o.to === 'active' ? 'the window they use has no free top edge' : 'there is no such place now';
    switch (what) {
      case 'gesture': case 'emote': case 'greet': case 'dance': return anim.has(what) ? null : 'no clip for it';
      case 'react': return anim.has('poke') ? null : 'no clip for it';
      case 'stroll': return (dir ? b.room(dir) : Math.max(b.room(-1), b.room(1))) >= b.H * 0.3 ? null : 'there is no room to walk';
      case 'shelf': return br.api.corner?.can() && br.api.corner.items ? null : 'your shelf is not there now';
      case 'high': return br.api.wants?.high() ? null : 'there is no higher window';
      case 'nudge': return br.api.wants?.nudges() ? null : 'no window of theirs is open';
      case 'wake': return br.asleep ? null : 'you are awake';
      case 'holdhand': return br.api.hands ? null : 'not now';
      case 'lie': return up && b.fits(on, 'lie') && anim.has('lie') ? null : 'you can only lie on top of a window';
      case 'lean': return anim.has('lean') && br.leanSpots().some((s) => !dir || s.dir === dir) ? null : 'there is nothing to lean on';
      case 'peek': return anim.has('peek_left') && br.peekSpots().some((s) => !dir || s.open === -dir) ? null : 'there is nothing to hide behind here';
      case 'jump': return br.jumpTargets().some((t) => !o.to || t.p.id === at(o.to).id) ? null : 'there is no window in reach';
      case 'climb': return br.climbTargets(o.route).some((t) => (!o.to || t.p?.id === at(o.to).id) && (!o.route || o.route === (t.screen ? 'screen' : t.face ? 'front' : 'side'))) ? null : 'there is nothing to climb';
      case 'climbdown': return up || ['hang', 'climb'].includes(b.state) || br.climbTargets().some((t) => t.p) ? null : 'you are down already';
      case 'hang': {
        const p = at(o.to);
        if (p?.ledge) return b.platform === p.id ? 'you hang there already' : b.low(p) ? 'you reach it from the floor' : null;
        if (up && (!p || p.id === b.platform) && !b.low(on)) return null;
        return br.platforms().some((q) => (!p || q.id === p.id) && !q.floor && !q.underBar && b.fits(q, 'stand') && q.x2 - q.x1 > b.H * 0.5 && !b.low(q)) ? null : 'there is no window to hang from';
      }
      case 'visit': return br.activePlatform() ? null : 'the window they use has no free top edge';
      case 'go_to': {
        if (!o.surface) return null;
        if (o.surface === 'left' || o.surface === 'right') return b.room(o.surface === 'left' ? -1 : 1) > b.H * 0.1 ? null : 'you are there already';
        const p = at(o.surface);
        return !p ? (o.surface === 'active' ? 'the window they use has no free top edge' : 'there is no such place now') : p.id === b.platform ? 'you are there already' : p.ledge && b.low(p) ? 'you reach it from the floor' : null;
      }
      case 'fly': return at(o.to)?.ledge && b.low(at(o.to)) ? 'you reach it from the floor' : null;
      default: return null;
    }
  }
  const HERS = { jump: 'jump', climb: 'climb', climbdown: 'climb', hang: 'hang', fly: 'fly', sleep: 'sleep' };       // moves you can switch off for her own choices ([behavior])
  function bodyNow() {
    const br = c.act.c.brain(), b = br.api.body, can = [], own = [], why = {};
    for (const a of Object.keys(ACTIONS)) {
      if (a === 'say') continue;
      const no = cannot(a);
      if (no) why[a] = no; else { can.push(a); if (!HERS[a] || br.B[HERS[a]]) own.push(a); }
    }
    return { can, own, why, energy: br.energy, boredom: br.boredom, night: br.night(), asleep: br.asleep, pose: br.pose, on: b.platform === 'bar' ? 'bar' : b.platform === 'floor' ? 'floor' : b.platform ? 'window' : 'air' };
  }
  function say(text) {
    text = text.trim();
    if (!text) return;
    add('you', text);
    waiting = []; nextAt = 0; clearTimeout(timer); timer = 0;      // (what she still wanted to say to the message before)
    c.stay(15000);                                // (until her answer is there: then it is AFTER_MS)
    const body = bodyNow();                       // (before she looks at you)
    c.act.do('look', { at: 'you', seconds: 4 }, 'mind');
    c.act.set_mood('surprised', { level: 0.3, seconds: 0.7 }, 'mind');        // she heard you: at once, whatever the network does
    clearTimeout(thinks);
    thinks = setTimeout(think, THINKS_MS);
    send('mind', { what: 'say', text, body });
  }
  // no answer yet: you see her think it over (up, a hand at her chin, "んー…"), never frozen
  function think() {
    const br = c.act.c.brain(), b = br.api.body;
    if (br.asleep || c.held() || br.api.hands?.active) return;
    thinking = true;
    c.act.do('look', { at: 'up', seconds: 5 }, 'mind');
    if (b.state === 'ground' && br.pose === 'stand' && !br.requested && !cannot('gesture')) c.act.do('gesture', { clip: 'Thinking (Mixamo)' }, 'mind');
    if (!c.talk.talking) c.talk.say(HMM, performance.now(), { firm: true });
  }
  function thought() {
    clearTimeout(thinks); if (!thinking) return;
    thinking = false;
    const br = c.act.c.brain();
    if (br.taskName === 'gesture' && br.taskBy === 'mind' && br.api.anim.shotName === 'gesture') br.api.anim.endShot(0.5);
    c.act.do('look', { at: 'you', seconds: 4 }, 'mind');
  }
  function view(v) {
    info.textContent = v.provider === 'cloudflare' ? `Left today (estimate): ${v.left.toLocaleString('en')} of ${v.free.toLocaleString('en')} neurons`
      : v.provider === 'fake' ? 'Pretend mind (free)' : 'Her mind is off';
    info.title = v.provider === 'cloudflare' ? "Neurons: Cloudflare's measure for its free amount. This is an estimate, counted here from her answers; the exact number is on Cloudflare's dashboard." : '';
    if (v.busy) log.append(wait); else wait.remove();
    log.scrollTop = log.scrollHeight;
  }

  // what she remembers about you (store.py): click a line to change it, Enter keeps it
  const memory = (o) => send('mind', { what: 'memory', ...o });
  function showMemory(m) {
    const rows = m.facts.map((f) => {
      const row = make('div'), p = make('p', '', f.text), x = make('button', '', 'Delete');
      p.contentEditable = 'plaintext-only'; p.title = 'Click to change it, Enter keeps it';
      p.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); p.blur(); } });
      p.addEventListener('blur', () => { const t = p.textContent.trim(); if (t && t !== f.text) memory({ do: 'edit', id: f.id, text: t }); else p.textContent = f.text; });
      x.addEventListener('click', () => memory({ do: 'delete', id: f.id }));
      row.append(p, x); return row;
    });
    const all = make('button', '', 'Delete everything'); let sure = false;
    all.addEventListener('click', () => { if (sure) memory({ do: 'clear' }); else { sure = true; all.textContent = 'Really delete everything? Click again'; } });
    book.replaceChildren(make('p', 'note', m.facts.length ? `What ${m.name} remembers about you, and ${m.chats} messages` : `${m.name} remembers nothing about you yet (${m.chats} messages)`), ...rows, ...(m.facts.length || m.chats ? [all] : []));
  }
  // her diary (diary.py), newest day first, and the jokes that run between you two: the same way to change and delete
  function showDiary(d) {
    const row = (text, title, keep, drop) => {
      const r = make('div'), p = make('p', '', text), x = make('button', '', 'Delete');
      if (keep) {
        p.contentEditable = 'plaintext-only'; p.title = title;
        p.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); p.blur(); } });
        p.addEventListener('blur', () => { const t = p.textContent.trim(); if (t && t !== text) keep(t); else p.textContent = text; });
      }
      x.addEventListener('click', drop); r.append(p, x); return r;
    };
    const day = (s) => new Date(s + 'T12:00').toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'long' });
    const n = make('p', 'note', d.entries.length ? `${d.name}'s secret diary. "You" is you.` : `${d.name} has not written anything yet. She does it in the evening.`);
    book.replaceChildren(n, ...d.entries.flatMap((e) => { const r = row(e.text, 'Click to change it, Enter keeps it', (t) => memory({ do: 'edit_diary', id: e.id, text: t }), () => memory({ do: 'delete_diary', id: e.id })); r.className = 'page'; return [make('p', 'day', day(e.day)), r]; }),
      ...(d.jokes.length ? [make('p', 'day', 'Your running jokes'), ...d.jokes.map((j) => row(`${j.text}${j.used > 1 ? ` (${j.used}×)` : ''}`, '', null, () => memory({ do: 'delete_joke', id: j.id })))] : []));
    if (!hand) { hand = new FontFace('Caveat', 'url(fonts/Caveat.woff2)', { weight: '400 700' }); hand.load().then((f) => document.fonts.add(f), () => {}); }
  }
  let page = null, hand = null;                   // which book is open: null (the talk), 'memory' or 'diary'
  function open(which) {
    page = page === which ? null : which;
    book.hidden = !page; log.hidden = !!page; book.replaceChildren(); mem.textContent = page === 'memory' ? 'Chat' : 'Memory'; dia.textContent = page === 'diary' ? 'Chat' : 'Diary';
    if (page) memory({ do: page === 'diary' ? 'diary' : 'list' });
  }
  mem.addEventListener('click', () => open('memory'));
  dia.addEventListener('click', () => open('diary'));

  // what happens on the box is not on her (unless you are dragging her across it)
  for (const type of ['mousedown', 'mousemove', 'mouseup', 'contextmenu', 'wheel']) {
    el.addEventListener(type, (e) => {
      if (c.held()) return;
      if (type === 'mousemove') c.left();
      if (type === 'contextmenu') e.preventDefault();
      if (!moved) e.stopPropagation();
    }, { passive: type !== 'contextmenu' });
  }
  head.addEventListener('pointerdown', (e) => { if (e.target.tagName !== 'BUTTON') { moved = [e.clientX - at[0], e.clientY - at[1]]; head.setPointerCapture(e.pointerId); } });
  head.addEventListener('pointermove', (e) => { if (moved) pulled = true, put(e.clientX - moved[0], e.clientY - moved[1]); });
  for (const type of ['pointerup', 'pointercancel']) head.addEventListener(type, () => { moved = null; });
  field.addEventListener('input', () => {
    c.stay(TYPING_MS);
    if (performance.now() - typed > 20000) { typed = performance.now(); send('mind', { what: 'typing' }); }
  });
  el.addEventListener('keydown', (e) => {
    e.stopPropagation();
    if (e.key === 'Escape') hide();
    else if (e.key === 'Enter' && !e.shiftKey && !e.isComposing && e.target === field) { e.preventDefault(); say(field.value); field.value = ''; }
  });
  close.addEventListener('click', hide);
  fresh.addEventListener('click', () => { log.replaceChildren(); send('mind', { what: 'new' }); field.focus(); });
  new ResizeObserver(() => { if (!el.hidden) put(...at); }).observe(el);

  // Her lines, one after the other: the next one waits until this one can be read (and heard). A voice that keeps a waiting line
  // itself (c.talk.queues) gets each at once, so it can prepare it.
  let waiting = [], nextAt = 0, timer = 0;
  function speak(line) { waiting.push(line); if (!timer) utter(); }
  let patient = 0;
  function utter() {
    timer = 0;
    const now = performance.now();
    if (!waiting.length) return;
    if (!c.talk.queues && now < nextAt) { timer = setTimeout(utter, nextAt - now); return; }
    if (waiting[0].after && c.talk.talking && patient++ < 30) { timer = setTimeout(utter, 250); return; }      // (she is still saying what this one follows)
    patient = 0;
    const { text, ja = '', how = '' } = waiting.shift();
    nextAt = now + Math.max(1400, ja.length * 150 + 500, text.length * 55 + 500);
    c.act.do('say', { text: text || ja, ja, how }, 'mind');
    if (waiting.length) utter();
  }

  on('chat', (m) => {
    if (m.show === true) show(); else if (m.show === false) hide();
    if (m.view) view(m.view);
    if (m.typed) say(m.typed);
    if (m.memory && page === 'memory') showMemory(m.memory);
    if (m.diary && page === 'diary') showDiary(m.diary);
    if (m.open && (page || null) !== m.open) open(m.open);
    if (m.said) {
      add(m.said.who === 'she' ? 'she' : 'note', m.said.text || m.said.ja, m.said.ja);
      if (m.said.who !== 'she' && thinking) c.talk.clear();
      thought();
      if (m.said.face) c.act.set_mood(m.said.face, { level: 0.9, seconds: 7 }, 'mind');
      if (m.said.who === 'she' && !m.said.silent) speak(m.said);
      c.stay(m.said.who === 'she' ? AFTER_MS : 1500);
    }
    if (m.first) {                                // she would like to speak first (first.py): is she free, and are you not just writing to her?
      const br = c.act.c.brain();
      if (!br.asleep && !br.focus && !c.held() && !field.value.trim() && !c.talk.visible) send('mind', { what: 'first', kind: m.first, body: bodyNow() });
    }
    if (m.order) {
      if (thinking && m.order.what !== 'set_mood') { thinking = false; clearTimeout(thinks); }      // (her answer begins with a move)
      const { what } = m.order, options = STAYS.has(what) ? { seconds: 12 + Math.round(Math.random() * 10), ...m.order.options } : m.order.options, no = ACTIONS[what] ? cannot(what, options) : null;       // (the world may have changed since you wrote)
      const r = no ? { ok: false, error: no } : c.act.do(what, options, 'mind');
      send('mind', { what: 'did', id: m.order.id, error: r.ok ? null : r.error });
    }
  });
  on('command', (m) => { if (m.name === 'hidden') hide(); });
  send('mind', { what: 'spec', actions: ACTIONS, values: VALUES, moods: MOODS });
  return { rect, cannot, bodyNow, allowed: (a) => { const br = c.act.c.brain(); return !HERS[a] || !!br.B[HERS[a]]; } };
}
