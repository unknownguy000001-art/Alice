// What stands in her corner. Metres for a girl of 1.434 m (Lazuli; others: scaled), x from the right end of it leftward (negative), y up from the floor,
// z toward you. White wood, lavender cloth, dark plum, one red accent each. PLACES: where she sits, lies and writes, for corner.js.
import * as THREE from 'three';
import { RoundedBoxGeometry } from 'three/addons/geometries/RoundedBoxGeometry.js';
import { Thing, drawn, SLANT } from './draw.js';

export const C = {
  wood: { c: '#f3edf9', shade: '#b7a7d8' }, wood2: { c: '#dccff0', shade: '#a996cf' }, dark: { c: '#4a3f5e', shade: '#8f7fb0' }, black: { c: '#2f2839', shade: '#8d7fa8' },
  sheet: { c: '#fffafd', shade: '#c3b4e0' }, lav: { c: '#b49ee6', shade: '#a68fd0' }, lav2: { c: '#8d74c9', shade: '#9d8acb' }, red: { c: '#d8324f', shade: '#a5668c' }, pink: { c: '#f6bfd2', shade: '#c99fc4' },
  gold: { c: '#f3cf73', shade: '#c99a86' }, paper: { c: '#fff6e6', shade: '#cdb8cf' }, green: { c: '#7fb98a', shade: '#7f9bb0' }, clay: { c: '#d98e6b', shade: '#b0809c' }, glow: { c: '#ffe9b0', shade: '#ffd9a0', lit: 0.75 }, glass: { c: '#cfe3f5', shade: '#a9b6dd' },
};
export const BOX = [-2.95, -0.03, 0.03, 2.0], TOP = 0.46;               // everything there is; the top of the mattress (the height of the chair clips' seat)
export const BED = { x1: -1.80, x2: -0.13, front: -0.12, back: -0.80 }, DESK = { x: -2.42, w: 0.86, top: 0.665, front: -0.14, back: -0.56 };
export const COVER = { x1: -1.76, x2: -0.52 };                           // the blanket, from her feet to her chest
export const PLACES = { bed: -0.82, desk: -2.42, shelf: [-1.72, -0.30], boards: [1.25, 1.54] };
// high: metres there are up to the top of the screen. A big girl's upper board would be above it: then the shelf has only the lower one
export function fit(high) { PLACES.boards = high < 1.95 ? [Math.min(1.25, high - 0.38)] : [1.25, 1.54]; }

const box = (w, h, d, r = 0.025, seg = 3) => new RoundedBoxGeometry(w, h, d, seg, Math.min(r, w / 2.01, h / 2.01, d / 2.01));
const tube = (r1, r2, h, n = 28) => new THREE.CylinderGeometry(r1, r2, h, n);
const ball = (r, n = 24) => new THREE.SphereGeometry(r, n, Math.round(n * 0.7));
const lathe = (pts, n = 40) => new THREE.LatheGeometry(pts.map(([x, y]) => new THREE.Vector2(x, y)), n);
const bar = (pts, r, n = 48) => new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pts.map((p) => new THREE.Vector3(...p))), n, r, 8);
// a flat shape with a soft edge, its face toward you
export function slab(draw, deep = 0.04, bevel = 0.012) {
  const s = new THREE.Shape(); draw(s);
  const g = new THREE.ExtrudeGeometry(s, { depth: deep, bevelEnabled: true, bevelSize: bevel, bevelThickness: bevel, bevelSegments: 3, curveSegments: 18 }); g.translate(0, 0, -deep / 2); return g;
}
// a board with a cat's ears on top: w wide, h high up to the ears, e: how high they are
const catBoard = (w, h, e, r = 0.06) => (s) => {
  const a = w / 2, ew = Math.min(0.26, w * 0.3);
  s.moveTo(-a + r, 0); s.lineTo(a - r, 0); s.quadraticCurveTo(a, 0, a, r); s.lineTo(a, h - 0.02);
  s.quadraticCurveTo(a + 0.005, h + e * 0.95, a - 0.045, h + e); s.quadraticCurveTo(a - 0.085, h + e * 0.95, a - ew, h + 0.012);
  s.quadraticCurveTo(0, h + 0.05, -a + ew, h + 0.012);
  s.quadraticCurveTo(-a + 0.085, h + e * 0.95, -a + 0.045, h + e); s.quadraticCurveTo(-a - 0.005, h + e * 0.95, -a, h - 0.02); s.lineTo(-a, r); s.quadraticCurveTo(-a, 0, -a + r, 0);
};
// a stuffed pillow: w x h x d
export function pillow(w, h, d, n = 40) {
  const g = new THREE.SphereGeometry(1, n, n), p = g.attributes.position, sg = Math.sign, k = (v, e) => sg(v) * Math.abs(v) ** e;
  for (let i = 0; i < p.count; i++) {
    const x = p.getX(i), y = p.getY(i), z = p.getZ(i), px = k(x, 0.5), py = k(y, 0.5), edge = Math.max(Math.abs(px), Math.abs(py));
    p.setXYZ(i, px * w / 2 * (1 - 0.05 * py * py), py * h / 2 * (1 - 0.05 * px * px), k(z, 0.8) * d / 2 * (1 - 0.35 * edge ** 6));
  }
  g.computeVertexNormals(); return g;
}
const bow = (T, col, x, y, z, s = 1) => {
  for (const d of [-1, 1]) T.add(ball(0.03 * s), col, x + d * 0.034 * s, y, z, { s: [1.15, 0.78, 0.5], rz: d * 0.35, ghost: true });
  T.add(ball(0.014 * s), col, x, y, z + 0.014 * s, { ghost: true });
};

