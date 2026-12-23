// Body brain: what she does on her own. No AI, no waiting: a little utility AI over a few drives,
// run inside the frame loop (and only when a frame runs anyway, or when it asks for one).
//
// Drives (0..1): energy (drains while awake, faster when she climbs or flies; sleep restores it),
// boredom (grows while she stands around, an activity lowers it), attention (the window you just
// switched to). Every decision scores the activities she can do from where she is and picks one at
// random by score. An activity is a generator: it yields a wait (ms, or {until, timeout}) and resumes
// when it is over. Being picked up, thrown or knocked off cancels it.
//
// Poses she holds between frames are reported as `pose` (stand | sit | sit_floor | lie | lean | peek) and
// `asleep`; main.js turns them into animation loops.
//
// Windows (round 3, for maximized/tiled desktops): every top edge is somewhere to be; what she does there
// follows the room above it (stand, sit with legs over the front, lie on it, or hang from it). She leans on
// window sides and the screen sides, peeks out from behind them (`clip`: main hides the part of her behind
// the edge), sits on the screen's bottom edge with her legs dangling off the screen, catches a top edge when
// you let go of her near it, and hangs from tops she climbed to but can't stand on.

const rand = (a, b) => a + Math.random() * (b - a);
const pick = (arr) => arr[Math.floor(Math.random() * arr.length)];

export class Brain {
  constructor(settings, api) {
    this.api = api;                   // { body, anim, log(kind, data) }
    this.configure(settings);
    this.energy = 0.85; this.boredom = 0.15; this.attention = 0;
    this.pose = 'stand'; this.asleep = false; this.seat = null;   // seat: 'edge' | 'floor'
    this.sleepPose = null;            // asleep on the floor: 'sleep_sit' (head on knees) | 'sleep_lie'
    this.task = null; this.taskName = 'rest'; this.wait = null;
    this.focus = false;            // a focus session's work time (round 3.7): she sits quietly on your window, nothing else
    this.next = performance.now() + 5000;
    this.last = performance.now();
    this.requested = null;
    this.activeId = null; this.activeSince = 0;
    this.leanDir = 0;                 // leaning: -1 against an edge on her left, 1 on her right
    this.peekDir = 0;                 // peeking: the open side (1: she hides on the left and leans out right)
    this.clip = null;                 // {x, hide: -1|1}: hide the part of her on that side of x (behind an edge)
  }

  configure(settings) { this.B = settings.behavior; this.life = settings.life?.liveliness ?? 1; }

  get busyTask() { return !!this.task; }

  // ms until the brain needs a frame (the scheduler sleeps until then while she rests)
  nextInMs(now) {
    if (this.requested) return 0;
    if (this.task) {
      if (!this.wait) return 0;
      if (this.wait.at) return Math.max(0, this.wait.at - now);
      return Math.max(0, Math.min(this.wait.deadline - now, 1000));
    }
    if (!this.B.wander || this.asleep) return this.asleep ? this.wakeInMs(now) : Infinity;
    return Math.max(0, this.next - now);
  }

  wakeInMs() { return this.sleepUntil ? Math.max(0, this.sleepUntil - Date.now()) : 60000; }

  // Do this as soon as her body is free (act.js checks the action and its options). by: 'you' (a menu, D-Bus, later
  // an AI) or 'her' (something that happened to her leads to it: she caught an edge, landed where she can only sit).
  request(what, options = {}, by = 'you') { this.requested = { what, options, by }; }

  // How long she keeps a pose: asked for (option `seconds`), or somewhere between a and b seconds. In ms.
  stay(a, b) { return (this.options?.seconds ?? rand(a, b)) * 1000; }

  // The platform an option names: 'floor', 'bar', 'active' (the focused window), a window's address or class.
  surface(name) {
    const b = this.api.body, n = String(name).toLowerCase();
    if (n === 'floor' || n === 'bar') return b.plat(n) || null;
    if (n === 'active' || n === 'window') return this.activePlatform();
    return b.plat(name) || this.platforms().filter((p) => !p.floor && (p.win === name || (p.cls || '').toLowerCase().includes(n)))
      .sort((p, q) => (q.x2 - q.x1) - (p.x2 - p.x1))[0] || null;
  }

  // A body event the brain cares about (main forwards them).
  onEvent(ev) {
    const b = this.api.body;
    if (ev.kind === 'music') { this.music = !!ev.playing; return; }
    this.idleSince = performance.now();
    if (ev.kind === 'dragstart') this.musicAt = performance.now() + 6000;    // picked up: dancing stops a while
    if (ev.kind === 'dragstart' || (ev.kind === 'fall' && !this.expectFall)) this.abort(ev.kind);
    if (ev.kind === 'poke') {
      if (this.taskName === 'wakeup' && this.task) { /* she is getting up already */ } else if (this.asleep || this.pose === 'sleep_bed') this.abort('woken');
      else if (this.task && b?.state === 'ground' && this.pose === 'stand') this.abort('poked');   // stop and react
      // give the reaction room: nothing new for a few seconds
      if (!this.task) this.next = Math.max(this.next, performance.now() + rand(4000, 7000));
      this.boredom = Math.max(0, this.boredom - 0.2);
      this.attention = Math.min(1, this.attention + 0.3);
    }
    if (ev.kind === 'land' && !ev.soft && !this.task) this.next = Math.min(this.next, performance.now() + rand(2500, 5000));
    // landed (or pulled up) on a top with no room to stand: settle into sitting or lying there at once
    // let go while sitting on a window edge (Mate Engine's window sitting): she stays seated there a while
    if (ev.kind === 'land' && ev.seated && b?.state === 'ground') {
      if (this.task) this.abort('seated');
      this.pose = 'sit'; this.seat = 'edge'; this.request('stay_seated', {}, 'her');
    }
    if (ev.kind === 'land' && ev.low && b?.state === 'ground') { if (this.task) this.abort('low'); this.request(ev.low === 'sit' ? 'perch' : 'lie', {}, 'her'); }
    // caught a top edge (let go near it): hang there a while (a running task that climbed or lowered her
    // into the hang carries on with its own ledge routine; see the watchdog in update())
    if (ev.kind === 'caught' && b?.state === 'hang') {
      if (this.task) this.abort('caught');
      this.request('ledge', {}, 'her');
    }
    if (ev.kind === 'world' && b) this.noticeActive(ev.world);
  }

  noticeActive(world) {
    const a = (world.platforms || []).find((p) => p.active);
    const id = a ? a.id.split('#')[0] : null;
    if (id !== this.activeId) { this.activeId = id; this.activeSince = performance.now(); if (id) this.attention = Math.min(1, this.attention + 0.35); }
  }

