// The settings panel: a card beside her, inside her own overlay (so Hyprland never tiles it). What is on it comes from
// the host (app/alice/panel.py); this file draws it and sends changes back. settings.toml stays the source of truth:
//   you move a slider   -> she changes at once (preview: only in this page)
//   you let go          -> 'set' to the host, which writes the file, reads it again and sends the settings back
// While it is open the host gives the surface the panel's rectangle as a second input area and ON_DEMAND keyboard focus
// ('panel' and 'panelrect' messages); both end with it. No blur behind it: the iGPU would redraw that every frame.

const ICONS = {          // 20 x 20, strokes
  quick: 'M11 2.5 4.500 11h4.500l-1 6.500 7.500-9.500H11z',
  models: 'M10 3a3.200 3.200 0 1 0 0 6.400A3.200 3.200 0 0 0 10 3M4 17c.4-3.600 2.800-5.400 6-5.400s5.600 1.800 6 5.400',
  looks: 'M9 3l1.600 4.400L15 9l-4.400 1.600L9 15l-1.600-4.400L3 9l4.400-1.600zM15.500 13v4M13.500 15h4',
  life: 'M10 16.500S3.500 12.600 3.500 8.100A3.500 3.500 0 0 1 10 6.200a3.500 3.500 0 0 1 6.500 1.900c0 4.500-6.500 8.400-6.500 8.400z',
  behaviour: 'M10 3a7 7 0 1 0 0 14 7 7 0 0 0 0-14M12.800 7.200l-1.700 3.900-3.900 1.700 1.700-3.900z',
  moves: 'M3.500 5h13v10h-13zM8.500 7.700v4.600l3.800-2.300z',
  touch: 'M8 11V4.500a1.300 1.300 0 0 1 2.600 0V9l4 .9c.9.200 1.400 1 1.300 1.900l-.5 3.300c-.2 1.100-1 1.900-2.100 1.900H9.800c-.7 0-1.300-.3-1.700-.8L4.700 12.300c-.9-1.100.5-2.500 1.600-1.700z',
  awareness: 'M2.500 10c1.800-3.200 4.300-4.900 7.500-4.900s5.700 1.700 7.500 4.900c-1.800 3.200-4.300 4.900-7.500 4.900s-5.700-1.700-7.500-4.900zM10 7.600a2.400 2.400 0 1 0 0 4.800 2.400 2.400 0 0 0 0-4.800z',
  music: 'M8 14.500V4.500L16 3v10M8 14.500a2 2 0 1 1-4 0 2 2 0 0 1 4 0zM16 13a2 2 0 1 1-4 0 2 2 0 0 1 4 0z',
  timers: 'M10 17a6.500 6.500 0 1 0 0-13 6.500 6.500 0 0 0 0 13zM10 7v3.500l2.500 1.500M8 2h4',
  sound: 'M3 8h3l4-3.500v11L6 12H3zM13 7.500a3.500 3.500 0 0 1 0 5M15.500 5a7 7 0 0 1 0 10',
  rates: 'M4 15a7 7 0 1 1 12 0M10 12l3.200-4.200',
  screen: 'M3 4h14v9H3zM7.500 16.500h5M10 13v3.500',
  physics: 'M4 4c4.500.5 7 3 7.600 7M12 11a2.700 2.700 0 1 0 0 5.400A2.700 2.700 0 0 0 12 11M3 17h14',
  system: 'M4 6h6M14 6h2M12 4.200v3.600M4 14h2M10 14h6M8 12.200v3.600M4 10h8M16 10h0M14 8.200v3.600',
  close: 'M5.500 5.500l9 9M14.500 5.500l-9 9',
  find: 'M9 3.500a5.500 5.500 0 1 0 0 11 5.500 5.500 0 0 0 0-11zM13 13l4 4',
  reset: 'M4.600 8A6 6 0 1 1 4 11.500M4.300 4v4.200h4.200',
  play: 'M7 5l8 5-8 5z',
  down: 'M6 8l4 4 4-4',
};
const W = 500, SHORT = 370, MAXH = 590, GAP = 16, EDGE = 8;       // her panel, logical px; distance to her and to the screen's edges
const BUTTONS = {        // name: [label, the state (from the host) that makes it "on", label while on]
  pause: ['Pause', 'paused', 'Go on'], hide: ['Hide her'], bigscreen: ['Big screen', 'big', 'End big screen'], picture: ['Take a picture'],
  reset: ['Put her back'], 'open-models': ['Open the models folder'], 'open-reactions': ['Her reactions file'], rescan: ['Look again'], restart: ['Restart her'], quit: ['Quit'],
  'open-settings': ['Settings file'], 'open-pictures': ['Pictures'], credits: ['Credits'], 'reset-all': ['Reset everything'],
};

// --- little helpers ---
function h(tag, props = {}, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (v === undefined || v === null) continue;
    if (k === 'class') e.className = v;
    else if (k === 't') e.dataset.t = v;                      // its name for the tests (probe)
    else if (k.startsWith('on')) e.addEventListener(k.slice(2), v);
    else if (k in e) e[k] = v;
    else e.setAttribute(k, v);
  }
  for (const c of kids.flat()) if (c !== null && c !== undefined && c !== false) e.append(c);
  return e;
}
function icon(name) {
  const NS = 'http://www.w3.org/2000/svg', s = document.createElementNS(NS, 'svg'), p = document.createElementNS(NS, 'path');
  s.setAttribute('viewBox', '0 0 20 20'); s.setAttribute('class', 'ic'); s.setAttribute('aria-hidden', 'true');
  p.setAttribute('d', ICONS[name]); s.append(p);
  return s;
}
// a length of time, roughly, as you would say it
function span(s) {
  s = Math.max(0, Math.round(s));
  return s < 60 ? `${s} s` : s < 3600 ? `${Math.floor(s / 60)} min` : `${Math.floor(s / 3600)} h ${Math.floor((s % 3600) / 60)} min`;
}
// one of her senses' events as a sentence
function happened(e) {
  const v = e.value;
  switch (e.what) {
    case 'app': return (v === null ? 'No window' : `In ${v}`) + (e.before ? `, after ${span(e.before_s)} in ${e.before}` : '');
    case 'opened': case 'closed': return `${v} ${e.what}`;
    case 'workspace': return `Workspace ${v}`;
    case 'away': return v ? 'You went away' : `You are back after ${span(e.gone_s)}`;
    case 'charger': return `Charger ${v ? 'in' : 'out'} (${e.percent} %)`;
    case 'battery': return `The battery is ${v} (${e.percent} %)`;
    case 'heat': return v ? `The processor is hot (${e.temp} °C)` : `The processor has cooled down (${e.temp} °C)`;
    case 'time': return `It is ${v} now`;
    case 'media': return `${e.app}: ${v}`;
    case 'song': return `${v} plays another song`;
    case 'notification': return `A notification from ${v}${e.count > 1 ? ` (and ${e.count - 1} more)` : ''}${e.urgency === 2 ? ', urgent' : ''}`;
    default: return `${e.what}`;
  }
}
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const same = (a, b) => (Array.isArray(a) ? Array.isArray(b) && a.length === b.length && a.every((x, i) => x === b[i]) : a === b);
const decimals = (step) => (String(step).split('.')[1] || '').length;
function toHsv(hex) {
  const m = /^#?([0-9a-f]{6})$/i.exec(hex || ''), n = m ? parseInt(m[1], 16) : 0xffffff;
  const r = (n >> 16) / 255, g = ((n >> 8) & 255) / 255, b = (n & 255) / 255, v = Math.max(r, g, b), d = v - Math.min(r, g, b);
  const a = !d ? 0 : v === r ? ((g - b) / d + 6) % 6 : v === g ? (b - r) / d + 2 : (r - g) / d + 4;
  return [a * 60, v ? d / v : 0, v];
}
function toHex(a, s, v) {
  const f = (n) => { const k = (n + a / 60) % 6; return Math.round((v - v * s * Math.max(0, Math.min(k, 4 - k, 1))) * 255).toString(16).padStart(2, '0'); };
  return `#${f(5)}${f(3)}${f(1)}`;
}

