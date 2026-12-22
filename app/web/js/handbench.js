// How she takes a cursor that moves like a real hand (test:hands; tools/cursortest.py). No mouse: strokes that speed up and slow down, bend a
// little, miss by a little and correct, rest with a small tremor. Nothing of her is held still but her place and her brain: your settings, your size.
// Scenes: 'pass' (over her body, quick, slow, and slowly through her hand: she must not reach), 'left' / 'right' (it comes to that hand and
// stays), 'cross' (she has it; up over her head, then across to her other side, and it stays there), 'edge' (wavers where a reach begins),
// 'side' (it stays beside her: eyes, head, then her body), 'fast' (rushes about). plain: no measuring (for the CPU cost); film: pictures.
import * as THREE from 'three';
import { limbs } from './armbench.js';
import { clothOf, cloth, lifted } from './whipbench.js';

const S = (name, secs, strokes, start) => ({ name, secs, strokes, start });
// a stroke: [to(p) -> px, seconds, seconds it rests there]; p: { x, y (her chest, as the scene began), H, l(), r() (her hands now) }
const SCENES = [
  S('pass', 12.5, [[(p) => [p.x - p.H * 0.8, p.y], 0.7, 1.2], [(p) => [p.x + p.H * 0.8, p.y + p.H * 0.12], 2.4, 1.2], [(p) => [p.x - p.H * 0.7, p.y + p.H * 0.27], 2.8, 1], [(p) => [p.x + p.H * 0.6, p.y - p.H * 0.1], 1.6, 1]], (p) => [p.x + p.H * 0.8, p.y - p.H * 0.05]),
  S('left', 7, [[(p) => add(p.l(), 26, -14), 1.1, 0.12], [(p) => p.l(), 0.4, 4], [(p) => [p.x + p.H * 0.75, p.y], 0.35, 1]], (p) => [p.x + p.H * 0.85, p.y - p.H * 0.1]),
  S('right', 7, [[(p) => add(p.r(), -24, 18), 1.1, 0.12], [(p) => p.r(), 0.4, 4], [(p) => [p.x - p.H * 0.75, p.y], 0.35, 1]], (p) => [p.x - p.H * 0.85, p.y + p.H * 0.1]),
  S('cross', 14, [[(p) => add(p.r(), -20, 10), 1, 0.1], [(p) => p.r(), 0.4, 1.6], [(p) => [p.x - p.H * 0.09, p.y - p.H * 0.3], 1.4, 1.6], [(p) => [p.x + p.H * 0.34, p.y - p.H * 0.02], 1.5, 3.6], [(p) => [p.x + p.H * 0.1, p.y + p.H * 0.06], 0.9, 1.4]], (p) => [p.x - p.H * 0.8, p.y]),
  S('edge', 9, [[(p) => add(p.l(), 62, 0), 1.2, 0.8], [(p) => add(p.l(), 50, 6), 0.4, 0.5], [(p) => add(p.l(), 74, -4), 0.5, 0.6], [(p) => add(p.l(), 48, 4), 0.5, 0.4], [(p) => add(p.l(), 82, 8), 0.5, 0.5], [(p) => add(p.l(), 55, 0), 0.5, 2]], (p) => [p.x + p.H * 0.9, p.y]),
  S('side', 11, [[(p) => [p.x + p.H * 0.95, p.y - p.H * 0.1], 0.5, 3.4], [(p) => [p.x - p.H * 0.95, p.y - p.H * 0.1], 0.6, 3.4], [(p) => [p.x - p.H * 0.5, p.y - p.H * 0.35], 0.5, 0.2], [(p) => [p.x + p.H * 0.3, p.y - p.H * 0.4], 0.35, 1.5]], (p) => [p.x + p.H * 0.1, p.y - p.H * 0.5]),
  S('fast', 4, Array.from({ length: 9 }, (_, i) => [(p) => [p.x + p.H * [0.7, -0.6, 0.2, -0.75, 0.6, -0.1, 0.8, -0.7, 0.5][i], p.y + p.H * [0.2, -0.3, 0.4, 0.1, -0.35, 0.3, -0.1, 0.25, 0][i]], 0.26, 0.09]), (p) => [p.x - p.H * 0.7, p.y]),
];
const add = (a, x, y) => [a[0] + x, a[1] + y];
const ease = (u) => u * u * u * (10 - 15 * u + 6 * u * u);                      // (the least jerk: how a hand goes from one place to another)
const TORN = 3.2;                                 // one seam in a hundred of a garment pulled to this many times its length: it looks torn
const COLS = 12, FW = 300, FH = 340, FPS = 15, SHEET = COLS * 10;

