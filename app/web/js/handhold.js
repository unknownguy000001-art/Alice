// Holding hands with the cursor, on top of the upper-body overlay (upper.js), in any pose on a surface.
//
//   off -> notice   the cursor comes near one of her hands (not rushing past): she looks at it and smiles
//       -> reach    the hand goes to meet it, open
//       -> watch    she can't get there without crossing her own body, or it is too far: she only looks; within reach
//                   again she takes it up again
//       -> hold     it is there: her fingers close round it, a blush, sometimes a line. Moved slowly, she walks along
//                   (standing); kept still, she gently swings your hands; pulled away fast or out of reach, she lets
//                   go with a small wave or a pout.
//   offer           Tray > Do > Hold my hand: she holds a hand out toward the cursor and waits a while
import * as THREE from 'three';

const POSES = new Set(['stand', 'sit', 'sit_floor', 'lie', 'lean']);
// clips that must play out; anything else gives way to your hand
const BLOCK = new Set(['sit_down', 'stand_up', 'floor_sit_down', 'floor_stand_up', 'land_hard', 'land', 'crouch', 'intro', 'fly_land']);
// things she does standing that she drops for it (the rest are on their way somewhere)
const DROP = new Set(['stroll', 'gesture', 'emote', 'greet', 'dance', 'music', 'rest', 'stand', 'react', 'lean', 'holdhand']);
const STAYS = { reach: 0.7, hold: 0.35 };                      // seconds your hand stays out on one side before her body turns there and she walks
const CATCH = 14;              // px between her knuckles and the cursor: she has it
const _s = new THREE.Vector3(), _g = new THREE.Vector3(), _k = new THREE.Vector3();
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));

export class HandHold {
  // ctx: { av(), anim(), body, brain(), upper, talk, settings(), ppm(), H(), world, pointer(), head(), canStart(),
  //        mood(name, v, ms, after), blush(level, ms), log(kind, data) }
  constructor(ctx) {
    this.c = ctx; this.state = 'off'; this.side = 'left'; this.since = 0;
    this.near = 0; this.armed = true; this.coolUntil = 0;
    this.p = null; this.vx = 0; this.vy = 0; this.still = 0; this.swing = 0; this.far = 0; this.gap = null;
    this.away = null; this.walk = 0; this.glanceAt = 0; this.toYou = false;
    this.stay = 0; this.stayDir = 0;                            // how long your hand has been out of easy reach, always on that side
    this.bad = 0; this.good = 0; this.last = null;             // seconds your hand has been out of her reach / within it; her hand's last goal
  }

  get active() { return this.state !== 'off'; }
  get holding() { return this.state === 'hold'; }
  // the brain waits (her task keeps its place) while she is busy with your hand
  get holdsBrain() { return this.state === 'reach' || this.state === 'hold'; }

  go(state, now) { this.state = state; this.bad = this.good = this.stay = 0; if (state === 'notice' || state === 'offer') this.last = null; this.since = now; this.c.log('hand', { state, side: this.side }); }
  screen(v) { return [v.x * this.c.ppm(), this.c.world.h - v.y * this.c.ppm()]; }
  knucklePx(side) {
    const k = this.c.upper.knuckle(this.c.av(), side); if (!k) return null;
    return this.screen(k.getWorldPosition(_k));
  }

  allowed() {
    const { body } = this.c, brain = this.c.brain(), a = this.c.anim();
    return body.state === 'ground' && !body.peek && !brain.clip && !brain.asleep && POSES.has(brain.pose) && !BLOCK.has(a.shotName) &&
      !(brain.task && brain.pose === 'stand' && !DROP.has(brain.taskName)) && this.c.canStart(this.active);
  }

  // Tray > Do: hold out the hand nearer to the cursor, and wait for it
  offer(now = performance.now()) {
    const P = this.c.pointer();
    this.side = this.sideFor(P ? P.x : this.c.body.x + 1);
    this.go('offer', now); this.c.anim().setCalm(true);
    this.c.mood('happy', 0.6, 4000, 0);
    this.say('hand_offer', 1);
  }
  // her hand on the cursor's side (as she stands now)
  sideFor(x) {
    const l = this.knucklePx('left'), r = this.knucklePx('right');
    if (!l || !r) return 'left';
    return Math.abs(l[0] - x) <= Math.abs(r[0] - x) ? 'left' : 'right';
  }
  // where to walk first when she is asked for it and the cursor is far off (null: she is close enough)
  walkSpot() {
    const P = this.c.pointer(), b = this.c.body, H = this.c.H();
    if (!P || Math.abs(P.x - b.x) < H * 0.5) return null;
    return P.x - Math.sign(P.x - b.x) * H * 0.32;
  }

