// Her faces: a table (name -> shapes of Lazuli's face mesh and how strong), and Face, which blends them, blinks, and draws her eyebrows
// over her hair (hers are pale and lie behind it: nobody would see them). face.js says which face when, motion.js calls update().
// Another model has only the five faces of the VRM standard: `vrm` is the nearest of those.
import * as THREE from 'three';
import { VRMExpression } from '@pixiv/three-vrm';

// eyes, brows, mouth: shape -> level (over 1 is allowed: bolder than its maker drew it). blush, tears, sweat: 0..1 (blush.js).
// in, out: seconds until it is there / gone. lid: how far her lids hang. slow: she blinks slowly.
// line: her mouth as a drawn line when she is small [curve (+ smile), tilt, wave]. light: the face for a level under 0.7.
export const FACES = {
  happy: { eyes: { Eye_Smile: 1, Eye_Under_Up: 0.3 }, brows: { Brow_Up: 0.7 }, mouth: { 'えー': 0.95 }, blush: 0.35, in: 0.18, out: 0.6, slow: 1, light: 'smile', vrm: { happy: 1 } },
  smile: { eyes: { Eye_Under_Up: 0.5, Eye_Highlight_Big: 0.3 }, brows: { Brow_Up: 0.6, Brow_Anger: 0.3 }, mouth: { Mouth_V: 1.8 }, line: [1, 0, 0], blush: 0.3, in: 0.25, out: 0.6, slow: 1, vrm: { happy: 0.5 } },
  smug: { eyes: { Eye_Jito: 0.8, Eye_Tsuri: 0.6, Eye_Under_Up: 0.6 }, lid: 0.3, brows: { Brow_Anger_R: 0.8, Brow_Down_R: 0.6, Brow_Up_L: 1.4 }, mouth: { Mouth_V: 1.4, 'にやり': 0.6 }, line: [1.1, 0.45, 0], in: 0.3, out: 0.6, vrm: { happy: 0.3 } },
  teasing: { eyes: { Eye_Close_L: 1, Eye_Under_Up: 0.5 }, brows: { Brow_Up_R: 1.3, Brow_Down_L: 0.8 }, mouth: { Mouth_Pero: 1 }, blush: 0.3, in: 0.2, out: 0.5, light: 'smug', vrm: { happy: 0.6 } },
  pout: { eyes: { Eye_Jito: 0.6, Eye_Tsuri: 0.5 }, lid: 0.18, brows: { Brow_Anger: 1.3, Brow_Down: 0.8 }, mouth: { 'Mouth_Λ': 1.8 }, line: [-1.3, 0, 0], puff: 0.7, blush: 0.6, in: 0.25, out: 0.7, vrm: { angry: 0.6 } },
  angry: { eyes: { Eye_Tsuri: 1.4, Eye_Jito: 0.4, Eye_Small: 0.25 }, brows: { Brow_Anger: 1.9, Brow_Down: 1.4 }, mouth: { Mouth_Hawawa: 1.2 }, in: 0.15, out: 0.7, vrm: { angry: 1 } },
  shy: { eyes: { Eye_Tare: 0.9, Eye_Jito: 0.3, Eye_Teary: 0.6 }, lid: 0.15, brows: { Brow_Sad: 1.3, Brow_Up: 0.4 }, mouth: { Mouth_H: 1 }, line: [0, 0, 1], blush: 1, in: 0.3, out: 0.9, vrm: { sad: 0.35 } },
  love: { eyes: { Option_Heart: 1, Eye_Big: 0.8, Eye_Open: 0.6 }, brows: { Brow_Up: 1.3, Brow_Sad: 0.4 }, mouth: { 'えー': 0.85 }, blush: 0.9, in: 0.3, out: 0.8, slow: 1, vrm: { happy: 0.8 } },
  surprised: { eyes: { Eye_Open: 1.5, Eye_Small: 0.3 }, brows: { Brow_Surprised: 1, Brow_Up: 1.2 }, mouth: { Mouth_o: 1.1 }, in: 0.12, out: 0.45, vrm: { surprised: 1 } },
  shocked: { eyes: { Eye_Open: 1.6, Eye_Small: 1, Eye_Highlight_x: 1 }, brows: { Brow_Sad: 1.2, Brow_Up: 1.6 }, mouth: { Mouth_Hawawa: 1.5 }, sweat: 1, in: 0.1, out: 0.6, vrm: { surprised: 1 } },
  worried: { eyes: { Eye_Tare: 0.8, Eye_Small: 0.2 }, brows: { Brow_Sad: 1.7, Brow_Up: 0.6 }, mouth: { 'Mouth_Λ': 1.4 }, line: [-0.4, 0, 0.8], sweat: 1, in: 0.3, out: 0.7, vrm: { sad: 0.6 } },
  sad: { eyes: { Eye_Tare: 1.1, Eye_Teary: 1, Eye_Highlight_Small: 0.6 }, lid: 0.3, brows: { Brow_Sad: 2 }, mouth: { 'Mouth_Λ': 1.8 }, line: [-1.2, 0, 0], in: 0.4, out: 1, vrm: { sad: 1 } },
  crying: { eyes: { Eye_Nagomi: 1 }, brows: { Brow_Sad: 2.1, Brow_Up: 0.3 }, mouth: { Mouth_Hawawa: 1.2 }, tears: 1, blush: 0.5, in: 0.35, out: 1, light: 'sad', vrm: { sad: 1 } },
  bored: { eyes: { Eye_Jito: 1 }, lid: 0.42, brows: { Brow_Parallel: 1, Brow_Down: 1.2 }, mouth: { Mouth_H: 0.7 }, line: [-0.25, -0.35, 0], in: 0.4, out: 0.7, slow: 1, vrm: {} },
  sleepy: { eyes: { Eye_Tare: 0.8, Eye_Jito: 0.4 }, lid: 0.62, brows: { Brow_Up: 0.9, Brow_Sad: 0.7 }, mouth: { 'Mouth_○': 1.2 }, in: 0.4, out: 0.9, slow: 1, vrm: {} },
  relaxed: { eyes: { Eye_Tare: 0.6, Eye_Under_Up: 0.4 }, lid: 0.3, brows: { Brow_Up: 0.6, Brow_Anger: 0.2 }, mouth: { Mouth_V: 1.6 }, line: [0.9, 0, 0], blush: 0.2, in: 0.4, out: 0.9, slow: 1, vrm: { happy: 0.35 } },
};
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
// how much of a face a level shows: also a light mood is to be seen
const shown = (level) => (level <= 0 ? 0 : Math.min(1, level) ** 0.55);