// Cloth over the bed: a grid over its top, round the front edge and down to a hem. mound(x): how high what lies under it is.
function cloth(x1, x2, { mound = () => 0, hem = 0.17, lift = 0.022, folds = 1, back = BED.back + 0.03 } = {}) {
  const N = 110, M = 60, pos = [], uv = [], idx = [], front = BED.front + 0.015 + (lift - 0.022), L = front - back, R = 0.05;
  for (let i = 0; i <= N; i++) {
    const x = x1 + (x2 - x1) * i / N, h = mound(x);
    for (let j = 0; j <= M; j++) {
      const s = j / M * (L + hem + 0.02), wave = folds * (0.010 * Math.sin(x * 31) + 0.007 * Math.sin(x * 53 + 1.3));
      let y, z;
      if (s < L - R) { z = back + s; y = TOP + lift; } else if (s < L - R + R * 1.571) { const a = (s - L + R) / R; z = front - R + Math.sin(a) * R; y = TOP + lift - R + Math.cos(a) * R; }
      else { const t = s - (L - R + R * 1.571); z = front + (wave + 0.012) * Math.min(1, t / 0.12); y = TOP + lift - R - t + 0.008 * Math.sin(x * 31 + 0.6) * Math.min(1, t / 0.1); }
      const m = Math.max(0, 1 - ((z - (back + L * 0.48)) / (L * 0.52)) ** 2);       // (what lies in the middle of the bed)
      y += h * m ** 0.55 + (h > 0.05 && s < L ? 0.010 * Math.sin(x * 23 + z * 14) * m : 0);
      pos.push(x, y, z); uv.push((x - x1) / 0.42, (s < L ? s * 0.5 : s - L * 0.5) / 0.42 + 0.1);
    }
  }
  for (let i = 0; i < N; i++) for (let j = 0; j < M; j++) { const a = i * (M + 1) + j, b = a + M + 1; idx.push(a, a + 1, b, b, a + 1, b + 1); }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2)); g.setIndex(idx); g.computeVertexNormals(); return g;
}
const star = (g, x, y, r, n = 5) => { g.beginPath(); for (let i = 0; i < n * 2; i++) { const a = i * Math.PI / n - Math.PI / 2, q = i % 2 ? r * 0.48 : r; g.lineTo(x + Math.cos(a) * q, y + Math.sin(a) * q); } g.closePath(); g.fill(); };
const starry = () => drawn(256, 256, (g) => { g.lineJoin = 'round'; g.fillStyle = '#f4ecff'; star(g, 60, 64, 25); star(g, 190, 186, 25); g.fillStyle = '#d9c9f7'; for (const [x, y] of [[190, 60], [62, 190]]) { g.beginPath(); g.arc(x, y, 9, 0, 7); g.fill(); } });
// how high she lies under it, from her feet (left) to her chest
const HER = [[0, 0.03], [0.1, 0.10], [0.17, 0.155], [0.26, 0.13], [0.42, 0.15], [0.56, 0.19], [0.70, 0.265], [0.82, 0.27], [0.92, 0.235], [1, 0.225]];
const lies = (x) => { const u = Math.min(1, Math.max(0, (x - COVER.x1) / (COVER.x2 - COVER.x1))); for (let i = 1; i < HER.length; i++) if (u <= HER[i][0]) { const [a, p] = HER[i - 1], [b, q] = HER[i], t = (u - a) / (b - a), k = t * t * (3 - 2 * t); return p + (q - p) * k; } return HER.at(-1)[1]; };