  abort(why) {
    if (this.task) { try { this.task.return(); } catch { /* finally blocks */ } }
    this.task = null; this.wait = null; this.expectFall = false;
    const { anim, body } = this.api;
    const lying = !!this.sleepPose;
    const corner = this.api.corner, inBed = corner?.using && this.pose === 'sleep_bed' && body.state === 'ground';
    if (this.asleep) { if (!inBed) anim.closeEyes(0); this.asleep = false; this.sleepUntil = 0; }      // (in bed they open slowly: corner.wakeup)
    this.sleepPose = null;
    this.endPeek();
    if (corner?.using && body.state !== 'ground') corner.drop();
    if (this.pose === 'lean' || this.pose === 'peek' || this.pose === 'dance') { this.pose = 'stand'; this.leanDir = 0; this.peekDir = 0; }
    if (body.state !== 'ground') { this.pose = 'stand'; this.seat = null; }      // picked up, knocked off
    else if (corner?.using) { if (why !== 'request') this.requested ??= { what: inBed && why === 'woken' ? 'wakeup' : 'corner_out', options: {}, by: 'her' }; }      // (out of bed, up from the desk: in her own time)
    else if (why === 'woken' && this.pose !== 'stand') this.standUp(!lying);
    // on 'request' she keeps her pose: the next task stands up first if it needs to
    body.stopWalking?.();
    this.taskName = 'rest';
    this.next = performance.now() + rand(3000, 6000);
    this.api.log('brain', { abort: why });
  }

  // --- per frame ---
  update(now) {
    if (this.holdUntil > now) { this.last = now; return; }      // (tests: 'test:hold' keeps her doing nothing)
    const dt = Math.min(10, (now - this.last) / 1000); this.last = now;
    const B = this.B, { body } = this.api;
    // drives
    if (this.asleep) this.energy = Math.min(1, this.energy + dt / (B.sleep_minutes * 60));
    else {
      const cost = { climb: 4, climbdown: 3, fly: 3, jump: 2, stroll: 1.5, hang: 3 }[this.taskName] || 1;
      this.energy = Math.max(0, this.energy - dt * cost / (B.awake_minutes * 60));
      if (!this.task) this.boredom = Math.min(1, this.boredom + dt / B.bored_seconds);
    }
    this.attention = Math.max(0, this.attention - dt / 120);

    // your hand in hers: her task waits where it is; asked for something else, she lets go
    const hands = this.api.hands;
    if (hands?.active && this.requested) hands.letGo(null, now);
    if (hands?.holdsBrain) {
      this.idleSince = now; this.boredom = Math.max(0, this.boredom - dt / 30); this.attention = Math.min(1, this.attention + dt / 20);
      return;
    }

    const ask = this.requested;
    if (ask && (body.state === 'ground' || this.asleep || (ask.what === 'ledge' && body.state === 'hang') ||
        (ask.what === 'climbdown' && (body.state === 'hang' || body.state === 'climb')))) {
      const { what, options, by } = ask; this.requested = null;
      if (what === 'wake') { if (this.asleep || (this.pose === 'sleep_bed' && this.taskName !== 'wakeup')) this.abort('woken'); return; }      // (also while she is just lying down)
      if (this.task) this.abort('request');
      this.start(what, now, true, options, by);
    }
    // Watchdog: she must never be left hanging or clinging to a wall with nothing to do (a task that ended
    // early, wandering off, a world change). Runs whatever `wander` says.
    if (!this.task && (body.state === 'hang' || body.state === 'climb' || body.state === 'fly' || body.state === 'pull')) {
      this.start({ hang: 'ledge', climb: 'wall', fly: 'land', pull: 'pulling' }[body.state], now, false);
      return;
    }
    if (this.task) { this.idleSince = now; return this.run(now); }
    // music playing in an allowed app (the host listens, [dance]): she dances (Mate Engine's dance to music)
    if (this.music && !this.focus && !this.asleep && body.state === 'ground' && now >= (this.musicAt || 0) && this.api.anim.has('dance')) {
      this.start('music', now, false); return;
    }
    // Mate Engine's "sleep after idle" (off by default): standing around this long with nothing happening
    this.idleSince ??= now;
    if (this.asleep) this.idleSince = now;
    if (B.sleep_after_idle > 0 && B.sleep && !this.asleep && !this.focus && body.state === 'ground' &&
        now - this.idleSince > B.sleep_after_idle * 1000) {
      this.idleSince = now; this.api.act.do('sleep', {}, 'her'); return;
    }
    if (!B.wander || this.stayPut || this.asleep || body.state !== 'ground' || now < this.next) return;
    const step = this.api.life?.take();           // a move of her mind's plan (life.js), else her own choice
    const s = step && (this.api.corner?.diary(step) || step);
    if (s) this.api.act.do(s.what, s.options, 'life'); else this.api.act.do(this.choose(now), {}, 'her');
  }

  start(what, now, forced, options = {}, by = 'her') {
    const fn = this['do_' + what];
    if (!fn) { this.api.log('brain', { unknown: what }); return; }
    const self = this, seated = ['sit', 'sleep', 'ledge', 'perch', 'lie', 'wall', 'land', 'stay_seated', 'pulling', 'holdhand'].includes(what) ||
      (what === 'climbdown' && this.api.body.state !== 'ground');
    const gen = (function* () {
      if (self.api.corner?.using) { if (what !== 'wakeup') yield* self.api.corner.out(self); }
      else if (!seated && self.pose !== 'stand') yield* self.getUp();
      yield* fn.call(self, forced, options);
    })();
    this.task = gen; this.taskName = what; this.taskBy = by; this.wait = null; this.options = options;
    this.api.life?.did(what);
    this.api.log('brain', { start: what, by, ...(Object.keys(options).length ? { options } : {}), forced, energy: +this.energy.toFixed(2), boredom: +this.boredom.toFixed(2) });
    this.run(now);
  }

  run(now) {
    for (let guard = 0; this.task && guard < 20; guard++) {
      const w = this.wait;
      if (w) {
        if (w.at !== undefined && now < w.at) return;
        if (w.until && !w.until() && now < w.deadline) return;
      }
      let r;
      try { r = this.task.next(); } catch (e) { this.api.log('brain', { error: String(e?.stack || e) }); r = { done: true }; }
      if (r.done) {
        this.task = null; this.wait = null; this.expectFall = false;
        this.api.log('brain', { done: this.taskName });
        this.taskName = this.asleep ? 'sleep' : 'rest';
        this.next = now + (this.api.life?.pause() ?? rand(this.B.idle_min, this.B.idle_max) * 1000 / Math.max(0.2, this.B.activity));
        return;
      }
      const y = r.value;
      this.wait = typeof y === 'number' ? { at: now + y } : { until: y.until, deadline: now + (y.timeout ?? 20000) };
    }
  }

