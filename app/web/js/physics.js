// Her body in screen space (logical px, y down). (x, y) is the point between her feet.
// Platforms are horizontal segments: the screen bottom plus the visible top edges of windows,
// sent by the host from Hyprland IPC. Each window platform also carries its window's sides
// (wx1, wx2) and bottom (wy2), which she can climb.
//
// States:
//   ground  standing/walking/sitting on a platform (rides it when it moves)
//   air     falling, thrown, or an aimed jump
//   held    dragged by the user
//   hang    hanging from a platform's edge by her hands (y = edge + her reach)
//   climb   climbing a window side up to its top edge
//   fly     floating toward a target point, no gravity
//
// Room above a window top (Phase 2 round 3): every visible top edge is a platform, however close it is to
// the screen top (maximized and tiled windows start right under the bar; she may overlap the bar). What
// fits there decides what she does: stand (0.95 of her height), sit (0.62), lie (0.34), else she can only
// hang from it. Let go near a top edge, she catches it. Peeking: she may stand past the screen sides.

const FLOOR = 'floor';

export class Body {
  constructor(settings, heightPx) {
    this.configure(settings, heightPx);
    this.x = 200; this.y = 0; this.vx = 0; this.vy = 0;
    this.state = 'air';
    this.platform = null;             // id of the platform she stands on / hangs from / climbs to
    this.facing = 1;
    this.walkDir = 0;                 // -1, 0, 1 (set by the brain), or use walkTo(x)
    this.walkTarget = null;
    this.walkSpeed = 60;              // px/s, set by main from the walk clip's stride
    this.world = { w: innerWidth, h: innerHeight, top: 0, platforms: [] };
    this.plats = new Map();
    this.lag = [0, 0];                // visual offset that eases out (riding, pull-ups)
    this.lagTau = 0.08;
    this.events = [];                 // {kind: 'land'|'fall'|'bounce'|'arrived'|'top'|'release'...} consumed by main
    this.samples = [];
    this.grab = [0, 0];
    this.jumping = null;              // {from} while an aimed jump is in the air
    this.hangReach = heightPx * 1.25; // px from her feet origin up to her hands when hanging (set by main)
    this.climbX = 0; this.climbSide = 0;
    this.fly = null;                  // {x, y, platform, speed}
    this.extentUp = heightPx;
    this.setWorld(this.world);
  }

  configure(settings, heightPx) {
    this.S = settings.physics; this.B = settings.behavior; this.H = heightPx;
  }

  get halfWidth() { return this.H * 0.22; }
  // the ceiling: the screen top (she may overlap the bar) or the bar's bottom
  get ceilY() { return this.S.bar_overlap === false ? (this.world.top || 0) : 0; }
  roomAbove(p) { return !p || p.floor ? Infinity : p.y - this.ceilY; }
  fits(p, what) { return this.roomAbove(p) >= ({ stand: 0.95, sit: 0.62, lie: 0.34 }[what] || 0.95) * this.H; }
  // the best pose a platform allows: 'stand' | 'sit' | 'lie' | null (hang only)
  bestPose(p) { return this.fits(p, 'stand') ? 'stand' : this.fits(p, 'sit') ? 'sit' : this.fits(p, 'lie') ? 'lie' : null; }
  get footTol() { return this.H * 0.08; }
  plat(id) { return this.plats.get(id); }

  setWorld(world) {
    const old = this.plats;
    this.world = world;
    this.plats = new Map([[FLOOR, { id: FLOOR, x1: 0, x2: world.w, y: world.h, floor: true }]]);
    for (const p of world.platforms || []) this.plats.set(p.id, p);
    const attached = this.state === 'ground' || this.state === 'hang' || this.state === 'climb';
    if (!attached || this.platform === FLOOR) {
      if (this.state === 'fly' && this.fly?.platform && !this.plats.has(this.fly.platform)) this.fly.platform = null;
      return;
    }
    const was = old.get(this.platform), now = this.plats.get(this.platform);
    if (!now) { this.fall('platform-gone'); return; }
    if (was) {
      // Ride the window: keep her offset from its left edge (or centre if it was resized).
      const dx = (now.x2 - now.x1) === (was.x2 - was.x1) ? now.x1 - was.x1 : (now.x1 + now.x2 - was.x1 - was.x2) / 2;
      const dy = now.y - was.y;
      if (dx || dy) {
        this.x += dx; this.y += dy; this.climbX += dx;
        if (this.walkTarget !== null) this.walkTarget += dx;
        this.lag[0] -= dx; this.lag[1] -= dy; this.lagTau = 0.08;
      }
    }
  }