// and while she sits up under it: only her legs, and a fold where it lies round her waist
const LEGS = [[0, 0.02], [0.14, 0.07], [0.24, 0.15], [0.34, 0.115], [0.6, 0.15], [0.86, 0.185], [0.95, 0.20], [1, 0.17]], SAT = COVER.x2 - 0.20;
const curve = (P, u) => { for (let i = 1; i < P.length; i++) if (u <= P[i][0]) { const [a, p] = P[i - 1], [b, q] = P[i], t = (u - a) / (b - a), k = t * t * (3 - 2 * t); return p + (q - p) * k; } return P.at(-1)[1]; };
const legs = (x) => curve(LEGS, Math.min(1, Math.max(0, (x - COVER.x1) / (SAT - COVER.x1))));
// how high the blanket is on the screen at x: what of her is under it is not seen ('lie', 'sit')
export function coverTop(how, x) {
  if (how === 'sit' && x > SAT + 0.01) return 0;
  const h = how === 'sit' ? legs(x) : lies(x), back = BED.back + 0.03, L = BED.front + 0.015 - back; let top = 0;
  for (let i = 1; i < 24; i++) { const z = back + L * i / 24, m = Math.max(0, 1 - ((z - (back + L * 0.48)) / (L * 0.52)) ** 2); top = Math.max(top, TOP + 0.022 + h * m ** 0.55 - SLANT * z); }
  return top - 0.006;
}
export function blanket(how) {
  const T = new Thing(), m = how ? { mound: how === 'sit' ? legs : lies } : {}, x2 = how === 'sit' ? SAT : COVER.x2;
  T.add(cloth(COVER.x1, x2, { ...m, hem: 0.20 }), { ...C.lav, map: starry() });
  T.add(cloth(x2 - 0.13, x2 + 0.012, { ...m, hem: 0.215, lift: 0.040, folds: 1 }), C.sheet);        // the sheet, turned over it
  return T;
}

