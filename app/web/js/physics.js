// Her body in screen space (logical px, y down). (x, y) is the point between her feet.
// Platforms are horizontal segments: the screen bottom plus the visible top edges of windows,
// sent by the host from Hyprland IPC. Each window platform also carries its window's sides
// (wx1, wx2) and bottom (wy2), which she can climb.
//
// States:
//   ground  standing/walking/sitting on a platform (rides it when it moves)
//   air     falling, thrown, or an aimed jump
//   held    dragged by the user
//   hang    hanging from a platform's edge by her hands (y = edge + her reach; main pins her hands on the
//           edge every frame, measured from the posed hand bones, so it fits every model). hangSide 0: in front
//           of the window, facing it (back to you); -1/1: braced at the window's top corner on that side, side-on
//   climb   climbing a wall up or down: a window side or a screen side (side-on, facing it), or a window's
//           front (wall.face: her back to you)
//   pull    a scripted move at an edge, driven by main.js (ledge.js): pulling up onto the top, or pushing off
//           to drop; her hands stay on the edge until her feet are on it. Physics only rides the platform.
//   fly     flying along a smooth path to a target point, no gravity
//
// The bar's lower edge is a ledge ('bar'): she can hang from it (caught, or at the top of a screen-side
// climb), never stand on it. Tiled windows side by side at the same height count as one floor for walking
// (she steps over the gap between them).
//
// Room above a window top (Phase 2 round 3): every visible top edge is a platform, however close it is to
// the screen top (maximized and tiled windows start right under the bar; she may overlap the bar). What
// fits there decides what she does: stand (0.95 of her height), sit (0.62), lie (0.34), else she can only
// hang from it. Let go near a top edge, she catches it. Peeking: she may stand past the screen sides.

