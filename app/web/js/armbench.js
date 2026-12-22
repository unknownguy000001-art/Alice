// Do her hands and forearms go into her body and clothes when the cursor is about? (test:arms; tools/armtest.py) A made-up cursor, no
// mouse: it circles her at several distances, comes to her hand and leads it across her, races about, rubs her head, picks her up. In
// every drawn frame her forearms, hands and fingers are measured against her mesh as it is drawn (shell.js, live).
// Phases: 'idle' (no cursor), 'look' (she only looks at it), 'hands' (she only takes hands), 'all' (her normal settings), 'lead', 'fast',
// 'pat', 'drag'. The worst moment of each: a picture.
import * as THREE from 'three';
import { cloth, clothOf, lifted } from './whipbench.js';

const RINGS = [0.16, 0.32, 0.55];                            // the circles: this share of her height from the middle of her chest
const LAP = 1.8;                                              // seconds for one
const PHASES = [['idle', 2], ['look', LAP * 3], ['hands', LAP * 3], ['all', LAP * 3], ['lead', 8.2], ['fast', 2.5], ['pat', 3], ['drag', 6.6], ['stay', 6]];
const SKIN = { arm: 0.012, hand: 0.008 };                     // how thick a forearm and a hand are (radius, share of her height)
const W = 240, HH = 340;
const _p = new THREE.Vector3(), _q = new THREE.Vector3(), _r = new THREE.Vector3();

// [[limb, point, radius]]: along her forearms, hands and fingers (drawn bones)
export function limbs(av) {
  const h = av.vrm.humanoid, out = [], at = (b) => h.getRawBoneNode(b)?.getWorldPosition(new THREE.Vector3()), k = av.height;
  for (const s of ['left', 'right']) {
    const e = at(s + 'LowerArm'), w = at(s + 'Hand'), m = at(s + 'MiddleProximal'), d = at(s + 'MiddleDistal') || at(s + 'MiddleIntermediate'); if (!e || !w) continue;
    for (const f of [0.25, 0.5, 0.75, 1]) out.push([s, 'arm', e.clone().lerp(w, f), SKIN.arm * k]);
    if (m) { out.push([s, 'hand', w.clone().lerp(m, 0.5), SKIN.hand * k], [s, 'hand', m, SKIN.hand * k]); if (d) out.push([s, 'fingers', d.clone().add(_r.subVectors(d, m).multiplyScalar(0.3)), SKIN.hand * 0.7 * k]); }
  }
  return out;
}

const deepOf = (cm, av) => cm * av.height / 150;

export class ArmBench {
  // c: { av, H, ppm, chest() -> px, head() -> px, hand(side) -> px, cursor(x, y), press(x, y), release(), only(look, hands), settle(), done(result) }
  constructor(c, label, phases) {
    this.c = c; this.label = label; this.i = -1; this.t = 0; this.out = {}; this.shots = {}; this.gone = false;
    this.phases = phases?.length ? PHASES.filter(([n]) => phases.includes(n)) : PHASES;
    this.shell = c.av.shell;
    this.show = label === 'show';                               // (to be watched: nothing measured, no pictures; the cursor is a dot)
    if (!this.show) { this.r = new THREE.WebGLRenderer({ alpha: true, antialias: true, preserveDrawingBuffer: true }); this.r.setSize(W * 2, HH * 2, false); this.r.outputColorSpace = THREE.SRGBColorSpace; }
    if (this.show) { this.dot = document.createElement('div'); Object.assign(this.dot.style, { position: 'fixed', width: '14px', height: '14px', margin: '-7px 0 0 -7px', borderRadius: '50%', background: '#fff', border: '2px solid #e0457b', boxSizing: 'border-box', pointerEvents: 'none', zIndex: 99, left: '-50px' }); document.body.append(this.dot); const to = c.cursor; c.cursor = (x, y) => { this.dot.style.left = x + 'px'; this.dot.style.top = y + 'px'; to(x, y); }; }
    this.scene = new THREE.Scene(); this.scene.add(new THREE.AmbientLight(0xffffff, 1.2)); const sun = new THREE.DirectionalLight(0xffffff, 2.2); sun.position.set(1, 2, 3); this.scene.add(sun);
    this.next();
  }
  next() {
    this.i++; this.t = 0; this.prev = null; this.was = null; this.skip = 2;
    if (this.i >= this.phases.length) { this.finish(); return; }
    const n = this.name = this.phases[this.i][0]; this.c.settle(n); this.hold = null; this.down = false;
    this.c.only(n !== 'hands' && n !== 'lead' && n !== 'idle', n !== 'look' && n !== 'idle', n === 'pat' || n === 'all');
    this.o = this.out[n] = { frames: 0, deep: 0, in: 0, much: 0, sum: 0, all: [], what: '', speed: 0, jerk: 0, spin: 0, hem: 0, hair: 0, front: -99 };
  }

