// Her body in screen space (logical px, y down). (x, y) is the point between her feet.
// Platforms are horizontal segments: the screen bottom plus the visible top edges of windows,
// sent by the host from Hyprland IPC. She stands on one, falls through the air, or is held.

const FLOOR = 'floor';

export class Body {
  constructor(settings, heightPx) {
    this.S = settings.physics;
    this.H = heightPx;
    this.x = 200; this.y = 0; this.vx = 0; this.vy = 0;
    this.state = 'air';               // 'ground' | 'air' | 'held'
    this.platform = null;             // id of the platform she stands on
    this.facing = 1;
    this.walkDir = 0;                 // set by the behaviour: -1, 0, 1
    this.walkSpeed = settings.behavior.walk_speed;
    this.world = { w: innerWidth, h: innerHeight, top: 0, platforms: [] };
    this.plats = new Map();
    this.lag = [0, 0];                // visual offset that eases out when her platform jumps (riding)
    this.events = [];                 // {kind: 'land'|'fall'|'bounce', ...} consumed by main
    this.samples = [];                // pointer history while held, for the throw
    this.grab = [0, 0];
    this.setWorld(this.world);
  }

  configure(settings, heightPx) { this.S = settings.physics; this.H = heightPx; this.walkSpeed = settings.behavior.walk_speed; }

  get halfWidth() { return this.H * 0.22; }
  get footTol() { return this.H * 0.08; }

  setWorld(world) {
    const old = this.plats;
    this.world = world;
    this.plats = new Map([[FLOOR, { id: FLOOR, x1: 0, x2: world.w, y: world.h }]]);
    for (const p of world.platforms || []) this.plats.set(p.id, p);
    if (this.state !== 'ground' || this.platform === FLOOR) return;
    const was = old.get(this.platform), now = this.plats.get(this.platform);
    if (!now) { this.fall('platform-gone'); return; }
    if (was) {
      // Ride the window: keep her offset from its left edge (or centre if it was resized).
      const dx = (now.x2 - now.x1) === (was.x2 - was.x1) ? now.x1 - was.x1 : (now.x1 + now.x2 - was.x1 - was.x2) / 2;
      const dy = now.y - was.y;
      if (dx || dy) { this.x += dx; this.y = now.y; this.lag[0] -= dx; this.lag[1] -= dy; }
    }
  }

  fall(reason) {
    if (this.state !== 'ground') return;
    this.state = 'air'; this.platform = null; this.vy = Math.min(this.vy, 0);
    this.events.push({ kind: 'fall', reason });
  }

  // --- dragging ---
  grabAt(px, py) {
    this.state = 'held'; this.platform = null; this.vx = this.vy = 0; this.walkDir = 0;
    this.grab = [px - this.x, py - this.y]; this.samples = [[performance.now(), px, py]];
  }

  dragTo(px, py) {
    this.x = px - this.grab[0]; this.y = py - this.grab[1];
    const now = performance.now();
    this.samples.push([now, px, py]);
    while (this.samples.length > 2 && now - this.samples[0][0] > 100) this.samples.shift();
  }

  release() {
    if (this.state !== 'held') return;
    this.state = 'air';
    const s = this.samples, now = performance.now();
    // Velocity over the last ~80 ms; a pause before letting go means a gentle drop, not a throw.
    if (s.length >= 2 && now - s[s.length - 1][0] < 60) {
      const a = s[0], b = s[s.length - 1], dt = Math.max(0.016, (b[0] - a[0]) / 1000);
      let vx = (b[1] - a[1]) / dt * this.S.throw_scale, vy = (b[2] - a[2]) / dt * this.S.throw_scale;
      const sp = Math.hypot(vx, vy), max = this.S.max_throw_speed;
      if (sp > max) { vx *= max / sp; vy *= max / sp; }
      this.vx = vx; this.vy = vy;
    }
    this.samples = [];
    this.events.push({ kind: 'release', vx: Math.round(this.vx), vy: Math.round(this.vy) });
  }

  hop(vy) { if (this.state === 'ground') { this.state = 'air'; this.platform = null; } this.vy = -vy; }

