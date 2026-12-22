// What she says: her voice (parts/voice.js) and its subtitle. say(line) is the one way; a line is { en, ja, how } (docs/architecture.md), a
// plain string is a subtitle without a voice. The subtitle comes with the sound, or after WAIT_MS without one, whole and at once, stays as
// long as she speaks and you need to read it, and fades. A new line waits for the one she is saying; only the newest waits.
// Now and then she says something about what she is doing (dragged, sitting on a window, sitting, dancing): app/defaults/messages.json.

const WAIT_MS = 2500, FADE_MS = 280;
const READ_S = 1.6, CHARS_PER_S = 15;              // time to read a subtitle: this, and the letters
const REST = [150, 420];                           // seconds between two lines about what she is doing (life.js may ask for more, not for less)
const CHANCE = { held: 0.7, dance: 0.5 };          // of a line as it begins (else 0.35), and each time after REST

export class Talk {
  constructor(el, lines) {
    this.el = el; this.lines = lines?.lines || {};
    this.state = null; this.nextAt = 0; this.gap = REST; this.about = new Map();      // about: state -> when she last spoke of it
    this.text = ''; this.shown = 0; this.until = 0; this.fades = 0;       // the subtitle on the screen; fades: since when
    this.id = 0; this.sound = 0;                   // the voice's number of this line; until when it sounds
    this.next = null;                              // the line that waits for its sound: { line, text, id, since, firm, own }
    this.last = new Map();                         // state -> last line, so the same line doesn't come twice in a row
    this.spot = 'above'; this.at = null;           // where the bubble is (place)
    this.firm = false;                             // somebody asked for this line: a passing remark never takes its place
    this.own = false;                              // not from a file of ours: never written to the log
    this.voice = null; this.lang = () => 'en';
  }

  // she is speaking, or about to
  get talking() { return !!this.next || performance.now() < this.sound || (!!this.text && !this.fades && performance.now() < this.until - 1000); }
  get visible() { return !!this.text; }

  // state: 'held' | 'window_sit' | 'sit' | 'dance' | null. Returns true while her mouth has to move without a voice.
  update(now, state, settings) {
    const on = settings?.random_messages !== false;
    this.lang = () => settings?.message_language || 'en';
    if (state !== this.state) {
      this.state = state;
      const again = state === 'held' ? 25000 : REST[0] * 1000;
      this.nextAt = state && now - (this.about.get(state) ?? -1e9) > again ? now + 500 + Math.random() * 900 : now + this.pause();
    }
    if (state && on && now >= this.nextAt) {
      this.nextAt = now + this.pause();
      if (Math.random() < (CHANCE[state] ?? 0.35) && !this.talking) { this.about.set(state, now); this.say(this.pick(state), now); }
    }
    const n = this.next;
    if (n && now - n.since > WAIT_MS && now >= this.sound) this.show(n, now);
    if (this.text && !this.fades && now >= this.until && now >= this.sound) { this.fades = now; this.el.classList.add('fades'); }
    if (this.fades && now - this.fades > FADE_MS) this.wipe();
    return this.mute && !!this.text && !this.fades && now < this.mute;
  }
  pause() { const a = Math.max(REST[0], this.gap[0]), b = Math.max(REST[1], this.gap[1]); return (a + Math.random() * (b - a)) * 1000; }

  pick(state) {
    const list = this.lines[state] || [];
    if (!list.length) return null;
    let line = list[Math.floor(Math.random() * list.length)];
    if (list.length > 1 && line === this.last.get(state)) line = list[(list.indexOf(line) + 1) % list.length];
    this.last.set(state, line);
    return line;
  }

  say(line, now = performance.now(), { firm = false, own = false } = {}) {
    if (!line || (this.next?.firm && !firm)) return;
    if (typeof line === 'string') line = { en: line };
    const text = (this.lang() === 'ja' && line.ja) || line.en || line.ja, id = this.voice?.say(line) || 0;
    if (!text) return;
    this.next = { line, text, id, since: now, firm, own };
    if (!id && now >= this.sound) this.show(this.next, now);
  }

  // from the voice: this line sounds from now on, for so many seconds (a long one comes in pieces) / it won't
  sounds(id, seconds, last) {
    const now = performance.now();
    if (this.next?.id === id) this.show(this.next, now, true);
    if (this.id !== id) return;
    this.sound = now + seconds * 1000 + (last ? 0 : 900); this.mute = 0;
    this.until = Math.max(this.until, this.sound + 900);
  }
  silent(id) { if (this.next?.id === id) this.next.since = -1e9; }       // (as soon as nothing else sounds)

  show(n, now, voiced = false) {
    if (n === this.next) this.next = null;
    const read = (READ_S + n.text.length / CHARS_PER_S) * 1000;
    this.text = n.text; this.shown = n.text.length; this.id = n.id; this.firm = n.firm; this.own = n.own; this.fades = 0;
    this.until = now + read; this.sound = 0; this.mute = voiced ? 0 : now + n.text.length / CHARS_PER_S * 1000;
    this.el.textContent = n.text; this.el.hidden = false; this.el.classList.add('speech'); this.el.classList.remove('fades');
    this.el.animate?.([{ opacity: 0 }, { opacity: 1 }], { duration: 160, easing: 'ease-out' });
  }

  clear() { this.next = null; this.sound = 0; this.voice?.stop(); this.wipe(); }
  wipe() {
    this.text = ''; this.shown = 0; this.fades = 0; this.firm = this.own = false; this.spot = 'above'; this.at = null;
    this.el.textContent = ''; this.el.hidden = true; this.el.classList.remove('speech', 'fades');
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
