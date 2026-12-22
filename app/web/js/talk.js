// Speech bubbles: now and then she says a line for what she is doing (dragged, sitting on a window, sitting,
// dancing). Mate Engine's random messages, rebuilt: on entering a state and then every 5-10 s, a 60% chance of a
// line; the text types out at 25 characters a second (her mouth moves meanwhile) and is gone after 10 s, or 1.5 s
// after she leaves that state. Lines come from app/defaults/messages.json (plain text, English and Japanese).

const CHANCE = 0.6, CHARS_PER_S = 25, SHOW_S = 10, LINGER_S = 1.5;

// With her mind on she speaks for herself: of the ready-made lines only the useful ones are left (they would clash with her character)
const USEFUL = /^(battery|break_offer|hot|notification|alarm|timer|focus)/;

export class Talk {
  constructor(el, lines) {
    this.el = el; this.lines = lines || {};
    this.state = null; this.nextAt = 0;
    this.text = ''; this.shown = 0; this.startT = 0; this.until = 0; this.leftAt = 0;
    this.last = new Map();             // state -> last line, so the same line doesn't come twice in a row
    this.gap = [5, 10];
    this.spot = 'above'; this.at = null;       // where the bubble is (place)
    this.firm = false;                 // this line is said to the end: no other one over it, not cut when her state changes
    this.own = false;                  // not from messages.json: never written to the log
  }

  get talking() { return this.text && this.shown < this.text.length; }
  get visible() { return !!this.text; }

  // state: 'held' | 'window_sit' | 'sit' | 'dance' | null. Returns true while text is typing out.
  update(now, state, settings) {
    const on = settings?.random_messages !== false;
    if (state !== this.state) {
      this.state = state;
      if (state && on) this.nextAt = now + 400 + Math.random() * 800;      // a line soon after she starts
      if (!state && this.text && !this.firm) this.leftAt = now;
    }
    if (state && on && now >= this.nextAt) {
      this.nextAt = now + (this.gap[0] + Math.random() * (this.gap[1] - this.gap[0])) * 1000;
      if (Math.random() < CHANCE && !this.talking && !this.firm) this.say(this.pick(state, settings.message_language), now);
    }
    if (this.text) {
      const n = Math.min(this.text.length, Math.floor((now - this.startT) / 1000 * CHARS_PER_S));
      if (n !== this.shown) { this.shown = n; this.el.textContent = this.text.slice(0, n) || ' '; }
      if (now >= this.until || (this.leftAt && now - this.leftAt > LINGER_S * 1000)) this.clear();
    }
    return this.talking;
  }

  pick(state, lang) {
    const set = this.lines[lang] || this.lines.en || {};
    const list = set[state] || [];
    if (!list.length || (this.mind?.() && !USEFUL.test(state))) return '';
    let line = list[Math.floor(Math.random() * list.length)];
    if (list.length > 1 && line === this.last.get(state)) line = list[(list.indexOf(line) + 1) % list.length];
    this.last.set(state, line);
    return line;
  }

  say(text, now = performance.now(), { firm = false, own = false } = {}) {
    if (!text) return;
    this.firm = firm; this.own = own;
    this.text = text; this.shown = 0; this.startT = now; this.leftAt = 0;
    this.until = now + Math.max(SHOW_S * 1000, (text.length / CHARS_PER_S + 3) * 1000);
    this.el.textContent = ' '; this.el.hidden = false; this.el.classList.add('speech');
  }

  clear() {
    this.text = ''; this.shown = 0; this.leftAt = 0; this.firm = this.own = false; this.spot = 'above'; this.at = null;
    this.el.textContent = ''; this.el.hidden = true; this.el.classList.remove('speech');
  }

  // Where the bubble goes: above her head if it fits; else beside her or below, wherever it covers her face least (never, if there
  // is any room), then not under the settings panel or the chat box, then not over her body. It stays on a side until another one is
  // clearly better, so it doesn't hop about. box: her drawn box; nots: rectangles of the panel and the chat box while they are open.
  place(head, box, W, top, nots = [], bottom = innerHeight) {
    if (!this.text) return;
    const w = this.el.offsetWidth, h = this.el.offsetHeight, hx = head ? head[0] : (box.x1 + box.x2) / 2, hy = head ? head[1] : box.y1 + (box.y2 - box.y1) * 0.15;
    const r = Math.max(22, (hy - box.y1) * 1.15), face = { x: hx - r, y: hy - r, width: 2 * r, height: 2 * r }, her = { x: box.x1, y: box.y1, width: box.x2 - box.x1, height: box.y2 - box.y1 };
    const fit = (x, y) => [Math.max(4, Math.min(W - w - 4, x)), Math.max(top + 4, Math.min(bottom - h - 4, y))];
    const right = Math.max(box.x2, hx + r) + 8, left = Math.min(box.x1, hx - r) - w - 8, above = Math.min(box.y1, hy - r) - h - 8;
    const spots = { above: [hx - w / 2, above], aboveLeft: [hx - w + 12, above], aboveRight: [hx - 12, above], right: [right, hy - h / 2], left: [left, hy - h / 2], lowRight: [right, hy + r], lowLeft: [left, hy + r], below: [hx - w / 2, box.y2 + 8] };
    const over = (x, y, o) => Math.max(0, Math.min(x + w, o.x + o.width) - Math.max(x, o.x)) * Math.max(0, Math.min(y + h, o.y + o.height) - Math.max(y, o.y)) / Math.max(1, Math.min(w * h, o.width * o.height));
    let best = null, n = 0;
    for (const [name, at] of Object.entries(spots)) {
      const [x, y] = fit(...at);
      const cost = over(x, y, face) * 100 + nots.reduce((s, o) => s + over(x, y, o), 0) * 30 + over(x, y, her) * 10 + n++ * 0.1 + (name === this.spot ? -0.8 : 0);
      if (!best || cost < best.cost) best = { name, x, y, cost };
    }
    this.spot = best.name;
    const x = Math.round(best.x), y = Math.round(best.y);
    this.at = { x, y, width: w, height: h, face: +over(x, y, face).toFixed(2) };
    this.el.style.transform = `translate(${x}px, ${y}px)`;
  }
}
