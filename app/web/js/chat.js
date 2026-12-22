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
#chat .you { align-self: flex-end; background: var(--bg2); }
#chat .she { align-self: flex-start; border: 1px solid var(--line); }
#chat .log p.note { align-self: center; max-width: 100%; padding: 2px 6px; color: var(--dim); font-size: 11.5px; text-align: center; }
#chat textarea { font: inherit; color: inherit; background: var(--bg2); border: 1px solid var(--line); border-radius: 10px; margin: 10px; padding: 7px 10px; height: 34px; box-sizing: border-box;
  resize: none; outline: none; -webkit-user-select: text; user-select: text; }
#chat textarea:focus { border-color: var(--acc); }
#chat textarea::placeholder { color: var(--dim); }`;
const KEEP = 60, W = 320;

// c: { act, settings(), box(): her rect, world, held(): is she being dragged, left(): the pointer is not on her, busy(ms): she stays for so long }
export function startChat(c) {
  const el = document.createElement('div'), make = (tag, cls = '', text = '') => { const n = document.createElement(tag); n.className = cls; n.textContent = text; return n; };
  el.id = 'chat'; el.hidden = true;
  const head = make('header'), info = make('span'), fresh = make('button', '', 'New'), close = make('button', '', 'Close');
  const log = make('div', 'log'), field = make('textarea'), wait = make('p', 'note', '...');
  fresh.title = 'Start over: she forgets this conversation'; field.maxLength = 1000; field.placeholder = 'Say something to her (Enter sends)';
  head.append(info, fresh, close); el.append(head, log, field);
  let at = [0, 0], moved = null, styled = false;

  const rect = () => (el.hidden ? null : { x: at[0], y: at[1], width: el.offsetWidth, height: el.offsetHeight });
  const tellRect = () => send('mind', { what: 'rect', rect: rect() });
  const put = (x, y) => {
    const w = c.world, h = el.offsetHeight;
    at = [Math.round(Math.max(8, Math.min(w.w - W - 8, x))), Math.round(Math.max((w.top || 0) + 8, Math.min(w.h - h - 8, y)))];
    el.style.transform = `translate(${at[0]}px, ${at[1]}px)`;
    tellRect();
  };
  function show() {
    if (!styled) { const s = new CSSStyleSheet(); s.replaceSync(CSS); document.adoptedStyleSheets = [...document.adoptedStyleSheets, s]; document.body.append(el); styled = true; }
    const p = c.settings().panel, b = c.box();
    el.style.setProperty('--h', p.hue); el.style.setProperty('--s', p.saturation); el.classList.toggle('light', p.theme === 'light');
    if (el.hidden) {
      el.hidden = false;
      const right = b.x + b.width + 12;
      put(right + W + 8 <= c.world.w ? right : b.x - W - 12, b.y + b.height * 0.35);
    }
    field.focus();
  }
  function hide() { if (!el.hidden) { el.hidden = true; field.blur(); tellRect(); } }
  function add(who, text) {
    const p = make('p', who, text);
    if (wait.parentNode) wait.before(p); else log.append(p);
    while (log.children.length > KEEP) log.firstChild.remove();
    log.scrollTop = log.scrollHeight;
  }
  function say(text) {
    text = text.trim();
    if (!text) return;
    add('you', text);
    c.busy(60000);
    c.act.do('look', { at: 'you', seconds: 4 }, 'mind');
    send('mind', { what: 'say', text });
  }
  function view(v) {
    const calls = `${v.cap - v.requests} of ${v.cap} requests`;
    info.textContent = v.provider === 'cloudflare' ? `Left today (estimate): ${v.left.toLocaleString('en')} of ${v.free.toLocaleString('en')} neurons, ${calls}`
      : v.provider === 'fake' ? `Pretend mind (free). Left today: ${calls}` : 'Her mind is off';
    info.title = v.provider === 'cloudflare' ? "Neurons: Cloudflare's measure for its free amount. This is an estimate, counted here from her answers; the exact number is on Cloudflare's dashboard." : '';
    if (v.busy) log.append(wait); else wait.remove();
    log.scrollTop = log.scrollHeight;
  }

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
  head.addEventListener('pointermove', (e) => { if (moved) put(e.clientX - moved[0], e.clientY - moved[1]); });
  for (const type of ['pointerup', 'pointercancel']) head.addEventListener(type, () => { moved = null; });
  field.addEventListener('input', () => c.busy(30000));
  el.addEventListener('keydown', (e) => {
    e.stopPropagation();
    if (e.key === 'Escape') hide();
    else if (e.key === 'Enter' && !e.shiftKey && !e.isComposing && e.target === field) { e.preventDefault(); say(field.value); field.value = ''; }
  });
  close.addEventListener('click', hide);
  fresh.addEventListener('click', () => { log.replaceChildren(); send('mind', { what: 'new' }); field.focus(); });
  new ResizeObserver(() => { if (!el.hidden) put(...at); }).observe(el);

  on('chat', (m) => {
    if (m.show === true) show(); else if (m.show === false) hide();
    if (m.view) view(m.view);
    if (m.typed) say(m.typed);
    if (m.said) {
      add(m.said.who === 'she' ? 'she' : 'note', m.said.text);
      if (m.said.who === 'she') c.act.do('say', { text: m.said.text }, 'mind');
    }
    if (m.order) {
      const r = c.act.do(m.order.what, m.order.options, 'mind');
      if (r.ok && m.order.what !== 'set_mood') c.busy(60000);
      send('mind', { what: 'did', id: m.order.id, error: r.ok ? null : r.error });
    }
  });
  on('command', (m) => { if (m.name === 'hidden') hide(); });
  send('mind', { what: 'spec', actions: ACTIONS, values: VALUES, moods: MOODS });
  return { rect };
}