// her clothes' edges, as she was made: [mesh, a, b, length]: how far they are pulled apart now says whether something is torn
export function seams(av, kinds = ['skirt', 'sleeve']) {
  const on = new Set(av.springs.list.filter((o) => kinds.includes(o.kind)).map((o) => o.j.bone)), all = [], v = new THREE.Vector3(), w = new THREE.Vector3();
  av.vrm.scene.traverse((m) => {
    if (!m.isSkinnedMesh) return; const g = m.geometry, si = g.attributes.skinIndex, sw = g.attributes.skinWeight, ix = g.index; if (!ix) return;
    const soft = m.skeleton.bones.map((b) => on.has(b)), is = (i) => { let s = 0; for (let k = 0; k < 4; k++) if (soft[si.getComponent(i, k)]) s += sw.getComponent(i, k); return s > 0.3; }, seen = new Set();
    for (let t = 0; t < ix.count; t += 3) for (const [p, q] of [[0, 1], [1, 2], [2, 0]]) {
      const a = ix.getX(t + p), b = ix.getX(t + q), key = Math.min(a, b) * 1e6 + Math.max(a, b); if (a === b || seen.has(key)) continue; seen.add(key); if (!is(a) && !is(b)) continue;
      const l = v.fromBufferAttribute(g.attributes.position, a).distanceTo(w.fromBufferAttribute(g.attributes.position, b)) * m.getWorldScale(new THREE.Vector3()).x;
      if (l > 0.004 * av.height) { let n = null, top = 0; for (const i of [a, b]) for (let k = 0; k < 4; k++) if (soft[si.getComponent(i, k)] && sw.getComponent(i, k) > top) { top = sw.getComponent(i, k); n = m.skeleton.bones[si.getComponent(i, k)].name; } all.push([m, a, b, l, n]); }
    }
  });
  return all;
}
// garment by garment (what hangs on the same bone: a small cape would be lost among the seams of a skirt), at most 400 seams of each; loose
// ribbons are none: they stretch as they swing. [[name, seams]]
export function garments(av) {
  const by = new Map(), top = new Map(); for (const o of av.springs.list) { let t = o; while (t.up) t = t.up; top.set(o.j.bone.name, t.j.bone.parent.name); }
  for (const s of seams(av)) { const k = top.get(s[4]); if (!k) continue; if (!by.has(k)) by.set(k, []); by.get(k).push(s); }
  return [...by].filter(([, l]) => l.length > 30).map(([k, l]) => { const every = Math.max(1, l.length / 400), out = []; for (let i = 0; i < l.length; i += every) out.push(l[Math.floor(i)]); return [k, out]; });
}
// one of the longest edges (`of` of them are shorter), and the worst: how many times its own length; and the bone it hangs on
export function torn(list, of = 0.99) {
  const v = new THREE.Vector3(), w = new THREE.Vector3(), r = list.map(([m, a, b, l, n]) => { m.getVertexPosition(a, v); m.localToWorld(v); m.getVertexPosition(b, w); m.localToWorld(w); return [v.distanceTo(w) / l, n]; }).sort((p, q) => p[0] - q[0]);
  return r.length ? { p99: r[Math.floor(r.length * of)][0], worst: r.at(-1)[0], at: r.at(-1)[1] } : { p99: 1, worst: 1, at: null };
}

// how her meshes name their bones: [bits, highest index used, bones] per mesh, each once (more than 255 in 8 bits would tear her)
function skins(av) {
  const all = new Map(); av.vrm.scene.traverse((m) => { if (!m.isSkinnedMesh) return; const a = m.geometry.attributes.skinIndex.array; all.set(a, [a.BYTES_PER_ELEMENT * 8, a.reduce((x, y) => Math.max(x, y), 0), m.skeleton.bones.length]); }); return [...new Set([...all.values()].map(String))];
}