  // --- choosing ---
  night() {
    const h = new Date().getHours(), a = this.B.night_start, b = this.B.night_end;
    return a > b ? (h >= a || h < b) : (h >= a && h < b);
  }

  choose() {
    const { body } = this.api, B = this.B, e = this.energy, bo = this.boredom, act = B.activity;
    if (this.focus) {                            // a focus session: over to your window and sit there; nothing else
      const a = this.activePlatform(), pose = body.bestPose(body.plat(body.platform));
      return a && a.id !== body.platform ? 'visit' : pose === 'sit' || pose === 'stand' ? 'sit' : 'rest';
    }
    const onWindow = body.platform !== 'floor';
    const opts = [['rest', 1.0]];
    if (body.room(-1) + body.room(1) > body.H * 0.6) opts.push(['stroll', (0.35 + bo * 0.5) * e * act]);
    const life = Math.max(0, this.life);
    if (this.api.anim.has('gesture')) opts.push(['gesture', (0.15 + bo * 0.8) * act * Math.max(0.5, life)]);
    if (life > 0 && this.api.anim.has('emote')) opts.push(['emote', (0.04 + bo * 0.15) * act * life]);
    const here = body.plat(body.platform), best = body.bestPose(here);
    if (best === 'stand' || best === 'sit') opts.push(['sit', 0.15 + (1 - e) * 0.9]);
    if (onWindow && body.fits(here, 'lie') && this.api.anim.has('lie')) opts.push(['lie', 0.15 + (1 - e) * 0.6]);
    if (!onWindow && this.api.anim.has('sit')) opts.push(['dangle', 0.1 + (1 - e) * 0.35]);
    if (this.leanSpots().length && this.api.anim.has('lean')) opts.push(['lean', (0.15 + bo * 0.4) * act]);
    if (!onWindow && this.peekSpots().length && this.api.anim.has('peek_left')) opts.push(['peek', (0.12 + bo * 0.5) * act * Math.max(0.5, life)]);
    const corner = this.api.corner;                       // her own place: the diary, her things, a sulk
    if (corner?.can()) opts.push(['desk', (0.15 + bo * 0.3) * act], ['shelf', corner.items ? (0.06 + bo * 0.2) * act : 0], ['sulk', corner.sulky ? 1.5 : 0]);
    if (B.sleep) opts.push(['sleep', this.night() ? 4 : e < 0.2 ? 2.5 : e < 0.35 ? 0.4 : 0]);
    if (B.jump && this.jumpTargets().length) opts.push(['jump', bo * e * 1.0 * act]);
    if (B.climb && this.climbTargets().length) opts.push(['climb', bo * e * 0.8 * act]);
    if (B.hang && onWindow) opts.push(['hang', bo * e * 0.5 * act]);
    if (B.fly) opts.push(['fly', bo * e * 0.6 * act]);
    const active = this.activePlatform();
    if (active && active.id !== body.platform) opts.push(['visit', this.attention * 1.2 * act]);
    if (this.api.life?.on) for (const o of opts) o[1] *= this.api.life.again(o[0]) * this.api.life.likes(o[0]);      // (not what she has just done)
    let r = Math.random() * opts.reduce((s, o) => s + o[1], 0);
    for (const [name, s] of opts) { r -= s; if (r <= 0) return name; }
    return 'rest';
  }

  // --- where she can go ---
  platforms() { return [...this.api.body.plats.values()].filter((p) => !p.ledge && !p.own); }
  activePlatform() {
    const b = this.api.body, ps = this.platforms().filter((p) => p.active && b.fits(p, 'sit'));
    return ps.sort((a, b) => (b.x2 - b.x1) - (a.x2 - a.x1))[0] || null;
  }

  // Platforms she can jump to from where she stands: [{p, fromX (take-off), toX (landing)}]
  jumpTargets() {
    const b = this.api.body, cur = b.plat(b.platform); if (!cur) return [];
    const hw = b.halfWidth, W = b.world.w, out = [];
    for (const p of this.platforms()) {
      if (p.id === cur.id || p.x2 - p.x1 < hw * 3 || !b.bestPose(p)) continue;
      if (!p.floor && p.y < cur.y && p.y < b.ceilY + b.H * 1.25) continue;      // too high up: her hair would hit the top of the screen and she would drop past it
      const dir = (p.x1 + p.x2) / 2 >= b.x ? 1 : -1;
      let fromX;
      if (p.x1 >= cur.x2 - hw) fromX = cur.x2 - hw * 0.8;          // target to the right of her platform
      else if (p.x2 <= cur.x1 + hw) fromX = cur.x1 + hw * 0.8;     // to the left
      else fromX = Math.max(cur.x1 + hw, Math.min(cur.x2 - hw, b.x));   // above or below her platform
      fromX = Math.max(hw, Math.min(W - hw, fromX));
      const toX = Math.max(p.x1 + hw * 1.5, Math.min(p.x2 - hw * 1.5, fromX + dir * b.H * 0.7));
      if (Math.abs(p.y - cur.y) < 8 && Math.abs(toX - fromX) < b.H) continue;   // same height and close: walk
      if (b.planJump(fromX, cur.y, p, toX)) out.push({ p, fromX, toX });
    }
    return out;
  }

  // Windows she can climb from her platform: [{p, side, x}] up a side (side-on), or [{p, face: true, x}] up its
  // front (her back to you). [avatar] climb_route: "side", "front" or "" (both).
  climbTargets(asked = '') {
    const b = this.api.body, cur = b.plat(b.platform); if (!cur) return [];
    const out = [], route = asked || this.api.settings?.()?.avatar?.climb_route || '';
    for (const p of this.platforms()) {
      if (p.floor || p.id === cur.id || p.wx1 === undefined) continue;
      if (p.y > b.y - b.hangReach * 1.15) continue;          // its top is within reach: jump, don't climb
      if (p.wy2 < b.y - b.H * 0.9) continue;                  // its bottom is out of reach above her
      if (!b.bestPose(p)) continue;                            // no room up there (a window just under the bar)
      if (route !== 'side') {
        // its front reaches down to where she stands: straight up it, from a spot on her platform under it
        const lo = Math.max(p.x1, cur.x1) + b.halfWidth * 1.2, hi = Math.min(p.x2, cur.x2) - b.halfWidth * 1.2;
        if (hi > lo && p.wy2 >= b.y - b.H * 0.25) out.push({ p, face: true, x: Math.max(lo, Math.min(hi, b.x)) });
      }
      if (route === 'front') continue;
      for (const side of [-1, 1]) {
        const corner = side < 0 ? p.x1 <= p.wx1 + 2 : p.x2 >= p.wx2 - 2;   // the top corner on that side is visible
        if (!corner) continue;
        const x = b.climbStartX(p, side);
        if (x < cur.x1 - b.footTol || x > cur.x2 + b.footTol) continue;  // she can't walk there
        out.push({ p, side, x: Math.max(cur.x1, Math.min(cur.x2, x)) });
      }
    }
    // the screen sides, from the floor up to the bar's lower edge
    if (cur.floor && b.plat('bar') && route !== 'front') {
      const off = b.halfWidth * 0.55, W = b.world.w;
      out.push({ screen: -1, side: 1, x: off }, { screen: 1, side: -1, x: W - off });
    }
    return out;
  }