export class Panel {
  // c: { send(type, data), settings(), preview(), world, box() her box {x, y, width, height}, head() [x, y] or null,
  //      held(), power() {ac, full}, model() {name, tris}, wearing() path, portrait(path), opened(), closed() }
  constructor(c) {
    this.c = c;
    this.open = false; this.tab = 'quick'; this.desc = null; this.state = {}; this.models = null; this.suggestions = {};
    this.pending = new Map();                    // 'section.key' -> value you chose that the host hasn't confirmed yet
    this.rows = [];                              // the rows on view: { key, update(), busy() }
    this.at = [0, 0]; this.side = 1; this.moved = false; this.hot = false; this.sent = ''; this.query = '';
    this.livings = [];
    this.build();
  }

  // --- the frame: header, rail, page, footer ---
  build() {
    this.el = h('section', { id: 'panel', hidden: true, role: 'dialog' });
    this.title = h('b', {}, 'Alice'); this.sub = h('span', {});
    this.search = h('input', { type: 'text', class: 'find', placeholder: 'Find a setting', spellcheck: false, t: 'search',
      oninput: () => { this.query = this.search.value.trim().toLowerCase(); this.draw(); } });
    this.find = h('label', { class: 'findbox' }, icon('find'), this.search);
    this.head = h('header', { t: 'head' }, h('div', { class: 'who' }, this.title, this.sub), this.find,
      h('button', { class: 'x', title: 'Close (Esc)', t: 'close', onclick: () => this.close() }, icon('close')));
    this.rail = h('nav', {});
    this.page = h('div', { class: 'page', tabIndex: -1 });
    this.toast = h('span', { class: 'toast' });
    this.undoBtn = h('button', { class: 'link', hidden: true, t: 'undo', onclick: () => this.undo() }, 'Undo');
    this.resetBtn = h('button', { class: 'link', t: 'reset-tab', onclick: () => this.resetTab() }, 'Reset this tab');
    this.tail = h('i', { class: 'tail' });
    this.deepBtn = h('button', { class: 'link', t: 'advanced', onclick: () => this.go(this.deep || 'models') }, 'Advanced…');
    this.foot = h('footer', {}, this.toast, this.undoBtn, this.resetBtn, this.deepBtn);
    this.card = h('div', { class: 'card' }, this.head, h('div', { class: 'mid' }, this.rail, this.page), this.foot);
    this.el.append(this.tail, this.card);
    document.body.append(this.el);
    // drag it by its header
    this.head.addEventListener('pointerdown', (e) => {
      if (e.button !== 0 || e.target.closest('input, button, label')) return;
      const from = [e.clientX - this.at[0], e.clientY - this.at[1]];
      this.head.setPointerCapture(e.pointerId); this.el.classList.add('moving'); this.moved = true;
      const move = (m) => this.put(m.clientX - from[0], m.clientY - from[1]);
      const up = () => { this.head.removeEventListener('pointermove', move); this.head.removeEventListener('pointerup', up); this.head.removeEventListener('pointercancel', up); this.el.classList.remove('moving'); };
      this.head.addEventListener('pointermove', move); this.head.addEventListener('pointerup', up); this.head.addEventListener('pointercancel', up);
    });
    this.el.addEventListener('pointerenter', () => { this.hot = true; });
    this.el.addEventListener('pointerleave', () => { this.hot = false; });
    // a click beside an open list closes it
    this.el.addEventListener('pointerdown', (e) => { if (this.pop && !this.pop.el.contains(e.target) && !this.pop.by.contains(e.target)) this.closePop(); });
    addEventListener('keydown', (e) => {
      if (!this.open || e.key !== 'Escape' || e.isComposing) return;
      e.preventDefault();
      if (this.pop) this.closePop(true); else if (!(this.editing && this.editing())) this.close();
    });
  }

  // --- open and close ---
  show(m) {
    this.desc = m.panel; this.state = m.state || {};
    this.about = new Map();                      // 'section.key' -> its row description
    for (const t of this.desc.tabs) for (const g of t.groups) for (const r of g.rows) if (r.key && !this.about.has(r.key)) this.about.set(r.key, r);
    if (m.tab && this.desc.tabs.some((t) => t.id === m.tab)) { this.tab = m.tab; this.search.value = this.query = ''; }
    this.rail.replaceChildren(...this.desc.tabs.map((t) => h('button', { t: `tab:${t.id}`, 'data-tab': t.id, onclick: () => this.go(t.id) }, icon(ICONS[t.id] ? t.id : 'system'), h('span', {}, t.title))));
    const was = this.open;
    this.open = true; this.moved = false; this.root = m.root;
    this.theme(); this.draw();
    clearTimeout(this.hiding);
    this.el.hidden = false;
    if (!was) this.c.send('panel', { open: true });          // (before its rectangle: the host takes none while it is closed)
    this.place(true);
    if (!was) { this.el.classList.remove('in'); void this.el.offsetWidth; this.el.classList.add('in'); this.c.opened(); }
  }

  close() {
    if (!this.open) return;
    this.open = false; this.hot = false; this.closePop();
    if (this.el.contains(document.activeElement)) document.activeElement.blur();
    for (const r of this.rows) r.leave?.();
    this.el.classList.remove('in');
    this.c.send('panel', { open: false });       // the host gives back the keyboard and the clicks at once
    this.sent = '';
    this.sndLib = null; this.sndLibAsked = false;  // (your sound library: read again next time)
    this.hiding = setTimeout(() => { this.el.hidden = true; this.page.replaceChildren(); this.rows = []; this.livings = []; this.awareEl = this.aware = null; }, 160);
    this.c.closed();
  }

  go(tab) { if (tab !== 'quick') this.deep = tab; this.tab = tab; this.search.value = this.query = ''; this.draw(); this.place(!this.moved); this.fit(); }
  // the short page it opens with: no tabs, no search, only as high as its rows
  get short() { return this.tab === 'quick' && !this.query; }
  fit() { if (this.at) this.put(...this.at); }

  // --- where it is: beside her, on the side with room, inside the screen; where you put it once you dragged it ---
  size() {
    const most = Math.min(this.short ? MAXH + 90 : MAXH, this.c.world.h - (this.c.world.top || 0) - 2 * EDGE), w = Math.min(this.short ? SHORT : W, this.c.world.w - 2 * EDGE);
    if (!this.short || this.el.hidden) return [w, most];
    if (!this.tall) {                                                                    // (measured once for each drawing of the page)
      const was = this.el.style.height;
      this.el.style.width = `${w}px`; this.el.style.height = '120px';                    // smaller than its rows: scrollHeight is theirs
      this.tall = this.page.scrollHeight + this.head.offsetHeight + this.foot.offsetHeight + 2;
      this.el.style.height = was;
    }
    return [w, Math.min(most, this.tall)];
  }
  place(force = false) {
    if (!this.open || (this.moved && !force)) return;
    const b = this.c.box(), [w, ht] = this.size(), sw = this.c.world.w;
    // (room for her arms: her box is as wide as her pose just now, and the next pose may be wider)
    const mid = b.x + b.width / 2, arm = Math.max(b.width / 2, this.c.height() * 0.28), right = mid + arm + GAP, left = mid - arm - GAP - w;
    const fits = { 1: right + w <= sw - EDGE, [-1]: left >= EDGE };
    if (!fits[this.side]) this.side = fits[-this.side] ? -this.side : sw - b.x - b.width >= b.x ? 1 : -1;
    else if (force && fits[1] && fits[-1]) this.side = sw - b.x - b.width >= b.x ? 1 : -1;
    const head = this.c.head();
    this.put(this.side > 0 ? right : left, (head ? head[1] : b.y) - ht * 0.3);
  }
  put(x, y) {
    const [w, ht] = this.size(), top = (this.c.world.top || 0) + EDGE;
    x = Math.round(clamp(x, EDGE, Math.max(EDGE, this.c.world.w - w - EDGE)));
    y = Math.round(clamp(y, top, Math.max(top, this.c.world.h - ht - EDGE)));
    this.at = [x, y];
    this.el.style.width = `${w}px`; this.el.style.height = `${ht}px`;
    this.el.style.transform = `translate(${x}px, ${y}px)`;
    this.point();
    const r = { x, y, width: w, height: ht }, k = JSON.stringify(r);
    if (k !== this.sent && this.open) { this.sent = k; this.c.send('panelrect', r); }
  }
  // the little tail points at her head while she is right beside it
  point() {
    const b = this.c.box(), head = this.c.head(), [w, ht] = this.size(), [x, y] = this.at;
    const toRight = b.x + b.width / 2 > x + w / 2, gap = toRight ? b.x - (x + w) : x - (b.x + b.width);
    const ty = head ? head[1] - y : -1, on = gap > 4 && gap < 60 && ty > 30 && ty < ht - 40;
    this.tail.hidden = !on;
    if (on) { this.tail.classList.toggle('r', toRight); this.tail.style.transform = `translateY(${Math.round(ty)}px)`; }
  }
  // Once a second and after a drag. It only moves when she really is under it or has left it behind, never while the
  // pointer is on it, and never once you put it somewhere yourself.
  follow() {
    if (!this.open) return;
    const [w, ht] = this.size();
    this.put(...this.at);                        // (the bar or the screen changed)
    if (this.moved || this.hot || this.pop || this.c.held()) return;
    const b = this.c.box(), [x, y] = this.at;
    const over = Math.min(b.x + b.width, x + w) - Math.max(b.x, x) > 12 && Math.min(b.y + b.height, y + ht) - Math.max(b.y, y) > 12;
    const gap = Math.max(b.x - (x + w), x - (b.x + b.width));
    if (over || gap > 140) this.place();
  }
  rect() { return this.open ? { x: this.at[0], y: this.at[1], width: this.size()[0], height: this.size()[1] } : null; }
  owns(e) { return this.open && this.el.contains(e.target); }