export class HandBench {
  // c: as armbench.js, and canvas() -> [canvas, left, top, css px per canvas px], state() -> what she does with her hands, look() -> [eyes, head, body] yaw
  constructor(c, how, names) {
    this.c = c; this.how = how; this.list = names?.length ? SCENES.filter((s) => names.includes(s.name)) : SCENES; this.i = -1; this.out = {}; this.gone = false; this.sheets = 0;
    this.seed = 7; if (how !== 'plain') { this.seams = garments(c.av); this.long = clothOf(c.av); }
    this.next();
  }
  rnd() { this.seed = (this.seed * 16807) % 2147483647; return this.seed / 2147483647; }

  next() {
    this.send(); this.i++; if (this.i >= this.list.length) { this.gone = true; this.c.done(this.out, null, { skins: skins(this.c.av) }); return; }
    const s = this.s = this.list[this.i], c = this.c; c.settle(s.name); this.p = null;
    this.t = -2.5; this.k = -1; this.end = 0; this.rest = 0; this.n = 0; this.was = null;
    this.o = this.out[s.name] = { frames: 0, events: [], own: 1, crossed: 0, deep: 0, much: 0, p99: 1, worst: 1, torn: 0, wornAt: null, hem: 0, hair: 0, speed: 0, turn: 0, rows: [] }; this.hangs = null; this.last = null;
  }

  // the cursor now: whole pixels, as Hyprland tells them
  cursor(dt) {
    const s = this.s, c = this.c; this.t += dt; if (this.t < -0.5) return;
    if (!this.p) { const [x, y] = c.chest(); this.p = { x, y, H: c.H, l: () => c.hand('left') || [x, y], r: () => c.hand('right') || [x, y] }; this.at = this.from = s.start(this.p); }
    if (this.t < 0) return;
    if (this.t >= this.end + this.rest && this.k < s.strokes.length - 1) {
      const [to, secs, rest] = s.strokes[++this.k]; this.from = this.at; this.to = to(this.p); this.begin = this.t; this.end = this.t + secs; this.rest = rest;
      this.bow = (this.rnd() - 0.5) * 0.16; this.over = secs < 0.8 ? 0.035 : 0.012;
    }
    const secs = this.end - this.begin, u = Math.max(0, Math.min(1, (this.t - this.begin) / secs)), after = Math.max(0, this.t - this.end), e = ease(u), [ax, ay] = this.from, [bx, by] = this.to, dx = bx - ax, dy = by - ay;
    const miss = this.over * ease(Math.min(1, u * 1.02)) * (1 - ease(Math.min(1, after / 0.22))), side = Math.sin(Math.PI * u) * this.bow, T = this.t;
    this.at = [ax + dx * (e + miss) - dy * side, ay + dy * (e + miss) + dx * side];
    const shake = [1.4 * Math.sin(T * 5.1) + 0.8 * Math.sin(T * 11.7 + 1) + 0.6 * Math.sin(T * 55), 1.1 * Math.sin(T * 4.3 + 2) + 0.8 * Math.sin(T * 13.1) + 0.6 * Math.sin(T * 59 + 1)];
    this.c.cursor(Math.round(this.at[0] + shake[0]), Math.round(this.at[1] + shake[1]));
  }

  step(dt) {
    if (this.gone) return;
    const o = this.o, { av } = this.c; this.cursor(dt); o.frames++;
    const st = this.c.state(); if (st !== this.last && this.t >= 0) { o.events.push([+this.t.toFixed(2), st]); this.last = st; }
    if (this.how !== 'plain' && this.t > -0.4) this.measure(dt, st);
    if (this.how === 'film' && this.t > -0.4 && (this.t + 0.4) * FPS >= this.n) this.picture(st);
    if (this.t >= this.s.secs) this.next();
  }