  say(state, chance) {
    const S = this.c.settings().interact, { talk } = this.c;
    if (S.random_messages === false || talk.talking || Math.random() > chance) return;
    talk.say(talk.pick(state, S.message_language || 'en'));
  }

  // the pointer's filtered speed (px/s); it only reports when it moves
  track(dt, now) {
    const P = this.c.pointer();
    if (!P) { this.p = null; this.vx = this.vy = 0; return null; }
    if (this.p && dt > 0) {
      const k = 1 - Math.exp(-dt / 0.06);
      this.vx += ((P.x - this.p.x) / dt - this.vx) * k; this.vy += ((P.y - this.p.y) / dt - this.vy) * k;
    }
    this.p = { x: P.x, y: P.y };
    this.still = Math.hypot(this.vx, this.vy) < 18 ? this.still + dt : 0;
    return P;
  }

  update(dt, now) {
    const { upper, body } = this.c, brain = this.c.brain(), S = this.c.settings().interact;
    if (this.away && now > this.away.until) this.away = null;
    if (!this.active && !S.hand_holding) return;
    const P = this.track(dt, now);
    if (!this.allowed()) { if (this.active) this.letGo(null, now); this.near = 0; return; }
    const R = S.hand_notice_px || 60;

    if (this.state === 'off') {
      if (!P) return;
      const head = this.c.head(), l = this.knucklePx('left'), r = this.knucklePx('right'); if (!l || !r) return;
      const dl = Math.hypot(P.x - l[0], P.y - l[1]), dr = Math.hypot(P.x - r[0], P.y - r[1]), d = Math.min(dl, dr);
      if (d > R * 1.4) this.armed = true;                              // it went away: next time counts again
      const dHead = head ? Math.hypot(P.x - head[0], P.y - head[1]) : 1e9;
      const near = this.armed && now > this.coolUntil && d < R && d < dHead && Math.hypot(this.vx, this.vy) < 420;
      this.near = near ? this.near + dt : 0;
      if (this.near > 0.18) {
        this.side = dl <= dr ? 'left' : 'right';
        this.c.mood('happy', 0.7);
        this.go('notice', now);
      }
      return;
    }

    const av = this.c.av(), ppm = this.c.ppm(), H = this.c.H(), s = this.side, sx = s === 'left' ? 1 : -1;
    const reach = upper.shoulder(av, s, _s), [shx, shy] = this.screen(_s), L = reach * ppm, t = (now - this.since) / 1000;
    const k = this.knucklePx(s); if (!k || !L) { this.letGo(null, now); return; }
    const out = P ? Math.hypot(P.x - shx, P.y - shy) - L : Infinity;       // how far past her arm's length it is
    this.gap = P ? Math.hypot(P.x - k[0], P.y - k[1]) : null;

    if (this.state === 'notice') {
      if (!P || this.gap > R * 1.7) { this.letGo(null, now); return; }
      if (t > 0.3) {
        if (brain.task && brain.pose === 'stand' && brain.taskName !== 'holdhand') brain.abort('hand');
        this.c.anim().endShot(0.4); this.c.anim().setCalm(true);
        this.go('reach', now);
      }
      return;
    }
    if (this.state === 'offer') {
      if (t > 14) { this.letGo('pout', now); return; }
      // held out toward the cursor, a little below the shoulder
      const dir = P ? clamp((P.x - shx) / (L * 0.6), -1, 1) : sx, dy = P ? clamp((P.y - shy) / L, -0.5, 0.6) : 0.2;
      // (across her body is no way to offer it: then to her own side)
      const side = Math.abs(dir) < 0.45 || dir * sx < 0 ? sx * 0.45 : dir;
      if (this.reaches(shx + side * L * 0.8, shy + dy * L * 0.6 + L * 0.12, reach, dt)) this.aim({ curl: 0.08, follow: 8 });
      if (P && t > 0.5 && this.gap < R) this.go('reach', now);
      return;
    }
    if (this.state === 'reach') {
      if (!P || out > L * 1.1 || t > 9) { this.armed = false; this.letGo(null, now); return; }
      if (this.reaches(P.x, P.y, reach, dt)) this.aim({ curl: 0.12, follow: 10 });
      else if (this.bad > 0.15) { this.watch(now); return; }
      if (this.gap < CATCH && upper.weight(s) > 0.8) {
        this.c.mood('happy', 0.9); this.c.blush(0.75);
        this.say('hand_hold', 0.45);
        this.still = 0; this.swing = 0; this.far = 0;
        this.go('hold', now);
      } else if (out > L * 0.15 && t > 0.8) this.follow(dt, P, shx, shy, L, 0.5);   // just out of reach: a step closer
      else { this.stay = 0; this.stopWalk(); }
      return;
    }

    if (this.state === 'watch') {
      if (!P || out > L * 1.1 || t > 5) { this.letGo(null, now); return; }
      if (this.reaches(P.x, P.y, reach, dt) && this.good > 0.3 && Math.hypot(this.vx, this.vy) < 420) this.go('reach', now);
      return;
    }

    // --- holding ---
    const speed = Math.hypot(this.vx, this.vy);
    if (!P || (speed > 750 && this.gap > 20)) { this.letGo(Math.random() < 0.5 ? 'wave' : 'pout', now); return; }
    this.far = out > L * 0.75 ? this.far + dt : 0;
    if (this.far > (this.walk ? 2 : 0.3 + STAYS.hold)) { this.letGo('wave', now); return; }           // (time enough to turn and come along)
    // moved sideways: she walks along, at your pace
    if (brain.pose === 'stand' || brain.pose === 'lean') this.follow(dt, P, shx, shy, L, 1);
    // kept still: she swings your hands, gently
    const rest = this.still > 0.7 && !this.walk ? 1 : 0;
    this.swing += (rest - this.swing) * Math.min(1, dt * 1.8);
    const ph = now / 1000 * 2 * Math.PI / 1.7, A = H * 0.032 * this.swing;
    upper.lean({ z: 0.035 * this.swing * Math.sin(ph - 0.6), y: 0.05 * this.swing * Math.sin(ph) });
    if (this.reaches(P.x + A * Math.sin(ph), P.y - A * 0.35 * (1 - Math.cos(2 * ph)) / 2, reach, dt)) this.aim({ curl: 0.85, follow: 30 });
    else if (this.bad > 0.15) this.watch(now);
  }

