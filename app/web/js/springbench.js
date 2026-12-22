// Measures springs.js on the model she wears, without drawing (test:springs bench; tools/springtest.py). One made-up movement: stand,
// turn, walk, stop, stand, jump, land, stand; at several frame rates, by the clock of the movement, not the real one.
import * as THREE from 'three';

const TIMES = { turn: 1.5, walk: 2, stop: 4, back: 4.6, jump: 6.5, end: 9.5 }, T = TIMES;
const ease = (t, a, b) => { const x = Math.max(0, Math.min(1, (t - a) / (b - a))); return x * x * (3 - 2 * x); };

// her place (metres), turn and pose at time t
// (T.turn2: when she turns back; else right after the stop)
export function pose(av, t, at, T = TIMES) {
  const h = av.vrm.humanoid, s = av.height / 1.5, set = (b, x, y, z) => h.getNormalizedBoneNode(b)?.rotation.set(x, y, z);
  const f = av.vrm.meta?.metaVersion === '0' ? 1 : -1;                                    // (which way a leg swings)
  const go = ease(t, T.walk, T.walk + 0.4) * (1 - ease(t, T.stop, T.stop + 0.25)), ph = t * 2 * Math.PI * 0.95;
  // the way walked: the integral of the speed (0.9 m/s), in closed form where it is steady
  let x = 0; for (let u = T.walk; u < Math.min(t, T.stop + 0.25); u += 1 / 288) x += 0.9 * s / 288 * ease(u, T.walk, T.walk + 0.4) * (1 - ease(u, T.stop, T.stop + 0.25));
  const crouch = ease(t, T.jump - 0.25, T.jump - 0.05) * (1 - ease(t, T.jump - 0.05, T.jump + 0.05)) + 0.7 * ease(t, T.jump + 0.36, T.jump + 0.42) * (1 - ease(t, T.jump + 0.42, T.jump + 0.8));
  const j = Math.max(0, Math.min(0.4, t - T.jump)), y = (4.2 * j - 10.5 * j * j) * s;
  av.root.position.set(at.x + x, at.y + y, at.z); av.root.rotation.set(0, 1.1 * ease(t, T.turn, T.walk) * (1 - ease(t, T.turn2 ?? T.stop, T.back)), 0);
  const sw = 0.45 * go * Math.sin(ph), knee = (v) => 0.75 * go * Math.max(0, v);
  set('leftUpperLeg', f * (sw + crouch * 0.6), 0, 0); set('rightUpperLeg', f * (-sw + crouch * 0.6), 0, 0);
  set('leftLowerLeg', -f * (knee(Math.cos(ph)) + crouch * 1.1), 0, 0); set('rightLowerLeg', -f * (knee(-Math.cos(ph)) + crouch * 1.1), 0, 0);
  set('leftUpperArm', 0, 0, f * 1.2); set('rightUpperArm', 0, 0, -f * 1.2);
  set('spine', f * -crouch * 0.25, 0.05 * Math.sin(ph) * go, 0); const look = 1 - ease(t, 0.9, 1.5); set('head', f * 0.06 * Math.sin(t * 2) * look, 0.2 * Math.sin(t * 2) * look, 0);
}

function run(av, fps, today, { breeze = 0, until = T.end, depth = false } = {}) {
  const sp = av.springs, at = new THREE.Vector3(), prev = new THREE.Vector3(), move = new THREE.Vector3(), v = new THREE.Vector3(), dt = 1 / fps;
  sp.setToday(today); sp.setLevel(0); sp.set({ ...sp.weights, breeze }); sp.t = 0; sp.wind = 0;
  pose(av, 0, at); av.vrm.update(0); av.root.updateMatrixWorld(true); sp.reset(); prev.copy(av.root.position);
  const rows = [], n = sp.list.length; let cost = 0, frames = 0, deep = 0, deepIn = 0;
  for (let k = 1; k * dt <= until + 1e-9; k++) {
    const t = k * dt; pose(av, t, at);
    move.subVectors(av.root.position, prev); prev.copy(av.root.position);
    av.vrm.update(0);
    const t0 = performance.now(); sp.update(dt, move, 0.75, false, breeze > 0); cost += performance.now() - t0; frames++;
    av.root.updateMatrixWorld(true);
    const row = new Float32Array(n * 3);
    sp.list.forEach((o, i) => { v.copy(o.j._initialLocalChildPosition).applyMatrix4(o.j.bone.matrixWorld).sub(av.root.position); row[i * 3] = v.x; row[i * 3 + 1] = v.y; row[i * 3 + 2] = v.z; });
    rows.push([t, row]);
    if (depth) {
      // how deep a tail is in her legs and trunk, further than in the rest pose
      sp.list.forEach((o, i) => { for (const { col, r } of sp.cols[i]) if (col.body) {
        const N = sp.nodes[col.node], a = N.localToWorld(col.a.clone()), b = N.localToWorld(col.b.clone()).sub(a);
        v.set(row[i * 3], row[i * 3 + 1], row[i * 3 + 2]).add(av.root.position).sub(a); const u = Math.max(0, Math.min(1, v.dot(b) / b.lengthSq())); const d = r - v.addScaledVector(b, -u).length();
        if (d > 0.004) deepIn++; if (d > deep) deep = d; } });
    }
  }
  return { rows, cost, frames, deep, deepIn: deepIn / frames };
}
// the tails at time t, between two frames
function sample(rows, t) {
  let i = rows.findIndex((r) => r[0] >= t - 1e-9); if (i < 0) i = rows.length - 1;
  const b = rows[i], a = rows[Math.max(0, i - 1)], f = b[0] > a[0] ? (t - a[0]) / (b[0] - a[0]) : 1;
  return b[1].map((x, k) => a[1][k] + (x - a[1][k]) * f);
}

