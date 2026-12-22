// Does long cloth or hair whip? (part of test:springs bench; tools/springtest.py) The same two moves every time, not drawn: a quick turn of
// 60 degrees and back again (quicker than she turns by herself: the springs alone must hold it), and a landing: a drop of 0.5 m with some
// speed sideways, a crouch, her body turning 40 degrees and back in it, as the landing clip does. Then she stands still.
import * as THREE from 'three';
import { pose } from './springbench.js';

const STILL = { turn: 98, walk: 99, stop: 99.5, back: 99.8, jump: 200, end: 300 };
const ease = (t, a, b) => { const x = Math.max(0, Math.min(1, (t - a) / (b - a))); return x * x * (3 - 2 * x); };
const DOWN = 0.5 + Math.sqrt(0.5 / 10.5);                         // when she lands
const MOVES = {
  turn: { end: 1.75, at: (t) => ({ yaw: 1.09 * (ease(t, 0.5, 0.8) - ease(t, 1.4, 1.75)) }) },
  land: { end: DOWN + 0.6, at: (t) => { const f = Math.max(0, Math.min(t, DOWN) - 0.5), c = ease(t, DOWN - 0.03, DOWN + 0.14) * (1 - ease(t, DOWN + 0.2, DOWN + 0.6));
    return { x: 1.4 * Math.min(Math.max(0, t - 0.5), DOWN - 0.5) + 0.1 * ease(t, DOWN, DOWN + 0.15), y: 0.5 - 10.5 * f * f, sink: 0.3 * c, bow: 0.6 * c, yaw: 0.7 * (ease(t, DOWN - 0.02, DOWN + 0.2) - ease(t, DOWN + 0.2, DOWN + 0.55)) }; } },
};

// her skirt's ends, and the long strands (from 0.5 m on a 1.5 m model): their bones, and their ends
export function clothOf(av) {
  const sp = av.springs, hair = sp.list.filter((o) => o.kind === 'hair' && o.total > 0.5 * av.height / 1.5);
  return { hem: sp.list.filter((o) => o.kind === 'skirt' && !o.more), hair, tips: hair.filter((o) => !o.more) };
}
// each end's height over the floor under her and over her hips; how far forward each bone of a strand is from the line from her hips to her neck (below: straight down), the way she faces (cm on a 1.5 m model)
export function cloth(av, { hem, tips, hair }) {
  const cm = 150 / av.height, f = av.root.position.y, hp = av.vrm.humanoid.getNormalizedBoneNode('hips').getWorldPosition(new THREE.Vector3()), nk = av.vrm.humanoid.getNormalizedBoneNode('neck').getWorldPosition(new THREE.Vector3()), v = new THREE.Vector3(), side = new THREE.Vector3(av.vrm.meta?.metaVersion === '0' ? -1 : 1, 0, 0).transformDirection(av.vrm.humanoid.getNormalizedBoneNode('hips').matrixWorld), n = Math.hypot(side.x, side.z) || 1, fx = -side.z / n, fz = side.x / n;      // (the way her hips face)
  const e = (o) => v.copy(o.j._initialLocalChildPosition).applyMatrix4(o.j.bone.matrixWorld), ends = (l) => l.map((o) => { e(o); return [(v.y - f) * cm, (v.y - hp.y) * cm]; });
  return { hem: ends(hem), tips: ends(tips), fore: hair.map((o) => { e(o); const u = Math.max(0, Math.min(1, (v.y - hp.y) / Math.max(0.05, nk.y - hp.y))); return ((v.x - hp.x - (nk.x - hp.x) * u) * fx + (v.z - hp.z - (nk.z - hp.z) * u) * fz) * cm; }) };
}
// against how it hung (r0): the hem's mean and highest point, the highest strand, how far one that hangs behind her comes forward
export function lifted(r, r0) {
  const lift = (a, b) => a.map((q, i) => Math.min(q[0] - b[i][0], q[1] - b[i][1])), A = lift(r.hem, r0.hem), B = lift(r.tips, r0.tips);
  return { hem: A.length ? A.reduce((x, y) => x + y, 0) / A.length : 0, top: Math.max(0, ...A), tip: Math.max(0, ...B), front: Math.max(-99, ...r.fore.map((q, i) => (r0.fore[i] < -3 ? q : -99))) };
}