  // The hand's goal at a point on screen; the closer it is to her shoulder, the further toward you (a bent arm), and always in front of
  // her. Can she get there without crossing her body (upper.js)? this.last: the last goal she could; dt: how long it is true or not.
  reaches(x, y, reach, dt) {
    const ppm = this.c.ppm(), gx = x / ppm, gy = (this.c.world.h - y) / ppm;
    const d = Math.hypot(gx - _s.x, gy - _s.y), want = reach * 0.86;
    _g.set(gx, gy, _s.z + clamp(Math.sqrt(Math.max(0, want * want - d * d)), 0.03, reach * 0.7));
    const yes = d > reach || this.c.upper.canReach(this.c.av(), this.side, _g);          // (only too far: she stretches toward it, and steps closer)
    if (yes) { this.good += dt; this.bad = 0; (this.last ||= new THREE.Vector3()).copy(_g); } else { this.bad += dt; this.good = 0; }
    return yes;
  }
  aim(opts) { if (this.last) this.c.upper.reach(this.side, this.last, opts); }
  // she can't get there: her arm goes back, her eyes stay on your hand
  watch(now) { this.stopWalk(); this.c.upper.drop(this.side); this.c.upper.lean({}); this.c.blush(0); this.go('watch', now); }

  // walk so the hand stays within easy reach: starts when it gets further than her arm goes at that height, matches
  // its speed, stops when the arm is comfortable again
  follow(dt, P, shx, shy, L, scale) {
    const b = this.c.body, brain = this.c.brain(), d = P.x - shx, dir = Math.sign(d), far = Math.abs(d);
    const n = b.walkNatural || b.walkSpeed, at = (k) => Math.sqrt(Math.max(0, (k * L) ** 2 - (P.y - shy) ** 2));
    const easy = Math.max(L * 0.3, at(0.88));                        // sideways reach with the arm nearly straight
    // only if it stays out there on that side: a cursor that circles her turns her eyes and her head, not her body
    const gone = far > Math.max(easy + L * 0.1, at(1.02)); this.stay = gone && dir === this.stayDir ? this.stay + dt : 0; this.stayDir = dir;
    if (!this.walk && gone && this.stay > STAYS[this.state === 'hold' ? 'hold' : 'reach']) this.walk = dir;
    if (this.walk && (far < easy * 0.85 || dir !== this.walk)) this.walk = 0;
    if (this.walk && b.room(this.walk) < 3) this.walk = 0;               // the end of the window: she stops there
    if (!this.walk) { this.stopWalk(); return; }
    if (brain.pose === 'lean') { brain.pose = 'stand'; brain.leanDir = 0; }
    const turned = clamp(Math.sin(this.c.anim().yaw * this.walk) / 0.85, 0, 1);               // (no faster than she has turned that way: no sliding sideways)
    const want = clamp(Math.abs(this.vx) + (far - easy) * 4, n * 0.55, n * 2.1) * scale * (0.25 + 0.75 * turned);
    b.ledSpeed = b.ledSpeed ? b.ledSpeed + (want - b.ledSpeed) * Math.min(1, dt * 5) : n * 0.15;
    b.walkTarget = null; b.walkDir = this.walk;
  }
  stopWalk() { const b = this.c.body; this.walk = 0; if (b.ledSpeed) { b.ledSpeed = 0; b.walkDir = 0; } }