  // --- values ---
  get(key) {
    if (this.pending.has(key)) return this.pending.get(key);
    const [s, k] = key.split('.');
    return this.c.settings()[s]?.[k];
  }
  def(key) { const [s, k] = key.split('.'); return this.desc.defaults[s]?.[k]; }
  // The settings from the host with what you are changing right now on top (a slider never jumps back while you hold it).
  overlay(settings) {
    for (const [key, v] of this.pending) {
      const [s, k] = key.split('.');
      if (!settings[s]) continue;
      if (same(settings[s][k], v)) this.pending.delete(key); else settings = { ...settings, [s]: { ...settings[s], [k]: v } };
    }
    return settings;
  }
  try(key, v) {                                  // preview: she shows it, nothing is saved yet
    this.pending.set(key, v); this.sync(key);
    this.soon ||= requestAnimationFrame(() => { this.soon = 0; this.c.preview(); });
  }
  save(key, v, show) {
    if (!show && !this.pending.has(key) && same(this.get(key), v)) return;
    this.pending.set(key, v); this.sync(key);
    const [section, k] = key.split('.');
    this.c.send('set', { section, key: k, value: v, show });
    this.c.preview();
  }
  saveMany(values, said) {                       // { key: value }, with Undo
    const before = {}, changes = [];
    for (const [key, v] of Object.entries(values)) {
      if (same(this.get(key), v)) continue;
      before[key] = this.get(key); this.pending.set(key, v); changes.push([...key.split('.'), v]);
    }
    if (!changes.length) { this.say('Nothing to change.'); return; }
    this.c.send('set-many', { changes }); this.sync(); this.c.preview();
    this.say(`${said} (${changes.length} ${changes.length === 1 ? 'setting' : 'settings'})`, { undo: before });
  }
  undo() {
    const b = this.undoing, again = this.redo; if (!b) return;
    this.undoing = null; this.saveMany(b, again ? 'Done again' : 'Undone');
    this.redo = !again; this.undoBtn.textContent = again ? 'Undo' : 'Redo';
  }
  refused(m) {                                   // the host could not save it: back to what is in the file
    for (const key of m.keys || []) this.pending.delete(key);
    this.say(m.text, { bad: true }); this.sync();
  }
  // new settings from the host (your change, a menu, or the file edited by hand)
  settings() { if (this.open) { this.theme(); this.sync(); } }
  sync(key) { for (const r of this.rows) if (!key || r.key === key || r.any) r.update(); }

  resetTab() {
    const t = this.desc.tabs.find((x) => x.id === this.tab), out = {};
    for (const g of t.groups) for (const r of g.rows) if (r.key) out[r.key] = r.default;
    this.saveMany(out, `${t.title}: back to how it came`);
  }
  resetAll() {
    const out = {};
    for (const [s, ks] of Object.entries(this.desc.defaults)) for (const [k, v] of Object.entries(ks)) if (`${s}.${k}` !== 'avatar.model') out[`${s}.${k}`] = v;
    this.saveMany(out, 'Everything is back to how it came; she keeps her model');
  }

  say(text, { undo = null, bad = false } = {}) {
    this.toast.textContent = text; this.toast.classList.toggle('bad', bad);
    this.undoing = undo; this.undoBtn.hidden = !undo; this.redo = false; this.undoBtn.textContent = 'Undo';
    clearTimeout(this.saying);
    this.saying = setTimeout(() => { this.toast.textContent = ''; this.undoBtn.hidden = true; this.undoing = null; }, undo ? 15000 : bad ? 8000 : 4000);
  }

  theme() {
    const s = this.c.settings(), P = { theme: 'dark', hue: 325, saturation: 1, ...s.panel };
    for (const k of Object.keys(P)) if (this.pending.has(`panel.${k}`)) P[k] = this.pending.get(`panel.${k}`);
    this.el.classList.toggle('light', P.theme === 'light');
    this.el.style.setProperty('--h', P.hue); this.el.style.setProperty('--s', P.saturation);
  }

  // --- the page: a tab, or what you searched for ---
  draw() {
    this.closePop(); this.tall = 0;
    for (const r of this.rows) r.leave?.();
    this.rows = []; this.livings = []; this.awareEl = null; this.editing = null;
    const out = [];
    if (this.query) {
      const words = this.query.split(/\s+/), seen = new Set();
      for (const t of this.desc.tabs) {
        const hits = [];
        for (const g of t.groups) for (const r of g.rows) {
          if (!r.key || seen.has(r.key)) continue;
          const text = `${r.label} ${r.note || ''} ${r.key.replace(/[._]/g, ' ')} ${r.key} ${g.title || ''} ${t.title}`.toLowerCase();
          if (words.every((w) => text.includes(w))) { seen.add(r.key); hits.push(r.label ? r : { ...r, label: g.title }); }
        }
        if (hits.length) out.push(this.group(t.title, hits));
      }
      if (!out.length) out.push(h('p', { class: 'none' }, `No setting has “${this.search.value.trim()}” in its name.`));
    } else {
      const t = this.desc.tabs.find((x) => x.id === this.tab) || this.desc.tabs[0];
      if (!this.short) out.push(h('h2', {}, t.title), h('p', { class: 'lead' }, t.note));
      for (const g of t.groups) out.push(this.group(g.title, g.rows));
    }
    for (const b of this.rail.children) b.classList.toggle('on', !this.query && b.dataset.tab === this.tab);
    const resets = !this.query && this.desc.tabs.find((x) => x.id === this.tab)?.groups.some((g) => g.rows.some((r) => r.key));
    this.rail.hidden = this.find.hidden = this.short; this.deepBtn.hidden = !this.short;
    this.resetBtn.hidden = !resets || this.short;
    this.page.replaceChildren(...out); this.page.scrollTop = 0;
    this.live();
  }
  group(title, rows) {
    return h('div', { class: 'group' }, title && h('h3', {}, title), rows.map((r) => this.row(r)));
  }