  fall(reason) {
    if (this.state === 'air' || this.state === 'held') return;
    this.state = 'air'; this.platform = null; this.vy = Math.min(this.vy, 0); this.fly = null;
    this.walkDir = 0; this.walkTarget = null;
    this.events.push({ kind: 'fall', reason });
  }

  // --- dragging ---
  grabAt(px, py) {
    this.thrown = false; this.peek = null;
    this.state = 'held'; this.platform = null; this.vx = this.vy = 0; this.walkDir = 0; this.walkTarget = null;
    this.jumping = null; this.fly = null;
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
    this.thrown = Math.hypot(this.vx, this.vy) > 400;
    this.samples = [];
    this.events.push({ kind: 'release', vx: Math.round(this.vx), vy: Math.round(this.vy), x: Math.round(this.x), y: Math.round(this.y), up: Math.round(this.extentUp || 0), plats: [...this.plats.values()].map((p) => [p.id.slice(-4), Math.round(p.x1), Math.round(p.x2), Math.round(p.y)]) });
    // let go with a window's top edge at her chest or head: she catches it (not when thrown hard)
    const ledge = Math.hypot(this.vx, this.vy) < 900 ? this.ledgeNear() : null;
    if (ledge) this.hangFrom(ledge, 'caught');
  }

  // A window top edge between her chest and just above her head, under her (for catching it).
  ledgeNear() {
    let best = null;
    const top = this.y - Math.max(this.H * 0.95, this.extentUp || 0) - this.H * 0.15, chest = this.y - this.H * 0.3;
    for (const p of this.plats.values()) {
      if (p.floor || this.x < p.x1 + this.halfWidth * 0.3 || this.x > p.x2 - this.halfWidth * 0.3) continue;
      if (p.y < top || p.y > chest) continue;
      if (!best || Math.abs(p.y - (this.y - this.hangReach)) < Math.abs(best.y - (this.y - this.hangReach))) best = p;
    }
    return best;
  }

  // Hang from platform p's edge by her hands (caught it, or climbed to a top with no room to stand).
  hangFrom(p, why) {
    this.state = 'hang'; this.platform = p.id; this.walkDir = 0; this.walkTarget = null; this.vx = this.vy = 0;
    this.jumping = null; this.fly = null; this.thrown = false;
    this.x = Math.max(p.x1 + this.halfWidth * 0.3, Math.min(p.x2 - this.halfWidth * 0.3, this.x));
    const ny = p.y + this.hangReach;
    this.lag[1] -= ny - this.y; this.lagTau = 0.12; this.y = ny;
    this.events.push({ kind: why || 'hanging', platform: p.id, room: this.bestPose(p) });
    return true;
  }

  hop(vy) { if (this.state === 'ground') { this.state = 'air'; this.platform = null; } this.vy = -vy; }

  // --- moves the brain asks for ---
  // free: may go past the platform's ends and the screen sides (peeking from behind an edge)
  walkTo(x, free = false) {
    if (this.state !== 'ground') return;
    const p = this.plat(this.platform), hw = this.halfWidth;
    const lo = free ? -this.H : Math.max(p ? p.x1 : 0, hw), hi = free ? this.world.w + this.H : Math.min(p ? p.x2 : this.world.w, this.world.w - hw);
    this.walkTarget = Math.max(lo, Math.min(hi, x));
  }
  stopWalking() { this.walkDir = 0; this.walkTarget = null; }

  // Highest point an aimed jump can reach above her feet.
  get jumpRise() { return this.H * (this.B.jump_height || 0.9); }

  // Plan an aimed jump from (fx, fy) to x on platform `to`: {vx, vy} or null if out of reach.
  planJump(fx, fy, to, x) {
    const g = this.S.gravity, ceil = this.ceilY + this.H * 1.05;
    // apex: a little above the higher end, below the bar (starting right under the bar: no rise at all)
    const top = Math.min(fy, Math.max(ceil, Math.min(fy, to.y) - this.H * 0.35));
    if (fy - top > this.jumpRise + 1 || top > to.y) return null;
    const vy = -Math.sqrt(2 * g * (fy - top));
    const t = -vy / g + Math.sqrt(2 * (to.y - top) / g);
    const vx = (x - fx) / t;
    if (Math.abs(vx) > this.H * 4) return null;               // too far to jump
    return { vx, vy };
  }

