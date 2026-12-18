// Phase 1 behaviour: stand around, sometimes take a short walk along the platform she is on,
// never off its edge. The Phase 2 body brain (mood, energy, boredom, attention) replaces this.

const rand = (a, b) => a + Math.random() * (b - a);

export class Wander {
  constructor(settings) { this.configure(settings); this.walking = false; this.next = performance.now() + 4000; }

  configure(settings) { this.B = settings.behavior; }

  reset(now) {
    this.walking = false;
    this.next = now + rand(this.B.idle_min, this.B.idle_max) * 1000;
  }

  nextInMs(now) { return this.B.wander ? Math.max(0, this.next - now) : Infinity; }

  update(now, body) {
    if (!this.B.wander || body.state !== 'ground') {
      if (this.walking || body.walkDir) { body.walkDir = 0; this.walking = false; }
      return;
    }
    const margin = body.H * 0.1;
    if (this.walking) {
      if (now >= this.next || body.room(body.walkDir) < margin) { body.walkDir = 0; this.reset(now); }
      return;
    }
    if (now < this.next) return;
    const l = body.room(-1), r = body.room(1);
    if (Math.max(l, r) < body.H * 0.4) { this.reset(now); return; }
    // prefer the side with more room, but not always
    body.walkDir = Math.random() < r / (l + r) ? 1 : -1;
    this.walking = true;
    this.next = now + rand(this.B.walk_min, this.B.walk_max) * 1000;
  }
}