export function bed(T) {
  const { x1, x2, front, back } = BED, L = x2 - x1, mx = (x1 + x2) / 2, mz = (front + back) / 2, D = front - back;
  T.add(slab(catBoard(D + 0.02, 0.80, 0.13), 0.05, 0.014), C.wood, x2 + 0.05, 0.04, mz, { ry: Math.PI / 2 });           // headboard, seen from its side
  T.add(slab(catBoard(0.80, 0.86, 0.12), 0.045, 0.014), C.dark, x2 - 0.40, 0.04, back - 0.03);                         // and behind her head: dark, for her white hair
  T.add(slab(catBoard(0.68, 0.70, 0.08, 0.05), 0.03, 0.014), C.lav2, x2 - 0.40, 0.12, back + 0.0);
  for (const [i, j] of [[-1, 0], [0, 0], [1, 0], [-0.5, 1], [0.5, 1]]) T.add(ball(0.012, 12), C.lav, x2 - 0.40 + i * 0.2, 0.60 + j * 0.12, back + 0.03, { cast: false });
  T.add(slab(catBoard(D + 0.02, 0.47, 0.0, 0.05), 0.04, 0.014), C.wood, x1 - 0.035, 0.04, mz, { ry: Math.PI / 2 });
  T.add(box(L, 0.17, D - 0.02, 0.02), C.wood, mx, 0.215, mz);
  for (const i of [-1, 0, 1]) { T.add(box(L / 3 - 0.05, 0.105, 0.02, 0.012), C.wood2, mx + i * (L / 3 - 0.012), 0.21, front - 0.005); T.add(ball(0.014), C.red, mx + i * (L / 3 - 0.012), 0.21, front + 0.012); }
  for (const x of [x1 + 0.03, x2 - 0.03]) T.add(box(0.055, 0.15, 0.055, 0.02), C.wood2, x, 0.075, front - 0.04);
  T.add(box(L - 0.02, 0.17, D - 0.03, 0.055, 5), C.sheet, mx, TOP - 0.085, mz);
  T.add(pillow(0.40, 0.50, 0.17), C.pink, x2 - 0.20, TOP + 0.085, mz - 0.04, { rx: -Math.PI / 2, ry: 0.12, ghost: true });
}
// the pillow she hugs when she sulks (it leans at the head of the bed)
export const CUSHION = [0.34, 0.34, 0.17];
export const PILLOW = [-0.66, TOP + 0.21, -0.62];                         // where its middle is, while nobody hugs it
export class Pillow extends Thing { constructor() { super(); this.add(pillow(...CUSHION), C.red); this.add(heart(0.0042), C.sheet, 0, 0.012, CUSHION[2] * 0.46); } }