  jumpTo(to, x) {
    if (this.state !== 'ground') return false;
    const plan = this.planJump(this.x, this.y, to, x);
    if (!plan) return false;
    this.vx = plan.vx; this.vy = plan.vy;
    this.jumping = { from: this.platform, to: to.id };
    this.state = 'air'; this.platform = null; this.walkDir = 0; this.walkTarget = null;
    if (Math.abs(this.vx) > 5) this.facing = Math.sign(this.vx);
    this.events.push({ kind: 'jump', to: to.id });
    return true;
  }

  // Where she stands to climb side `side` (-1 left, 1 right) of window platform p: just outside the
  // side, or just inside (on the window's front) when the screen edge leaves no room outside.
  climbStartX(p, side) {
    const off = this.halfWidth * 0.55, hw = this.halfWidth, edge = side < 0 ? p.wx1 : p.wx2;
    const x = side < 0 ? edge - off : edge + off;
    return x < hw || x > this.world.w - hw ? (side < 0 ? edge + off : edge - off) : x;
  }

  // Lower herself over the front of the platform she stands on and hang from its edge.
  hangHere() {
    if (this.state !== 'ground' || this.platform === FLOOR) return false;
    this.state = 'hang'; this.walkDir = 0; this.walkTarget = null; this.vx = this.vy = 0;
    const p = this.plat(this.platform);
    const ny = p.y + this.hangReach;
    this.lag[1] -= ny - this.y; this.lagTau = 0.3; this.y = ny;
    return true;
  }

  // From a hang: pull back up onto the edge.
  // allowLow: also onto a top with room only to sit or lie (the brain then sits / lies down there)
  pullUp(allowLow = false) {
    if (this.state !== 'hang') return false;
    const p = this.plat(this.platform);
    if (!p || !this.fits(p, allowLow ? 'lie' : 'stand')) return false;   // no room above that edge
    this.state = 'ground';
    this.lag[1] += this.y - p.y; this.lagTau = 0.35; this.y = p.y;
    this.events.push({ kind: 'land', impact: 0, platform: p.id, soft: true });
    return true;
  }

  // Slide off the front of a top with no room to stand (instead of standing up into the bar).
  letGoLow() {
    if (this.state !== 'ground' || this.platform === FLOOR) return;
    this.skipPlat = this.platform;
    this.fall('slide-off');
  }

  letGo() { if (this.state === 'hang' || this.state === 'climb') { const was = this.state; this.state = 'ground'; this.fall(was === 'hang' ? 'let-go' : 'climb-off'); } }

  // Climb a window side: `to` is the window's platform, side -1 = its left side, 1 = its right side.
  climb(to, side) {
    if (this.state !== 'ground') return false;
    this.climbX = this.climbStartX(to, side);
    this.climbSide = side;
    this.facing = -side;              // facing the wall: left side -> faces right
    this.state = 'climb'; this.platform = to.id; this.walkDir = 0; this.walkTarget = null; this.vx = this.vy = 0;
    this.lag[0] -= this.climbX - this.x; this.lagTau = 0.15; this.x = this.climbX;
    return true;
  }

  // Fly to (x, y); lands on `platform` there if given.
  flyTo(x, y, platform = null) {
    if (this.state === 'held') return;
    if (this.state !== 'fly') { this.events.push({ kind: 'takeoff' }); this.vx *= 0.5; this.vy = Math.min(this.vy, 0) - 60; }
    this.state = 'fly'; this.platform = null; this.walkDir = 0; this.walkTarget = null; this.jumping = null;
    // free flight stays below the bar; a platform is a safe target already (only made where she fits)
    const ceil = this.ceilY + Math.max(this.H * 1.05, this.extentUp || 0) + 4;
    const p = platform && this.plat(platform);
    this.fly = { x: Math.max(this.halfWidth, Math.min(this.world.w - this.halfWidth, x)),
      y: p ? p.y : Math.max(ceil, Math.min(this.world.h, y)), platform, speed: this.B.fly_speed || 160 };
  }