  // --- activity helpers (generators) ---
  *walkTo(x) {
    const b = this.api.body;
    b.walkTo(x);
    yield { until: () => b.walkTarget === null || b.state !== 'ground', timeout: 30000 };
    b.stopWalking();
  }

  *playOnce(name, opts = {}) {
    const anim = this.api.anim, d = anim.once(name, opts);
    if (d > 0) yield { until: () => anim.shotName !== name, timeout: d * 1000 + 1500 };
  }

  *sitDown(dangle = false) {
    const b = this.api.body, anim = this.api.anim;
    if (b.platform !== 'floor' && !b.fits(b.plat(b.platform), 'sit') && anim.has('lie')) { yield* this.lieDown(); return; }
    const edge = (b.platform !== 'floor' || dangle) && anim.has('sit');
    this.seat = edge ? 'edge' : 'floor';
    if (edge) { this.pose = 'sit'; yield* this.playOnce('sit_down', { then: 'sit', fade: 0.25, fadeOut: 0.5 }); }
    else {
      this.pose = 'sit_floor';
      if (anim.has('floor_sit_down')) yield* this.playOnce('floor_sit_down', { then: 'sit_floor', fade: 0.3, fadeOut: 0.6 });
      else yield 600;
    }
  }

  *lieDown() {
    this.pose = 'lie'; this.seat = 'lie';
    yield 1200;                                    // the loop's cross-fade lowers her onto the edge
  }

  standUp(now = false) {
    const anim = this.api.anim, was = this.pose;
    const b = this.api.body;
    if (b.platform !== 'floor' && !b.fits(b.plat(b.platform), 'stand') && (was === 'sit' || was === 'lie')) {
      // no room to stand up here: she slides off the front and drops
      this.pose = 'stand'; this.seat = null; b.letGoLow?.();
      return 0;
    }
    this.pose = 'stand'; this.seat = null; this.leanDir = 0; this.peekDir = 0;
    const name = was === 'sit' ? 'stand_up' : was === 'sit_floor' ? 'floor_stand_up' : null;
    return name ? anim.once(name, { then: 'idle', fade: now ? 0.15 : 0.3, fadeOut: 0.5 }) : 0;
  }

  *getUp() {
    const anim = this.api.anim, d = this.standUp();
    if (d > 0) yield { until: () => !anim.shot, timeout: d * 1000 + 1500 };
  }

  // --- activities ---
  *do_rest() { yield this.stay(this.B.idle_min, this.B.idle_max); }

  *do_stroll(forced, o = {}) {
    const b = this.api.body, l = b.room(-1), r = b.room(1);
    if (Math.max(l, r) < b.H * 0.3) return;
    const dir = o.dir ? (o.dir === 'left' ? -1 : 1) : Math.random() < r / (l + r) ? 1 : -1;
    const dist = Math.min(dir > 0 ? r : l, rand(b.H * (forced ? 1.4 : 0.5), b.H * 2.5));      // (asked to: far enough to see her start and stop)
    yield* this.walkTo(b.x + dir * dist);
    this.boredom = Math.max(0, this.boredom - 0.15);
    if (!forced && Math.random() < 0.3 && this.api.anim.has('gesture')) yield* this.playOnce('gesture', { fade: 0.4, fadeOut: 0.6 });
  }

  // Just stand here a while (Tray > Do > Stand idle: to look at the idle you picked).
  *do_stand() { if (this.api.anim.shot) this.api.anim.endShot(0.4); yield this.stay(15, 15); }

  // The reaction to a poke, without one (Tray > Do > React to a poke).
  *do_react(_f, o = {}) { yield* this.playOnce('poke', { fade: 0.15, fadeOut: 0.5, match: o.clip }); }

  // Sit down on the floor (from a window: fly down first).
  *do_sitfloor() {
    const b = this.api.body, anim = this.api.anim;
    if (b.platform !== 'floor') { b.flyTo(b.x, b.world.h, 'floor'); this.expectFall = true; yield { until: () => b.state === 'ground', timeout: 15000 }; this.expectFall = false; }
    if (b.state !== 'ground') return;
    this.seat = 'floor'; this.pose = 'sit_floor';
    if (anim.has('floor_sit_down')) yield* this.playOnce('floor_sit_down', { then: 'sit_floor', fade: 0.3, fadeOut: 0.6 });
    yield* this.sitAWhile();
  }

  *do_gesture(_f, o = {}) {
    yield* this.playOnce('gesture', { fade: 0.4, fadeOut: 0.6, match: o.clip });
    this.boredom = Math.max(0, this.boredom - 0.3);
  }

  *do_emote(_f, o = {}) {
    yield* this.playOnce('emote', { fade: 0.35, fadeOut: 0.6, match: o.clip });
    this.boredom = Math.max(0, this.boredom - 0.35);
  }

  *do_dance(_f, o = {}) {
    if (!this.api.anim.has('dance')) return;
    yield* this.playOnce('dance', { fade: 0.5, fadeOut: 0.8, match: o.clip });
    this.boredom = Math.max(0, this.boredom - 0.5);
  }

  // Dance while the music plays (switching dances every [dance] switch_seconds, blended); ends 1 s after it stops.
  *do_music() {
    const b = this.api.body;
    this.pose = 'dance';
    yield { until: () => !this.music || b.state !== 'ground' || this.asleep, timeout: this.api.life?.on ? rand(60, 120) * 1000 : 30 * 60 * 1000 };      // (with a life of her own: a dance, then something else)
    if (this.pose === 'dance') this.pose = 'stand';
    this.boredom = 0;
    this.musicAt = performance.now() + (this.music ? this.api.life?.on ? rand(90, 200) * 1000 : 20000 : 0);    // still playing after 30 min: a break
    yield 1200;
  }

