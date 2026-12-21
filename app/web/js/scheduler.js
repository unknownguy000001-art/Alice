// Frame scheduling: the main lever for idle cost.
//
// Every rendered frame costs ~0.5% of a core in the web process, ~0.15% in the GTK host and ~0.4% in
// Hyprland (measured, docs/performance.md), whatever she draws. So:
//   'raf'   : vsync-aligned frames while she moves, capped to an integer divisor of the display's rAF
//             rate (WebKit gives 144, or 72 in the power-saver profile), so pacing stays even
//   'timer' : plain timers at low rates while she stands still; no rAF loop runs at all
//   'none'  : nothing scheduled (hidden, paused); the page costs ~0
// The frame callback decides the next plan after each frame via set().

export class Scheduler {
  constructor(frame) {
    this.frame = frame;
    this.kind = 'none'; this.fps = 0;
    this.rafId = 0; this.timer = 0; this.count = 0; this.inRaf = false;
    this.lastRaf = 0; this.rafInterval = 0; this.frameStart = 0; this.lateEma = 0;
    this.onRaf = this.onRaf.bind(this);
    this.onTimer = this.onTimer.bind(this);
  }

  get rafHz() { return this.rafInterval ? 1000 / this.rafInterval : 0; }

  // Draw every n-th refresh: the smallest n whose rate is not above the target (a target is a ceiling: 48
  // on a 72 Hz refresh gives 36, not 72). 3% slack for the measured refresh (71.9 Hz is 72).
  every(fps) { return Math.max(1, Math.ceil((this.rafHz || 72) / Math.max(1, fps) - 0.03)); }
  // the real rate a 'raf' target gives
  effective(fps) { const hz = this.rafHz || 72; return hz / this.every(fps); }

  // kind: 'raf' | 'timer' | 'none'; fps: target rate; maxWaitMs: wake no later than this (timer mode)
  set(kind, fps, maxWaitMs = Infinity) {
    this.kind = kind; this.fps = fps;
    if (kind === 'raf') {
      if (this.timer) { clearTimeout(this.timer); this.timer = 0; }
      // (inside onRaf the chain continues by itself, keeping its frame-skip count)
      if (!this.rafId && !this.inRaf) { this.count = 1e9; this.rafId = requestAnimationFrame(this.onRaf); }
      return;
    }
    if (this.rafId) { cancelAnimationFrame(this.rafId); this.rafId = 0; }
    if (this.timer) { clearTimeout(this.timer); this.timer = 0; }
    if (kind === 'none') return;
    // measured from the start of the frame that is planning, so the frame's own time doesn't add up
    const spent = performance.now() - this.frameStart;
    const ms = Math.min(fps > 0 ? 1000 / fps : Infinity, maxWaitMs) - (spent < 200 ? spent : 0);
    // WebKit fires timers ~10-20 ms late (measured); ask early by the running average lateness.
    if (Number.isFinite(ms)) {
      this.timerDue = performance.now() + Math.max(1, ms);
      this.timer = setTimeout(this.onTimer, Math.max(1, ms - this.lateEma));
    }
  }

  // Run a frame as soon as possible (input, host message).
  wake() {
    if (this.rafId) return;
    if (this.timer) { clearTimeout(this.timer); this.timer = 0; }
    this.count = 1e9;
    this.rafId = requestAnimationFrame(this.onRaf);
  }

  stop() { this.set('none', 0); }

  onRaf(now) {
    this.rafId = 0;
    const d = now - this.lastRaf;
    if (this.lastRaf && d > 3 && d < 40) this.rafInterval = this.rafInterval ? this.rafInterval * 0.9 + d * 0.1 : d;
    this.lastRaf = now;
    if (++this.count >= this.every(this.fps)) {
      this.count = 0; this.inRaf = true; this.frameStart = performance.now();
      try { this.frame(now, 'raf'); } finally { this.inRaf = false; }
    }
    if (this.kind === 'raf' && !this.rafId) this.rafId = requestAnimationFrame(this.onRaf);
  }

  onTimer() {
    this.timer = 0;
    this.frameStart = performance.now();
    const late = this.frameStart - this.timerDue;
    if (late > -50 && late < 100) this.lateEma = Math.max(0, this.lateEma * 0.8 + (late + this.lateEma) * 0.2);
    (this.lateMs ||= []).push(late);
    this.frame(this.frameStart, 'timer');
  }
}