  // --- simulation ---
  get moving() {
    return this.state !== 'ground' || Math.abs(this.vx) > 1 || this.walkDir !== 0 ||
      Math.abs(this.lag[0]) > 0.5 || Math.abs(this.lag[1]) > 0.5;
  }

  step(dt) {
    // ease out the riding lag (~80 ms: platform positions arrive at 10 Hz while riding)
    const k = Math.exp(-dt / 0.08);
    this.lag[0] *= k; this.lag[1] *= k;
    if (Math.abs(this.lag[0]) < 0.3) this.lag[0] = 0;
    if (Math.abs(this.lag[1]) < 0.3) this.lag[1] = 0;

    if (this.state === 'held') return;
    const S = this.S, W = this.world.w, hw = this.halfWidth;

    if (this.state === 'ground') {
      const p = this.plats.get(this.platform);
      if (!p) { this.fall('platform-gone'); return this.step(dt); }
      this.y = p.y;
      if (this.walkDir) {
        this.vx = this.walkDir * this.walkSpeed;
      } else {
        this.vx *= Math.exp(-S.ground_friction * dt);
        if (Math.abs(this.vx) < 3) this.vx = 0;
      }
      this.x += this.vx * dt;
      this.wallClamp(hw, W);
      if (this.x < p.x1 - this.footTol || this.x > p.x2 + this.footTol) this.fall('edge');
      if (Math.abs(this.vx) > 5) this.facing = Math.sign(this.vx);
      return;
    }

    // air
    const prevY = this.y;
    this.vy += S.gravity * dt;
    const drag = Math.exp(-S.air_drag * dt);
    this.vx *= drag;
    this.x += this.vx * dt; this.y += this.vy * dt;
    this.wallClamp(hw, W);

    // ceiling: the reserved bar area at the top (Noctalia), measured at the top of her drawn box
    // (raised arms included), which main.js reports as `extentUp` each frame
    const headroom = Math.max(this.H * 0.95, this.extentUp || 0), ceil = this.world.top || 0;
    if (this.y - headroom < ceil && this.vy < 0) {
      this.y = ceil + headroom;
      this.vy = -this.vy * S.bounce_ceiling;
      this.vx *= 0.7;
    }

    // landing: the highest platform her feet crossed this step, while moving down
    if (this.vy > 0) {
      let hit = null;
      for (const p of this.plats.values()) {
        if (prevY <= p.y + 0.5 && this.y >= p.y && this.x >= p.x1 - this.footTol && this.x <= p.x2 + this.footTol) {
          if (!hit || p.y < hit.y) hit = p;
        }
      }
      // dropped with her feet below the screen bottom: put her on the floor
      if (!hit && this.y >= this.world.h) hit = this.plats.get(FLOOR);
      if (hit) this.land(hit);
    }
    if (Math.abs(this.vx) > 5) this.facing = Math.sign(this.vx);
  }

  land(p) {
    const impact = this.vy;
    this.y = p.y;
    if (impact > this.S.bounce_min_speed && this.S.bounce_floor > 0) {
      // a small hop, never a rubber-ball bounce
      this.vy = -impact * this.S.bounce_floor;
      this.vx *= 0.6;
      this.events.push({ kind: 'bounce', impact: Math.round(impact) });
      return;
    }
    this.vy = 0; this.vx *= 0.5;
    this.state = 'ground'; this.platform = p.id;
    this.events.push({ kind: 'land', impact: Math.round(impact), platform: p.id });
  }

  wallClamp(hw, W) {
    if (this.x < hw) { this.x = hw; if (this.vx < 0) this.vx = -this.vx * this.S.bounce_wall; }
    if (this.x > W - hw) { this.x = W - hw; if (this.vx > 0) this.vx = -this.vx * this.S.bounce_wall; }
  }

  // Room to walk on the current platform before the edge (or the screen side).
  room(dir) {
    const p = this.plats.get(this.platform);
    if (!p) return 0;
    const hw = this.halfWidth, edge = dir > 0 ? Math.min(p.x2, this.world.w - hw) : Math.max(p.x1, hw);
    return Math.max(0, dir > 0 ? edge - this.x : this.x - edge);
  }

  place(x, y) {
    this.x = x; this.y = y; this.vx = this.vy = 0; this.state = 'air'; this.platform = null; this.lag = [0, 0];
  }
}