  // --- simulation ---
  get moving() {
    return this.state === 'air' || this.state === 'held' || this.state === 'fly' || Math.abs(this.vx) > 1 || Math.abs(this.vy) > 1 ||
      this.walkDir !== 0 || this.walkTarget !== null || Math.abs(this.lag[0]) > 0.5 || Math.abs(this.lag[1]) > 0.5 ||
      (this.state === 'climb');
  }

  step(dt) {
    // ease out the visual lag (riding: ~80 ms; pull-ups and hang drops: longer)
    const k = Math.exp(-dt / this.lagTau);
    this.lag[0] *= k; this.lag[1] *= k;
    if (Math.abs(this.lag[0]) < 0.3) this.lag[0] = 0;
    if (Math.abs(this.lag[1]) < 0.3) this.lag[1] = 0;

    const S = this.S, W = this.world.w, hw = this.halfWidth;
    switch (this.state) {
      case 'held': return;
      case 'hang': {
        const p = this.plat(this.platform);
        if (!p || this.x < p.x1 - this.footTol || this.x > p.x2 + this.footTol) { this.letGo(); return; }
        this.y = p.y + this.hangReach;
        return;
      }
      case 'climb': return this.stepClimb(dt);
      case 'fly': return this.stepFly(dt);
      case 'ground': return this.stepGround(dt, S, W, hw);
      default: return this.stepAir(dt, S, W, hw);
    }
  }

  stepGround(dt, S, W, hw) {
    const p = this.plats.get(this.platform);
    const free = !!this.peek;                       // peeking: past the screen sides / platform ends
    if (!p) { this.fall('platform-gone'); return this.step(dt); }
    this.y = p.y;
    if (this.walkTarget !== null) {
      const d = this.walkTarget - this.x;
      if (Math.abs(d) < 2) { this.x = this.walkTarget; this.walkTarget = null; this.walkDir = 0; this.vx = 0; this.events.push({ kind: 'arrived' }); }
      else this.walkDir = Math.sign(d);
    }
    if (this.walkDir) {
      this.vx = this.walkDir * this.walkSpeed;
      if (this.walkTarget !== null) {          // don't overshoot the target
        const d = this.walkTarget - this.x;
        if (Math.abs(this.vx * dt) > Math.abs(d)) this.vx = d / dt;
      }
    } else {
      this.vx *= Math.exp(-S.ground_friction * dt);
      if (Math.abs(this.vx) < 3) this.vx = 0;
    }
    this.x += this.vx * dt;
    if (!free) {
      this.wallClamp(hw, W);
      if (this.x < p.x1 - this.footTol || this.x > p.x2 + this.footTol) this.fall('edge');
    }
    if (Math.abs(this.vx) > 5) this.facing = Math.sign(this.vx);
  }

  stepAir(dt, S, W, hw) {
    const prevY = this.y;
    this.vy += S.gravity * dt;
    if (!this.jumping) this.vx *= Math.exp(-S.air_drag * dt);
    this.x += this.vx * dt; this.y += this.vy * dt;
    this.wallClamp(hw, W);

    // ceiling: the reserved bar area at the top (Noctalia), measured at the top of her drawn box
    const headroom = Math.max(this.H * 0.95, this.extentUp || 0), ceil = this.ceilY;
    if (this.y - headroom < ceil && this.vy < 0) {
      this.y = ceil + headroom;
      this.vy = -this.vy * S.bounce_ceiling;
      this.vx *= 0.7;
    }

    // landing: the highest platform her feet crossed this step, while moving down
    if (this.vy > 0) {
      let hit = null;
      for (const p of this.plats.values()) {
        if (this.jumping && p.id === this.jumping.from && p.id !== this.jumping.to) continue;
        if (!p.floor && !this.fits(p, 'lie')) continue;     // no room on it: she passes in front of it
        if (p.id === this.skipPlat) continue;                // slid off it
        if (prevY <= p.y + 0.5 && this.y >= p.y && this.x >= p.x1 - this.footTol && this.x <= p.x2 + this.footTol) {
          if (!hit || p.y < hit.y) hit = p;
        }
      }
      if (!hit && this.y >= this.world.h) hit = this.plats.get(FLOOR);
      if (hit) this.land(hit);
    }
    if (Math.abs(this.vx) > 5) this.facing = Math.sign(this.vx);
  }

