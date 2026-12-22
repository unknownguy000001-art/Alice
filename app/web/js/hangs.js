// How her skirt and her long hair hang now, against the shape she was made in (avatar.js, `rest`): for ./alice check (main.js) and
// tools/switchtest.py. One row per strand, from its first bone to its tip: the angle between where it points and where it was made to
// point, seen from her hips (degrees), and where its tip is from her hips (cm on a 1.5 m model: x to her side, y up, z the way she faces).
import * as THREE from 'three';

export const ASKEW = { skirt: 25, hair: 35 };           // more than this while she stands still is wrong (./alice check)
const _t = new THREE.Vector3(), _b = new THREE.Vector3(), Y = new THREE.Vector3(0, 1, 0);

export function strands(av, kinds = ['skirt', 'hair'], from = 0.12) {
  const sp = av.springs, H = av.height, hip = av.vrm.humanoid.getNormalizedBoneNode('hips'), out = []; if (!sp?.list.length || !hip || !av.rest) return out;
  av.root.updateMatrixWorld(true);
  const e = hip.matrixWorld.elements, yaw = Math.atan2(-e[2], e[0]), at = _b.setFromMatrixPosition(hip.matrixWorld).clone();
  sp.list.forEach((o, i) => {
    if (o.below > 0 || !kinds.includes(o.kind) || o.total < from * H) return;
    let top = o; while (top.up) top = top.up;
    const a = av.rest.get(top.j.bone), b = av.rest.get(o.j.bone); if (!a || !b) return;
    const rest = b[1].clone().sub(a[0]).applyAxisAngle(Y, -av.rest.yaw), tip = o.j.bone.localToWorld(o.j._initialLocalChildPosition.clone());
    const live = tip.clone().sub(top.j.bone.getWorldPosition(_t)).applyAxisAngle(Y, -yaw);
    out.push({ i, kind: o.kind, cm: Math.round(o.total / H * 150), deg: live.angleTo(rest) * 57.3, down: live.angleTo(Y) * 57.3, made: rest.angleTo(Y) * 57.3, tip: tip.sub(at).applyAxisAngle(Y, -yaw).multiplyScalar(150 / H).toArray() });
  });
  return out;
}

// How far off it all is, in one number each (degrees): half of her skirt's strands, half of her long hair, hang further off than this. Hair
// may point where it was made to or straight down. Half of them, not the worst: a strand over her arm or her shoulder is nothing wrong.
export function askew(av) {
  const R = strands(av), mid = (k, f) => { const a = R.filter((x) => x.kind === k && (k === 'skirt' || x.cm >= 20)).map(f).sort((a, b) => a - b); return a.length ? Math.round(a[Math.floor(a.length / 2)]) : null; };
  return { skirt: mid('skirt', (x) => x.deg), hair: mid('hair', (x) => Math.min(x.deg, x.down)) };
}

// the mean of n looks, `every` ms apart
export async function hangs(av, n = 12, every = 120) {
  const sum = strands(av).map((x) => ({ ...x, deg: 0, down: 0, tip: [0, 0, 0] }));
  for (let k = 0; k < n; k++) {
    strands(av).forEach((x, i) => { sum[i].deg += x.deg / n; sum[i].down += x.down / n; x.tip.forEach((v, j) => { sum[i].tip[j] += v / n; }); });
    await new Promise((r) => setTimeout(r, every));
  }
  const r = (v) => +v.toFixed(1); return sum.map((x) => ({ ...x, deg: r(x.deg), down: r(x.down), made: r(x.made), tip: x.tip.map(r) }));
}

// what was measured from her mesh when she was loaded: the same, however she was loaded
export function measured(av) {
  const sp = av.springs, r = (x) => +x.toFixed(4), sum = (a) => r(a.reduce((s, x) => s + x, 0));
  return { body: (sp.bodyParts || []).map((p) => r(p.r)), shell: sp.shell?.ok ? sp.shell.parts.map((p) => [sum([...p.r]), sum([...p.b]), sum([...p.cz]), r(p.x)]) : [],
    made: sum((sp.list || []).flatMap((o) => (o.made || []).map((v, i) => v * (i + 1)))), back: sum((sp.list || []).map((o) => o.back || 0)), whip: sum(sp.whip || []),
    hits: sum((sp.cols || []).flatMap((c) => c.map((x) => (x.r || 0) + (x.slack || 0)))) };
}