const heart = (k) => slab((s) => { for (let i = 0; i <= 40; i++) { const a = i / 40 * Math.PI * 2, x = 16 * Math.sin(a) ** 3 * k, y = (13 * Math.cos(a) - 5 * Math.cos(2 * a) - 2 * Math.cos(3 * a) - Math.cos(4 * a)) * k; if (i) s.lineTo(x, y); else s.moveTo(x, y); } }, 0.01, 0.004);
export function desk(T) {
  const { x, w, top, front, back } = DESK, D = front - back, mz = (front + back) / 2;
  T.add(box(w, 0.045, D + 0.03, 0.02, 4), C.wood, x, top - 0.022, mz + 0.01);
  T.add(box(w - 0.10, 0.50, 0.03, 0.02), C.wood2, x, top - 0.31, front - 0.05);                                       // its front: her legs are behind it
  T.add(heart(0.0042), C.red, x, top - 0.29, front - 0.03);
  for (const s of [-1, 1]) { T.add(box(0.06, top - 0.045, 0.06, 0.02), C.wood, x + s * (w / 2 - 0.05), (top - 0.045) / 2, front - 0.045); T.add(box(0.06, top - 0.045, 0.06, 0.02), C.wood, x + s * (w / 2 - 0.05), (top - 0.045) / 2, back + 0.04); }
}
export const BOOK = [DESK.x + 0.03, DESK.top + 0.012, DESK.front - 0.17];
export const LAMP = [DESK.x - 0.33, DESK.top + 0.27, DESK.back + 0.12];
export function deskThings(T) {
  const [bx, by, bz] = BOOK, y = DESK.top;
  T.add(box(0.30, 0.018, 0.21, 0.008), C.lav2, bx, y + 0.010, bz);
  const page = drawn(256, 256, (g) => { g.fillStyle = '#fff6e6'; g.fillRect(0, 0, 256, 256); g.fillStyle = '#b9a8c9'; for (let i = 0; i < 9; i++) g.fillRect(28, 34 + i * 24, i === 8 ? 90 : 190 - (i * 37) % 50, 5); });
  for (const s of [-1, 1]) T.add(box(0.135, 0.018, 0.19, 0.007), { ...C.paper, map: s < 0 ? page : null }, bx + s * 0.069, y + 0.025, bz, { rz: s * 0.06 });
  // the lamp: a bell flower
  const [lx, ly, lz] = LAMP;
  T.add(lathe([[0, 0], [0.075, 0], [0.078, 0.012], [0.03, 0.026], [0.012, 0.05], [0.011, 0.24], [0, 0.24]]), C.dark, lx, y, lz);
  T.add(lathe([[0.118, 0], [0.112, 0.035], [0.088, 0.085], [0.05, 0.125], [0.018, 0.14], [0, 0.142]]), { ...C.lav, lit: 0.2 }, lx, ly - 0.055, lz);
  T.add(ball(0.042), C.glow, lx, ly - 0.06, lz + 0.02); T.add(ball(0.014), C.red, lx, ly + 0.095, lz);
  // books, a mug
  const bk = [[C.red, 0.20, 0.034], [C.dark, 0.18, 0.028], [C.lav, 0.19, 0.03]]; let h = y;
  bk.forEach(([c, w, t], i) => { T.add(box(w, t, 0.15, 0.008), c, DESK.x + 0.30 + (i - 1) * 0.008, h + t / 2, DESK.back + 0.13, { ry: (i - 1) * 0.14 }); h += t; });
  mug(T, DESK.x + 0.29, h, DESK.back + 0.13, C.sheet, 0.9);
}
function mug(T, x, y, z, col, s = 1) {
  T.add(lathe([[0, 0], [0.034, 0], [0.042, 0.01], [0.043, 0.08], [0.038, 0.08], [0.036, 0.062], [0, 0.062]]), col, x, y, z, { s });
  T.add(new THREE.TorusGeometry(0.024, 0.008, 10, 24), col, x + 0.05 * s, y + 0.042 * s, z, { s });
  T.add(tube(0.036, 0.036, 0.003), { c: '#7a4a3c', shade: '#a080a0' }, x, y + 0.066 * s, z, { s });
}
export function chair(T) {
  const x = DESK.x, z = -0.98;
  T.add(slab(catBoard(0.44, 0.40, 0.09, 0.05), 0.035, 0.014), C.dark, x, TOP + 0.10, z - 0.18);
  T.add(slab(catBoard(0.30, 0.24, 0.05, 0.04), 0.02, 0.01), C.lav2, x, TOP + 0.16, z - 0.15);
  T.add(box(0.44, 0.05, 0.38, 0.02), C.wood, x, TOP - 0.05, z); T.add(box(0.41, 0.05, 0.35, 0.024, 4), C.lav, x, TOP - 0.012, z);
  for (const a of [-1, 1]) for (const b of [-1, 1]) T.add(tube(0.02, 0.016, TOP - 0.06), C.wood2, x + a * 0.18, (TOP - 0.06) / 2, z + b * 0.15);
}
export function shelf(T) {
  const [a, b] = PLACES.shelf, w = b - a, x = (a + b) / 2, z = -0.62, o = { ghost: true };
  for (const y of PLACES.boards) {
    T.add(box(w, 0.032, 0.17, 0.014), C.wood, x, y - 0.016, z, o);
    for (const s of [-1, 1]) T.add(bar([[0, -0.03, 0.05], [0, -0.05, 0.0], [0, -0.11, -0.06]], 0.011), C.dark, x + s * (w / 2 - 0.16), y, z, o);
  }
}
// little lights on a string along the shelf; returns where they are, for their glow
export function lights(T) {
  const [a, b] = PLACES.shelf, z = -0.52, y = PLACES.boards.at(-1) - 0.035, at = [], n = 9, pts = [];
  for (let i = 0; i <= 36; i++) { const u = i / 36, s = (u * 3) % 1; pts.push([a + 0.02 + (b - a - 0.04) * u, y - 0.075 * 4 * s * (1 - s), z]); }
  T.add(bar(pts, 0.0045, 140), C.dark, 0, 0, 0, { ghost: true, cast: false });
  for (let i = 0; i < n; i++) { const p = pts[2 + i * 4]; T.add(ball(0.017, 14), C.glow, p[0], p[1] - 0.018, z + 0.004, { ghost: true, cast: false }); at.push([p[0], p[1] - 0.018 - 0.3 * z]); }
  return at;
}
export function rug(T) {
  const o = { ghost: true }, z = -0.42;
  T.add(tube(1, 1, 0.012, 96), C.lav2, -1.52, 0.006, z, { ...o, s: [1.36, 1, 0.40] });
  T.add(tube(1, 1, 0.012, 96), C.sheet, -1.52, 0.012, z, { ...o, s: [1.30, 1, 0.355] });
  T.add(tube(1, 1, 0.012, 96), C.lav, -1.52, 0.018, z, { ...o, s: [1.24, 1, 0.315] });
}