  // Tray > Do > Hold my hand: over to the cursor (if she stands and it is far), then she holds out a hand and waits
  *do_holdhand() {
    const h = this.api.hands; if (!h) return;
    const x = this.pose === 'stand' ? h.walkSpot() : null;
    if (x !== null) yield* this.walkTo(x);
    if (this.api.body.state !== 'ground') return;
    h.offer();
    yield { until: () => !h.active, timeout: 600000 };
  }

  *do_greet(_f, o = {}) { yield* this.playOnce('greet', { fade: 0.3, fadeOut: 0.6, match: o.clip }); }

  *do_sit(forced) {
    const b = this.api.body;
    if (this.pose === 'stand') {
      // on a window: sit somewhere along its top edge, not at the very end
      if (b.platform !== 'floor' && !forced) {
        const p = b.plat(b.platform);
        if (p && p.x2 - p.x1 > b.H) yield* this.walkTo(rand(p.x1 + b.H * 0.4, p.x2 - b.H * 0.4));
      }
      yield* this.sitDown();
    }
    if (this.focus) {                            // a focus session: she sits quietly until its break (or its end)
      yield { until: () => !this.focus, timeout: 4 * 3600000 };
      return;
    }
    // sitting a while; on a window edge she sometimes laughs, claps or waves (liveliness)
    let left = this.stay(25, 70);
    if (this.seat === 'edge' && this.api.anim.has('sit_gesture') && Math.random() < 0.45 * this.life) {
      const at = rand(0.3, 0.7) * left;
      yield at; left -= at;
      yield* this.playOnce('sit_gesture', { fade: 0.4, fadeOut: 0.7 });
    }
    yield left;
    if (this.energy < 0.3 && this.B.sleep) { yield* this.sleepHere(); return; }
    yield* this.getUp();
    this.boredom = Math.max(0, this.boredom - 0.1);
  }

  *sleepHere() {
    const anim = this.api.anim;
    this.asleep = true; this.taskName = 'sleep';
    anim.closeEyes(1); anim.setExpression('happy', 0); anim.setExpression('surprised', 0);
    // on the floor she curls up (head on her knees) or lies down
    if (this.pose === 'sit_floor') {
      const lie = anim.has('sleep_lie'), curl = anim.has('sleep_sit');
      const want = this.B.sleep_pose === 'lie' ? 1 : this.B.sleep_pose === 'curl' ? 0 : 0.6;
      this.sleepPose = lie && (!curl || Math.random() < want) ? 'sleep_lie' : curl ? 'sleep_sit' : null;
    }
    // until rested (or morning, at night); a poke or the tray wakes her (abort)
    // a nap by day; at night she sleeps until night_end
    this.sleepUntil = Date.now() + (this.options?.minutes ?? rand(this.B.nap_min, this.B.nap_max)) * 60000;
    for (;;) {
      yield { until: () => Date.now() >= this.sleepUntil, timeout: 13 * 3600000 };
      if (!this.night() || this.options?.minutes) break;
      this.sleepUntil = Date.now() + 10 * 60000;
    }
    anim.closeEyes(0); this.asleep = false; this.sleepUntil = 0;
    if (this.sleepPose) { this.sleepPose = null; yield 1800; }     // back to sitting first (slow blend)
    yield 1200;
    yield* this.getUp();
    if (this.life > 0 && anim.has('greet') && Math.random() < 0.5) yield* this.playOnce('greet', { fade: 0.3, fadeOut: 0.6 });
  }

  *do_sleep() {
    if (this.pose === 'stand' && this.api.corner?.can()) return yield* this.api.corner.bed(this);
    if (this.pose === 'stand') { yield* this.sitDown(); yield 1500; }
    yield* this.sleepHere();
  }

  // her own place at the edge of the screen (parts/corner.js has what she does there); without it: the nearest thing to it
  *do_bed() { if (this.api.corner?.can()) yield* this.api.corner.bed(this); else yield* this.do_sleep(); }
  *do_desk() { if (this.api.corner?.can()) yield* this.api.corner.desk(this); else yield* this.do_sitfloor(); }
  *do_sulk() { if (this.api.corner?.can()) yield* this.api.corner.sulk(this); else yield* this.do_sitfloor(); }
  *do_shelf(_f, o = {}) { if (this.api.corner?.can()) yield* this.api.corner.shelf(this, o.item); }
  *do_wakeup(_f, o = {}) { if (this.api.corner?.can()) yield* this.api.corner.wakeup(this, o); else if (this.asleep) this.abort('woken'); }
  *do_corner_out() { /* (start() got her out) */ yield 400; }

  *do_jump(forced, o = {}) {
    const b = this.api.body, anim = this.api.anim, want = o.to && this.surface(o.to);
    const targets = this.jumpTargets().filter((x) => !o.to || x.p.id === want?.id);
    if (!targets.length) { this.api.log('brain', { jump: 'no target' }); return; }
    const t = pick(targets);
    yield* this.walkTo(t.fromX);
    if (b.state !== 'ground') return;
    anim.once('crouch', { fade: 0.12, fadeOut: 0.12 });
    yield 230;
    this.expectFall = true;
    if (!b.jumpTo(t.p, t.toX)) { this.expectFall = false; this.api.log('brain', { jump: 'out of reach' }); return; }
    yield { until: () => b.state !== 'air', timeout: 6000 };
    this.expectFall = false;
    this.boredom = Math.max(0, this.boredom - 0.35);
    if (!forced && Math.random() < 0.3) yield* this.do_sit(false);
  }

  *do_climb(forced, o = {}) {
    const b = this.api.body, want = o.to && this.surface(o.to);
    const opts = this.climbTargets(o.route).filter((x) => (!o.to || x.p?.id === want?.id) && (!o.route || o.route === (x.screen ? 'screen' : x.face ? 'front' : 'side')));
    if (!opts.length) { this.api.log('brain', { climb: 'nothing to climb' }); return; }
    const wins = opts.filter((o) => o.p);
    // asked for (tray): a window if there is one (the screen sides end hanging from the bar)
    const t = pick(forced && wins.length ? wins : opts);
    yield* this.walkTo(t.x);
    if (b.state !== 'ground' || (t.p && !b.plat(t.p.id))) return;
    if (t.screen) b.climbScreenSide(t.screen); else if (t.face) b.climbFace(t.p); else b.climb(t.p, t.side);
    yield* this.climbing();
    this.boredom = Math.max(0, this.boredom - 0.4);
    if (b.state === 'hang') yield* this.ledge();                 // a top with no room: hang, then down
    if (b.state === 'ground') yield 800;
  }