  measure(dt, st) {
    const o = this.o, { av } = this.c, H = av.height, sh = av.shell, L = limbs(av), up = sh.upper, v = new THREE.Vector3(); sh.update();
    const r = cloth(av, this.long); this.hangs ??= r; const c = lifted(r, this.hangs); o.hem = Math.max(o.hem, c.hem); o.hair = Math.max(o.hair, c.tip);
    // her hand over on her other side: how far to its own side of her middle it is (share of her height), only where it reaches
    const [side, state] = st.split(' '); let own = null;
    if (state === 'reach' || state === 'hold') { v.copy(L.filter((l) => l[0] === side && l[1] === 'hand').at(-1)[2]).applyMatrix4(up.to); own = (v.x - up.x) * (side === 'left' ? 1 : -1) / H; o.own = Math.min(o.own, own); if (own < -0.07) o.crossed += dt; }
    let deep = 0; for (const [, , p, rad] of L) deep = Math.max(deep, sh.depth(p, rad, 0.014 * H)); o.deep = Math.max(o.deep, deep / H * 150); if (deep > 0.033 * H) o.much += dt;
    let t = { p99: 1, worst: 1, at: null }; for (const [, l] of this.seams) { const x = torn(l); if (x.p99 > t.p99) t = x; } o.p99 = Math.max(o.p99, t.p99); if (t.worst > o.worst) { o.worst = t.worst; o.wornAt = `${this.t.toFixed(1)} ${t.at}`; } if (t.p99 > TORN) o.torn += dt;
    const hands = L.filter((l) => l[1] === 'hand').map((l) => l[2].clone().sub(av.vrm.humanoid.getRawBoneNode('hips').getWorldPosition(v))), look = this.c.look();
    if (this.was && dt > 0.004 && dt < 0.05) { o.speed = Math.max(o.speed, ...hands.map((h, i) => h.distanceTo(this.was[0][i]) / dt)); o.turn = Math.max(o.turn, Math.abs(look[2] - this.was[1]) / dt); }
    this.was = [hands, look[2]];
    if (o.frames % 3 === 0) o.rows.push([+this.t.toFixed(2), st, ...this.at.map(Math.round), own === null ? null : +own.toFixed(3), ...look.map((x) => +x.toFixed(3)), +t.p99.toFixed(2), +(deep / H * 150).toFixed(1), +c.hem.toFixed(1), this.c.clip()]);
  }

  picture(st) {
    if (!this.g) { this.sheet = Object.assign(document.createElement('canvas'), { width: FW * COLS, height: FH * 10 }); this.g = this.sheet.getContext('2d'); this.g.fillStyle = '#e9c9c9'; this.g.fillRect(0, 0, this.sheet.width, this.sheet.height); this.cells = 0; this.g.font = '12px sans-serif'; }
    const g = this.g, H = this.c.H, X = (this.cells % COLS) * FW, Y = Math.floor(this.cells / COLS) * FH, k = FH / (H * 1.32), [cv, left, top, css] = this.c.canvas(), x0 = this.p.x - FW / k / 2, y0 = this.p.y - H * 0.58;
    g.save(); g.beginPath(); g.rect(X, Y, FW, FH); g.clip(); g.drawImage(cv, X + (left - x0) * k, Y + (top - y0) * k, cv.width * css * k, cv.height * css * k);
    const [cx, cy] = [X + (this.at[0] - x0) * k, Y + (this.at[1] - y0) * k]; g.fillStyle = '#fff'; g.strokeStyle = '#000'; g.lineWidth = 1.5; g.beginPath(); for (const [a, b] of [[0, 0], [0, 15], [4, 11.5], [7, 17], [9.5, 16], [7, 10.5], [11.5, 10.5]]) g.lineTo(cx + a, cy + b); g.closePath(); g.fill(); g.stroke();
    g.fillStyle = '#222'; g.fillText(`${this.s.name}  ${Math.max(0, this.t).toFixed(1)} s   ${st}`, X + 6, Y + 14); g.restore();
    this.n = Math.floor((this.t + 0.4) * FPS) + 1; if (++this.cells >= SHEET) this.send();
  }
  send() { if (!this.g || !this.cells) return; this.c.picture(this.sheet.toDataURL('image/png'), this.cells); this.g = null; this.cells = 0; }
}