// {turn, land: {skirt, hair: {up, top, calm}, front}}, cm on a 1.5 m model. up: how far the hem (its mean, all round her) or the end of the longest
// strands gets above where it hangs, over the floor or over her hips, whichever is less (as she crouches it comes nearer to both); top: the
// highest single point; calm: seconds after the move until it stays within 3 cm; front: how far a strand that hangs behind her comes in front of her middle
export function whip(av) {
  const long = clothOf(av);
  const sp = av.springs, h = av.vrm.humanoid, H = av.height, cm = 150 / H, s = H / 1.5, hips = h.getNormalizedBoneNode('hips'), at = new THREE.Vector3(), prev = new THREE.Vector3(), mv = new THREE.Vector3(), v = new THREE.Vector3();
  const keep = av.root.position.clone(), rot = av.root.rotation.clone(), was = { ...sp.weights }, face = av.vrm.meta?.metaVersion === '0' ? -1 : 1, out = {};
  h.resetNormalizedPose(); const hip0 = hips.position.clone();
  const { hem, tips } = long;
  out.long = { skirt: +(Math.max(0, ...hem.map((o) => o.total)) * cm).toFixed(0), hair: +(Math.max(0, ...tips.map((o) => o.total)) * cm).toFixed(0) };
  sp.setLevel(0); sp.set({ ...was, breeze: 0 }); sp.wind = 0; const up0 = sp.upright; sp.upright = true;
  for (const [name, M] of Object.entries(MOVES)) {
    const put = (t) => { const q = M.at(t); pose(av, 0, at, STILL); av.root.position.x += (q.x || 0) * s; av.root.position.y += (q.y || 0) * s; av.root.rotation.y = q.yaw || 0;
      hips.position.copy(hip0); hips.position.y -= (q.sink || 0) * s; hips.rotation.set(face * (q.bow || 0), 0, 0); for (const b of ['leftUpperLeg', 'rightUpperLeg']) h.getNormalizedBoneNode(b).rotation.x -= face * (q.bow || 0) * 1.9; for (const b of ['leftLowerLeg', 'rightLowerLeg']) h.getNormalizedBoneNode(b).rotation.x += face * (q.bow || 0) * 2.6; };
    put(0); av.vrm.update(0); av.root.updateMatrixWorld(true); sp.reset(); prev.copy(av.root.position);
    const look = () => { av.root.updateMatrixWorld(true); return cloth(av, long); };
    let r0 = null; const S = [];
    for (let k = 1; k <= 72 * (M.end + 3); k++) {
      const t = k / 72; put(t); mv.subVectors(av.root.position, prev); prev.copy(av.root.position); av.vrm.update(0); sp.update(1 / 72, mv, 0.75, false, false);
      const r = look(); if (k === 35) r0 = r; if (!r0) continue;
      const q = lifted(r, r0); S.push([t, q.hem, q.top, q.tip, q.front]);
    }
    const last = S.at(-1), calm = (i) => { const l = S.filter((q) => Math.abs(q[i] - last[i]) > 3).at(-1); return +(l ? Math.max(0, l[0] - M.end) : 0).toFixed(2); }, max = (i) => +Math.max(...S.map((q) => q[i])).toFixed(1);
    out[name] = { ...(hem.length ? { skirt: { up: max(1), top: max(2), calm: calm(1) } } : {}), ...(tips.length ? { hair: { up: max(3), calm: calm(3) }, front: max(4) } : {}) };
  }
  h.resetNormalizedPose(); hips.position.copy(hip0); av.root.position.copy(keep); av.root.rotation.copy(rot); sp.upright = up0; sp.set(was); av.vrm.update(0); av.root.updateMatrixWorld(true); sp.reset();
  return out;
}