  // wait while she climbs (up or down) and pulls herself up at the top; a climb that takes far too long ends
  // with her letting go
  *climbing() {
    const b = this.api.body;
    const len = Math.abs((b.wall?.bottom ?? b.y) - b.y) + b.world.h;
    yield { until: () => b.state !== 'climb', timeout: 4000 + len / Math.max(10, b.climbSpeed || this.B.climb_speed || 45) * 1000 };
    if (b.state === 'climb') b.letGo();
    yield* this.pulling();
  }

  // a pull-up (or push-off) at an edge plays out (ledge.js ends it); then, on a top with room only to sit or
  // lie, she settles into that
  *pulling() {
    const b = this.api.body;
    if (b.state !== 'pull') return;
    yield { until: () => b.state !== 'pull', timeout: 9000 };
    if (b.state === 'pull') b.letGo();
    if (b.state === 'air') { this.expectFall = true; yield { until: () => b.state !== 'air', timeout: 6000 }; this.expectFall = false; }
    if (b.state === 'ground' && b.platform !== 'floor') {
      const low = b.bestPose(b.plat(b.platform));
      if (low === 'sit' || low === 'lie') yield* this.settleLow(low);
    }
  }
  *do_pulling() { yield* this.pulling(); }

  // How she gets down a wall from a hang: [avatar] climb_down, or a mix of what this model has.
  downMethod() {
    const want = this.options?.how || this.api.settings?.()?.avatar?.climb_down || '';
    const a = this.api.anim, b = this.api.body;
    if (want === 'drop' || want === 'slide') return want;
    if (want === 'clip') return a.has('climb_down') ? 'clip' : 'slide';
    const opts = [['slide', 1], ['drop', b.hangSide ? 1 : 0.6]];
    if (a.has('climb_down')) opts.push(['clip', 2.5]);
    let r = Math.random() * opts.reduce((x, o) => x + o[1], 0);
    for (const [n, w] of opts) { r -= w; if (r <= 0) return n; }
    return 'slide';
  }

  // From a hang: get down by the chosen method. Returns false if there is nothing to climb down.
  *getDown(method = this.downMethod()) {
    const b = this.api.body;
    this.api.log('brain', { down: method, side: b.hangSide });
    if (method === 'drop') {
      // braced at a corner: push off with the drop clip; hanging in front: just let go and land
      if (b.hangSide && this.api.anim.has('drop')) { b.startPull('drop'); yield* this.pulling(); }
      else { b.letGo(); }
    } else if (!b.climbDown(method)) return false;
    else yield* this.climbing();
    if (b.state === 'hang') b.letGo();
    if (b.state === 'air') { this.expectFall = true; yield { until: () => b.state !== 'air', timeout: 6000 }; this.expectFall = false; }
    return true;
  }

  // Tray > Do > Climb down: show the chosen way down now. Hanging or climbing: from there; else she climbs up a
  // window (stopping at the top) or lowers herself over the edge of the one she is on, then gets down.
  *do_climbdown(forced) {
    const b = this.api.body;
    if (b.state === 'ground') {
      if (b.platform !== 'floor' && b.hangHere()) yield 900;
      else {
        const opts = this.climbTargets().filter((o) => o.p);
        if (!opts.length) { this.api.log('brain', { climbdown: 'nothing to climb' }); return; }
        const t = pick(opts);
        yield* this.walkTo(t.x);
        if (b.state !== 'ground' || !b.plat(t.p.id)) return;
        if (t.face) b.climbFace(t.p); else b.climb(t.p, t.side);
        if (b.wall) b.wall.stopAtTop = true;
        yield { until: () => b.state !== 'climb', timeout: 30000 };
        if (b.state === 'climb') { b.letGo(); return; }
        yield 700;
      }
    } else if (b.state === 'climb' && b.climbDir < 0) {
      b.climbDir = 1; if (b.wall) b.wall.mode = this.downMethod() === 'slide' ? 'slide' : 'clip';
      yield* this.climbing(); return;
    }
    if (b.state === 'hang') yield* this.getDown();
  }

  // Clinging to a wall with no task (watchdog): climb on in the direction she was going. Holding on and
  // peeking from behind a screen side (let go there while dragged): a few seconds, then down (or up).
  *do_wall() {
    const b = this.api.body;
    if (b.state === 'climb' && b.climbDir === 0) {
      yield { until: () => b.state !== 'climb', timeout: rand(4, 9) * 1000 };
      if (b.state !== 'climb') return;
      b.climbDir = Math.random() < 0.75 || !b.plat('bar') ? 1 : -1;
      this.api.log('brain', { cling: b.climbDir > 0 ? 'down' : 'up' });
    }
    yield* this.climbing();
    if (this.api.body.state === 'hang') yield* this.ledge();
  }

  // Landed (climbed, pulled up) on a top with room to sit or lie only: settle into that pose there.
  *settleLow(low) {
    if (low === 'sit') { yield* this.sitDown(); yield* this.sitAWhile(); }
    else if (low === 'lie' && this.api.anim.has('lie')) { yield* this.lieDown(); yield rand(20, 50) * 1000; if (Math.random() < 0.6) { this.pose = 'stand'; this.seat = null; this.api.body.letGoLow(); } }
  }

  *do_hang(forced, o = {}) {
    const b = this.api.body, to = o.to && this.surface(o.to);
    if (o.to && !to) { this.api.log('brain', { hang: 'no such surface' }); return; }
    if (to?.ledge) { yield* this.toBar(to); return; }
    if (b.platform === 'floor' || (to && to.id !== b.platform)) {
      if (!forced) return;
      // asked for from the floor: fly up to the nearest window top with room to hang under it
      const ok = this.platforms().filter((p) => (!to || p.id === to.id) && !p.floor && !p.underBar && b.fits(p, 'stand') && p.x2 - p.x1 > b.H * 0.5 && p.y + b.hangReach < b.world.h)
        .sort((p, q) => Math.abs((p.x1 + p.x2) / 2 - b.x) - Math.abs((q.x1 + q.x2) / 2 - b.x))[0];
      if (!ok) { this.api.log('brain', { hang: 'no window to hang from' }); return; }
      yield* this.do_fly(true, { to: ok.id });
      if (b.state !== 'ground' || b.platform !== ok.id) return;
      yield 500;
    }
    const p = b.plat(b.platform);
    if (p && p.x2 - p.x1 > b.H * 0.8) yield* this.walkTo(rand(p.x1 + b.H * 0.3, p.x2 - b.H * 0.3));
    if (!b.hangHere()) return;
    yield* this.ledge();
    this.boredom = Math.max(0, this.boredom - 0.3);
  }