  // how: 'wave' | 'pout' | null (no reaction: something else began)
  letGo(how, now = performance.now()) {
    const { upper } = this.c, held = this.state === 'hold', brain = this.c.brain(), a = this.c.anim();
    this.stopWalk(); upper.drop(this.side); upper.lean({}); a.setCalm(false);
    this.c.log('hand', { state: 'off', how, held, side: this.side });
    this.state = 'off'; this.near = 0; this.gap = null; this.armed = false;
    this.coolUntil = now + (held ? 2500 : 1200);
    this.c.blush(0); this.c.mood('happy', held && how === 'wave' ? 0.6 : 0, 2000, 0);
    if (!how || !this.allowed()) return;
    if (how === 'wave') {
      const ok = brain.pose === 'stand' ? a.once('greet', { fade: 0.3, fadeOut: 0.6, match: /rightwave1|gently_waving/ })
        : brain.pose === 'sit' ? a.once('sit_gesture', { fade: 0.3, fadeOut: 0.6, match: /wave/ }) : 0;
      if (ok) setTimeout(() => { if (a.shotName === 'greet' || a.shotName === 'sit_gesture') a.endShot(0.6); }, 3200);
      this.say('hand_wave', 0.5);
    } else {
      this.c.mood('sad', 0.45, 2400, 0); this.c.mood('angry', 0.35, 2400, 0);
      this.away = { yaw: (this.side === 'left' ? -1 : 1) * 0.65, until: now + 1700 };   // turns her head away: hmph
      this.say('hand_pout', 0.6);
    }
    brain.next = Math.max(brain.next || 0, now + 4000);
  }

  // where she looks meanwhile: your hand, now and then your eyes; after a pout, away from it. null: no opinion
  lookAt(now) {
    if (this.away) return { yaw: this.away.yaw, pitch: 0.05, w: 1 };
    if (!this.active || !this.p) return null;
    // (your hand moves off: her eyes go with it, no glance at you now)
    if (this.stay > 0 || Math.hypot(this.vx, this.vy) > 150) { this.toYou = false; this.glanceAt = Math.max(this.glanceAt, now + 1500); }
    if (now > this.glanceAt) { this.toYou = !this.toYou && this.state === 'hold'; this.glanceAt = now + (this.toYou ? 1500 + Math.random() * 1500 : 2500 + Math.random() * 3000); }
    return this.toYou && this.state === 'hold' ? { yaw: 0, pitch: -0.05, w: 0.9 } : { at: this.p, w: 1 };
  }
}