  // where the cursor is, t seconds into the phase
  drive(t) {
    const c = this.c, H = c.H, [x, y] = c.chest(), n = this.name;
    if (n === 'idle') return;
    if (n === 'look' || n === 'hands' || n === 'all') { const k = Math.min(RINGS.length - 1, Math.floor(t / LAP)), a = (t / LAP) * Math.PI * 2; c.cursor(x + Math.sin(a) * RINGS[k] * H, y + H * 0.1 - Math.cos(a) * RINGS[k] * H * 1.15); return; }
    if (n === 'fast') { c.cursor(x + Math.sin(t * 9.1) * H * 0.75, y + Math.sin(t * 13.3 + 1) * H * 0.55); return; }
    if (n === 'pat') { const [hx, hy] = c.head(); if (t < 2) c.cursor(hx + Math.sin(t * 16) * H * 0.07, hy); return; }
    if (n === 'stay') {
      // she has it; then it goes far out to that side and stays there: her eyes go first, then her head, then her body turns and she comes
      if (t < 2.2) { const [hx, hy] = c.hand('left'), f = Math.min(1, t / 1.2); this.hold = [hx + (1 - f) * H * 0.3, hy]; this.off = Math.sign(hx - x) || 1; c.cursor(...this.hold); return; }
      const f = Math.min(1, (t - 2.2) / 0.25); c.cursor(this.hold[0] + this.off * f * H * 0.42, this.hold[1] - f * H * 0.12); return;
    }
    if (n === 'lead') {
      // to her hand, wait until she has it (or 2.2 s), then across her body to the other side, up to her face, down over her skirt
      if (t < 2.2) { const [hx, hy] = c.hand('left'), f = Math.min(1, t / 1.2); this.hold = [hx + (1 - f) * H * 0.35, hy]; c.cursor(...this.hold); return; }
      const P = [this.hold, [x - H * 0.18, y + H * 0.08], [x - H * 0.02, y - H * 0.16], [x + H * 0.02, y + H * 0.3], [x - H * 0.12, y + H * 0.22], [x + H * 0.3, y]], u = Math.min(P.length - 1.001, (t - 2.2) / 1.2), k = Math.floor(u), f = u - k, e = f * f * (3 - 2 * f);
      c.cursor(P[k][0] + (P[k + 1][0] - P[k][0]) * e, P[k][1] + (P[k + 1][1] - P[k][1]) * e); return;
    }
    // drag: picked up by the chest, the head, a hand, each for 1.4 s, then let down
    const k = Math.min(2, Math.floor(t / 2.2)), u = t - k * 2.2;
    if (u < 1.2) {
      if (!this.down) { this.from = k === 0 ? [x, y] : k === 1 ? c.head() : c.hand('left'); this.down = true; c.press(...this.from); }
      c.cursor(this.from[0] + Math.sin(u * 5) * H * 0.35, this.from[1] - Math.min(1, u * 2) * H * 0.25);
    } else if (this.down) { this.down = false; c.release(); }
  }

