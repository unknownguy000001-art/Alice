// How she follows your cursor (interact.follow_mouse: 0 calm .. 0.5 normal .. 1 very curious): her eyes at once, her head and a little of her
// upper body right after (motion.js turns them, by gain and speed), and her whole body once the cursor has stayed on one side for a moment.
// Only the last one is kept here: which way she stands. A cursor that rushes past or circles her turns her head, not her body.
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
// [calm, normal, very curious]. wait: s the cursor stays to one side; off: how far off her front, rad; most: how far she turns, rad;
// rate: how fast (motion.js, yawRate); head: how much of the way her head and upper body go; quick: how fast, 1/s
const HOW = { wait: [0.9, 0.4, 0.2], off: [0.5, 0.32, 0.2], most: [0.3, 0.6, 0.85], rate: [1.8, 2.4, 3], head: [0.7, 0.92, 1.05], quick: [4, 7.5, 11] };
const STAYS = 1.1, BACK = 1.5;            // heights a second: slower than this is staying; s after it was last of interest before she faces you again

export class Follow {
  constructor() { this.to = 0; this.yaw = 0; this.side = 0; this.t = 0; this.idle = 0; this.speed = 0; this.p = null; this.turning = false; this.set(0.5); }
  set(level) {
    if (level === this.level) return; this.level = level; const u = clamp(level, 0, 1) * 2, k = Math.min(1, Math.floor(u));
    for (const [n, v] of Object.entries(HOW)) this[n] = v[k] + (v[k + 1] - v[k]) * (u - k);
  }
  // at: the cursor [x, y] on the screen, or null (nothing to follow); head: hers; may: she stands and is free to turn. Returns which way she stands (rad)
  step(dt, at, head, H, may) {
    if (at && this.p && dt > 0) this.speed += (Math.hypot(at[0] - this.p[0], at[1] - this.p[1]) / dt / H - this.speed) * Math.min(1, dt / 0.12);
    this.p = at && [at[0], at[1]];
    if (!may) { if (this.to || Math.abs(this.yaw) > 0.03) this.turning = true; this.to = this.yaw = 0; this.t = this.idle = 0; return 0; }       // (picked up, or something to do: she turns back just as softly)
    if (!at || !head) { this.t = 0; if (this.to && (this.idle += dt) > BACK) this.go(0); }
    else {
      this.idle = 0; const a = Math.atan2(at[0] - head[0], H * 0.9), off = a - this.to, side = Math.sign(off);
      this.t = Math.abs(off) > this.off && side === this.side && this.speed < STAYS ? this.t + dt : 0; this.side = side;
      if (this.t > this.wait) this.go(Math.abs(a) < this.off * 0.6 ? 0 : clamp(a * 0.75, -this.most, this.most));
    }
    this.yaw += (this.to - this.yaw) * Math.min(1, dt / 0.1);                    // (a turn starts softly)
    return this.yaw;
  }
  go(to) { if (Math.abs(to - this.to) > 0.03) { this.to = to; this.turning = true; } }
}