  row(r) {
    const make = { switch: 'asSwitch', slider: 'asSlider', hue: 'asSlider', choice: 'asChoice', clip: 'asClip', color: 'asColor', list: 'asList', text: 'asText' }[r.kind];
    if (!make) return { buttons: () => this.asButtons(r), models: () => this.asModels(), preset: () => this.asPreset(r), live: () => this.asLive(), aware: () => this.asAware(), timers: () => this.asTimers(), did: () => this.asDid(), state: () => this.asState(r), sound_actions: () => this.asSoundActions(r) }[r.kind]();
    const ctl = this[make](r);                   // { el, update(), wide, leave() }
    const back = h('button', { class: 'back', title: 'Back to how it came', t: `reset:${r.key}`, onclick: () => {
      const was = this.get(r.key); this.save(r.key, r.default); this.say(`${r.label || 'List'}: back to how it came`, { undo: { [r.key]: was } }); } }, icon('reset'));
    const text = h('div', { class: 'text' }, r.label && h('span', { class: 'name' }, r.label, r.restart && h('em', {}, 'after a restart')), r.note && h('small', {}, r.note));
    const el = h('div', { class: `row k-${r.kind}${ctl.wide ? ' wide' : ''}`, t: `row:${r.key}` }, text, ctl.el, back);
    const one = { key: r.key, leave: ctl.leave, update: () => { el.classList.toggle('changed', !same(this.get(r.key), r.default)); ctl.update(); } };
    this.rows.push(one); one.update();
    return el;
  }

  asSwitch(r) {
    const b = h('button', { class: 'switch', role: 'switch', t: `switch:${r.key}`, 'aria-label': r.label, onclick: () => this.save(r.key, !this.get(r.key)) }, h('i', {}));
    return { el: b, update: () => b.setAttribute('aria-checked', String(!!this.get(r.key))) };
  }

  // a slider with its value beside it; click the value to type one
  asSlider(r) {
    const steps = r.steps, dec = decimals(r.step ?? 1), k = r.scale || 1;
    const range = h('input', { type: 'range', t: `slider:${r.key}`, 'aria-label': r.label });
    const box = h('input', { type: 'text', class: 'value', t: `value:${r.key}`, spellcheck: false });
    const unit = h('span', { class: 'unit' }, r.unit || '');
    let list = steps, dragging = false, typing = false, fresh = false;
    const setup = (v) => {                       // (a value from the file outside the usual range widens it)
      if (steps) { list = steps.includes(v) ? steps : [...steps, v].sort((a, b) => a - b); range.min = 0; range.max = list.length - 1; range.step = 1; } else { range.min = Math.min(r.min, v); range.max = Math.max(r.max, v); range.step = r.step; }
    };
    const read = () => { const v = +range.value; return steps ? list[v] : +v.toFixed(4); };
    const words = (v) => r.names?.[String(v)] ?? String(+(v * k).toFixed(Math.max(0, dec - Math.round(Math.log10(k)))));
    const paint = (v) => {
      const a = +range.min, b = +range.max, p = steps ? list.indexOf(v) : v;
      range.style.setProperty('--p', String(b > a ? (p - a) / (b - a) : 0));
      if (!typing) { box.value = words(v); unit.hidden = r.names?.[String(v)] !== undefined; }
    };
    const update = () => { const v = this.get(r.key); if (typeof v !== 'number') return; if (!dragging) { setup(v); range.value = steps ? list.indexOf(v) : v; } paint(v); };
    range.addEventListener('input', () => { dragging = true; this.try(r.key, read()); });
    range.addEventListener('change', () => { const v = read(); dragging = false; this.save(r.key, v); });
    box.addEventListener('focus', () => { typing = true; unit.hidden = false; box.value = String(+(this.get(r.key) * k).toFixed(4)); box.select(); fresh = true; this.editing = () => { typing = false; box.blur(); update(); return true; }; });
    // (letting go of the button would put the caret there and drop the selection: what you type replaces the value)
    box.addEventListener('mouseup', (e) => { if (fresh) { e.preventDefault(); box.select(); fresh = false; } });
    const done = () => {
      if (!typing) return;
      typing = false; this.editing = null;
      const n = parseFloat(box.value.replace(',', '.')) / k;
      if (Number.isFinite(n)) {
        let v = clamp(n, steps ? steps[0] : r.min, steps ? steps[steps.length - 1] : r.max);
        if (r.whole || steps) v = Math.round(v);
        this.save(r.key, +v.toFixed(4));
      }
      update();
    };
    box.addEventListener('blur', done);
    box.addEventListener('keydown', (e) => { if (e.key === 'Enter') box.blur(); });
    const el = h('div', { class: 'slide' }, h('div', { class: 'bar' }, range, r.ends && h('div', { class: 'ends' }, r.ends.map((x) => h('span', {}, x)))), h('label', { class: 'num' }, box, unit));
    return { el, update, leave: () => { if (dragging) { dragging = false; this.save(r.key, read()); } done(); } };
  }

  asChoice(r) {
    if (r.choices.length > 4) return this.asClip(r);
    const bs = r.choices.map((c) => h('button', { t: `choice:${r.key}:${c.value}`, onclick: () => this.save(r.key, c.value, r.show) }, c.label));
    return { el: h('div', { class: 'seg' }, bs), wide: r.choices.length > 2 || !!r.note || r.restart, update: () => { const v = this.get(r.key); bs.forEach((b, i) => b.classList.toggle('on', same(r.choices[i].value, v))); } };
  }

  // a list to pick from; for clips also a button that shows the picked one again
  asClip(r) {
    const name = h('span', {}), b = h('button', { class: 'drop', t: `drop:${r.key}`, onclick: () => this.openPop(b, r.choices, this.get(r.key), (v) => this.save(r.key, v, r.show)) }, name, icon('down'));
    const again = r.kind === 'clip' && r.show && h('button', { class: 'again', title: 'Show me', t: `show:${r.key}`, onclick: () => this.c.send('panel-do', { name: 'show', what: r.show }) }, icon('play'));
    return { el: h('div', { class: 'pick' }, b, again), update: () => { const v = this.get(r.key), c = r.choices.find((x) => same(x.value, v)); name.textContent = c ? c.label : `${v}`; } };
  }