  // once a drawn frame, after everything is placed
  step(dt) {
    if (this.gone) return;
    const { av, ppm } = this.c, o = this.o; this.t += dt;
    if (this.show) { if (this.t >= this.phases[this.i][1]) this.next(); else this.drive(this.t); return; }
    const root = av.vrm.humanoid.getRawBoneNode('hips').getWorldPosition(_q).clone(), L = limbs(av);
    // how fast her hands go against her hips, and how much that changes from one frame to the next (m/s)
    const now = L.filter((l) => l[1] === 'hand').map((l) => l[2].clone().sub(root));
    if (this.prev && dt > 0.004 && dt < 0.05 && this.skip <= 0) {
      const v = now.map((p, k) => p.clone().sub(this.prev[k]).divideScalar(dt));
      for (const x of v) if (x.length() > o.speed) { o.speed = x.length(); o.fast = `${this.t.toFixed(2)} ${this.c.clip()} dt ${dt.toFixed(3)}`; } if (this.was) o.jerk = Math.max(o.jerk, ...v.map((x, k) => x.distanceTo(this.was[k]))); this.was = v;
    } else this.was = null;
    this.prev = now; this.skip--;
    // how fast her body turns by itself (rad/s), and how high her skirt and her long hair fly (cm; whipbench.js)
    const [yaw, own, eyes, head] = this.c.yaw(); if (this.name === 'stay' && this.t > 2.1) (o.turns ||= []).push([this.t - 2.2, eyes, head, yaw, this.c.clip()]); if (this.yaw0 !== undefined && own && dt > 0.004 && dt < 0.05) o.spin = Math.max(o.spin, Math.abs(yaw - this.yaw0) / dt); this.yaw0 = own ? yaw : undefined;
    this.long ??= clothOf(av); const r = cloth(av, this.long); this.hangs ??= r; const c = lifted(r, this.hangs);
    if (this.t > 0.3 || this.name !== 'idle') { o.hem = Math.max(o.hem, c.hem); o.hair = Math.max(o.hair, c.tip); if (c.front > o.front && !/^(held|fall)/.test(this.c.clip())) { o.front = c.front; o.frontAt = `${this.t.toFixed(2)} ${this.c.clip()}`; } }
    if (c.hem + c.tip > (this.shots[this.name + ' cloth']?.up ?? 6) + 4) { this.shoot(deepOf(c.hem + c.tip, av), `hem ${c.hem.toFixed(0)}, hair ${c.tip.toFixed(0)} cm up (${this.c.clip()})`, this.name + ' cloth'); this.shots[this.name + ' cloth'].up = c.hem + c.tip; this.skip = 2; }
    this.shell.update(); this.shell.live();
    let deep = 0, what = '';
    for (const [side, limb, p, r] of L) { const d = this.shell.deep(p, r); if (d > deep) { deep = d; what = `${side} ${limb} in her ${this.shell.part.name === 'hips' ? 'skirt/hips' : 'chest'} (${this.c.clip()})`; } }
    o.frames++; o.all.push(deep); if (deep > 0.01) o.in++; if (deep > 0.033 * av.height) o.much++;
    if (deep > o.deep) { const more = deep > (this.shots[this.name]?.d ?? 0) + 0.006; o.deep = deep; o.what = what; o.at = +this.t.toFixed(2); if (more) { this.shoot(deep, what); this.skip = 2; } }
    void ppm;
    if (this.t >= this.phases[this.i][1]) this.next(); else this.drive(this.t);
  }