  // Up to the bar (it is only an edge: nobody stands on it): she flies there and takes hold of it.
  *toBar(p) {
    const b = this.api.body;
    if (b.platform === p.id) return;
    const m = b.H * 0.6;
    b.flyTo(Math.max(p.x1 + m, Math.min(p.x2 - m, b.x)), p.y + b.hangReach, null);
    yield* this.flying();
    if (b.state !== 'fly' || !b.plat(p.id)) return;
    b.hangFrom(b.plat(p.id), 'grabbed');
    yield* this.ledge();
  }

  *do_fly(forced, o = {}) {
    const b = this.api.body, target = o.to ? this.surface(o.to) : null;
    if (o.to && !target) { this.api.log('brain', { fly: 'no such surface' }); return; }
    if (target?.ledge) { yield* this.toBar(target); return; }
    if (this.pose !== 'stand') yield* this.getUp();
    const W = b.world.w, top = (b.world.top || 0) + b.H * 1.2;
    // a loop through one or two points in the air, then down onto a platform
    const hops = target ? 0 : 1 + (Math.random() < 0.5 ? 1 : 0);
    const start = b.platform;
    for (let i = 0; i < hops; i++) {
      // a point well away from where she is (a short hop looks like a twitch)
      let x = 0, y = 0;
      for (let k = 0; k < 6; k++) {
        x = rand(b.H, W - b.H); y = rand(top, Math.max(top + 10, b.world.h - b.H * 0.6));
        if (Math.hypot(x - b.x, y - b.y) > b.H * 2) break;
      }
      b.flyTo(x, y, null, true);                          // passed through: no stop between legs
      yield* this.flying();
      if (b.state !== 'fly') return;
    }
    yield* this.landSomewhere(target, start);
    this.boredom = Math.max(0, this.boredom - 0.5);
  }

  // wait for the current flight leg (ends hovering, landed, or grabbed)
  *flying() {
    const b = this.api.body;
    const len = b.fly?.L || b.world.w;
    yield { until: () => b.state !== 'fly' || !b.fly?.moving, timeout: 4000 + len / ((b.fly?.speed || 160) * 0.5) * 1000 };
  }

  // fly down onto a platform with room to stand (target, else another one than `avoid`, else the floor)
  *landSomewhere(target = null, avoid = null) {
    const b = this.api.body;
    if (b.state !== 'fly' && !(target && b.state === 'ground')) return;      // (a target: straight there, from where she stands)
    const plats = this.platforms().filter((p) => p.floor || (p.x2 - p.x1 > b.H * 0.6 && b.fits(p, 'stand')));
    const p = (target && b.plat(target.id)) || pick(plats.filter((q) => q.id !== avoid)) || b.plat('floor');
    const lo = p.x1 + b.halfWidth * 1.5, hi = Math.max(lo, p.x2 - b.halfWidth * 1.5);
    b.flyTo(rand(lo, hi), p.y, p.id);
    this.expectFall = true;
    yield { until: () => b.state !== 'fly', timeout: 30000 };
    if (b.state === 'fly') { b.fly = null; b.fall('fly-timeout'); }
    if (b.state === 'air') yield { until: () => b.state !== 'air', timeout: 6000 };
    this.expectFall = false;
  }

  *do_stay_seated() { yield* this.sitAWhile(); }

  // Hovering with nothing to do (watchdog): come down.
  *do_land() { yield* this.landSomewhere(); }

  // --- edges: lean, peek, dangle, lie, ledge ---
  // Window sides (and the screen sides) she can lean on from where she stands: [{x (where she stands), dir, edge}]
  leanSpots() {
    const b = this.api.body, W = b.world.w, H = b.H, cur = b.plat(b.platform); if (!cur) return [];
    const d = H * 0.24, out = [];
    const edges = [{ x: 0, side: 1 }, { x: W, side: -1 }];            // screen sides: the wall is outside
    for (const s of b.world.sides || []) if (s.y1 <= b.y - H * 0.7 && s.y2 >= b.y - 6) edges.push({ x: s.x, side: s.side });
    for (const e of edges) {
      for (const dir of [-1, 1]) {                                    // dir: the edge is on her left (-1) or right (1)
        const x = e.x - dir * d;
        if (x < cur.x1 + b.halfWidth || x > cur.x2 - b.halfWidth || x < b.halfWidth || x > W - b.halfWidth) continue;
        out.push({ x, dir, edge: e.x });
      }
    }
    return out;
  }

  // Edges she can hide behind and peek out from, on the floor: the screen sides, and window sides with a
  // window behind them (she hides behind the window): [{edge, open (side she looks out to)}]
  peekSpots() {
    const b = this.api.body, W = b.world.w, H = b.H; if (b.platform !== 'floor') return [];
    const out = [{ edge: 0, open: 1 }, { edge: W, open: -1 }];
    for (const s of b.world.sides || []) {
      if (s.y2 < b.y - 12 || s.y1 > b.y - H * 0.9) continue;          // must cover her from the floor up
      if (s.x < H * 0.6 || s.x > W - H * 0.6) continue;                // too close to the screen side
      out.push({ edge: s.x, open: s.side });                           // a window's right edge: open to the right
    }
    return out;
  }

  endPeek() {
    const b = this.api.body;
    if (b) b.peek = null;
    this.clip = null;
  }

  *do_lean(_f, o = {}) {
    const b = this.api.body, spots = this.leanSpots().filter((s) => !o.dir || s.dir === (o.dir === 'left' ? -1 : 1));
    if (!spots.length) { this.api.log('brain', { lean: 'nothing to lean on' }); return; }
    const t = spots.sort((a, c) => Math.abs(a.x - b.x) - Math.abs(c.x - b.x))[Math.random() < 0.7 ? 0 : Math.floor(Math.random() * spots.length)];
    yield* this.walkTo(t.x);
    if (b.state !== 'ground') return;
    this.pose = 'lean'; this.leanDir = t.dir;
    yield this.stay(12, 35) / (o.seconds ? 1 : Math.max(0.5, this.B.activity));
    this.pose = 'stand'; this.leanDir = 0;
    yield 700;
    this.boredom = Math.max(0, this.boredom - 0.25);
  }