export class Face {
  constructor(vrm, blush) {
    this.vrm = vrm; this.blush = blush; this.w = {}; this.mouthOf = null; this.mouthW = 0; this.lipsW = 0; this.slow = false; this.busy = false;
    this.px = 170;                                     // pixels per metre on the screen: small, she is drawn bolder
    this.meshes = []; this.out = new Map(); this.set = new Set(); this.brow = null;
    const em = vrm.expressionManager;
    vrm.scene.traverse((o) => { if (o.morphTargetDictionary && 'Eye_Jito' in o.morphTargetDictionary && 'Brow_x' in o.morphTargetDictionary) this.meshes.push(o); });
    this.own = !!(em && this.meshes.length);
    if (!this.own) return;
    this._brows(); this._line();
    const ap = vrm.lookAt?.applier;                    // her eyes hardly moved: 14 degrees asked for turned them 1.5
    for (const [k, out] of [['rangeMapHorizontalInner', 20], ['rangeMapHorizontalOuter', 20], ['rangeMapVerticalDown', 14], ['rangeMapVerticalUp', 12]]) if (ap?.[k]) { ap[k].inputMaxValue = 18; ap[k].outputScale = out; }
    // the manager clears its shapes and sets them again with each vrm.update(): this one, added last, puts ours on top
    const e = new VRMExpression('alice_face'); e.weight = 1;
    e.addBind({ applyWeight: () => this._apply(1), clearAppliedWeight: () => this._apply(0) });
    em.registerExpression(e);
  }
  // her eyebrows once more: the same triangles, thicker, in the colour of her lashes, a little nearer to you than her fringe
  _brows() {
    for (const m of this.meshes) {
      const d = m.geometry.morphAttributes.position?.[m.morphTargetDictionary.Brow_x], ix = m.geometry.index; if (!d || !ix) continue;
      const is = new Set(), tri = [];
      for (let i = 0; i < d.count; i++) if (Math.abs(d.getX(i)) + Math.abs(d.getY(i)) + Math.abs(d.getZ(i)) > 1e-5) is.add(i);
      for (let i = 0; i < ix.count; i += 3) { const t = [ix.getX(i), ix.getX(i + 1), ix.getX(i + 2)]; if (t.every((v) => is.has(v))) tri.push(...t); }
      if (!tri.length) continue;
      const g = new THREE.BufferGeometry(); Object.assign(g.attributes, m.geometry.attributes); g.morphAttributes = { position: m.geometry.morphAttributes.position }; g.morphTargetsRelative = true; g.setIndex(tri);
      const mat = new THREE.MeshBasicMaterial({ color: 0x6b4a5c, side: THREE.DoubleSide, toneMapped: false, polygonOffset: true, polygonOffsetFactor: 0, polygonOffsetUnits: -30000 });
      const b = new THREE.SkinnedMesh(g, mat); b.bind(m.skeleton, m.bindMatrix); b.name = 'alice_brows'; b.frustumCulled = false; b.renderOrder = 9;
      b.morphTargetDictionary = m.morphTargetDictionary; b.morphTargetInfluences = new Array(m.morphTargetInfluences.length).fill(0);
      m.parent.add(b); b.position.copy(m.position); b.quaternion.copy(m.quaternion); b.scale.copy(m.scale);
      this.brow = b; return;
    }
  }
  // the line of her mouth, for when she is small (her own is a hair's breadth there)
  _line() {
    const m = this.meshes[0], d = m.geometry.morphAttributes.position?.[m.morphTargetDictionary.Mouth_V], head = this.vrm.humanoid.getRawBoneNode('head'); if (!d || !head) return;
    const box = new THREE.Box3(), at = new THREE.Vector3();
    for (let i = 0; i < d.count; i++) if (Math.abs(d.getY(i)) > 6e-4) box.expandByPoint(m.localToWorld(m.getVertexPosition(i, at)));
    if (box.isEmpty()) return;
    const g = new THREE.PlaneGeometry(1, 1, 14, 1), mat = new THREE.MeshBasicMaterial({ color: 0x9c4a55, transparent: true, opacity: 0, side: THREE.DoubleSide, toneMapped: false, depthWrite: false, polygonOffset: true, polygonOffsetFactor: 0, polygonOffsetUnits: -6000 });
    const l = new THREE.Mesh(g, mat); box.getCenter(l.position); l.position.z = box.max.z; l.scale.setScalar((box.max.x - box.min.x) * 0.95);
    l.frustumCulled = false; l.visible = false; l.renderOrder = 8; head.attach(l); this.line = l; this.lineKey = '';
  }
  _draw(shape, w, bold) {
    const l = this.line, a = clamp((bold - 0.6) / 0.4, 0, 1) * w; if (!l) return;
    l.visible = a > 0.02; if (!l.visible) return;
    l.material.opacity = Math.min(1, a * 1.3);
    const [c, tilt, wave] = shape.map((v) => v * w), key = `${c.toFixed(2)} ${tilt.toFixed(2)} ${wave.toFixed(2)} ${bold.toFixed(1)}`; if (key === this.lineKey) return;
    this.lineKey = key; const p = l.geometry.attributes.position, n = p.count / 2;
    for (let i = 0; i < n; i++) {
      const x = i / (n - 1) - 0.5, y = c * (x * x * 4 - 0.4) * 0.17 + tilt * x * 0.28 + wave * Math.sin(x * 4 * Math.PI) * 0.07, t = (0.02 + 0.04 * bold) * (1 - 1.6 * x * x);
      p.setY(i, y + t); p.setY(i + n, y - t);
    }
    p.needsUpdate = true;
  }
  _apply(on) {
    for (const m of this.meshes) {
      const I = m.morphTargetInfluences, D = m.morphTargetDictionary;
      if (!on) for (const n of this.set) I[D[n]] = 0;
      else for (const [n, v] of this.out) if (n in D) { I[D[n]] += v; this.set.add(n); }
    }
  }