  shoot(d, what, name = this.name) {
    const av = this.c.av, was = av.root.parent, h = av.height * 1.15, w = h * W / HH, cam = new THREE.OrthographicCamera(-w / 2, w / 2, h / 2, -h / 2, 0.1, 20); this.scene.add(av.root);
    av.vrm.humanoid.getRawBoneNode('hips').getWorldPosition(_p);
    const s = this.shots[name] ||= { c: Object.assign(document.createElement('canvas'), { width: W * 2, height: HH }) }; s.d = d; s.what = what;
    const g = s.c.getContext('2d'); g.fillStyle = '#30353c'; g.fillRect(0, 0, W * 2, HH);
    [0, what.startsWith('left') ? 1.2 : -1.2].forEach((yaw, i) => { cam.position.set(_p.x + 5 * Math.sin(yaw), _p.y, _p.z + 5 * Math.cos(yaw)); cam.rotation.set(0, yaw, 0); this.r.render(this.scene, cam); g.drawImage(this.r.domElement, i * W, 0, W, HH); });
    was?.add(av.root);
  }

  finish() {
    if (this.show) { this.gone = true; this.dot.remove(); this.c.done(null, null); return; }
    this.gone = true; const cm = (m) => +(m * 100 / this.c.av.height * 1.5).toFixed(1), res = {};              // (cm on a 1.5 m model)
    // the three that take hands, as one: the same behaviour, and long enough to say how often
    const T = ['hands', 'all', 'lead'].map((n) => this.out[n]).filter(Boolean);
    if (T.length > 1) { const top = T.reduce((p, q) => (q.deep > p.deep ? q : p)), quick = T.reduce((p, q) => (q.speed > p.speed ? q : p)), sum = (k) => T.reduce((s, o) => s + o[k], 0);
      this.out.taking = { ...top, speed: quick.speed, fast: quick.fast, ...Object.fromEntries(['spin', 'hem', 'hair', 'front'].map((k) => [k, Math.max(...T.map((o) => o[k]))])), jerk: Math.max(...T.map((o) => o.jerk)), all: T.flatMap((o) => o.all), frames: sum('frames'), in: sum('in'), much: sum('much') }; }
    if (this.out.stay?.turns) { const T = this.out.stay.turns, side = Math.sign(T.filter((r) => r[0] < 0.6).at(-1)[1] - T[0][1]) || 1, first = (i) => { const r = T.find((r) => (r[i] - T[0][i]) * side > 0.12); return r ? +r[0].toFixed(2) : null; }; res.order = { eyes: first(1), head: first(2), body: first(3), gap: +Math.max(...T.filter((r) => r[0] < 0.7).map((r, i, l) => (i ? r[0] - l[i - 1][0] : 0))).toFixed(2), then: [...new Set(T.map((r) => r[4]))].join(' > ') }; }
    for (const [n, o] of Object.entries(this.out)) { const a = o.all.sort((x, y) => x - y); res[n] = { spin: +o.spin.toFixed(2), hem: +o.hem.toFixed(1), hair: +o.hair.toFixed(1), front: +o.front.toFixed(1), frontAt: o.frontAt, deep: cm(o.deep), p95: cm(a[Math.floor(a.length * 0.95)] || 0), mean: cm(a.reduce((s, x) => s + x, 0) / (a.length || 1)), in: +(o.in / (o.frames || 1)).toFixed(2), much: +(o.much / (o.frames || 1)).toFixed(3), what: o.what, at: o.at, frames: o.frames, speed: +o.speed.toFixed(2), fast: o.fast, jerk: +o.jerk.toFixed(2) }; }
    const N = Object.keys(this.shots), c = document.createElement('canvas'); c.width = W * 8; c.height = (HH + 22) * Math.max(1, Math.ceil(N.length / 4)); const g = c.getContext('2d'); g.fillStyle = '#22262b'; g.fillRect(0, 0, c.width, c.height); g.font = '13px sans-serif';
    N.forEach((n, i) => { const x = (i % 4) * W * 2, y = Math.floor(i / 4) * (HH + 22); g.drawImage(this.shots[n].c, x, y + 22); g.fillStyle = '#fff'; g.fillText(`${this.label} ${n}: ${cm(this.shots[n].d)} cm, ${this.shots[n].what}`, x + 4, y + 15); });
    this.r.dispose(); this.r.forceContextLoss();
    this.c.done(res, c.toDataURL('image/png'));
  }
}
