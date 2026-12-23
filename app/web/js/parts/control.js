// What she does on the computer: apps, music, windows, pranks, the stop key. (js/parts.js says how a part works; docs/control.md is the whole of it.)
// Her body does it, the host (app/alice/parts/control.py) decides whether it may be and moves the real window. In a prank the window goes where her
// hands go: J.follow ties it to her, J.glide lets it slide. Whatever ends a prank (done, poked, dragged, the stop key) ends in letGo(): the window goes home.
import { on, send } from '../bridge.js';
import { twoBone, poseFingers, ARM } from '../ik.js';
import * as THREE from 'three';

const LINES = new URL('../../../defaults/pranks.json', import.meta.url);
const PUSH = 80;                                     // px she pushes a window with her shoulder
const LONGEST = 9000;                                // ms a window may be away from home (the host brings it back after 9.6 s)
const PACE = { heavy: 0.75, carry: 1.75, chase: 1.9 };        // of her natural walk
const CSS = `.toy { position: absolute; left: 0; top: 0; pointer-events: none; font: 600 11px system-ui, sans-serif; transform-origin: 50% 50%; opacity: 0; transition: opacity .18s; will-change: transform; }
.toy.on { opacity: 1; }
.toy.x b { display: grid; place-items: center; width: 24px; height: 24px; border-radius: 8px; background: #e5484d; color: #fff; font-size: 15px; line-height: 1; box-shadow: 0 2px 6px #0006, inset 0 1px #fff5; transition: transform .12s, background .12s; }
.toy.x.down b { transform: scale(.82); background: #b42a30; }
.toy.wifi { display: flex; flex-direction: column; align-items: center; gap: 4px; padding: 6px 9px 7px; border-radius: 12px; background: #fffef8; color: #334; box-shadow: 0 3px 10px #0005; }
.toy.wifi i { position: relative; width: 40px; height: 21px; border-radius: 11px; background: #30a46c; transition: background .15s; }
.toy.wifi i::after { content: ''; position: absolute; left: 21px; top: 2px; width: 17px; height: 17px; border-radius: 9px; background: #fff; box-shadow: 0 1px 3px #0006; transition: left .13s; }
.toy.wifi.down i { background: #c3c6cf; } .toy.wifi.down i::after { left: 2px; }`;
const clamp = (v, a, b) => Math.max(a, Math.min(b, v)), ease = (t) => t * t * (3 - 2 * t);
const _s = new THREE.Vector3(), _g = new THREE.Vector3(), _w = new THREE.Vector3(), _k = new THREE.Vector3(), _hint = new THREE.Vector3(), _t = new THREE.Vector3();

