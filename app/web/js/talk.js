// Speech bubbles: now and then she says a line for what she is doing (dragged, sitting on a window, sitting,
// dancing). Mate Engine's random messages, rebuilt: on entering a state and then every 5-10 s, a 60% chance of a
// line; the text types out at 25 characters a second (her mouth moves meanwhile) and is gone after 10 s, or 1.5 s
// after she leaves that state. Lines come from app/defaults/messages.json (plain text, English and Japanese).

const CHANCE = 0.6, CHARS_PER_S = 25, SHOW_S = 10, LINGER_S = 1.5;

export class Talk {
  constructor(el, lines) {
    this.el = el; this.lines = lines || {};
    this.state = null; this.nextAt = 0;
    this.text = ''; this.shown = 0; this.startT = 0; this.until = 0; this.leftAt = 0;
    this.last = new Map();             // state -> last line, so the same line doesn't come twice in a row
    this.gap = [5, 10];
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
    if (!list.length) return '';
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
    this.text = ''; this.shown = 0; this.leftAt = 0; this.firm = this.own = false;
    this.el.textContent = ''; this.el.hidden = true; this.el.classList.remove('speech');
  }

  // Above her head, centred on it, kept on screen (below the bar). No room above her (hanging at the top of the
  // screen): beside her head, on the side with more room, so it doesn't cover her. box: her drawn box; not: the settings
  // panel's rectangle while it is open (a line never goes under it).
  place(head, box, W, top, not = null) {
    if (!this.text) return;
    const w = this.el.offsetWidth, h = this.el.offsetHeight, headX = head ? head[0] : (box.x1 + box.x2) / 2;
    let x = Math.max(4, Math.min(W - w - 4, headX - w / 2)), y = box.y1 - h - 10;
    if (y < top + 4) {
      const right = W - box.x2 >= box.x1;
      x = right ? Math.min(W - w - 4, box.x2 + 8) : Math.max(4, box.x1 - w - 8);
      y = Math.max(top + 4, (head ? head[1] : box.y1 + (box.y2 - box.y1) * 0.25) - h / 2);
    }
    if (not && x < not.x + not.width + 4 && x + w > not.x - 4 && y < not.y + not.height && y + h > not.y)
      x = not.x + not.width / 2 > headX ? Math.max(4, not.x - w - 6) : Math.min(W - w - 4, not.x + not.width + 6);
    x = Math.round(x); y = Math.round(y);
    this.el.style.transform = `translate(${x}px, ${y}px)`;
  }
}