  asColor(r) {
    let [hu, sa, va] = toHsv(this.get(r.key)), holding = false;
    const now = () => toHex(hu, sa, va);
    const bar = (cls, max, get, set) => {
      const i = h('input', { type: 'range', class: cls, min: 0, max, step: max / 200, t: `${cls}:${r.key}`, 'aria-label': cls === 'huebar' ? 'Colour' : 'Strength' });
      i.addEventListener('input', () => { holding = true; set(+i.value); this.try(r.key, now()); });
      i.addEventListener('change', () => { holding = false; this.save(r.key, now()); });
      i.read = () => { i.value = get(); i.style.setProperty('--p', String(get() / max)); };
      return i;
    };
    const a = bar('huebar', 360, () => hu, (v) => { hu = v; if (sa < 0.02) sa = 0.35; }), b = bar('satbar', 1, () => sa, (v) => { sa = v; });
    const dots = (r.swatches || []).map((c) => { const d = h('button', { class: 'dot', title: c, t: `swatch:${c}`, onclick: () => this.save(r.key, c) }); d.style.background = c; return d; });
    const hex = h('input', { type: 'text', class: 'value hex', maxLength: 7, spellcheck: false, t: `value:${r.key}` });
    hex.addEventListener('change', () => { const m = /^#?([0-9a-f]{6})$/i.exec(hex.value.trim()); if (m) this.save(r.key, `#${m[1].toLowerCase()}`); else { this.say('A colour looks like #ffe8d0.', { bad: true }); hex.value = this.get(r.key); } });
    hex.addEventListener('keydown', (e) => { if (e.key === 'Enter') hex.blur(); });
    const el = h('div', { class: 'color' }, h('div', { class: 'dots' }, dots, hex), a, b);
    const update = () => {
      const v = this.get(r.key), n = toHsv(v);
      if (!holding && now() !== String(v).toLowerCase()) { if (n[1] > 0.005) hu = n[0]; sa = n[1]; va = n[2]; }
      a.read(); b.read(); el.style.setProperty('--c', v); el.style.setProperty('--hue', String(Math.round(hu)));
      if (document.activeElement !== hex) hex.value = v;
      dots.forEach((d, i) => d.classList.toggle('on', r.swatches[i] === String(v).toLowerCase()));
    };
    return { el, wide: true, update };
  }

  asText(r) {
    const i = h('input', { type: 'text', class: 'line', placeholder: r.placeholder || '', spellcheck: false, t: `text:${r.key}` });
    const save = () => this.save(r.key, i.value.trim());
    i.addEventListener('change', save);
    i.addEventListener('keydown', (e) => { if (e.key === 'Enter') i.blur(); });
    return { el: i, update: () => { if (document.activeElement !== i) i.value = this.get(r.key) ?? ''; } };
  }

  // a list of words: chips to take away, a field to add one, and what the host suggests (apps playing or open now)
  asList(r) {
    const chips = h('div', { class: 'chips' }), hints = h('div', { class: 'hints' });
    const add = (w) => { w = w.trim(); const v = this.get(r.key); if (w && !v.includes(w)) this.save(r.key, [...v, w]); };
    const field = h('input', { type: 'text', class: 'line', placeholder: 'Add …', spellcheck: false, t: `add:${r.key}` });
    field.addEventListener('keydown', (e) => { if (e.key === 'Enter') { add(field.value); field.value = ''; } });
    let drawn = '';
    const update = () => {
      const v = this.get(r.key) || [], k = JSON.stringify(v);
      if (k !== drawn) {
        drawn = k;
        chips.replaceChildren(...v.map((w) => h('span', { class: 'chip', title: w }, h('b', {}, w), h('button', { title: 'Take it off', t: `take:${r.key}:${w}`, onclick: () => this.save(r.key, this.get(r.key).filter((x) => x !== w)) }, icon('close')))));
        if (!v.length) chips.append(h('small', {}, 'Nothing here.'));
      }
      // (a suggestion goes in as a pattern that means exactly that name)
      const s = (this.suggestions[r.suggest] || []).map((w) => [w, w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')]).filter(([w, p]) => !v.some((x) => { try { return new RegExp(`^(?:${x})$`, 'i').test(w); } catch { return x === p; } }));
      hints.replaceChildren(...(s.length ? [h('small', {}, `${r.hint}:`), ...s.map(([w, p]) => h('button', { class: 'hint', t: `hint:${w}`, onclick: () => add(p) }, `+ ${w}`))] : []));
    };
    if (r.suggest) this.c.send('panel-do', { name: 'suggest', what: r.suggest });
    return { el: h('div', { class: 'list' }, chips, field, hints), wide: true, update };
  }

  asButtons(r) {
    const bs = r.names.map((n) => {
      const [label, state, on] = BUTTONS[n] || [n], b = h('button', { class: `btn${n === 'reset-all' || n === 'quit' ? ' careful' : ''}`, t: `button:${n}` }, label);
      let sure = 0;
      b.addEventListener('click', () => {
        if (n === 'reset-all' || n === 'quit') {             // these two ask once more
          if (performance.now() > sure) { sure = performance.now() + 4000; b.textContent = n === 'quit' ? 'Really quit?' : 'Really? Click again'; b.classList.add('sure'); setTimeout(() => { b.textContent = label; b.classList.remove('sure'); }, 4000); return; }
          sure = 0; b.textContent = label; b.classList.remove('sure');
          if (n === 'reset-all') { this.resetAll(); return; }
        }
        this.c.send('panel-do', { name: n });
        if (n === 'rescan') { this.models = null; this.c.send('panel-do', { name: 'models' }); this.say('Looking through models/ …'); }
      });
      this.rows.push({ any: true, update: () => { if (state) { b.classList.toggle('on', !!this.state[state]); b.textContent = this.state[state] ? on : label; } } });
      return b;
    });
    const el = h('div', { class: 'btns' }, bs);
    this.sync();
    return el;
  }

  // something the host knows that is not a setting (start with the desktop)
  asState(r) {
    const b = h('button', { class: 'switch', role: 'switch', t: `state:${r.state}`, 'aria-label': r.label, onclick: () => this.c.send('panel-do', { name: r.do }) }, h('i', {}));
    const one = { any: true, update: () => b.setAttribute('aria-checked', String(!!this.state[r.state])) };
    this.rows.push(one); one.update();
    return h('div', { class: 'row' }, h('div', { class: 'text' }, h('span', { class: 'name' }, r.label), h('small', {}, r.note)), b, h('span', { class: 'back' }));
  }

  asPreset(r) {
    const bs = r.presets.map((p) => h('button', { t: `preset:${p.id}`, onclick: () => this.saveMany(p.values, `Frame rate: ${p.label}`) }, p.label));
    const own = h('small', { class: 'own' }, 'Your own mix right now.');
    const one = { any: true, update: () => { let hit = false; r.presets.forEach((p, i) => { const on = Object.entries(p.values).every(([k, v]) => this.get(k) === v); hit ||= on; bs[i].classList.toggle('on', on); }); own.hidden = hit; } };
    this.rows.push(one); one.update();
    return h('div', { class: 'row wide' }, h('div', { class: 'text' }, h('span', { class: 'name' }, r.label), h('small', {}, r.note), own), h('div', { class: 'seg' }, bs), h('span', { class: 'back' }));
  }

  // what she notices right now (app/alice/senses.py view()): sent by the host only while this is on the screen
  asAware() {
    this.awareEl = h('div', { class: 'aware', t: 'aware' });
    this.c.send('panel-do', { name: 'aware', what: 'on' });
    this.rows.push({ any: true, update() {}, leave: () => { this.aware = null; this.c.send('panel-do', { name: 'aware', what: 'off' }); } });
    this.paintAware();
    return this.awareEl;
  }
  setAware(m) { this.aware = m; this.paintAware(); }

  // alarms, timers, a focus session (the host's timers.py): what is set, with a countdown, and new ones
  asTimers() {
    const list = h('div', { class: 'aware', t: 'timers' });
    const mins = h('input', { type: 'number', min: 1, max: 1440, value: 5, class: 'num', t: 'timer:minutes' });
    const clock = h('input', { type: 'time', value: '07:30', t: 'alarm:at' });
    const focus = h('button', { class: 'btn', t: 'button:focus', onclick: () => this.c.send('panel-do', { name: 'focus' }) }, 'Start a focus session');
    const two = (n) => String(n).padStart(2, '0');
    const left = (s) => { s = Math.max(0, Math.round(s)); const hh = Math.floor(s / 3600), mm = Math.floor((s % 3600) / 60); return hh ? `${hh}:${two(mm)}:${two(s % 60)}` : `${mm}:${two(s % 60)}`; };
    const what = (x) => x.kind === 'alarm' ? `Alarm at ${x.clock}` : x.kind === 'timer' ? `Timer, rings at ${x.at}` :
      `Focus: ${x.phase === 'work' ? 'work' : 'a break'}, round ${x.round} of ${x.rounds}`;
    const paint = () => {
      const m = this.timers || { items: [] }, age = (performance.now() - (this.timersAt || 0)) / 1000;
      const rows = m.items.map((x) => h('div', { class: 'now', t: `timer:${x.id}` }, h('span', {}, { alarm: 'Alarm', timer: 'Timer', focus: 'Focus' }[x.kind]),
        h('div', {}, h('b', {}, left(x.left - age)), h('small', {}, what(x))),
        h('button', { class: 'btn', t: `cancel:${x.id}`, onclick: () => this.c.send('panel-do', { name: 'cancel', what: x.id }) }, 'Cancel')));
      const ring = m.ringing && h('button', { class: 'btn careful', t: 'button:dismiss', onclick: () => this.c.send('panel-do', { name: 'dismiss' }) }, 'Stop the alarm');
      list.replaceChildren(...[ring, ...rows].filter(Boolean), ...(rows.length || ring ? [] : [h('small', {}, 'Nothing is set.')]));
      focus.textContent = m.items.some((x) => x.kind === 'focus') ? 'Stop the focus session' : 'Start a focus session';
    };
    const tick = setInterval(paint, 1000);
    this.rows.push({ any: true, update() {}, leave: () => { clearInterval(tick); this.paintTimers = null; } });
    this.paintTimers = paint; paint();
    this.c.send('panel-do', { name: 'timers' });           // (the host sends what is set now)
    const start = h('div', { class: 'row wide' }, h('div', { class: 'text' }, h('span', { class: 'name' }, 'New'), h('small', {}, 'A timer of so many minutes, an alarm at a time (the next time the clock shows it).')),
      h('div', { class: 'seg' }, mins, h('button', { class: 'btn', t: 'button:timer', onclick: () => this.c.send('panel-do', { name: 'timer', what: String(mins.value) }) }, 'Start a timer'),
        clock, h('button', { class: 'btn', t: 'button:alarm', onclick: () => this.c.send('panel-do', { name: 'alarm', what: clock.value }) }, 'Set the alarm'), focus));
    return h('div', {}, list, start);
  }
  // what she did on the computer, and the apps she knows you like (the host's parts/control.py)
  asDid() {
    const box = h('div', { class: 'aware', t: 'did' }), ask = (what) => this.c.send('panel-do', { name: 'did', what });
    this.paintDid = (m) => {
      const days = (t) => (t.slice(0, 10) === new Date().toLocaleDateString('sv') ? t.slice(11, 16) : t.slice(5, 16));
      box.replaceChildren(
        h('div', { class: 'now' }, h('span', {}, 'Works now'), h('div', {}, h('b', {}, m.key || 'no stop key'), h('small', {}, 'then 5 min quiet'))),
        ...m.apps.map((a) => h('div', { class: 'now', t: `app:${a.id}` }, h('span', {}, 'You like'), h('div', {}, h('b', {}, a.name), h('small', {}, a.hour === null ? '' : `usually around ${a.hour}:00`)),
          h('button', { class: 'btn', title: 'She forgets that you use it', onclick: () => ask(`forget ${a.id}`) }, 'Forget'))),
        h('div', { class: 'lately' }, m.list.length ? m.list.map((x) => h('div', { class: 'past' }, h('small', {}, days(x.t)), h('span', { style: 'white-space: normal' }, x.what), h('small', {}, x.why))) : h('small', {}, 'She has not done anything yet.')),
        ...(m.list.length ? [h('div', {}, h('button', { class: 'btn', t: 'button:did-clear', onclick: () => ask('clear') }, 'Clear this list'))] : []));
    };
    this.rows.push({ any: true, update() {}, leave: () => { this.paintDid = null; } });
    ask('show');
    return box;
  }
  setDid(m) { this.paintDid?.(m); }
  setTimers(m) { this.timers = m; this.timersAt = performance.now(); this.paintTimers?.(); }
  // --- the Sound tab: one row per action (the host's sound_choices.toml, saved at once); Edit opens a drawer, one at a time ---
  asSoundActions(r) {
    if (!this.sndAsk) { this.sndAsk = true; queueMicrotask(() => { this.sndAsk = false; this.c.send('panel-do', { name: 'sound-actions' }); }); }
    const rows = r.actions.map(([k, label]) => this.soundRow(k, label));
    this.rows.push({ any: true, update: () => rows.forEach((x) => x.update()), leave: () => rows.forEach((x) => x.leave()) });
    rows.forEach((x) => x.update());
    return h('div', { class: 'sacts', t: `sound:${r.actions[0][0]}` }, rows.map((x) => x.el));
  }
  setSound(m) {
    if (this.sndLib && this.sndLib.packName !== m.pack) this.sndLib = null;      // another pack: "This pack" differs
    this.snd = m; this.sync();
  }
  setSoundLib(m) {
    this.sndHome = m.home; this.sndLibAsked = false;
    for (const x of m.files) x.hay = `${x.name} ${x.folder} ${x.label}`.toLowerCase();
    this.sndLib = { files: m.files, pack: new Set(m.pack_src || []), packName: m.pack, root: m.root };
    this.sync();
  }
  wantSoundLib() {                               // read once per opening of the panel
    if (!this.sndLib && !this.sndLibAsked) { this.sndLibAsked = true; this.c.send('panel-do', { name: 'sound-library' }); }
  }
  sndNorm(p) { const H = this.sndHome; return H && p.startsWith(`${H}/`) ? `~${p.slice(H.length)}` : p; }
  sndName(p) {
    const x = this.sndLib?.files.find((f) => f.path === this.sndNorm(p));
    return this.snd?.labels?.[p] || x?.label || p.split('/').pop().replace(/\.[^.]+$/, '');
  }
  sndListen(p) { this.c.send('panel-do', { name: 'sound-preview', what: p }); }

  soundRow(k, label) {
    const MODES = [['off', 'Off'], ['voice', 'Voice'], ['effect', 'Effect'], ['both', 'Both']];
    const act = () => this.snd?.actions?.[k];
    const set = (fields) => {                    // (shown at once; the host saves it and sends the actions back)
      const a = act(); if (a) { Object.assign(a.now, fields); Object.assign(a.mine, fields); }
      this.c.send('panel-do', { name: 'sound-set', what: { kind: k, fields } }); this.sync();
    };
    const pills = MODES.map(([m, t]) => h('button', { t: `smode:${k}:${m}`, onclick: () => set({ mode: m }) }, t));
    const test = h('button', { class: 'btn', title: 'Plays it now, as set (always heard: no chance roll)', t: `stest:${k}`, onclick: () => this.c.send('panel-do', { name: 'sound-test', what: k }) }, '▶ Test');
    const edit = h('button', { class: 'btn', t: `sedit:${k}`, onclick: () => { this.sndOpen = this.sndOpen === k ? null : k; this.sndPick = false; this.sync(); } }, 'Edit');
    const el = h('div', { class: 'sact', t: `saction:${k}` }, h('div', { class: 'shead' }, h('span', { class: 'name' }, label), h('div', { class: 'seg' }, pills), test, edit));
    let drawer = null;
    const update = () => {
      const a = act();
      pills.forEach((b, i) => b.classList.toggle('on', !!a && a.now.mode === MODES[i][0]));
      el.classList.toggle('changed', !!a && Object.keys(a.mine).length > 0);
      edit.classList.toggle('on', this.sndOpen === k);
      if (a && this.sndOpen === k) {
        if (!drawer) { drawer = this.soundDrawer(k, act, set); el.append(drawer.el); }
        drawer.update();
      } else if (drawer) { drawer.leave(); drawer.el.remove(); drawer = null; }
    };
    return { el, update, leave: () => drawer?.leave() };
  }

  soundDrawer(k, act, set) {
    const slider = (f, label, max, step, unit, scale) => {
      const range = h('input', { type: 'range', min: 0, max, step, t: `sslider:${k}:${f}`, 'aria-label': label }), val = h('small', {});
      let holding = false;
      const show = (v) => { val.textContent = `${+(v * scale).toFixed(scale === 1 ? 1 : 0)} ${unit}`; range.style.setProperty('--p', String(v / max)); };
      range.addEventListener('input', () => { holding = true; show(+range.value); });
      range.addEventListener('change', () => { holding = false; set({ [f]: +range.value }); });
      return { el: h('div', { class: 'srow' }, h('small', {}, label), range, val), update: (a) => { if (!holding) { range.value = a.now[f]; show(+a.now[f]); } },
        leave: () => { if (holding) { holding = false; set({ [f]: +range.value }); } } };
    };
    const sl = [slider('volume', 'Volume', 1, 0.05, '%', 100), slider('chance', 'Chance', 1, 0.05, '%', 100), slider('cooldown', 'Cooldown', 10, 0.1, 's', 1)];
    const voices = h('div', { class: 'chips' }), effects = h('div', { class: 'chips' });
    let drawn = '';
    const chips = (a) => {
      const key = JSON.stringify([a.voices, a.effects]);
      if (key === drawn) return;
      drawn = key;
      const chip = (p, f) => h('span', { class: 'chip', title: p }, h('b', {}, this.sndName(p)),
        h('button', { title: 'Listen', t: `sprev:${p}`, onclick: () => this.sndListen(p) }, icon('play')),
        h('button', { title: 'Take it off', t: `stake:${k}:${p}`, onclick: () => set({ [f]: act().now[f].filter((x) => x !== p) }) }, icon('close')));
      voices.replaceChildren(...(a.voices.length ? a.voices.map((p) => chip(p, 'voices')) : [h('small', {}, 'none')]));
      effects.replaceChildren(...(a.effects.length ? a.effects.map((p) => chip(p, 'effects')) : [h('small', {}, 'none')]));
    };
    const pick = h('button', { class: 'btn', t: `spick:${k}`, onclick: () => { this.sndPick = !this.sndPick; this.sync(); } }, '+ Pick sounds');
    const reset = h('button', { class: 'btn', t: `sreset:${k}`, onclick: () => this.c.send('panel-do', { name: 'sound-set', what: { reset: k } }) }, 'Reset to pack');
    const el = h('div', { class: 'sdrawer' }, sl.map((x) => x.el), h('small', {}, 'Voices'), voices, h('small', {}, 'Effects'), effects, h('div', { class: 'btns' }, pick, reset));
    let picker = null;
    return {
      el,
      update: () => {
        const a = act(); if (!a) return;
        sl.forEach((x) => x.update(a)); chips(a.now);
        reset.disabled = !Object.keys(a.mine).length;
        pick.classList.toggle('on', !!this.sndPick);
        if (this.sndPick && !picker) { picker = this.soundPicker(k, act, set); el.append(picker.el); } else if (!this.sndPick && picker) { picker.el.remove(); picker = null; }
        picker?.update();
      },
      leave: () => sl.forEach((x) => x.leave()),
    };
  }

  // your library (~/Music/alice-sounds/): search, a filter, listen, tick to add
  soundPicker(k, act, set) {
    this.wantSoundLib();
    const F = [['voice', 'Voices'], ['effect', 'Effects'], ['pack', 'This pack'], ['all', 'All']], MAX = 120;
    const find = h('input', { type: 'text', class: 'line', placeholder: 'Search: file, folder, what she says', spellcheck: false, t: `sfind:${k}` });
    const fb = F.map(([f, t]) => h('button', { t: `sfilter:${f}`, onclick: () => { this.sndFilter = f; paint(); } }, t));
    const list = h('div', { class: 'slist' });
    let boxes = [], lib = null;
    const chosen = () => { const a = act().now; return new Set([...a.voices, ...a.effects].map((p) => this.sndNorm(p))); };
    const toggle = (x, on) => {
      const a = act().now, fields = {};
      for (const g of ['voices', 'effects']) { const l = a[g].filter((p) => this.sndNorm(p) !== x.path); if (l.length !== a[g].length) fields[g] = l; }
      if (on) {
        const g = x.voice ? 'voices' : 'effects', want = x.voice ? 'voice' : 'effect';
        fields[g] = [...(fields[g] || a[g]), x.path];
        if (a.mode === 'off') fields.mode = want; else if (a.mode !== want && a.mode !== 'both') fields.mode = 'both';
      }
      set(fields);
    };
    const paint = () => {
      lib = this.sndLib;
      const f = this.sndFilter || 'all';
      fb.forEach((b, i) => b.classList.toggle('on', f === F[i][0]));
      if (!lib) { boxes = []; list.replaceChildren(h('small', {}, 'Reading ~/Music/alice-sounds/ …')); return; }
      const have = chosen(), words = find.value.trim().toLowerCase().split(/\s+/).filter(Boolean);
      const hits = lib.files.filter((x) => (f === 'all' || (f === 'voice' ? x.voice : f === 'effect' ? !x.voice : lib.pack.has(x.path) || have.has(x.path)))
        && words.every((w) => x.hay.includes(w)));
      boxes = [];
      const rows = hits.slice(0, MAX).map((x) => {
        const box = h('input', { type: 'checkbox', checked: have.has(x.path), t: `stick:${x.path}`, onchange: () => toggle(x, box.checked) });
        boxes.push([box, x.path]);
        return h('div', { class: 'sfile' }, box, h('span', { title: x.path }, x.label), h('small', { title: x.folder }, x.folder),
          h('button', { class: 'again', title: 'Listen', t: `slisten:${x.path}`, onclick: () => this.sndListen(x.path) }, icon('play')));
      });
      list.replaceChildren(...rows, ...(hits.length > MAX ? [h('small', {}, `${hits.length - MAX} more: search to narrow it down`)] : []),
        ...(hits.length ? [] : [h('small', {}, lib.files.length ? 'Nothing matches.' : `No sound files in ${lib.root} yet.`)]));
    };
    find.addEventListener('input', paint);
    paint();
    return {
      el: h('div', { class: 'spicker' }, find, h('div', { class: 'seg' }, fb), list),
      update: () => {
        if (!this.sndLib) this.wantSoundLib();
        if (lib !== this.sndLib) { paint(); return; }
        const have = chosen();
        for (const [b, p] of boxes) b.checked = have.has(p);
      },
    };
  }
  paintAware() {
    const el = this.awareEl, m = this.aware;
    if (!el) return;
    if (!m) { el.replaceChildren(h('small', {}, 'Looking …')); return; }
    const n = m.now, since = (t) => `for ${span(Date.now() / 1000 - t)}`;
    const line = (id, sense, name, what, more, title) => h('div', { class: `now${m.on[sense] ? '' : ' off'}`, t: `aware:${id}` }, h('span', {}, name),
      h('div', {}, h('b', {}, m.on[sense] ? what : 'not looking'), m.on[sense] && title && h('small', { class: 'private', title }, title)), h('small', {}, m.on[sense] ? more || '' : ''));
    const rows = [
      line('app', 'apps', 'App', n.app ? n.app.name : 'no window', n.app && since(n.app.since), n.app?.title),
      line('space', 'apps', 'Workspace', n.workspace ? n.workspace.name : '–', n.workspace && since(n.workspace.since)),
      line('you', 'idle', 'You', n.away?.on ? 'away' : 'here', n.away && since(n.away.since)),
      line('power', 'power', 'Battery', n.battery ? `${n.battery.percent} %` : 'none', n.charger && `${n.battery?.level ? `${n.battery.level}, ` : ''}charger ${n.charger.on ? 'in' : 'out'} ${since(n.charger.since)}`),
      line('heat', 'heat', 'Processor', n.heat ? `${n.heat.temp} °C` : '–', n.heat?.hot ? 'hot' : ''),
      line('time', 'clock', 'Time', n.time ? n.time.part : '–', ''),
      line('media', 'media', 'Music', n.media ? `${n.media.app}, ${n.media.status}` : 'nothing', n.media && since(n.media.since), n.media?.title),
      m.ear && h('div', { class: 'now', t: 'aware:ear' }, h('span', {}, 'She hears'),
        h('div', {}, h('b', {}, !m.ear.listen ? 'not listening: she dances' : { beat: 'a beat: she dances', calm: 'calm music: she sways', none: m.ear.speech ? 'a voice: no dancing' : 'nothing to dance to' }[m.ear.tier])),
        h('small', {}, m.ear.listen && m.ear.bpm ? `about ${m.ear.bpm} a minute` : '')),
      line('notes', 'notifications', 'Notifications', n.notifications ? `${n.notifications.hour} in the last hour` : '–', n.notifications?.last ? `last ${span(Date.now() / 1000 - n.notifications.last)} ago` : ''),
    ];
    const S = this.c.settings().awareness, last = this.c.reacted?.()[0];
    rows.push(h('div', { class: `now${S.react ? '' : ' off'}`, t: 'aware:reacts' }, h('span', {}, 'Reacts'),
      h('div', {}, h('b', {}, S.react ? { focus: 'Focus', cozy: 'Cozy', playful: 'Playful' }[S.strength] || S.strength : 'no'),
        last && h('small', {}, `last: ${last.name.replace(/_/g, ' ')}`)), h('small', {}, last ? `${span(Date.now() / 1000 - last.at / 1000)} ago` : '')));
    if (n.quiet) rows.push(h('div', { class: 'now', t: 'aware:quiet' }, h('span', {}, 'Quiet hours'), h('div', {}, h('b', {}, 'now')), h('small', {}, 'she doesn’t react')));
    const past = m.events.slice(-8).reverse().map((e) => h('div', { class: 'past' }, h('small', {}, new Date(e.t * 1000).toLocaleTimeString('en-GB')), h('span', {}, happened(e))));
    el.replaceChildren(...rows.filter(Boolean), h('div', { class: 'lately', t: 'aware:lately' }, past.length ? past : h('small', {}, 'Nothing has changed yet.')));
  }

  // what she really does: frames drawn in the last second, and why
  asLive() {
    const n = h('b', {}, '–'), why = h('small', {});
    this.livings.push({ n, why });
    return h('div', { class: 'live', t: 'live' }, h('span', {}, n, ' fps now'), why);
  }
  live(st) {
    if (st) { this.last = { ...st, at: performance.now() }; }
    if (!this.open) return;
    this.paintAware();
    const m = this.c.model(), p = this.c.power(), s = this.last, on = s && performance.now() - s.at < 2500;
    this.title.textContent = m.name || 'Alice';
    this.sub.textContent = this.short ? '' : `${m.tris ? `${m.tris.toLocaleString('en')} triangles · ` : ''}${on ? `${s.fps} fps` : 'resting'}`;
    const L = this.c.settings().life, saver = !p.full;
    for (const l of this.livings) {
      l.n.textContent = on ? String(s.fps) : '0';
      l.why.textContent = `${p.ac ? 'Mains power' : 'Battery'}: ${saver ? `saver rates, liveliness × ${L.battery_liveliness}` : 'full rates'}. ${this.hot ? 'The moving cursor makes her draw more.' : ''}`;
    }
  }

  // --- the models ---
  asModels() {
    const grid = h('div', { class: 'cards' }), info = h('div', { class: 'info' });
    const one = { any: true, update: () => {
      if (!this.models) { grid.replaceChildren(h('p', { class: 'none' }, 'Looking through models/ …')); info.replaceChildren(); return; }
      const cur = this.rel(this.get('avatar.model'));
      grid.replaceChildren(...this.models.map((m) => {
        const pic = m.thumb ? h('img', { src: m.thumb, alt: '', draggable: false }) : h('span', { class: 'nopic' }, icon('models'));
        return h('button', { class: `model${m.path === cur ? ' on' : ''}${m.error ? ' broken' : ''}${this.loading === m.path ? ' loading' : ''}`, disabled: !!m.error, title: m.error ? `Can’t be used: ${m.error}` : m.path, t: `model:${m.path}`,
          onpointerenter: () => { about(m); }, onpointerleave: () => { about(); },
          onclick: () => { if (m.path === this.rel(this.get('avatar.model'))) return; this.loading = m.path; this.save('avatar.model', m.path); this.say(`${m.title} …`); } },
        pic, h('b', {}, m.check && h('i', { class: `dot ${m.check.level}` }), m.title), h('small', {}, m.error ? 'damaged file' : m.author || 'author unknown'));
      }));
      if (!this.models.length) grid.replaceChildren(h('p', { class: 'none' }, 'No .vrm files in the models folder yet.'));
      about();
    } };
    // about the model under the pointer, else the one she wears
    const about = (m = this.models?.find((x) => x.path === this.rel(this.get('avatar.model')))) => {
      info.replaceChildren(...(m && !m.error ? [h('b', {}, m.title), h('span', {}, [m.author && `by ${m.author}`, m.version && `version ${m.version.replace(/^v/i, '')}`].filter(Boolean).join(', ')),
        h('span', {}, `VRM ${m.vrm} · ${m.tris.toLocaleString('en')} triangles · ${(m.size / 1e6).toFixed(0)} MB`),
        h('span', { class: 'lic' }, m.licence && h('i', {}, m.licence), (m.allows || []).map(([what, ok]) => h('i', { class: ok ? 'yes' : 'no' }, `${ok ? '✓' : '✕'} ${what}`))),
        m.check && h('div', { class: 'check', t: 'model-check' }, h('b', {}, 'Model check'), m.check.rows.map((r) => h('div', {}, h('i', { class: `dot ${r.level}`, title: r.level }), h('span', {}, r.what), h('span', {}, r.value), r.text && h('small', {}, r.text))))].filter(Boolean) : []));
    };
    this.rows.push(one); one.update();
    if (!this.models) this.c.send('panel-do', { name: 'models' });
    return h('div', {}, grid, info);
  }
  setModels(list) {
    this.models = list; this.sync();
    this.wantPortrait();
  }
  // the setting may name a model by its full path; the cards go by their path in this project
  rel(path) { return this.root && path?.startsWith(`${this.root}/`) ? path.slice(this.root.length + 1) : path; }
  // a model whose file has no picture: take one of her now that she wears it
  wantPortrait() {
    const cur = this.rel(this.c.wearing()), m = this.models?.find((x) => x.path === cur);
    if (this.open && m && !m.thumb && !m.error) this.c.portrait(cur);
  }
  modelDone(error) {                             // main.js: the model is on her, or could not be loaded
    const m = this.models?.find((x) => x.path === this.loading);
    this.loading = null;
    if (!this.open) return;
    if (error) this.say(`That model could not be loaded: ${error}`, { bad: true }); else if (m) this.say(`${m.title} is here.`);
    this.sync(); this.live(); this.wantPortrait();
  }

  setState(s) { this.state = s; this.sync(); }
  suggest(m) { this.suggestions[m.what] = m.names; this.sync(); }

  // --- a list that opens over the page, inside the panel (so it is inside the input area too) ---
  openPop(by, choices, value, pick) {
    if (this.pop) { const again = this.pop.by === by; this.closePop(); if (again) return; }
    let at = choices.findIndex((c) => same(c.value, value)), typed = '', typedAt = 0;
    const items = choices.map((c, i) => h('button', { class: `opt${i === at ? ' on' : ''}`, disabled: !!c.off, t: `item:${c.label}`, tabIndex: -1, onclick: () => { this.closePop(true); pick(c.value); } }, c.label, c.off && h('small', {}, 'not downloaded')));
    const el = h('div', { class: 'pop', tabIndex: -1 }, items);
    this.card.append(el);
    const b = by.getBoundingClientRect(), p = this.card.getBoundingClientRect(), room = p.bottom - b.bottom - 12, above = b.top - p.top - 12;
    const ht = Math.min(el.scrollHeight + 2, 260, Math.max(room, above)), up = room < ht && above > room;
    el.style.width = `${Math.max(b.width, 210)}px`; el.style.height = `${ht}px`;
    el.style.left = `${Math.min(b.left - p.left, p.width - Math.max(b.width, 210) - 10)}px`; el.style.top = `${up ? b.top - p.top - ht - 4 : b.bottom - p.top + 4}px`;
    const mark = (i) => { items[at]?.classList.remove('at'); at = i; items[at]?.classList.add('at'); items[at]?.scrollIntoView({ block: 'nearest' }); };
    el.addEventListener('keydown', (e) => {
      const step = (d) => { let i = at; do i += d; while (items[i]?.disabled); if (items[i]) mark(i); };
      if (e.key === 'ArrowDown') step(1); else if (e.key === 'ArrowUp') step(-1); else if (e.key === 'Enter') items[at]?.click();
      else if (e.key.length === 1) {
        const now = performance.now(); typed = (now - typedAt < 900 ? typed : '') + e.key.toLowerCase(); typedAt = now;
        const i = choices.findIndex((c) => !c.off && c.label.toLowerCase().startsWith(typed)); if (i >= 0) mark(i);
      } else return;
      e.preventDefault();
    });
    this.pop = { el, by }; by.classList.add('open');
    items[at]?.scrollIntoView({ block: 'center' }); el.focus({ preventScroll: true });
  }
  closePop(focus = false) { if (!this.pop) return; const { el, by } = this.pop; this.pop = null; el.remove(); by.classList.remove('open'); if (focus) by.focus({ preventScroll: true }); }

  // tests (tools/paneltest.py): where is the thing called `name` on the screen? It is scrolled into view first.
  probe(name) {
    const e = [...this.el.querySelectorAll('[data-t]')].find((x) => x.dataset.t === name);
    if (!e || !this.open) return { name, found: false };
    if (this.page.contains(e)) e.scrollIntoView({ block: 'center' }); else e.scrollIntoView({ block: 'nearest' });
    const b = e.getBoundingClientRect(), shown = e.cloneNode(true);             // (this goes into the log of a test: without titles)
    for (const x of shown.querySelectorAll('.private')) x.textContent = '(private)';
    return { name, found: true, x: b.x, y: b.y, w: b.width, h: b.height, value: e.value ?? null, text: e.matches('.private') ? '(private)' : shown.textContent.slice(0, 80), p: +(e.style.getPropertyValue('--p') || 0),
      on: e.classList.contains('on') || e.getAttribute('aria-checked') === 'true', focus: document.activeElement === e };
  }
}