  // o: { name, level (the face she should have), blink 0..1, lips { aa.. } or null, look { x, y } -1..1 (where her eyes are; y > 0: up), brow 0..1 (a small lift) }
  update(dt, o) {
    const light = o.level < 0.7 && FACES[o.name]?.light, want = light || (FACES[o.name] ? o.name : null), level = want ? shown(o.level) : 0;
    if (want) this.w[want] ??= 0;
    let sum = 0, busy = false; this.slow = !!FACES[want]?.slow;
    for (const n in this.w) {
      const to = n === want ? level : 0, F = FACES[n], rate = 3 / (to > this.w[n] ? F.in : F.out);        // (3 time constants: 95%)
      this.w[n] += (to - this.w[n]) * (1 - Math.exp(-dt * rate));
      if (Math.abs(this.w[n] - to) < 0.01) { this.w[n] = to; if (!to) delete this.w[n]; } else busy = true;
      sum += this.w[n] || 0;
    }
    const k = sum > 1 ? 1 / sum : 1;                    // (while one goes and one comes: never more than one whole face)
    // one mouth at a time: the old one closes before the new one opens; while she speaks her lips have it
    const speaks = o.lips ? 1 : 0; this.lipsW += clamp(speaks - this.lipsW, -dt / 0.2, dt / 0.08);
    const mTo = this.mouthOf === want ? level : 0, had = this.mouthW;
    this.mouthW += (mTo - this.mouthW) * (1 - Math.exp(-dt * (mTo > had ? 3 / (FACES[want]?.in || 0.3) : 18)));
    if (Math.abs(this.mouthW - mTo) < 0.03) { this.mouthW = mTo; if (this.mouthOf !== want) this.mouthOf = want; }
    this.busy = busy || this.mouthW !== (want ? level : 0) || Math.abs(this.lipsW - speaks) > 0.01;

    let blush = 0, tears = 0, sweat = 0, lid = 0;
    let shut = 0; for (const n in this.w) shut += this.w[n] * k * Math.max(FACES[n].eyes.Eye_Smile || 0, FACES[n].eyes.Eye_Nagomi || 0);
    const blink = o.blink * (1 - clamp(shut, 0, 1)), out = this.out, open = 1 - blink, bold = clamp(300 / this.px, 0.5, 1.6), vrm = {};
    out.clear();
    const add = (n, v) => { if (v) out.set(n, (out.get(n) || 0) + v); };
    for (const n in this.w) {
      const F = FACES[n], w = this.w[n] * k;
      for (const s in F.eyes) add(s, F.eyes[s] * w * open);
      for (const s in F.brows) add(s, F.brows[s] * w);
      if (F.puff) add('CheekPuff', F.puff * w);
      lid += (F.lid || 0) * w; blush += (F.blush || 0) * w; tears += (F.tears || 0) * w; sweat += (F.sweat || 0) * w;
      for (const s in F.vrm) vrm[s] = (vrm[s] || 0) + F.vrm[s] * w;
    }
    const F = FACES[this.mouthOf], mouth = this.mouthW * (1 - 0.9 * this.lipsW);
    const drawn = this.line && F?.line ? clamp((bold - 0.6) / 0.4, 0, 1) : 0;          // (small: the drawn line instead of her own)
    for (const s in F?.mouth) add(s, F.mouth[s] * mouth * (1 - drawn));
    this._draw(F?.line || [0, 0, 0], F?.line ? mouth : 0, bold);
    this.blush?.mood(blush, tears, sweat);
    if (!this.own) { const em = this.vrm.expressionManager; for (const n of ['happy', 'surprised', 'relaxed', 'angry', 'sad']) em?.setValue(n, vrm[n] || 0); em?.setValue('blink', Math.max(o.blink, vrm.sad ? 0 : lid * 0.8)); return; }
    // her lids go with her eyes; a smile with closed eyes needs no more
    const closed = clamp((out.get('Eye_Smile') || 0) + (out.get('Eye_Nagomi') || 0), 0, 1), y = o.look?.y || 0;
    add('Eye_Close', blink + open * (1 - closed) * clamp(lid + Math.max(0, -y) * 0.28, 0, 0.8));
    if (y > 0) add('Eye_Open', y * 0.5 * open * (1 - closed));
    add('Brow_Anger', 0.35 * (1 - Math.min(1, sum))); add('Brow_Up', 0.3 * (1 - Math.min(1, sum)));       // (at rest they hang a little, and small that looks worried)
    add('Brow_Up', (o.brow || 0) * 0.8 + y * 0.25);
    if (this.brow) {
      const b = this.brow; b.morphTargetInfluences.fill(0);
      for (const [n, v] of out) if (n.startsWith('Brow_')) b.morphTargetInfluences[b.morphTargetDictionary[n]] = v;
      b.morphTargetInfluences[b.morphTargetDictionary.Brow_Thick] = 0.1 + 2.7 * bold;
      out.set('Brow_x', 1);
    }
  }
}