export function start(G) {
  const br = G.brain, body = G.body, last = new Map();
  let lines = { pranks: {}, do: {}, no: {} }, J = null, seq = 0, quietUntil = 0, handsUp = 0, up = 0;
  const asked = new Map();
  fetch(LINES).then((r) => r.json()).then((d) => { lines = d; }).catch((e) => send('error', { where: 'pranks.json', msg: String(e) }));

  // --- asking the host ---
  const ask = (what, data = {}) => { const q = { id: ++seq, a: null }; asked.set(q.id, q); send('control', { what, id: q.id, ...data }); return q; };
  function* told(q, timeout = 4000) { yield { until: () => q.a, timeout }; asked.delete(q.id); return q.a || { ok: false, no: 'what' }; }
  const say = (list) => {
    if (!list?.length) return;
    let l = list[Math.floor(Math.random() * list.length)];
    if (list.length > 1 && l === last.get(list)) l = list[(list.indexOf(l) + 1) % list.length];
    last.set(list, l); G.talk.say(l, performance.now(), { firm: true }); G.sched.wake();
  };
  const face = (name, seconds, level = 0.9) => G.act.set_mood(name, { seconds, level }, 'her');
  const look = (at, seconds) => G.act.do('look', { at, seconds }, 'her');

  // --- her hands: at a point of the screen, z metres in front of her middle ---
  const world = (x, y, z, out) => out.set(x / G.PPM, (G.world.h - y) / G.PPM, z);
  const hand = (side, x, y, z = 0.2, o = {}) => { G.upper.reach(side, world(x, y, z, _g), { curl: 0.1, follow: 16, ...o }); J.arms = true; };
  const shoulderPx = (side) => { const L = G.upper.shoulder(G.av, side, _s) * G.PPM; return [_s.x * G.PPM, G.world.h - _s.y * G.PPM, L]; };
  const handPx = (side) => { const k = G.upper.knuckle(G.av, side); if (!k) return null; k.getWorldPosition(_k); return [_k.x * G.PPM, G.world.h - _k.y * G.PPM]; };

  // --- one thing at a time: what she holds, how she stands to it ---
  const begin = () => { J = { arms: false, follow: null, glide: null, walk: null, brace: 0, grip: null, each: null, free: null, el: null, moved: 0 };
    const f = G.anim.forced ||= {}, walk = G.anim.list('walk')?.[0]?.label;
    if (!f.walk && walk) { f.walk = walk; J.walks = true; }          // (her calm walk, never the jog that comes up now and then)
  };
  function letGo() {
    if (!J) return;
    if (J.win) send('control', { what: J.keep ? 'leave' : 'back' });
    if (J.arms) { G.upper.drop(); G.upper.lean({}); }
    if (J.walk || J.brace || body.ledSpeed) { body.ledSpeed = 0; body.stopWalking(); }
    if (body.peek && !br.clip) {
      const x = clamp(body.x, body.halfWidth, G.world.w - body.halfWidth);         // (interrupted half outside: she slides in, no jump)
      if (body.state === 'ground' && x !== body.x) { body.lag[0] += body.x - x; body.lagTau = 0.3; body.x = x; }
      body.peek = null;
    }
    if (J.el) { const e = J.el; e.classList.remove('on'); setTimeout(() => e.remove(), 250); }
    G.anim.setCalm?.(false); if (J.walks) G.anim.forced.walk = '';
    if (body.state === 'fly' && body.fly?.upright && !body.fly.platform) rise(body.x, body.world.h, 'floor');      // (interrupted up there: down the same way)
    J = null;
  }
  const put = (x, y) => { if (!J.moved) J.moved = performance.now(); J.at = [x, y]; send('control', { what: 'move', x, y }); };
  function* take(a) {
    const t = yield* told(ask('take', { at: a }));
    if (!t.ok || !J) return false;
    J.win = { a, x: t.at[0], y: t.at[1], w: t.at[2], h: t.at[3] }; J.at = [t.at[0], t.at[1]];
    return true;
  }
  // straight up or down through the air, upright, as if she stood on nothing (pose.js, physics.js: fly.upright)
  function rise(x, y, platform = null) {
    body.flyTo(x, y, platform); const f = body.fly; if (!f) return;
    const [a, , , d] = f.P, at = (k) => [a[0] + (d[0] - a[0]) * k, a[1] + (d[1] - a[1]) * k];
    f.P = [a, at(1 / 3), at(2 / 3), d]; f.speed = Math.min(f.speed, G.H * 0.36); f.upright = true; body.measurePath(f);
  }
  const land = br.do_land;
  br.do_land = function* (...a) {
    if (!body.fly?.upright) { yield* land.apply(this, a); return; }
    this.expectFall = true; yield { until: () => body.state !== 'fly', timeout: 6000 }; this.expectFall = false;
  };
  // over there on foot; also partly past the side of the screen
  function* to(x) {
    if (body.platform !== 'floor') yield* br.do_go_to(true, { surface: 'floor' });
    if (body.state !== 'ground' || Math.abs(x - body.x) < 3) return;
    const out = (v) => v < body.halfWidth || v > G.world.w - body.halfWidth;
    if (out(x) || out(body.x)) body.peek = { edge: x < body.x ? 0 : G.world.w };
    body.walkTo(x, true);
    yield { until: () => body.walkTarget === null || body.state !== 'ground', timeout: 12000 };
  }
  // she walks with the window (J.follow) until x, facing dir
  function* haul(dir, x, pace) {
    J.walk = { dir, x, pace }; J.follow = J.at[0] - body.x; J.brace = 0;
    yield { until: () => !J || !J.walk || body.state !== 'ground', timeout: 6000 };
    if (J) { J.walk = null; J.follow = null; }
  }
  function* glide(x, y, ms, how = ease) {
    J.glide = { from: [...J.at], to: [x, y], t0: performance.now(), ms, how };
    yield { until: () => !J?.glide, timeout: ms + 1500 };
  }
  // the window is home; she comes in from the side of the screen
  function* home() {
    send('control', { what: 'back' }); J.win = null; J.grip = null; J.brace = 0; G.upper.drop(); G.upper.lean({});
    const x = clamp(body.x, body.halfWidth * 1.3, W() - body.halfWidth * 1.3);
    if (Math.abs(x - body.x) > 3) yield* to(x);
  }
  const prop = (cls, html) => {
    const e = document.createElement('div'); e.className = 'toy ' + cls; e.append(...html); document.body.append(e);
    requestAnimationFrame(() => e.classList.add('on')); J.el = e; return e;
  };
  const el = (tag, text = '') => { const e = document.createElement(tag); e.textContent = text; return e; };

  // both hands on the upright side of the window at its x: before her (dir: where she faces) or, dragging it, behind her
  function gripSide(now) {
    const g = J.grip, H = G.H, yaw = G.anim.yaw, vx = J.follow !== null ? body.vx : 0, x = g.edge() + vx * 0.07;
    const top = J.at[1] + 14, y0 = body.y - H * g.height, y = Math.max(top, y0) + Math.sin(now / 95) * (J.walk ? H * 0.004 : 0);
    for (const s of ['left', 'right']) {
      const own = s === 'left' ? 1 : -1, z = -Math.sin(yaw) * own * 0.13;          // (turned to the side her shoulders are one behind the other)
      if (g.one && (s === 'left') !== (-Math.sin(yaw) > 0)) { G.upper.drop(s); continue; }       // (dragging: the arm nearer to you, so that you see it)
      hand(s, x, y + (g.one ? 0 : own * H * 0.035), z, { curl: g.one ? 0.8 : 0.35, follow: 26 });
    }
    G.upper.lean({ x: g.lean });
  }

  // --- the pranks. plan(w): can she with this window, as she stands? ---
  const W = () => G.world.w, win = (a) => (G.world.windows || []).find((w) => w.id === a);
  const speed = (pace) => (body.walkNatural || body.walkSpeed || 100) * pace;
  const sideOK = (w) => w.y < body.world.h - G.H * 0.66 && w.y + w.h > body.world.h - G.H * 0.62;       // its side is where her hands are
  const beside = (d) => (G.world.monitors || []).some((m) => m.name !== G.world.monitor && (d > 0 ? m.x > 0 : m.x < 0));
  // another window lies over its top right corner (G.world.windows: from the bottom to the top)
  const covered = (w) => { const ws = G.world.windows, x = w.x + w.w - 18, y = w.y + 18; return ws.slice(ws.indexOf(w) + 1).some((o) => x > o.x && x < o.x + o.w && y > o.y && y < o.y + o.h); };
  const PLANS = {
    carry(w) {
      if (!sideOK(w)) return null;
      const ways = [1, -1].map((d) => ({ d, far: (d > 0 ? W() - w.x : w.x + w.w) + 6 })).filter((o) => !beside(o.d) && o.far > G.H * 0.5 && (2 * o.far) / speed(PACE.carry) * 1000 + 2600 < LONGEST);
      return ways.sort((a, b) => a.far - b.far)[0] || null;
    },
    push(w) {
      if (!sideOK(w)) return null;
      const room = (d) => (d > 0 ? w.x : W() - w.x - w.w);                       // where she stands to push it that way
      return { d: room(1) >= room(-1) ? 1 : -1 };
    },
    hide: (w) => (w.y + w.h > body.world.h - G.H * 0.95 && w.y < body.world.h - G.H * 0.9 && w.w > G.H * 0.8 ? {} : null),
    close(w) {
      if (w.x + w.w > W() + 2 || w.y < 0 || w.w < G.H * 0.5 || covered(w)) return null;
      const p = [...body.plats.values()].find((q) => q.win === w.id && q.x2 >= w.x + w.w - 3 && q.x2 - q.x1 > G.H * 0.8);
      return { p: p && body.fits(p, 'sit') && w.x + w.w < W() - 4 ? p : null };
    },
    cursor: () => (G.cursor ? {} : null), wifi: () => ({}),
  };
  const LOOSE = new Set(['cursor', 'wifi']);          // without a window
  const pool = (which, may) => (LOOSE.has(which) ? [null] : (which === 'close' ? may.seen : may.windows).map(win).filter((x) => x && x.fullscreen !== 2 && (which === 'close' || !x.fullscreen)));

  const DO = {
    // she pushes it out over the side of the screen, is very innocent, and drags it back
    *carry(w, { d, far }) {
      const off = G.H * 0.27, edge = () => (d > 0 ? J.at[0] : J.at[0] + w.w);
      yield* to(edge() - d * off);
      if (body.state !== 'ground' || !(yield* take(w.id))) return false;
      const start = body.x;
      say(lines.pranks.carry?.before); face('smug', 5);
      J.brace = d; J.grip = { edge, height: 0.6, lean: 0.42 }; yield 900;
      yield* haul(d, start + d * far, PACE.carry);
      if (!J) return false;
      J.grip = null; G.upper.drop(); G.upper.lean({}); look('you', 3); face('teasing', 3); say(lines.pranks.carry?.during);
      yield clamp(LONGEST - (performance.now() - J.moved) - far / speed(PACE.carry) * 1000 - 900, 500, 1900);
      if (!J) return false;
      J.brace = -d; J.grip = { edge, height: 0.6, lean: 0.34, one: true }; yield 450;
      yield* haul(-d, start, PACE.carry);
      if (J) yield* home();
      return true;
    },
    // her shoulder against it: 80 px, a step back to look at it, and back again. keep: you asked for it, it stays
    *push(w, { d }, keep = false) {
      const off = G.H * 0.17, edge = () => (d > 0 ? J.at[0] : J.at[0] + w.w);
      J.at = [w.x, w.y];
      yield* to(edge() - d * off);
      if (body.state !== 'ground' || !(yield* take(w.id))) return false;
      const start = body.x;
      say(keep ? null : lines.pranks.push?.before); face('angry', 2.5, 0.5);
      J.brace = d; J.grip = { edge, height: 0.68, lean: 0.62 }; yield 1000;
      yield* haul(d, start + d * PUSH, PACE.heavy);
      if (!J) return false;
      J.grip = null; G.upper.drop(); G.upper.lean({});
      if (keep) { J.keep = true; face('smug', 4); say(lines.do.shove); yield 1200; return true; }
      face('smug', 3); look('you', 1.6); yield 1700;
      if (!J) return false;
      say(lines.pranks.push?.after);
      J.brace = -d; J.grip = { edge, height: 0.6, lean: 0.3, one: true }; yield 450;
      yield* haul(-d, start, PACE.heavy * 1.3);
      if (J) yield* home();
      return true;
    },
    // she pulls it down like a blind, stands there and knows of nothing; it comes up again behind her
    *hide(w) {
      yield* to(clamp(body.x, w.x + G.H * 0.4, w.x + w.w - G.H * 0.4));
      if (body.state !== 'ground' || !(yield* take(w.id))) return false;
      yield { until: () => Math.abs(G.anim.yaw) < 0.25, timeout: 900 };
      const H = G.H, y = (h) => body.y - H * h, hi = 1.06, lo = 0.52; let h = hi, t0 = 0;
      say(lines.pranks.hide?.before); face('smug', 4); look('up', 1.2);
      J.each = (now) => {
        if (t0) { const t = ease(clamp((now - t0) / 750, 0, 1)); h = hi + (lo - hi) * t; put(w.x, w.y + (hi - h) * H); }
        hand('left', body.x + H * 0.17, y(h), 0.16, { curl: 0.55, follow: 24 }); hand('right', body.x - H * 0.17, y(h), 0.16, { curl: 0.55, follow: 24 });
        G.upper.lean({ x: t0 ? 0.22 * (hi - h) / (hi - lo) : -0.06 });
      };
      yield 950; t0 = performance.now(); yield 780;
      if (!J) return false;
      J.each = null; J.glide = { from: [...J.at], to: [w.x, G.world.h + 8], t0: performance.now(), ms: 520, how: (t) => t * t };
      yield 260; G.upper.drop(); G.upper.lean({}); yield 500;
      look('up', 2.2); face('neutral', 1); yield 700;
      say(lines.pranks.hide?.during); look('left', 1.4); yield 1500; look('you', 1.6); face('shy', 2.5); yield 1500;
      if (!J) return false;
      face('surprised', 1.4); G.act.do('look', { at: 'up', seconds: 1.2 }, 'her');
      yield* glide(w.x, w.y, 620, (t) => 1 + 2.2 * (t - 1) ** 3 + 1.2 * (t - 1) ** 2);
      return true;
    },
    // she sits on its corner (or floats beside it, when there is no room above), her finger on the close button, and counts
    *close(w, { p }) {
      const at = () => { const n = win(w.id) || w; return p ? [n.x + n.w - 13, n.y + 5] : [n.x + n.w - 18, n.y + 18]; };
      if (p) {
        yield* br.travel(p, true);
        const q = body.plat(p.id); if (body.state !== 'ground' || body.platform !== p.id || !q) return false;
        yield* br.walkTo(q.x2 - G.H * 0.29); yield* br.sitDown();
      } else {
        if (br.pose !== 'stand') yield* br.getUp();
        yield* to(clamp(at()[0] - G.H * 0.3, body.halfWidth, W() - body.halfWidth));
        if (body.state !== 'ground') return false;
        look('up', 1.4); yield { until: () => Math.abs(G.anim.yaw) < 0.25, timeout: 1200 }; yield 350;
        G.anim.setCalm?.(true);
        const y = at()[1] + G.H * 0.86;
        if (y < body.y - 12) {                          // too high for her arm
          br.expectFall = true; rise(body.x, y);
          yield { until: () => body.state !== 'fly' || !body.fly?.moving, timeout: 6000 }; br.expectFall = false;
          if (body.state !== 'fly') return false;
        }
      }
      const e = prop('x', [el('b', '×')]);
      let down = 0;
      J.each = () => {
        const [x, y] = at(), k = down ? 0 : 0.05 * G.H;
        e.style.transform = `translate(${Math.round(x - 12)}px, ${Math.round(y - 12)}px)`;
        if (p) { hand('left', x - 2, y - 7 - k, 0.12, { curl: 0.45, follow: 14 }); G.upper.lean({ z: -0.24, x: 0.1 }); } else if (body.state === 'ground') hand('left', x - 2, y - k, 0.12, { curl: 0.45, follow: 14 }); else J.free = { side: 'left', x: x - 2, y: y - k, curl: 0.5 };
      };
      say(lines.pranks.close?.before); face('smug', 4); look('you', 2.5); yield 2700;
      if (!J) return false;
      down = 1; e.classList.add('down'); face('teasing', 4, 0.6); say(lines.pranks.close?.during); yield 2900;
      if (!J) return false;
      e.classList.remove('down'); down = 0; face('happy', 4); say(lines.pranks.close?.after); yield 1500;
      if (!J) return false;
      J.each = null; J.free = null; G.upper.drop(); G.upper.lean({}); e.classList.remove('on'); yield 700;
      if (!p && body.state === 'fly') { rise(body.x, body.world.h, 'floor'); yield* br.do_land(); yield 500; } else yield 1200;
      return true;
    },
    // after your cursor, one arm out
    *cursor() {
      if (body.platform !== 'floor') yield* br.do_go_to(true, { surface: 'floor' });
      if (body.state !== 'ground') return false;
      say(lines.pranks.cursor?.before); face('happy', 6); look('cursor', 9);
      let side = null, got = 0; const end = performance.now() + 7500;
      J.each = (now) => {
        const c = G.cursor; if (!c || !J) return;
        const dx = c.x - body.x, d = Math.sign(dx) || 1, near = Math.abs(dx) < G.H * 0.3;
        if (!near) J.walk = { dir: d, x: clamp(c.x - d * G.H * 0.22, body.halfWidth, W() - body.halfWidth), pace: PACE.chase }; else J.walk = null;
        const own = dx * Math.cos(G.anim.yaw) >= 0 ? 'left' : 'right'; if (side && side !== own) G.upper.drop(side); side = own;
        const [sx, sy, L] = shoulderPx(side), ex = c.x - sx, ey = c.y - sy, l = Math.hypot(ex, ey) || 1, k = Math.min(1, L * 0.96 / l);
        hand(side, sx + ex * k, sy + ey * k, 0.2, { curl: near && l < L * 1.15 ? 0.8 : 0.1, follow: 12 });
        got = l < L * 1.15 && Math.abs(dx) < G.H * 0.5 ? got || now : 0;
      };
      yield { until: () => !J || (got && performance.now() - got > 900) || performance.now() > end, timeout: 9000 };
      if (!J) return false;
      J.each = null; J.walk = null; body.ledSpeed = 0; body.stopWalking();
      face(got ? 'smug' : 'pout', 4); say([lines.pranks.cursor?.after?.[got ? 0 : 1]].filter(Boolean)); yield 1600;
      return true;
    },
    // a toy switch in her hand. Nothing real
    *wifi() {
      if (br.pose !== 'stand') yield* br.getUp();
      yield { until: () => Math.abs(G.anim.yaw) < 0.3, timeout: 1200 };
      const e = prop('wifi', [el('span', 'Wi-Fi'), el('i')]); let press = 0;
      J.each = () => {
        const H = G.H, x = body.x + H * 0.2, y = body.y - H * 0.64, h = handPx('left');
        hand('left', x, y, 0.3, { curl: 0.7, follow: 10 });
        const tx = h ? h[0] : x, ty = (h ? h[1] : y) - e.offsetHeight * 0.55;
        e.style.transform = `translate(${Math.round(tx - e.offsetWidth / 2)}px, ${Math.round(ty - e.offsetHeight / 2)}px) rotate(-4deg)`;
        if (press) hand('right', tx - H * (press === 1 ? 0.02 : 0.08), ty + H * 0.03, 0.36, { curl: 0.45, follow: 16 }); else G.upper.drop('right');
      };
      face('smug', 4); say(lines.pranks.wifi?.before); look('you', 2); yield 2300;
      press = 2; yield 600; press = 1; yield 280; e.classList.add('down'); if (!J) return false;
      face('teasing', 4); say(lines.pranks.wifi?.during); yield 400; press = 0; yield 3600;
      press = 2; yield 500; press = 1; yield 280; e.classList.remove('down'); if (!J) return false;
      face('happy', 4); say(lines.pranks.wifi?.after); yield 400; press = 0; yield 2000;
      J.each = null; G.upper.drop(); e.classList.remove('on'); yield 500;
      return true;
    },
  };

  br.do_prank = function* (_f, o = {}) {
    const by = this.taskBy;
    begin();
    try {
      const may = yield* told(ask('prank', { which: o.which || '', by }));
      if (!may.ok) { if (by === 'you' || by === 'mind') yield* refuse(may.no); return; }
      const all = [];
      for (const which of o.which ? [o.which] : Object.keys(PLANS)) {
        for (const w of pool(which, may)) { const plan = PLANS[which](w); if (plan) all.push({ which, w, plan }); }
      }
      const fresh = all.filter((x) => !may.lately.includes(x.which)), can = fresh.length ? fresh : all;
      if (!can.length) { if (by !== 'idea') yield* refuse('window'); return; }
      const kinds = [...new Set(can.map((x) => x.which))], kind = kinds[Math.floor(Math.random() * kinds.length)], these = can.filter((x) => x.which === kind), one = these.find((x) => x.w?.active) || these[Math.floor(Math.random() * these.length)];
      send('evt', { kind: 'prank', which: kind, by });
      if (one.w) J.at = [one.w.x, one.w.y];
      const ok = yield* told(ask('begins', { which: kind, by }));
      if (!ok.ok) return;
      const done = yield* DO[kind](one.w, one.plan);
      if (!J) return;
      letGo();                                        // (home, exactly; then what she has to say about it)
      send('evt', { kind: 'prank', which: kind, done: !!done });
      if (done && ['carry', 'hide'].includes(kind)) { face('happy', 4); look('you', 3); say(lines.pranks[kind]?.after); }
      this.boredom = Math.max(0, this.boredom - 0.6);
      yield 1800;
    } finally { letGo(); }
  };

  // --- what you ask for: a flick of her hand, and it is done (or she says why not) ---
  function* refuse(why) { face(why === 'private' ? 'neutral' : 'pout', 3, 0.6); look('you', 3); say(lines.no[why] || lines.no.what); yield 1500; }
  function* flick(both = false) {
    const t0 = performance.now(), seated = br.pose !== 'stand';
    J.each = (now) => {
      const t = (now - t0) / 1000, up = t < 0.5;
      for (const s of both ? ['left', 'right'] : ['right']) {
        const own = s === 'left' ? 1 : -1, [x, y, L] = shoulderPx(s);
        if (both) hand(s, x + own * L * (up ? 0.7 : 0.02), y + L * (up ? -0.1 : 0.28), 0.32, { curl: 0.1, follow: 15 });
        else hand(s, x + own * L * (up ? 0.42 : 0.72), y - L * (up ? 0.62 : 0.02), up ? 0.22 : 0.3, { curl: up ? 0.5 : 0.05, follow: 17 });
      }
      if (!seated) G.upper.lean({ x: up ? -0.04 : 0.08 });
    };
    yield both ? 760 : 640;
  }
  const order = (what, data, line, both) => Object.assign(function* (_f, o = {}) {
    const by = this.taskBy;
    begin();
    try {
      const d = data(o);
      if (d === null) { yield* refuse('window'); return; }
      look(d.at || 'you', 1.2); yield* flick(both);
      const r = yield* told(ask(what, { ...d, by }), 5000);
      if (!J) return;
      if (!r.ok) { if (by !== 'idea') { yield 200; J.each = null; G.upper.drop(); yield* refuse(r.no); } return; }
      face('smug', 4); say(lines.do[line(o, by)]);
      yield 350; J.each = null; G.upper.drop(); G.upper.lean({});
      if (what === 'open_app') { yield 500; look('active', 1.8); yield 1300; }
      look('you', 2); yield 900;
    } finally { letGo(); }
  }, { seated: true });                                   // (also where she sits: no standing up first)
  // the window you mean: the one you use (also a tiled one under the bar, where she cannot sit), the only one, or by its class
  const target = (o) => {
    const ws = G.world.windows || [], n = String(o.to || 'active').toLowerCase(), last = (l) => l.find((w) => w.active) || l[l.length - 1];
    const w = n === 'active' || n === 'window' ? ws.find((x) => x.active) || (ws.length === 1 ? ws[0] : null) : last(ws.filter((x) => x.id === n || x.id === br.surface(o.to)?.win || (x.cls || '').toLowerCase().includes(n)));
    return w ? { at: w.id } : null;
  };
  br.do_open_app = order('open_app', (o) => ({ app: o.app || '' }), (_o, by) => (by === 'idea' ? 'habit' : 'open'));
  br.do_media = order('media', (o) => ({ press: o.press || 'play' }), (o) => o.press || 'play');
  br.do_tidy = order('tidy', () => ({}), () => 'tidy', true);
  br.do_minimize = order('minimize', target, () => 'minimize');
  br.do_restore = order('restore', () => ({}), () => 'restore', true);
  br.do_bring = order('bring', target, () => 'bring');
  br.do_workspace = order('workspace', (o) => ({ number: o.number }), () => 'workspace');
  br.do_shove = function* (_f, o = {}) {
    begin();
    try {
      const t = target(o), w = t && win(t.at), plan = w && w.floating && !w.fullscreen && PLANS.push(w);
      if (!plan) { yield* refuse('window'); return; }
      if (!(yield* DO.push(w, plan, true)) && J) yield* refuse('window');
    } finally { letGo(); }
  };

  // --- from the host ---
  on('control', (m) => {
    G.sched.wake();
    if (m.what === 'answer') { const q = asked.get(m.id); if (q) q.a = m; }
    else if (m.what === 'back') { if (J?.win && m.at === J.win.a) { J.win = null; br.abort('home'); } }       // (its time was up: the host has brought it back)
    else if (m.what === 'idea') {
      const R = G.react;
      if (br.task && !['rest', 'stand', 'stroll', 'gesture', 'emote', 'sit', 'dangle', 'sitfloor', 'lean'].includes(br.taskName)) return;
      if (R?.c.busy(false) || !(R?.c.free?.() ?? true)) return;
      G.act.do(m.do, m.do === 'open_app' ? { app: m.app } : {}, 'idea');
    } else if (m.what === 'stop') {
      const now = performance.now(); quietUntil = now + m.seconds * 1000;
      if (J) J.win = null;                            // (it is home already)
      br.requested = null; if (br.task && !br.asleep) br.abort('stop');
      letGo(); body.stopWalking(); G.hands.active && G.hands.letGo(null, now); G.talk.clear();
      G.react.steps = []; G.react.scr = G.react.waiting = G.react.then = null;
      const air = body.state === 'fly' && body.fly?.upright;           // (hands up as soon as she is down)
      if (!br.asleep && (body.state === 'ground' || air)) { handsUp = now + (air ? 4400 : 2600); face('surprised', 1.2); setTimeout(() => face('shy', 2.5), 1250); }
    }
  });
  const busyWas = G.react.c.busy; G.react.c.busy = (urgent) => busyWas(urgent) || (performance.now() < quietUntil ? 'stopped' : null);

  // --- each frame ---
  function walkStep(dt) {
    const w = J.walk, n = body.walkNatural || body.walkSpeed, dir = w ? w.dir : J.brace;
    if (!dir || body.state !== 'ground') { J.walk = null; return; }
    const turned = clamp(Math.sin(G.anim.yaw * dir) / 0.85, 0, 1), left = w ? (w.x - body.x) * dir : 0;
    if (w && left <= 1.5) { body.x = Math.abs(left) < 12 ? w.x : body.x; J.walk = null; body.ledSpeed = 0; body.walkDir = 0; body.vx = 0; return; }
    const want = w ? n * w.pace * clamp(left / (G.H * 0.12), 0.25, 1) * (0.05 + 0.95 * turned) : 0.01;
    body.ledSpeed = w ? Math.max(1, (body.ledSpeed || 0) + (want - (body.ledSpeed || 0)) * Math.min(1, dt * 6)) : 0.01;
    body.walkTarget = null; body.walkDir = body.facing = dir;
    if (G.anim.loopName !== 'walk') G.anim.play('walk', 0.25, { v: G.anim.list('walk')?.[0] });       // (her calm walk: never the jog)
    if (w || J.win) body.peek ||= { edge: dir < 0 ? 0 : G.world.w };
  }
  return {
    before(dt, now) {
      if (now < quietUntil) { br.next = Math.max(br.next, quietUntil); br.musicAt = quietUntil; G.talk.nextAt = Math.max(G.talk.nextAt, quietUntil); }
      if (handsUp && !(body.state === 'fly' && body.fly?.upright && now < handsUp)) {
        if (now > handsUp || body.state !== 'ground' || J) { handsUp = 0; if (!J) G.upper.drop(); } else for (const s of ['left', 'right']) {
          const own = s === 'left' ? 1 : -1, [x, y, L] = shoulderPx(s);
          G.upper.reach(s, world(x + own * L * 0.42, y - L * 0.72, 0.14, _g), { curl: 0, follow: 18 });
        }
      }
      if (!J) return;
      if (J.walk || J.brace) walkStep(dt); else if (body.ledSpeed) { body.ledSpeed = 0; body.stopWalking(); }
      J.each?.(now);
      if (J?.grip) gripSide(now);
    },
    after(dt, now) {
      // in the air her toes point down and one knee is a little bent: she hangs in the air, she does not stand on it
      up = clamp(up + (body.state === 'fly' && body.fly?.upright && (!body.fly.platform || body.world.h - body.y > G.H * 0.1) ? dt : -dt) / 0.5, 0, 1);
      if (up > 0) {
        const h = G.av.vrm.humanoid, k = ease(up) * (G.av.vrm.meta?.metaVersion === '0' ? -1 : 1), slow = Math.sin(now / 900) * 0.05;
        for (const [name, x] of [['leftFoot', 0.6 + slow], ['rightFoot', 0.75 - slow], ['rightUpperLeg', -0.2], ['rightLowerLeg', 0.5 + slow]]) h.getNormalizedBoneNode(name)?.rotateX(k * x);
      }
      if (!J) return;
      if (J.follow !== null && J.win) put(body.x + body.lag[0] + J.follow, J.win.y);
      if (J.glide) {
        const g = J.glide, t = clamp((now - g.t0) / g.ms, 0, 1), k = g.how(t);
        put(g.from[0] + (g.to[0] - g.from[0]) * k, g.from[1] + (g.to[1] - g.from[1]) * k); if (t >= 1) J.glide = null;
      }
      // floating beside a corner upper.js leaves her arms alone: here one of them
      J.w = clamp((J.w || 0) + (J.free && body.state === 'fly' ? dt : -dt) / 0.35, 0, 1);
      if (J.w > 0 && (J.free || J.was)) {
        const f = J.was = J.free || J.was, h = G.av.vrm.humanoid, names = ARM[f.side], e = h.getNormalizedBoneNode(names[2]), k = G.upper.knuckle(G.av, f.side); if (!e || !k) return;
        G.av.root.updateMatrixWorld(true);
        G.upper.shoulder(G.av, f.side, _s); world(f.x, f.y, _s.z + 0.1, _g); _hint.set(f.side === 'left' ? 0.5 : -0.5, -1, -0.35).applyQuaternion(G.av.root.quaternion);
        for (let i = 0; i < 2; i++) { e.getWorldPosition(_w); k.getWorldPosition(_k); twoBone(h, names, _t.copy(_g).sub(_k).add(_w), _hint, ease(J.w)); }
        poseFingers(h, f.side, f.curl, ease(J.w), G.av.vrm.meta?.metaVersion === '0');
      }
    },
    busy: () => !!J || !!handsUp,
  };
}
const sheet = new CSSStyleSheet(); sheet.replaceSync(CSS); document.adoptedStyleSheets = [...document.adoptedStyleSheets, sheet];
