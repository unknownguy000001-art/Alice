// Body brain: what she does on her own. No AI, no waiting: a little utility AI over a few drives,
// run inside the frame loop (and only when a frame runs anyway, or when it asks for one).
//
// Drives (0..1): energy (drains while awake, faster when she climbs or flies; sleep restores it),
// boredom (grows while she stands around, an activity lowers it), attention (the window you just
// switched to). Every decision scores the activities she can do from where she is and picks one at
// random by score. An activity is a generator: it yields a wait (ms, or {until, timeout}) and resumes
// when it is over. Being picked up, thrown or knocked off cancels it.
//
// Poses she holds between frames are reported as `pose` (stand | sit | sit_floor) and `asleep`;
// main.js turns them into animation loops.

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
    this.next = performance.now() + 5000;
    this.last = performance.now();
    this.requested = null;
    this.activeId = null; this.activeSince = 0;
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

  // Something outside wants her to do `what` now (tray menu).
  request(what) { this.requested = what; }

  // A body event the brain cares about (main forwards them).
  onEvent(ev) {
    const b = this.api.body;
    if (ev.kind === 'dragstart' || (ev.kind === 'fall' && !this.expectFall)) this.abort(ev.kind);
    if (ev.kind === 'poke') {
      if (this.asleep) this.abort('woken');
      else if (this.task && b?.state === 'ground' && this.pose === 'stand') this.abort('poked');   // stop and react
      // give the reaction room: nothing new for a few seconds
      if (!this.task) this.next = Math.max(this.next, performance.now() + rand(4000, 7000));
      this.boredom = Math.max(0, this.boredom - 0.2);
      this.attention = Math.min(1, this.attention + 0.3);
    }
    if (ev.kind === 'land' && !ev.soft && !this.task) this.next = Math.min(this.next, performance.now() + rand(2500, 5000));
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
    if (this.asleep) { anim.closeEyes(0); this.asleep = false; this.sleepUntil = 0; }
    this.sleepPose = null;
    if (body.state !== 'ground') { this.pose = 'stand'; this.seat = null; }      // picked up, knocked off
    else if (why === 'woken' && this.pose !== 'stand') this.standUp(!lying);
    // on 'request' she keeps her pose: the next task stands up first if it needs to
    body.stopWalking?.();
    this.taskName = 'rest';
    this.next = performance.now() + rand(3000, 6000);
    this.api.log('brain', { abort: why });
  }

  // --- per frame ---
  update(now) {
    const dt = Math.min(10, (now - this.last) / 1000); this.last = now;
    const B = this.B, { body } = this.api;
    // drives
    if (this.asleep) this.energy = Math.min(1, this.energy + dt / (B.sleep_minutes * 60));
    else {
      const cost = { climb: 4, fly: 3, jump: 2, stroll: 1.5, hang: 3 }[this.taskName] || 1;
      this.energy = Math.max(0, this.energy - dt * cost / (B.awake_minutes * 60));
      if (!this.task) this.boredom = Math.min(1, this.boredom + dt / B.bored_seconds);
    }
    this.attention = Math.max(0, this.attention - dt / 120);

    if (this.requested && (body.state === 'ground' || this.asleep)) {
      const what = this.requested; this.requested = null;
      if (what === 'wake') { if (this.asleep) this.abort('woken'); return; }
      if (this.task) this.abort('request');
      this.start(what, now, true);
    }
    if (this.task) return this.run(now);
    if (!B.wander || this.asleep || body.state !== 'ground' || now < this.next) return;
    this.start(this.choose(now), now, false);
  }

  start(what, now, forced) {
    const fn = this['do_' + what];
    if (!fn) { this.api.log('brain', { unknown: what }); return; }
    const self = this, seated = what === 'sit' || what === 'sleep';
    const gen = (function* () {
      if (!seated && self.pose !== 'stand') yield* self.getUp();
      yield* fn.call(self, forced);
    })();
    this.task = gen; this.taskName = what; this.wait = null;
    this.api.log('brain', { start: what, forced, energy: +this.energy.toFixed(2), boredom: +this.boredom.toFixed(2) });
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
        this.next = now + rand(this.B.idle_min, this.B.idle_max) * 1000 / Math.max(0.2, this.B.activity);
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
    const onWindow = body.platform !== 'floor';
    const opts = [['rest', 1.0]];
    if (body.room(-1) + body.room(1) > body.H * 0.6) opts.push(['stroll', (0.35 + bo * 0.5) * e * act]);
    const life = Math.max(0, this.life);
    if (this.api.anim.has('gesture')) opts.push(['gesture', (0.15 + bo * 0.8) * act * Math.max(0.5, life)]);
    if (life > 0 && this.api.anim.has('emote')) opts.push(['emote', (0.04 + bo * 0.15) * act * life]);
    opts.push(['sit', 0.15 + (1 - e) * 0.9]);
    if (B.sleep) opts.push(['sleep', this.night() ? 4 : e < 0.2 ? 2.5 : e < 0.35 ? 0.4 : 0]);
    if (B.jump && this.jumpTargets().length) opts.push(['jump', bo * e * 1.0 * act]);
    if (B.climb && this.climbTargets().length) opts.push(['climb', bo * e * 0.8 * act]);
    if (B.hang && onWindow) opts.push(['hang', bo * e * 0.5 * act]);
    if (B.fly) opts.push(['fly', bo * e * 0.6 * act]);
    const active = this.activePlatform();
    if (active && active.id !== body.platform) opts.push(['visit', this.attention * 1.2 * act]);
    let r = Math.random() * opts.reduce((s, o) => s + o[1], 0);
    for (const [name, s] of opts) { r -= s; if (r <= 0) return name; }
    return 'rest';
  }

  // --- where she can go ---
  platforms() { return [...this.api.body.plats.values()]; }
  activePlatform() {
    const ps = this.platforms().filter((p) => p.active);
    return ps.sort((a, b) => (b.x2 - b.x1) - (a.x2 - a.x1))[0] || null;
  }

  // Platforms she can jump to from where she stands: [{p, fromX (take-off), toX (landing)}]
  jumpTargets() {
    const b = this.api.body, cur = b.plat(b.platform); if (!cur) return [];
    const hw = b.halfWidth, W = b.world.w, out = [];
    for (const p of this.platforms()) {
      if (p.id === cur.id || p.x2 - p.x1 < hw * 3) continue;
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

  // Window sides she can climb from her platform: [{p, side, x}]
  climbTargets() {
    const b = this.api.body, cur = b.plat(b.platform); if (!cur) return [];
    const out = [];
    for (const p of this.platforms()) {
      if (p.floor || p.id === cur.id || p.wx1 === undefined) continue;
      if (p.y > b.y - b.hangReach * 1.15) continue;          // its top is within reach: jump, don't climb
      if (p.wy2 < b.y - b.H * 0.9) continue;                  // its bottom is out of reach above her
      for (const side of [-1, 1]) {
        const corner = side < 0 ? p.x1 <= p.wx1 + 2 : p.x2 >= p.wx2 - 2;   // the top corner on that side is visible
        if (!corner) continue;
        const x = b.climbStartX(p, side);
        if (x < cur.x1 - b.footTol || x > cur.x2 + b.footTol) continue;  // she can't walk there
        out.push({ p, side, x: Math.max(cur.x1, Math.min(cur.x2, x)) });
      }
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

  *sitDown() {
    const b = this.api.body, anim = this.api.anim;
    const edge = b.platform !== 'floor' && anim.has('sit');
    this.seat = edge ? 'edge' : 'floor';
    if (edge) { this.pose = 'sit'; yield* this.playOnce('sit_down', { then: 'sit', fade: 0.25, fadeOut: 0.5 }); }
    else {
      this.pose = 'sit_floor';
      if (anim.has('floor_sit_down')) yield* this.playOnce('floor_sit_down', { then: 'sit_floor', fade: 0.3, fadeOut: 0.6 });
      else yield 600;
    }
  }

  standUp(now = false) {
    const anim = this.api.anim, was = this.pose;
    this.pose = 'stand'; this.seat = null;
    const name = was === 'sit' ? 'stand_up' : was === 'sit_floor' ? 'floor_stand_up' : null;
    return name ? anim.once(name, { then: 'idle', fade: now ? 0.15 : 0.3, fadeOut: 0.5 }) : 0;
  }

  *getUp() {
    const anim = this.api.anim, d = this.standUp();
    if (d > 0) yield { until: () => !anim.shot, timeout: d * 1000 + 1500 };
  }

  // --- activities ---
  *do_rest() { yield rand(this.B.idle_min, this.B.idle_max) * 1000; }

  *do_stroll(forced) {
    const b = this.api.body, l = b.room(-1), r = b.room(1);
    if (Math.max(l, r) < b.H * 0.3) return;
    const dir = Math.random() < r / (l + r) ? 1 : -1;
    const dist = Math.min(dir > 0 ? r : l, rand(b.H * 0.5, b.H * 2.5));
    yield* this.walkTo(b.x + dir * dist);
    this.boredom = Math.max(0, this.boredom - 0.15);
    if (!forced && Math.random() < 0.3 && this.api.anim.has('gesture')) yield* this.playOnce('gesture', { fade: 0.4, fadeOut: 0.6 });
  }

  *do_gesture() {
    yield* this.playOnce('gesture', { fade: 0.4, fadeOut: 0.6 });
    this.boredom = Math.max(0, this.boredom - 0.3);
  }

  *do_emote() {
    yield* this.playOnce('emote', { fade: 0.35, fadeOut: 0.6 });
    this.boredom = Math.max(0, this.boredom - 0.35);
  }

  *do_greet() { yield* this.playOnce('greet', { fade: 0.3, fadeOut: 0.6 }); }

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
    // sitting a while; on a window edge she sometimes laughs, claps or waves (liveliness)
    let left = rand(25, 70) * 1000;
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
    this.sleepUntil = Date.now() + rand(this.B.nap_min, this.B.nap_max) * 60000;
    for (;;) {
      yield { until: () => Date.now() >= this.sleepUntil, timeout: 13 * 3600000 };
      if (!this.night()) break;
      this.sleepUntil = Date.now() + 10 * 60000;
    }
    anim.closeEyes(0); this.asleep = false; this.sleepUntil = 0;
    if (this.sleepPose) { this.sleepPose = null; yield 1800; }     // back to sitting first (slow blend)
    yield 1200;
    yield* this.getUp();
    if (this.life > 0 && anim.has('greet') && Math.random() < 0.5) yield* this.playOnce('greet', { fade: 0.3, fadeOut: 0.6 });
  }

  *do_sleep() {
    if (this.pose === 'stand') { yield* this.sitDown(); yield 1500; }
    yield* this.sleepHere();
  }

  *do_jump(forced, want = null) {
    const b = this.api.body, anim = this.api.anim;
    const targets = this.jumpTargets();
    if (!targets.length) { this.api.log('brain', { jump: 'no target' }); return; }
    const t = (want && targets.find((x) => x.p.id === want)) || pick(targets);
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

  *do_climb(forced, want = null) {
    const b = this.api.body;
    const opts = this.climbTargets();
    if (!opts.length) { this.api.log('brain', { climb: 'nothing to climb' }); return; }
    const t = (want && opts.find((o) => o.p.id === want)) || pick(opts);
    yield* this.walkTo(t.x);
    if (b.state !== 'ground' || !b.plat(t.p.id)) return;
    b.climb(t.p, t.side);
    yield { until: () => b.state !== 'climb', timeout: 40000 };
    if (b.state === 'climb') b.letGo();
    this.boredom = Math.max(0, this.boredom - 0.4);
    if (b.state === 'ground') yield 800;
  }

  *do_hang() {
    const b = this.api.body;
    if (b.platform === 'floor') return;
    const p = b.plat(b.platform);
    if (p && p.x2 - p.x1 > b.H * 0.8) yield* this.walkTo(rand(p.x1 + b.H * 0.3, p.x2 - b.H * 0.3));
    if (!b.hangHere()) return;
    this.expectFall = true;
    yield rand(3, 8) * 1000;
    if (b.state !== 'hang') return;
    if (Math.random() < 0.6) {
      b.pullUp();
      if (this.api.anim.has('pull_up')) yield* this.playOnce('pull_up', { fade: 0.15, fadeOut: 0.35, then: 'idle' });
      else yield 700;
    }
    else { b.letGo(); yield { until: () => b.state !== 'air', timeout: 6000 }; }
    this.expectFall = false;
    this.boredom = Math.max(0, this.boredom - 0.3);
  }

  *do_fly(forced, target = null) {
    const b = this.api.body;
    if (this.pose !== 'stand') yield* this.getUp();
    const W = b.world.w, top = (b.world.top || 0) + b.H * 1.2;
    // a loop through one or two points in the air, then down onto a platform
    const hops = target ? 0 : 1 + (Math.random() < 0.5 ? 1 : 0);
    for (let i = 0; i < hops; i++) {
      b.flyTo(rand(b.H, W - b.H), rand(top, Math.max(top + 10, b.world.h - b.H * 0.6)));
      yield { until: () => b.state !== 'fly' || !b.fly, timeout: 15000 };
      if (b.state === 'held') return;
    }
    const plats = this.platforms().filter((p) => p.x2 - p.x1 > b.H * 0.6);
    const p = target || pick(plats.filter((q) => q.id !== b.platform)) || plats[0];
    const x = rand(p.x1 + b.halfWidth * 1.5, Math.max(p.x1 + b.halfWidth * 1.5, p.x2 - b.halfWidth * 1.5));
    b.flyTo(x, p.y, p.id);
    this.expectFall = true;
    yield { until: () => b.state !== 'fly', timeout: 20000 };
    this.expectFall = false;
    this.boredom = Math.max(0, this.boredom - 0.5);
  }

  // Go to the focused window: jump, climb or fly there, then sit on it for a while.
  *do_visit(forced) {
    const b = this.api.body, p = this.activePlatform();
    if (!p) { this.api.log('brain', { visit: 'no active window platform' }); return; }
    if (p.id !== b.platform) {
      const j = this.jumpTargets().find((t) => t.p.id === p.id);
      const c = this.climbTargets().find((t) => t.p.id === p.id);
      if (j && this.B.jump) yield* this.do_jump(true, p.id);
      else if (c && this.B.climb) yield* this.do_climb(true, p.id);
      else if (this.B.fly) yield* this.do_fly(true, p);
      else return;
    }
    this.attention = 0;
    if (b.state === 'ground' && b.platform === p.id) yield* this.do_sit(forced);
  }
}