export function bench(av, ppm, what) {
  const sp = av.springs, was = { ...sp.weights }, keep = av.root.position.clone(), rot = av.root.rotation.clone();
  av.vrm.humanoid.resetNormalizedPose();                          // (always the same start, not whatever idle she was in)
  const kinds = [...new Set(sp.list.map((o) => o.kind))], out = { body: sp.bodyParts.map((p) => +(p.r * ppm).toFixed(1)), pairs: sp.cols.map((c, i) => [sp.list[i].kind, c.filter((x) => x.col.body)]).filter((x) => x[1].length).reduce((a, [k, c]) => { const e = (a[k] ??= [0, 0]); e[0] += c.length; e[1] = Math.max(e[1], ...c.map((x) => +(x.r * ppm).toFixed(1))); return a; }, {}), model: av.info?.name, count: sp.count(), ppm, kinds: {}, cost: {}, tip: {} };
  const tip = (k) => sp.list.map((o, i) => [o, i]).filter(([o]) => o.kind === k && !o.more).sort((a, b) => b[0].total - a[0].total)[0]?.[1];       // the end of the longest one
  const ref = {}, rest = (() => { sp.setToday(false); pose(av, 0, new THREE.Vector3()); av.vrm.update(0); av.root.updateMatrixWorld(true); sp.reset(); return null; })();
  for (const today of [false, true]) {
    const name = today ? 'today' : 'new', runs = {};
    for (const fps of [144, 72, 36, 16]) { runs[fps] = run(av, fps, today, { depth: fps === 72 }); (out.cost[name] ??= {})[fps] = +(runs[fps].cost / T.end).toFixed(3); }   // ms per second of her life
    out[`deep_${name}`] = [+(runs[72].deep * ppm).toFixed(2), +runs[72].deepIn.toFixed(3)];
    const times = []; for (let t = 0.25; t <= T.end - 0.01; t += 0.125) times.push(t);
    const A = times.map((t) => sample(runs[144].rows, t)), first = A[3];
    for (const k of kinds) {
      const ids = sp.list.map((o, i) => (o.kind === k ? i : -1)).filter((i) => i >= 0), res = ((out.kinds[k] ??= {})[name] = { n: ids.length });
      let amp = 0; for (const row of A) for (const i of ids) amp = Math.max(amp, Math.hypot(row[i * 3] - first[i * 3], row[i * 3 + 1] - first[i * 3 + 1]));
      res.swing = +(amp * ppm).toFixed(1);
      for (const fps of [72, 36, 16]) {
        let worst = 0, sum = 0, c = 0;
        times.forEach((t, q) => { const B = sample(runs[fps].rows, t); for (const i of ids) { const d = Math.hypot(B[i * 3] - A[q][i * 3], B[i * 3 + 1] - A[q][i * 3 + 1], B[i * 3 + 2] - A[q][i * 3 + 2]); worst = Math.max(worst, d); sum += d; c++; } });
        res[fps] = [+(sum / c * ppm).toFixed(2), +(worst * ppm).toFixed(2)];
      }
      // after the stop and after the landing: when is it calm (within 1 px of where it comes to rest), how often does it swing back
      const i = tip(k), R = runs[72].rows;
      const calm = (from, to) => {
        const seg = R.filter((r) => r[0] >= from && r[0] <= to), e = seg.at(-1)[1], x0 = e[i * 3], y0 = e[i * 3 + 1]; let last = from, turns = 0, side = 0;
        for (const [t, r] of seg) { const d = Math.hypot(r[i * 3] - x0, r[i * 3 + 1] - y0) * ppm, s = Math.sign(r[i * 3] - x0); if (d > 1) { last = t; if (side && s !== side) turns++; side = s; } }
        return [+(last - from).toFixed(2), turns];
      };
      res.stop = calm(T.back, T.jump - 0.3); res.land = calm(T.jump + 0.8, T.end);
      // still? the most it moves in the last half second, without breeze
      const z = R.slice(-36), L = z.at(-1)[1]; res.still = +(Math.max(...z.map(([, r]) => Math.max(...ids.map((q) => Math.hypot(r[q * 3] - L[q * 3], r[q * 3 + 1] - L[q * 3 + 1]))))) * ppm).toFixed(2);
      // how far standing changed the shape it was made in
      const st = sample(R, 1.2); sp.setToday(false); pose(av, 1.2, new THREE.Vector3()); av.vrm.update(0); av.root.updateMatrixWorld(true); sp.reset(); av.root.updateMatrixWorld(true);
      const v = new THREE.Vector3(); let off = 0; for (const q of ids) { const o = sp.list[q]; v.copy(o.j._initialLocalChildPosition).applyMatrix4(o.j.bone.matrixWorld).sub(av.root.position); off = Math.max(off, Math.hypot(v.x - st[q * 3], v.y - st[q * 3 + 1])); }
      res.shape = +(off * ppm).toFixed(1);
      if (what === 'trace') (out.tip[k] ??= {})[name] = R.filter((_, q) => q % 6 === 5).map(([t, r]) => [+t.toFixed(2), +(r[i * 3] * ppm).toFixed(1), +(r[i * 3 + 1] * ppm).toFixed(1), +(r[i * 3 + 2] * ppm).toFixed(1)]);
    }
  }
  // the breeze alone: how far the tips go
  const b = run(av, 72, false, { breeze: 1, until: 1.5 }), w = {}; sp.setToday(false);
  const c = (() => { const n = sp.list.length, lo = new Float32Array(n).fill(1e9), hi = new Float32Array(n).fill(-1e9); const at = new THREE.Vector3(); pose(av, 0, at); av.vrm.update(0); av.root.updateMatrixWorld(true); sp.reset(); const z = new THREE.Vector3(), v = new THREE.Vector3();
    for (let q = 0; q < 72 * 20; q++) { sp.update(1 / 72, z, 1, false, true); if (q % 6 || q < 200) continue; av.root.updateMatrixWorld(true); sp.list.forEach((o, i) => { v.copy(o.j._initialLocalChildPosition).applyMatrix4(o.j.bone.matrixWorld); lo[i] = Math.min(lo[i], v.x); hi[i] = Math.max(hi[i], v.x); }); }
    return [lo, hi]; })();
  for (const k of kinds) w[k] = +(Math.max(...sp.list.map((o, i) => (o.kind === k ? c[1][i] - c[0][i] : 0))) * ppm).toFixed(1);
  // and in other poses than upright (idles lean and tilt their heads): does everything come to rest there too? The most a tail still moves
  // in the last half second, 3 s after the landing (hair 85 cm long needs that)
  const h = av.vrm.humanoid, lean = (x, y, z) => { h.getNormalizedBoneNode('neck')?.rotation.set(x, y, z); h.getNormalizedBoneNode('chest')?.rotation.set(x * 0.6, y * 0.4, z * 0.5); };
  out.restless = {};
  for (const q of [[0.25, 0, 0.2], [-0.22, 0.4, 0], [0.1, -0.5, -0.25]]) {
    lean(...q); const z = run(av, 72, false, { until: T.end + 1 }).rows.slice(-36), L = z.at(-1)[1]; lean(0, 0, 0);
    for (const k of kinds) out.restless[k] = Math.max(out.restless[k] || 0, +(Math.max(...z.map(([, r]) => Math.max(...sp.list.map((o, i) => (o.kind === k ? Math.hypot(r[i * 3] - L[i * 3], r[i * 3 + 1] - L[i * 3 + 1]) : 0))))) * ppm).toFixed(2));
  }
  out.breeze = w; void b; void ref; void rest;
  av.root.position.copy(keep); av.root.rotation.copy(rot); sp.set(was); sp.setToday(false);
  return out;
}