  stepClimb(dt) {
    const p = this.plat(this.platform);
    if (!p) { this.letGo(); return; }
    this.x = this.climbX;
    const topY = p.y + this.hangReach;                     // hands reach the top edge here
    this.vy = -(this.B.climb_speed || 45);
    this.y = Math.max(topY, this.y + this.vy * dt);
    if (this.y <= topY + 0.5 && !this.fits(p, 'stand')) {
      // no room to stand up there: she stays hanging from the top edge
      this.y = topY; this.vy = 0;
      this.x = this.climbSide < 0 ? Math.max(p.x1 + this.halfWidth * 0.6, this.climbX) : Math.min(p.x2 - this.halfWidth * 0.6, this.climbX);
      this.lag[0] += this.climbX - this.x; this.lagTau = 0.3;
      return this.hangFrom(p, 'hanging');
    }
    if (this.y <= topY + 0.5) {
      // pull up onto the top, a little in from the side
      this.state = 'ground'; this.vy = 0;
      const nx = this.climbSide < 0 ? Math.max(p.x1, this.climbX) + this.halfWidth * 0.9 : Math.min(p.x2, this.climbX) - this.halfWidth * 0.9;
      this.lag[0] += this.x - nx; this.lag[1] += this.y - p.y; this.lagTau = 0.3;
      this.x = nx; this.y = p.y;
      this.events.push({ kind: 'land', impact: 0, platform: p.id, soft: true, climbed: true });
    }
  }

  stepFly(dt) {
    const f = this.fly;
    if (!f) { this.fall('fly-end'); return; }
    const dx = f.x - this.x, dy = f.y - this.y, d = Math.hypot(dx, dy);
    // arrive: full speed far away, slowing down within ~1.2 s of the target
    const want = Math.min(f.speed, d * 1.6), k = Math.min(1, dt * 3);
    const tx = d > 0.1 ? dx / d * want : 0, ty = d > 0.1 ? dy / d * want : 0;
    this.vx += (tx - this.vx) * k; this.vy += (ty - this.vy) * k;
    this.x += this.vx * dt; this.y += this.vy * dt;
    if (Math.abs(this.vx) > 8) this.facing = Math.sign(this.vx);
    if (d < 3 && Math.hypot(this.vx, this.vy) < 25) {
      const p = f.platform && this.plat(f.platform);
      this.fly = null; this.vx = this.vy = 0;
      if (p && Math.abs(p.y - this.y) < 6 && this.x >= p.x1 - this.footTol && this.x <= p.x2 + this.footTol) {
        this.y = p.y; this.state = 'ground'; this.platform = p.id;
        this.events.push({ kind: 'land', impact: 0, platform: p.id, soft: true, flew: true });
      } else {
        this.state = 'air';
        this.events.push({ kind: 'arrived', flying: true });
      }
    }
  }

  land(p) {
    const impact = this.vy;
    this.skipPlat = null;
    this.y = p.y;
    const aimed = !!this.jumping;
    this.jumping = null;
    // only a throw bounces: a plain fall lands at once (a bounce before the hard landing read as a stutter)
    if (!aimed && this.thrown && impact > this.S.bounce_min_speed && this.S.bounce_floor > 0) {
      this.vy = -impact * this.S.bounce_floor;
      this.vx *= 0.6;
      this.events.push({ kind: 'bounce', impact: Math.round(impact) });
      return;
    }
    this.vy = 0; this.vx *= aimed ? 0.15 : 0.5; this.thrown = false;
    this.state = 'ground'; this.platform = p.id;
    // a top with room to sit or lie but not to stand: she lands low and settles into that pose
    const low = p.floor || this.fits(p, 'stand') ? null : this.fits(p, 'sit') ? 'sit' : 'lie';
    if (low) this.vx = 0;
    this.events.push({ kind: 'land', impact: Math.round(impact), platform: p.id, aimed, low });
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
    this.peek = null;
    this.x = x; this.y = y; this.vx = this.vy = 0; this.state = 'air'; this.platform = null; this.lag = [0, 0];
    this.jumping = null; this.fly = null; this.walkTarget = null; this.walkDir = 0;
  }
}