// --- the things on her shelf: each about 0.15 m high, standing on y = 0 ---
const flat = (pts, deep, bevel = 0.004) => slab((s) => pts.forEach(([x, y], i) => (i ? s.lineTo(x, y) : s.moveTo(x, y))), deep, bevel);
export const ITEMS = {
  crane(T) {
    T.add(flat([[-0.075, 0.075], [-0.02, 0.05], [0.0, 0.02], [0.03, 0.045], [0.09, 0.115], [0.035, 0.075], [0.0, 0.062]], 0.018), C.sheet);
    T.add(flat([[-0.028, 0.055], [0.03, 0.06], [0.012, 0.155]], 0.006), C.pink, 0, 0, 0.018, { rx: 0.25 }); T.add(flat([[-0.028, 0.055], [0.03, 0.06], [-0.03, 0.14]], 0.006), C.red, 0, 0, -0.02, { rx: -0.25 });
    T.add(flat([[-0.075, 0.075], [-0.098, 0.062], [-0.07, 0.086]], 0.01), C.red);
  },
  cactus(T) { T.add(lathe([[0, 0], [0.036, 0], [0.048, 0.055], [0.052, 0.055], [0.052, 0.068], [0, 0.068]]), C.clay); T.add(ball(0.042), C.green, 0, 0.105, 0, { s: [0.95, 1.25, 0.95] }); T.add(ball(0.018), C.green, 0.045, 0.115, 0, { s: [1, 1.5, 1] }); T.add(ball(0.014), C.pink, 0, 0.16, 0); },
  cassette(T) {
    const m = drawn(256, 160, (g) => { g.fillStyle = '#4a3f5e'; g.fillRect(0, 0, 256, 160); g.fillStyle = '#fff6e6'; g.fillRect(26, 18, 204, 92); g.fillStyle = '#d8324f'; g.fillRect(26, 18, 204, 20); g.fillStyle = '#4a3f5e'; g.beginPath(); g.roundRect(62, 52, 132, 42, 20); g.fill(); g.fillStyle = '#fff'; for (const x of [84, 172]) { g.beginPath(); g.arc(x, 73, 13, 0, 7); g.fill(); } });
    T.add(box(0.155, 0.10, 0.026, 0.008), { ...C.dark, map: m }, 0, 0.052, 0, { rx: -0.12 });
  },
  cup(T) { mug(T, -0.012, 0, 0, C.red, 1.45); },
  stars(T) { T.add(lathe([[0, 0], [0.048, 0], [0.054, 0.012], [0.054, 0.085], [0.036, 0.108], [0.036, 0.118], [0, 0.118]]), C.glass); [[-0.022, 0.03], [0.02, 0.035], [0, 0.062], [-0.024, 0.08], [0.026, 0.074]].forEach(([x, y], i) => T.add(slab((s) => { for (let k = 0; k < 10; k++) { const a = k * Math.PI / 5 + Math.PI / 2 + i, r = k % 2 ? 0.007 : 0.015; if (k) s.lineTo(Math.cos(a) * r, Math.sin(a) * r); else s.moveTo(Math.cos(a) * r, Math.sin(a) * r); } }, 0.004, 0.002), [C.gold, C.pink, C.gold, C.lav, C.red][i], x, y, 0.056)); T.add(tube(0.039, 0.039, 0.024), C.clay, 0, 0.13, 0); },
  cat(T) {
    T.add(ball(0.046), C.sheet, 0, 0.045, 0, { s: [1, 1.05, 0.85] }); T.add(ball(0.04), C.sheet, 0, 0.115, 0.006);
    for (const s of [-1, 1]) { T.add(new THREE.ConeGeometry(0.017, 0.035, 4), C.sheet, s * 0.024, 0.155, 0, { rz: -s * 0.25 }); T.add(ball(0.005, 10), C.black, s * 0.015, 0.118, 0.045); }
    T.add(new THREE.TorusGeometry(0.03, 0.006, 8, 24), C.red, 0, 0.083, 0.004, { rx: Math.PI / 2 }); T.add(ball(0.009, 12), C.gold, 0, 0.079, 0.038); T.add(ball(0.016), C.sheet, 0.04, 0.10, 0.02, { s: [0.9, 1.7, 0.9] });
  },
  polaroid(T) { const m = drawn(200, 240, (g) => { g.fillStyle = '#fffafd'; g.fillRect(0, 0, 200, 240); const s = g.createLinearGradient(0, 18, 0, 180); s.addColorStop(0, '#7f6bc4'); s.addColorStop(1, '#f7b9c9'); g.fillStyle = s; g.fillRect(18, 18, 164, 160); g.fillStyle = '#fff3c9'; g.beginPath(); g.arc(130, 70, 20, 0, 7); g.fill(); g.fillStyle = '#4a3f5e'; g.beginPath(); g.moveTo(18, 178); g.lineTo(70, 110); g.lineTo(110, 150); g.lineTo(145, 122); g.lineTo(182, 178); g.fill(); g.fillStyle = '#d8324f'; g.fillRect(60, 200, 80, 7); }); T.add(box(0.115, 0.138, 0.008, 0.003), { ...C.sheet, map: m }, 0, 0.069, 0, { rx: -0.16, rz: -0.05 }); },
  moon(T) { T.add(slab((s) => { s.absarc(0, 0, 0.055, 0.9, 5.4, false); s.absarc(0.03, 0.0, 0.046, 4.9, 1.4, true); }, 0.02, 0.008), C.gold, 0, 0.09, 0, { rz: -0.3 }); T.add(tube(0.028, 0.036, 0.02), C.dark, 0, 0.01, 0); },
  bell(T) { T.add(lathe([[0.052, 0], [0.05, 0.012], [0.038, 0.035], [0.034, 0.075], [0.018, 0.1], [0, 0.104]]), C.gold, 0, 0.012, 0); T.add(ball(0.013, 14), C.dark, 0, 0.012, 0.02); bow(T, C.red, 0, 0.122, 0.0, 1.2); },
  plant(T) { T.add(lathe([[0, 0], [0.036, 0], [0.046, 0.06], [0, 0.06]]), C.sheet); for (const [x, r, h] of [[-0.03, 0.55, 0.115], [0.03, -0.55, 0.115], [0, 0, 0.13]]) T.add(ball(0.024), C.green, x, h, 0, { s: [0.75, 1.7, 0.4], rz: r }); },
  book(T) { [[C.red, 0.13, -0.03], [C.lav, 0.115, 0.002], [C.dark, 0.14, 0.034]].forEach(([c, h, x], i) => T.add(box(0.028, h, 0.09, 0.005), c, x + (i === 2 ? 0.01 : 0), h / 2, 0, { rz: i === 2 ? -0.14 : 0 })); },
  gift(T) { T.add(box(0.105, 0.088, 0.09, 0.008), C.lav, 0, 0.045, 0); T.add(box(0.02, 0.092, 0.094, 0.003), C.red, 0, 0.046, 0); T.add(box(0.11, 0.022, 0.095, 0.005), C.lav2, 0, 0.086, 0); bow(T, C.red, 0, 0.108, 0.02, 1.1); },
};
export function item(kind) { const T = new Thing(); (ITEMS[kind] || ITEMS.gift)(T); return T; }
export function pen() { const T = new Thing(); T.add(tube(0.006, 0.006, 0.12, 12), C.red, 0, 0.045, 0); T.add(new THREE.ConeGeometry(0.006, 0.018, 12), C.gold, 0, -0.024, 0, { rx: Math.PI }); return T; }

// everything that stands still, in one: { scene, glows: where the string lights are }
export function room() { const T = new Thing(); rug(T); shelf(T); const glows = lights(T); chair(T); bed(T); desk(T); deskThings(T); return { T, glows }; }