  *do_peek(_f, o = {}) {
    const b = this.api.body, anim = this.api.anim, spots = this.peekSpots().filter((s) => !o.dir || s.open === (o.dir === 'left' ? 1 : -1));
    if (!spots.length) { this.api.log('brain', { peek: 'nothing to hide behind' }); return; }
    const t = pick(spots), H = b.H, open = t.open;
    // walk up to the edge on the open side, then on past it (behind it: the part past the edge is hidden)
    yield* this.walkTo(t.edge + open * H * 0.35);
    if (b.state !== 'ground') return;
    b.peek = { edge: t.edge }; this.clip = { x: t.edge, hide: -open };
    const lean = (anim.metrics.peekLean?.[open > 0 ? 'left' : 'right'] || 0.25) * (this.api.ppm?.() || 1);
    const behind = t.edge + open * (H * 0.07 - lean);               // her head just past the edge
    b.walkTo(t.edge - open * H * 0.25, true);                       // all the way behind it first...
    yield { until: () => b.walkTarget === null || b.state !== 'ground', timeout: 10000 };
    if (b.state !== 'ground') { this.endPeek(); return; }
    yield rand(400, 1200);
    b.walkTo(behind, true);                                          // ...then lean out
    yield { until: () => b.walkTarget === null || b.state !== 'ground', timeout: 6000 };
    if (b.state !== 'ground') { this.endPeek(); return; }
    this.pose = 'peek'; this.peekDir = open;
    yield this.stay(8, 20);
    this.pose = 'stand'; this.peekDir = 0;
    yield 900;
    b.walkTo(t.edge + open * H * 0.4, true);                         // come back out
    yield { until: () => b.walkTarget === null || b.state !== 'ground', timeout: 10000 };
    this.endPeek();
    this.boredom = Math.max(0, this.boredom - 0.4);
  }

  // Sit on the screen's bottom edge, legs dangling off the screen.
  *do_dangle() {
    const b = this.api.body;
    if (b.platform !== 'floor') return yield* this.do_sit(false);
    yield* this.walkTo(b.x + rand(-1, 1) * b.H);
    yield* this.sitDown(true);
    yield* this.sitAWhile();
  }

  // Lie on the window top she is on (on her tummy, feet kicking; or on her side).
  *do_lie() {
    const b = this.api.body;
    if (b.platform === 'floor' || !b.fits(b.plat(b.platform), 'lie')) return;
    if (this.pose === 'stand') {
      const p = b.plat(b.platform);
      if (p && p.x2 - p.x1 > b.H) yield* this.walkTo(rand(p.x1 + b.H * 0.4, p.x2 - b.H * 0.4));
      if (b.fits(p, 'sit')) { yield* this.sitDown(); yield 800; }
    }
    yield* this.lieDown();
    yield this.stay(25, 70);
    if (this.energy < 0.35 && this.B.sleep) { yield* this.sleepHere(); return; }
    if (b.fits(b.plat(b.platform), 'stand')) yield* this.getUp();
    else if (Math.random() < 0.5) { this.pose = 'stand'; this.seat = null; b.letGoLow(); }
  }

  // Landed on a top with room to sit but not to stand: sit there.
  *do_perch() { yield* this.sitDown(); yield* this.sitAWhile(); }

  // Hanging from an edge (caught it, lowered herself, or climbed to a top with no room): a calm hang of a few
  // seconds, then always one of: pull up (room to stand, sit or lie), climb down a wall within reach, or let
  // go. Never stays: if a move fails she lets go.
  *do_ledge() { yield* this.ledge(); }

  *ledge() {
    const b = this.api.body, anim = this.api.anim;
    yield { until: () => b.state !== 'hang', timeout: rand(3, 6) * 1000 };
    if (b.state !== 'hang') return;
    const p = b.plat(b.platform), best = p && !p.ledge ? b.bestPose(p) : null;
    const wall = b.hangSide || (p && !p.ledge && (p.wy2 ?? 0) > p.y + b.H * 0.3) || b.wallNear();
    const opts = [];
    if (best) opts.push(['up', 3]);
    if (wall) opts.push(['down', best ? 1 : 2.5]);
    opts.push(['drop', best || wall ? 0.8 : 1]);
    let r = Math.random() * opts.reduce((a, o) => a + o[1], 0), what = 'drop';
    for (const [n, w] of opts) { r -= w; if (r <= 0) { what = n; break; } }
    this.api.log('brain', { ledge: what, room: best, wall: !!wall });
    if (what === 'up') {
      // a pull-up onto the top (ledge.js: braced or free-hang, hands on the edge until her feet are up there)
      if (b.pullUp(best !== 'stand')) yield* this.pulling();
      if (b.state === 'hang') b.letGo();
    } else if (what === 'down') {
      yield* this.getDown();
    }
    if (b.state === 'hang') b.letGo();
    if (b.state === 'air') { this.expectFall = true; yield { until: () => b.state !== 'air', timeout: 6000 }; this.expectFall = false; }
  }

  *sitAWhile() {
    yield this.stay(25, 70);
    const b = this.api.body;
    if (this.energy < 0.3 && this.B.sleep) { yield* this.sleepHere(); return; }
    yield* this.getUp();
    if (b.state === 'ground') this.boredom = Math.max(0, this.boredom - 0.1);
  }

  // Onto platform p, her own way: jump, climb or fly, whatever works from here and is switched on (forced: you asked
  // for it, then she also flies with flying switched off).
  *travel(p, forced) {
    const b = this.api.body;
    if (p.id === b.platform) return;
    if (p.ledge) { yield* this.toBar(p); return; }
    if (p.floor) { b.flyTo(b.x, p.y, p.id); this.expectFall = true; yield { until: () => b.state === 'ground', timeout: 15000 }; this.expectFall = false; return; }
    if (this.B.jump && this.jumpTargets().some((t) => t.p.id === p.id)) yield* this.do_jump(true, { to: p.id });
    else if (this.B.climb && this.climbTargets().some((t) => t.p?.id === p.id)) yield* this.do_climb(true, { to: p.id });
    else if (this.B.fly || forced) yield* this.do_fly(true, { to: p.id });
  }

  // act.go_to: to a surface, or to a side of the screen along what she stands on.
  *do_go_to(_f, o = {}) {
    const b = this.api.body;
    if (o.surface === 'left' || o.surface === 'right') {
      const d = o.surface === 'left' ? -1 : 1;
      yield* this.walkTo(b.x + d * Math.max(0, b.room(d)));
      return;
    }
    if (o.surface === 'bed' || o.surface === 'desk') { yield* this['do_' + o.surface](); return; }
    const p = this.surface(o.surface);
    if (!p) { this.api.log('brain', { go_to: 'no such surface' }); return; }
    yield* this.travel(p, true);
  }

  // Go to the focused window: jump, climb or fly there, then sit on it for a while.
  *do_visit(forced) {
    const b = this.api.body, p = this.activePlatform();
    if (!p) { this.api.log('brain', { visit: 'no active window platform' }); return; }
    yield* this.travel(p, forced);
    if (b.state === 'ground' && b.platform !== p.id && b.plat(p.id) && this.B.fly) { yield 700; yield* this.do_fly(true, { to: p.id }); }      // (missed it: she flies up instead)
    this.attention = 0;
    if (b.state === 'ground' && b.platform === p.id) yield* this.do_sit(forced);
  }
}