const FLOOR = 'floor', BAR = 'bar';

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
    this.ledSpeed = 0;                // px/s while she is led by the hand (handhold.js); 0: her own pace
    this.drive = null;                // px/s sideways (signed) while her walking clips move her (gait.js); null: walkSpeed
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
    this.climbDir = -1;               // -1 up, 1 down
    this.wall = null;                 // {x, side, top (platform id), bottom (y)} while climbing
    this.hangSince = 0;
    this.hangSide = 0;                // 0: front hang; -1/1: braced at the left/right top corner (side-on)
    this.pull = null;                 // {kind: 'front'|'side'|'drop', side} while state is 'pull'
    this.climbSpeed = 0;              // px/s up a wall: set by main from the clip (0: settings climb_speed)
    this.climbDownSpeed = 0;          // px/s down (the down clip's own pace)
    this.fly = null;                  // see flyTo
    this.extentUp = heightPx;
    this.setWorld(this.world);
  }

  configure(settings, heightPx) {
    const was = this.H;
    this.S = settings.physics; this.B = settings.behavior; this.H = heightPx;
    if (was && was !== heightPx) this.resized(heightPx / was);
  }

  // Another size while she stands, sits, hangs or climbs somewhere: she stays there. What she may overhang an end by,
  // and how far beside a wall she is, go with her size (smaller, and she would be past the end and fall off).
  resized(k) {
    if (this.hangOff) this.hangOff *= k;
    const w = this.wall;
    if (this.state === 'climb' && w && w.edge !== undefined) { w.x = this.climbX = w.edge + (w.x - w.edge) * k; return; }
    const p = this.state === 'ground' || this.state === 'hang' ? this.plats.get(this.platform) : null;
    if (!p || p.floor || this.hangSide) return;
    const x = Math.max(p.x1 - this.footTol, Math.min(p.x2 + this.footTol, this.x));
    if (x !== this.x) { this.lag[0] += this.x - x; this.x = x; }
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
    // the bar's lower edge: a ledge to hang from (never to stand on: no room above it)
    if ((world.top || 0) > 4) this.plats.set(BAR, { id: BAR, x1: world.bar?.x1 ?? 0, x2: world.bar?.x2 ?? world.w, y: world.top, ledge: true });
    for (const p of world.platforms || []) this.plats.set(p.id, p);
    for (const p of this.own || []) this.plats.set(p.id, p);        // her corner's (parts/corner.js): only where its own activities put her
    // Window tops just under the bar (maximized and tiled windows start a few px below it): with the bar
    // shown she hangs from the bar's edge instead, not from the strip under it.
    const bar = this.plats.get(BAR);
    if (bar) for (const p of world.platforms || []) if (p.y >= bar.y - 1 && p.y - bar.y <= this.H * 0.1 && p.x1 < bar.x2 && p.x2 > bar.x1) p.underBar = true;
    if (this.state === 'fly' && this.fly?.platform && !this.plats.has(this.fly.platform)) this.retargetFlight();
    if (this.state === 'held' && this.snap?.kind === 'sit') {
      const p = this.plats.get(this.snap.id);
      if (!p || !this.fits(p, 'sit')) this.unsnap('gone'); else this.y = p.y;
      return;
    }
    const attached = this.state === 'ground' || this.state === 'hang' || this.state === 'climb' || this.state === 'pull';
    if (!attached || this.platform === FLOOR) return;
    const was = old.get(this.platform);
    let now = this.plats.get(this.platform);
    if (!now && was) {
      // the same edge under a new id (a window above now splits it, a tiled window was re-made): keep standing
      now = [...this.plats.values()].find((q) => !q.floor && Math.abs(q.y - was.y) < 3 && this.x >= q.x1 - this.footTol && this.x <= q.x2 + this.footTol);
      if (now) this.platform = now.id;
    }
    if (!now && was && this.state === 'hang') {
      // the edge she hangs from went away (the bar hid): she grabs the nearest edge within reach above or
      // below her hands (the window top that moved up into its place), else she falls
      let q = null;
      for (const c of this.plats.values()) {
        if (c.floor || this.x < c.x1 - this.footTol || this.x > c.x2 + this.footTol || Math.abs(c.y - was.y) > this.H * 0.3) continue;
        if (!q || Math.abs(c.y - was.y) < Math.abs(q.y - was.y)) q = c;
      }
      if (q && this.hangFrom(q.underBar && bar ? bar : q, 'regrip', 0, was.id)) return;
    }
    if (!now) { this.fall('platform-gone'); return; }
    if (was) {
      // Ride the window: moved -> keep her offset from its left edge; resized -> keep her fraction along it.
      const ww = was.x2 - was.x1, nw = now.x2 - now.x1;
      const nx = Math.abs(nw - ww) < 1 ? this.x + now.x1 - was.x1 : now.x1 + (this.x - was.x1) / Math.max(1, ww) * nw;
      const dx = nx - this.x, dy = now.y - was.y;
      if (dx || dy) {
        this.x += dx; this.y += dy; this.climbX += dx;
        if (this.wall) { this.wall.x += dx; if (!this.wall.screen) this.wall.edge += dx; if (this.wall.bottom !== undefined && now.wy2 !== undefined && was.wy2 !== undefined) this.wall.bottom += now.wy2 - was.wy2; }
        if (this.walkTarget !== null) this.walkTarget += dx;
        this.lag[0] -= dx; this.lag[1] -= dy; this.lagTau = 0.08;
      }
      // the edge moved out from under her (resized, or now covered there): she falls
      if (this.state === 'ground' && (this.x < now.x1 - this.footTol || this.x > now.x2 + this.footTol) && !this.peek) this.fall('edge-moved');
    }
    // hanging from a window top that is now just under the shown bar: over to the bar's edge
    if (this.state === 'hang' && now.underBar && bar && this.platform !== BAR && !this.hangFrom(bar, 'regrip', 0, now.id)) this.letGo();
  }

  fall(reason) {
    if (this.state === 'air' || this.state === 'held') return;
    this.state = 'air'; this.platform = null; this.vy = Math.min(this.vy, 0); this.fly = null;
    this.walkDir = 0; this.walkTarget = null; this.pull = null; this.hangSide = 0; this.wall = null;
    this.events.push({ kind: 'fall', reason });
  }

  // --- dragging ---
  grabAt(px, py) {
    this.thrown = false; this.peek = null; this.snap = null; this.wall = null; this.pull = null; this.hangSide = 0;
    this.state = 'held'; this.platform = null; this.vx = this.vy = 0; this.walkDir = 0; this.walkTarget = null;
    this.jumping = null; this.fly = null;
    this.grab = [px - this.x, py - this.y]; this.samples = [[performance.now(), px, py]];
    this.heldAt = performance.now(); this.cursor = [px, py]; this.press = [px, py];
  }

  // --- Mate Engine's snaps while dragged ---
  // sit: her hips came to a window's top edge: she sits on it, sliding along it with the cursor; pulled more
  //      than ~25% of her height up or down, she comes off it. Let go: she stays seated there.
  // hide: her hand came to a screen side: she hides behind it and peeks out, following the cursor up and
  //      down; pulled 24 px back in, she comes out. Let go: she clings to the side, then climbs down.
  snapSit(p, hipsX) {
    if (this.state !== 'held') return;
    const [cx, cy] = this.cursor;
    this.snap = { kind: 'sit', id: p.id, cy, gx: cx - hipsX };
    this.lag[0] += this.x - hipsX; this.lag[1] += this.y - p.y; this.lagTau = 0.075;     // Mate Engine: 0.075 s
    this.x = hipsX; this.y = p.y;
    this.events.push({ kind: 'snap', what: 'sit', platform: p.id });
  }
  snapHide(side, x) {
    if (this.state !== 'held') return;
    const [cx, cy] = this.cursor;
    this.snap = { kind: 'hide', side, x, cx, gy: cy - this.y };
    this.lag[0] += this.x - x; this.lagTau = 0.1; this.x = x;                           // Mate Engine: 0.1 s
    this.events.push({ kind: 'snap', what: 'hide', side });
  }
  unsnap(why) {
    if (!this.snap) return;
    const kind = this.snap.kind;
    this.snap = null; this.unsnapAt = performance.now();
    const nx = this.cursor[0] - this.grab[0], ny = this.cursor[1] - this.grab[1];
    this.lag[0] += this.x - nx; this.lag[1] += this.y - ny; this.lagTau = 0.12;
    this.x = nx; this.y = ny;
    this.events.push({ kind: 'unsnap', what: kind, why });
  }

  dragTo(px, py) {
    const now = performance.now();
    this.cursor = [px, py];
    this.samples.push([now, px, py]);
    while (this.samples.length > 2 && now - this.samples[0][0] > 120) this.samples.shift();
    const s = this.snap;
    if (s?.kind === 'sit') {
      const p = this.plat(s.id), hw = this.halfWidth;
      if (p && Math.abs(py - s.cy) <= this.H * 0.25) {
        this.x = Math.max(p.x1 + hw * 0.4, Math.min(p.x2 - hw * 0.4, px - s.gx)); this.y = p.y;
        return;
      }
      this.unsnap(p ? 'pulled' : 'gone');
      return;
    }
    if (s?.kind === 'hide') {
      if ((s.side < 0 ? px - s.cx : s.cx - px) <= 24) { this.y = py - s.gy; return; }
      this.unsnap('pulled');
      return;
    }
    this.x = px - this.grab[0]; this.y = py - this.grab[1];
  }

  // The cursor's velocity at release (px/s): a least-squares line through its positions over the last
  // 80 ms (one late or bunched mouse event doesn't skew it). Still for 50 ms before letting go: 0 (a drop).
  releaseVelocity(now) {
    const s = this.samples.filter((q) => now - q[0] <= 80);
    if (s.length < 2 || now - s[s.length - 1][0] > 50) return [0, 0];
    const n = s.length, mt = s.reduce((a, q) => a + q[0], 0) / n;
    let stt = 0, sx = 0, sy = 0;
    for (const q of s) { const t = (q[0] - mt) / 1000; stt += t * t; }
    if (stt < 1e-8) return [0, 0];
    const mx = s.reduce((a, q) => a + q[1], 0) / n, my = s.reduce((a, q) => a + q[2], 0) / n;
    for (const q of s) { const t = (q[0] - mt) / 1000; sx += t * (q[1] - mx); sy += t * (q[2] - my); }
    return [sx / stt, sy / stt];
  }

  release() {
    if (this.state !== 'held') return;
    const s = this.snap;
    const [cvx, cvy] = this.releaseVelocity(performance.now());     // before the samples are cleared
    this.snap = null; this.samples = [];
    if (s?.kind === 'sit' && this.plat(s.id)) {                 // stays seated on the window edge
      this.state = 'ground'; this.platform = s.id; this.vx = this.vy = 0;
      this.events.push({ kind: 'land', impact: 0, platform: s.id, soft: true, seated: true });
      return;
    }
    if (s?.kind === 'hide' && !this.low(this.plats.get(BAR))) {                                    // clings to the screen side, peeking out
      const W = this.world.w;
      this.state = 'ground';
      this.startClimb({ x: s.x, side: -s.side, top: 'bar', bottom: this.world.h, screen: true, edge: s.side < 0 ? 0 : W, peek: s.side }, 0);
      this.events.push({ kind: 'cling', side: s.side });
      return;
    }
    this.state = 'air';
    let vx = cvx * this.S.throw_scale, vy = cvy * this.S.throw_scale;
    const sp = Math.hypot(vx, vy), max = this.S.max_throw_speed;
    if (sp > max) { vx *= max / sp; vy *= max / sp; }
    this.vx = vx; this.vy = vy;
    this.thrown = Math.hypot(this.vx, this.vy) > 400;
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
  // side: 0 in front of the window (facing it); -1/1 braced at its top corner on that side (after a side climb)
  hangFrom(p, why, side = 0, from = null) {
    if (p.underBar && this.plats.has(BAR)) { p = this.plats.get(BAR); side = 0; }      // the bar's edge, not the strip under it
    if (this.low(p)) return false;
    this.state = 'hang'; this.platform = p.id; this.walkDir = 0; this.walkTarget = null; this.vx = this.vy = 0;
    this.jumping = null; this.fly = null; this.thrown = false; this.hangSide = side; this.pull = null;
    this.hangOff = side && p.wx1 !== undefined ? this.x - (side < 0 ? p.wx1 : p.wx2) : 0;
    const hw = this.halfWidth, W = this.world.w;
    if (!side) this.x = Math.max(Math.max(p.x1 + hw * 0.3, hw), Math.min(Math.min(p.x2 - hw * 0.3, W - hw), this.x));
    const ny = p.y + this.hangReach;
    this.lag[1] -= ny - this.y; this.lagTau = 0.12; this.y = ny;
    this.hangSince = performance.now(); this.wall = null;
    this.events.push({ kind: why || 'hanging', platform: p.id, room: this.bestPose(p), ...(from ? { from } : {}) });
    return true;
  }

  hop(vy) { if (this.state === 'ground') { this.state = 'air'; this.platform = null; } this.vy = -vy; }

  // --- moves the brain asks for ---
  // free: may go past the platform's ends and the screen sides (peeking from behind an edge)
  walkTo(x, free = false) {
    if (this.state !== 'ground') return;
    const hw = this.halfWidth;
    const lo = free ? -this.H : this.x - this.room(-1), hi = free ? this.world.w + this.H : this.x + this.room(1);
    this.walkTarget = Math.max(Math.min(lo, this.x), Math.min(Math.max(hi, this.x), x));
    void hw;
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

  // An edge she could take hold of from the floor (she is big, or it is low): hanging there would be standing with both arms up. No climb, no hang.
  low(p) { return !!p && p.y > this.world.h - this.hangReach * 1.15; }

  // Lower herself over the front of the platform she stands on and hang from its edge.
  hangHere() {
    if (this.state !== 'ground' || this.platform === FLOOR || this.low(this.plat(this.platform))) return false;
    this.state = 'hang'; this.walkDir = 0; this.walkTarget = null; this.vx = this.vy = 0; this.hangSide = 0;
    const p = this.plat(this.platform);
    const ny = p.y + this.hangReach;
    this.lag[1] -= ny - this.y; this.lagTau = 0.3; this.y = ny;
    this.hangSince = performance.now(); this.wall = null;
    this.events.push({ kind: 'hanging', platform: p.id, room: this.bestPose(p), lowered: true });
    return true;
  }

  // From a hang: pull back up onto the edge (a scripted move, see startPull).
  // allowLow: also onto a top with room only to sit or lie (the brain then sits / lies down there)
  pullUp(allowLow = false) {
    if (this.state !== 'hang') return false;
    const p = this.plat(this.platform);
    if (!p || !this.fits(p, allowLow ? 'lie' : 'stand')) return false;   // no room above that edge
    return this.startPull(this.hangSide ? 'side' : 'front');
  }

  // A scripted move at the edge she holds (main.js / ledge.js animates it and ends it):
  //   'front' / 'side': pull up onto the top (then finishPull), 'drop': push off and let go (then dropFrom)
  startPull(kind) {
    const p = this.plat(this.platform);
    if (!p) return false;
    this.state = 'pull'; this.walkDir = 0; this.walkTarget = null; this.vx = this.vy = 0; this.wall = null;
    this.pull = { kind, side: this.hangSide, t0: performance.now() };
    this.y = p.y + this.hangReach;
    this.events.push({ kind: 'pull', what: kind, platform: p.id });
    return true;
  }

  // The pull-up ended with her feet on the top at x (where the picture has them): she stands there.
  finishPull(x) {
    if (this.state !== 'pull') return;
    const p = this.plat(this.platform);
    if (!p) { this.state = 'hang'; this.letGo(); return; }
    const hw = this.halfWidth;
    this.state = 'ground'; this.pull = null; this.hangSide = 0;
    this.x = Math.max(p.x1 + hw * 0.2, Math.min(p.x2 - hw * 0.2, x)); this.y = p.y;
    const pose = this.bestPose(p);
    this.events.push({ kind: 'land', impact: 0, platform: p.id, soft: true, climbed: true, low: pose === 'stand' ? null : pose });
  }

  // Pushed off the edge: from here (feet at x, y) she falls with this velocity.
  dropFrom(x, y, vx = 0, vy = 0) {
    if (this.state !== 'pull' && this.state !== 'hang') return;
    this.state = 'air'; this.platform = null; this.pull = null; this.hangSide = 0; this.wall = null;
    this.x = x; this.y = y; this.vx = vx; this.vy = vy; this.thrown = false;
    this.events.push({ kind: 'fall', reason: 'drop' });
  }

  // Slide off the front of a top with no room to stand (instead of standing up into the bar).
  letGoLow() {
    if (this.state !== 'ground' || this.platform === FLOOR) return;
    this.skipPlat = this.platform;
    this.fall('slide-off');
  }

  letGo() {
    if (this.state === 'hang' || this.state === 'climb' || this.state === 'pull') {
      const was = this.state; this.state = 'ground'; this.wall = null; this.pull = null; this.hangSide = 0;
      this.fall(was === 'climb' ? 'climb-off' : 'let-go');
    }
  }

  // Climb a window side: `to` is the window's platform, side -1 = its left side, 1 = its right side.
  climb(to, side) {
    if (this.state !== 'ground') return false;
    return this.startClimb({ x: this.climbStartX(to, side), side, top: to.id, bottom: to.wy2 ?? this.world.h, edge: side < 0 ? to.wx1 : to.wx2 }, -1);
  }

  // Climb a window's front, her back to you, straight up from where she stands to its top edge.
  climbFace(to) {
    if (this.state !== 'ground') return false;
    const hw = this.halfWidth, x = Math.max(to.x1 + hw, Math.min(to.x2 - hw, this.x));
    return this.startClimb({ x, side: 0, face: true, top: to.id, bottom: to.wy2 ?? this.world.h }, -1);
  }

  climbStartXScreen(edge) { const off = this.halfWidth * 0.55; return edge <= 0 ? off : this.world.w - off; }

  // Climb a screen side (-1 left, 1 right) from the floor up to the bar's lower edge.
  climbScreenSide(side) {
    if (this.state !== 'ground' || !this.plats.has(BAR) || this.low(this.plats.get(BAR))) return false;
    const off = this.halfWidth * 0.55, x = side < 0 ? off : this.world.w - off;
    return this.startClimb({ x, side: -side, top: BAR, bottom: this.world.h, screen: true, edge: side < 0 ? 0 : this.world.w }, -1);
  }

  // wall: {x (where she climbs), side (-1: the wall's face looks left... she faces -side), top, bottom}
  startClimb(wall, dir) {
    this.wall = wall; this.climbX = wall.x; this.climbSide = wall.side; this.climbDir = dir; this.hangSide = 0; this.pull = null;
    if (wall.side) this.facing = -wall.side;         // facing the wall: left side -> faces right
    this.state = 'climb'; this.platform = wall.top; this.walkDir = 0; this.walkTarget = null; this.vx = this.vy = 0;
    this.jumping = null; this.fly = null;
    this.lag[0] -= this.climbX - this.x; this.lagTau = 0.15; this.x = this.climbX;
    this.events.push({ kind: 'climb', dir, top: wall.top, screen: !!wall.screen });
    return true;
  }

  // From a hang: climb down. Braced at a corner: down the window side below her hands; hanging in front of a
  // window: down its front (her back to you); the bar: a screen side within reach. mode: how she gets down
  // ('clip' the climbing-down clip, 'slide' braking with her hands).
  // Returns false when there is no wall to climb down.
  climbDown(mode = 'clip') {
    if (this.state !== 'hang') return false;
    const p = this.plat(this.platform);
    let w = null;
    if (p && !p.ledge && this.hangSide) {
      const edge = this.hangSide < 0 ? p.wx1 : p.wx2;
      w = { x: this.x, side: this.hangSide, top: p.id, bottom: p.wy2 ?? this.world.h, edge };
    } else if (p && !p.ledge && p.wx1 !== undefined && (p.wy2 ?? 0) > p.y + this.H * 0.3) {
      w = { x: this.x, side: 0, face: true, top: p.id, bottom: p.wy2 ?? this.world.h };
    } else w = this.wallNear();
    if (!w) return false;
    w.mode = mode;
    this.state = 'ground';            // (startClimb wants to come from a stand)
    this.startClimb(w, 1);
    this.vy = 0;
    return true;
  }

  // A wall within reach of where she hangs: the side of the window whose top she hangs from (on the window's
  // front, inside, when the screen side leaves no room outside), or a screen side.
  wallNear() {
    const p = this.plat(this.platform); if (!p) return null;
    const reach = this.H * 0.5, W = this.world.w, off = this.halfWidth * 0.55;
    const cands = [];
    if (p.id === BAR) {
      if (this.x < reach + this.halfWidth) cands.push({ x: off, side: 1, top: BAR, bottom: this.world.h, screen: true, edge: 0 });
      if (this.x > W - reach - this.halfWidth) cands.push({ x: W - off, side: -1, top: BAR, bottom: this.world.h, screen: true, edge: W });
    } else if (p.wx1 !== undefined) {
      for (const side of [-1, 1]) {
        const edge = side < 0 ? p.wx1 : p.wx2;
        if (Math.abs(this.x - edge) > reach) continue;
        cands.push({ x: this.climbStartX(p, side), side, top: p.id, bottom: p.wy2 ?? this.world.h, edge });
      }
    }
    cands.sort((a, b) => Math.abs(a.x - this.x) - Math.abs(b.x - this.x));
    return cands[0] || null;
  }

  // Fly to (x, y); lands on `platform` there if given.
  // Fly to (x, y) along a smooth curve: she leaves along her current motion (straight up from a stand: the
  // take-off), and when she lands on a platform she comes in from above and settles down onto it. Her speed
  // eases in and out along the curve (no sudden turns or stops). platform: land on it at the end (it may move
  // meanwhile: the end of the curve follows it); without one she hovers there until the next flyTo.
  // through: a point to pass (she keeps going at speed, the next flyTo carries on from her motion)
  flyTo(x, y, platform = null, through = false) {
    if (this.state === 'held') return;
    const from = this.state;
    if (from !== 'fly') this.events.push({ kind: 'takeoff', from });
    const v0 = from === 'fly' || from === 'air' ? [this.vx, this.vy] : [0, 0];
    this.state = 'fly'; this.platform = null; this.walkDir = 0; this.walkTarget = null; this.jumping = null; this.wall = null;
    this.fly = this.flightPath(x, y, platform, v0, from === 'ground');
    this.fly.through = through && !platform;
  }

  get flyCeil() { return this.ceilY + Math.max(this.H * 1.05, this.extentUp || 0) + 4; }

  flightPath(x, y, platform, v0, fromGround) {
    const hw = this.halfWidth, W = this.world.w, ceil = this.flyCeil, floorY = this.world.h;
    const p = platform && this.plat(platform);
    const tx = Math.max(hw, Math.min(W - hw, x)), ty = p ? p.y : Math.max(ceil, Math.min(floorY, y));
    const P0 = [this.x, this.y], d = Math.hypot(tx - P0[0], ty - P0[1]);
    const speed = this.B.fly_speed || 160, T = d / speed + 0.8, sv = Math.hypot(v0[0], v0[1]);
    const lift = Math.min(this.H * 0.9, d * 0.3 + this.H * 0.3);
    const P1 = sv > 20 ? [P0[0] + v0[0] * T / 3, P0[1] + v0[1] * T / 3]
      : [P0[0] + (tx - P0[0]) * 0.12, P0[1] - (fromGround ? lift : lift * 0.3)];
    const P2 = p ? [tx - (tx - P0[0]) * 0.08, ty - Math.min(this.H * 1.1, d * 0.35 + this.H * 0.3)]
      : [tx - (tx - P0[0]) * 0.3, ty - (ty - P0[1]) * 0.3];
    for (const c of [P1, P2]) { c[0] = Math.max(hw, Math.min(W - hw, c[0])); c[1] = Math.max(ceil, Math.min(floorY, c[1])); }
    const f = { x: tx, y: ty, platform, P: [P0, P1, P2, [tx, ty]], speed, moving: true, s: 0, v: 0,
      at: p ? [tx - p.x1, p.x1, p.y] : null };
    this.measurePath(f);
    // start at her current speed along the curve (a turn in the air doesn't brake her)
    const t0 = this.bezTangent(f, 0);
    f.v = Math.max(0, Math.min(speed, v0[0] * t0[0] + v0[1] * t0[1]));
    return f;
  }

  bez(f, u) {
    const [a, b, c, d] = f.P, k = 1 - u;
    const w0 = k * k * k, w1 = 3 * k * k * u, w2 = 3 * k * u * u, w3 = u * u * u;
    return [a[0] * w0 + b[0] * w1 + c[0] * w2 + d[0] * w3, a[1] * w0 + b[1] * w1 + c[1] * w2 + d[1] * w3];
  }
  bezTangent(f, u) {
    const p = this.bez(f, Math.max(0, u - 0.01)), q = this.bez(f, Math.min(1, u + 0.01));
    const l = Math.hypot(q[0] - p[0], q[1] - p[1]) || 1;
    return [(q[0] - p[0]) / l, (q[1] - p[1]) / l];
  }
  measurePath(f) {
    const N = 48; f.len = [0];
    let prev = f.P[0];
    for (let i = 1; i <= N; i++) { const q = this.bez(f, i / N); f.len.push(f.len[i - 1] + Math.hypot(q[0] - prev[0], q[1] - prev[1])); prev = q; }
    f.L = f.len[N];
  }
  // curve parameter u for distance s along the curve
  uAt(f, s) {
    const N = f.len.length - 1;
    if (s <= 0) return 0;
    if (s >= f.L) return 1;
    let i = 1; while (i < N && f.len[i] < s) i++;
    return (i - 1 + (s - f.len[i - 1]) / Math.max(1e-6, f.len[i] - f.len[i - 1])) / N;
  }

  // The window she was flying to closed (or no longer has room): pick another place to land and fly on.
  retargetFlight() {
    const f = this.fly; if (!f) return;
    let best = null;
    for (const q of this.plats.values()) {
      if (q.ledge || (!q.floor && (!this.fits(q, 'stand') || q.x2 - q.x1 < this.H * 0.6))) continue;
      const qx = Math.max(q.x1 + this.halfWidth, Math.min(q.x2 - this.halfWidth, this.x));
      const dd = Math.hypot(qx - this.x, q.y - this.y);
      if (!best || dd < best.d) best = { q, x: qx, d: dd };
    }
    if (!best) { this.fly = null; this.fall('fly-end'); return; }
    this.fly = this.flightPath(best.x, best.q.y, best.q.id, [this.vx, this.vy], false);
    this.events.push({ kind: 'retarget', platform: best.q.id });
  }

  // --- simulation ---
  get moving() {
    return this.state === 'air' || this.state === 'held' || this.state === 'fly' || Math.abs(this.vx) > 1 || Math.abs(this.vy) > 1 ||
      this.walkDir !== 0 || this.walkTarget !== null || Math.abs(this.lag[0]) > 0.5 || Math.abs(this.lag[1]) > 0.5 ||
      this.state === 'climb' || this.state === 'pull';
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
        // (braced at a window's corner she is beside it, not under it: that is fine)
        const tol = this.footTol + (this.hangSide ? this.halfWidth * 1.5 : 0);
        if (!p || this.low(p) || this.x < p.x1 - tol || this.x > p.x2 + tol) { this.letGo(); return; }        // (low: she grew, or the window came down)
        if (this.hangSide && p.wx1 !== undefined) this.x = (this.hangSide < 0 ? p.wx1 : p.wx2) + (this.hangOff ?? 0);   // rides the corner
        this.y = p.y + this.hangReach;
        return;
      }
      case 'climb': return this.stepClimb(dt);
      case 'pull': {
        const p = this.plat(this.platform);
        if (!p) { this.letGo(); return; }
        this.y = p.y + this.hangReach;
        return;
      }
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
      this.vx = this.drive !== null && !this.ledSpeed ? this.drive : this.walkDir * (this.ledSpeed || this.walkSpeed);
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
      if (this.x < p.x1 - this.footTol || this.x > p.x2 + this.footTol) {
        // a neighbour at the same height (tiled windows with a gap): step over onto it
        const next = this.neighbour(p, this.x < p.x1 ? -1 : 1);
        if (next) this.platform = next.id;
        else this.fall('edge');
      }
    }
    if (this.drive !== null && this.walkDir) this.facing = this.walkDir;      // (a clip may sway back a little)
    else if (Math.abs(this.vx) > 5) this.facing = Math.sign(this.vx);
  }

  // The platform right next to p on side dir at the same height (gap smaller than her foot), if any.
  neighbour(p, dir) {
    const gap = this.footTol * 2;
    for (const q of this.plats.values()) {
      if (q === p || q.floor || q.ledge || Math.abs(q.y - p.y) > 3) continue;
      if (dir > 0 ? q.x1 >= p.x2 - 2 && q.x1 - p.x2 <= gap : q.x2 <= p.x1 + 2 && p.x1 - q.x2 <= gap) return q;
    }
    return null;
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
      if (this.vy < -400) this.events.push({ kind: 'hit', where: 'ceiling', impact: Math.round(-this.vy) });
      this.vy = -this.vy * S.bounce_ceiling;
      this.vx *= 0.7;
    }

    // landing: the highest platform her feet crossed this step, while moving down
    if (this.vy > 0) {
      let hit = null;
      for (const p of this.plats.values()) {
        if (this.jumping && p.id === this.jumping.from && p.id !== this.jumping.to) continue;
        if (p.ledge || p.own) continue;                      // the bar's edge: catch it (release), never land on it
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
    const w = this.wall, p = this.plat(this.platform);
    if (!w || !p) { this.letGo(); return; }
    this.x = this.climbX = w.x;
    const speed = this.climbSpeed || this.B.climb_speed || 45;
    if (this.climbDir === 0) { this.vy = 0; return; }       // holding on (peeking from behind the screen side)
    if (w.peek) { w.peek = 0; this.x = this.climbX = w.x = this.climbStartXScreen(w.edge); }
    if (this.climbDir > 0) { if (w.wait > 0) { this.vy = 0; return; } return this.stepClimbDown(dt, w, speed); }
    const topY = p.y + this.hangReach;                     // her hands reach the top edge here
    this.vy = -speed;
    this.y = Math.max(topY, this.y + this.vy * dt);
    if (this.y > topY + 0.5) return;
    // At the top, her hands on the edge: if there is room up there (stand, sit or lie) she pulls herself up
    // onto it (a scripted move: brace, pull up, crouch, stand; her hands stay on the edge until her feet are
    // on it), else she hangs from the edge (braced at the corner after a side climb; the brain then climbs
    // back down, or lets go: she never stays there).
    this.vy = 0; this.y = topY;
    const pose = p.ledge || w.stopAtTop ? null : this.bestPose(p);
    const side = w.face || w.screen ? 0 : w.side;
    this.wall = null;
    if (!pose) {
      const nx = w.screen || w.face ? this.x : side < 0 ? Math.max(p.x1 + this.halfWidth * 0.6, this.x) : Math.min(p.x2 - this.halfWidth * 0.6, this.x);
      if (!side) { this.lag[0] += this.x - nx; this.lagTau = 0.3; this.x = nx; }
      if (!this.hangFrom(p, 'hanging', side)) this.letGo();
      return;
    }
    this.hangSide = side; this.state = 'hang';
    this.startPull(side ? 'side' : 'front');
  }

  // Climbing down a wall: she steps off onto the first platform her feet reach, the floor, or, at the
  // bottom of a window that ends above the floor, lets go and drops the rest.
  stepClimbDown(dt, w, speed) {
    const prevY = this.y;
    if (w.mode === 'slide') {
      // sliding down, braking with her hands: speeds up to a steady slide
      const top = this.H * 1.15, acc = this.H * 1.6;
      this.vy = Math.min(top, Math.max(this.vy, 0) + acc * dt);
    } else this.vy = this.climbDownSpeed || speed;
    this.y += this.vy * dt;
    let hit = null;
    for (const q of this.plats.values()) {
      if (q.ledge || q.id === w.top || (!q.floor && !this.fits(q, 'stand'))) continue;
      if (prevY <= q.y + 0.5 && this.y >= q.y && this.x >= q.x1 - this.footTol && this.x <= q.x2 + this.footTol && (!hit || q.y < hit.y)) hit = q;
    }
    if (!hit && this.y >= this.world.h) hit = this.plats.get(FLOOR);
    if (hit) {
      const slid = w.mode === 'slide' ? Math.round(this.vy) : 0;
      this.state = 'ground'; this.platform = hit.id; this.y = hit.y; this.vy = 0; this.wall = null;
      // a slide lands with a little crouch (the landing clip); a climb steps off
      this.events.push({ kind: 'land', impact: slid, platform: hit.id, soft: !slid, climbed: true, slid: !!slid });
      return;
    }
    if (this.y - this.H * 0.55 >= w.bottom) {              // her hands passed the bottom of the wall
      this.vy = 0; this.letGo();
    }
  }

  stepFly(dt) {
    const f = this.fly;
    if (!f) { this.fall('fly-end'); return; }
    if (!f.moving) {
      if (f.through) {                                          // passed a point: coast on until the next flyTo
        const k = Math.exp(-dt * 1.5); this.vx *= k; this.vy *= k;
        this.x = Math.max(this.halfWidth, Math.min(this.world.w - this.halfWidth, this.x + this.vx * dt));
        this.y = Math.max(this.flyCeil, Math.min(this.world.h - 2, this.y + this.vy * dt));
      } else this.vx = this.vy = 0;                             // hovering, waiting for the next flyTo
      return;
    }
    // the target window moved: the end of the curve moves with it
    if (f.platform) {
      const p = this.plat(f.platform);
      if (!p || (!p.floor && !this.fits(p, 'lie'))) { this.retargetFlight(); return; }
      if (f.at && (p.x1 !== f.at[1] || p.y !== f.at[2])) {
        const ddx = p.x1 - f.at[1], ddy = p.y - f.at[2];
        for (const c of [f.P[2], f.P[3]]) { c[0] += ddx; c[1] += ddy; }
        f.x += ddx; f.y += ddy; f.at[1] = p.x1; f.at[2] = p.y;
        this.measurePath(f);
      }
    }
    // speed along the curve: ease in (take-off ~0.8 s), cruise, ease out to a stop at the end (~1 s)
    const left = f.L - f.s, acc = f.speed / 0.8, dec = f.speed / 1.0;
    f.v = Math.min(f.speed, f.v + acc * dt, f.through ? Infinity : Math.sqrt(2 * dec * Math.max(0, left)) + 4);
    f.s = Math.min(f.L, f.s + f.v * dt);
    const [nx, ny] = this.bez(f, this.uAt(f, f.s));
    this.vx = (nx - this.x) / dt; this.vy = (ny - this.y) / dt;
    this.x = nx; this.y = ny;
    if (Math.abs(this.vx) > 8) this.facing = Math.sign(this.vx);
    if (f.s < f.L - 0.25) return;
    // arrived
    const p = f.platform && this.plat(f.platform);
    if (f.through) { f.moving = false; this.events.push({ kind: 'arrived', flying: true, through: true }); return; }
    this.vx = this.vy = 0;
    if (p && Math.abs(p.y - this.y) < 6 && this.x >= p.x1 - this.footTol && this.x <= p.x2 + this.footTol) {
      this.fly = null; this.y = p.y; this.state = 'ground'; this.platform = p.id;
      this.events.push({ kind: 'land', impact: 0, platform: p.id, soft: true, flew: !f.upright });
    } else {
      f.moving = false;
      this.events.push({ kind: 'arrived', flying: true });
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
    const side = this.x < hw ? -1 : this.x > W - hw ? 1 : 0;
    if (!side) return;
    this.x = side < 0 ? hw : W - hw;
    if (this.vx * side > 0) {
      if (this.vx * side > 400) this.events.push({ kind: 'hit', where: 'wall', impact: Math.round(this.vx * side) });
      this.vx = -this.vx * this.S.bounce_wall;
    }
  }

  // Room to walk on the current platform before the edge (or the screen side).
  room(dir) {
    let p = this.plats.get(this.platform);
    if (!p) return 0;
    // walkable across same-height neighbours (tiled windows)
    let x1 = p.x1, x2 = p.x2;
    for (let q = p, n = 0; n < 8 && (q = this.neighbour(q, -1)); n++) x1 = q.x1;
    for (let q = p, n = 0; n < 8 && (q = this.neighbour(q, 1)); n++) x2 = q.x2;
    const hw = this.halfWidth, edge = dir > 0 ? Math.min(x2, this.world.w - hw) : Math.max(x1, hw);
    return Math.max(0, dir > 0 ? edge - this.x : this.x - edge);
  }

  place(x, y) {
    this.peek = null; this.pull = null; this.hangSide = 0; this.wall = null;
    this.x = x; this.y = y; this.vx = this.vy = 0; this.state = 'air'; this.platform = null; this.lag = [0, 0];
    this.jumping = null; this.fly = null; this.walkTarget = null; this.walkDir = 0;
  }
}
