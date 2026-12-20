// Edges: hanging from a window top (or the bar), and the moves that start or end there, put together so that
// every step starts in the pose the previous one ended in and her hands stay on the edge.
//
// - Contacts: each frame, after the clip has posed her, she is moved so a contact point of this pose sits where
//   it belongs: her knuckles (middle-finger bases) on the edge while she holds it, her soles on the top once her
//   feet are up there. Blending between the two contacts keeps every step continuous. Per-hand arm IK then
//   puts each hand exactly where it gripped (no sliding along the edge, both hands on it). Grip spots are kept
//   in her own frame (how far to *her* left or right of the middle), so they turn with her: she often grabs an
//   edge facing you and then turns her back, and her left hand has to stay her left hand.
// - Pull-ups (body state 'pull'): a sequence of clips, each played once and held on its last frame while the
//   next cross-fades in:
//     side (after climbing a window side, side-on): braced hang -> pull up to a crouch -> stand up
//     front (hanging in front of a window, back to you): a free-hang climb onto the top, or braced like the side
//     drop: push off the wall (the braced drop clip) until the hands let go, then she falls and lands
//   The clips keep their own root motion here; the contacts turn it into her position on screen. At the end the
//   physics position is set to where her feet are drawn, and what is left over eases out (body.lag), so nothing
//   jumps when the sequence hands over to standing.
import * as THREE from 'three';
import { twoBone, ARM } from './ik.js';

const GRIP_UP = 0.012;            // knuckles this far above a window's top edge (metres): fingers over it
const HOOK = 0.018;               // a bar is gripped from below: only the fingertips reach over its lower edge, by this much
const FINGER = 0.009;             // half a finger's thickness (metres)
const TIPS = ['Index', 'Middle', 'Ring', 'Little'].flatMap((f) => ['Proximal', 'Intermediate', 'Distal'].map((j) => f + j));
const SHOULDER_LIFT = 0.14;       // shoulders raised a little while she holds on (radians)
const SIDES = ['left', 'right'];
const smooth = (t) => (t <= 0 ? 0 : t >= 1 ? 1 : t * t * (3 - 2 * t));
// critically damped spring toward `to` (k: stiffness, 1/s): [value, velocity] after dt, clamped to 0..1
function spring(x, v, to, k, dt) {
  const n = Math.max(1, Math.ceil(dt / (1 / 120))), h = dt / n;
  for (let i = 0; i < n; i++) { v += (k * k * (to - x) - 2 * k * v) * h; x += v * h; }
  if (Math.abs(to - x) < 0.002 && Math.abs(v) < 0.02) return [to, 0];
  return [Math.max(0, Math.min(1, x)), v];
}
const _v = new THREE.Vector3(), _g = new THREE.Vector3(), _k = new THREE.Vector3(), _h = new THREE.Vector3(), _hint = new THREE.Vector3(),
  _s = new THREE.Vector3(), _hq = new THREE.Quaternion(), _pq = new THREE.Quaternion();

export class Ledge {
  // ctx: { av(), anim(), body, ppm(), world, settings(), log(kind, data) }
  constructor(ctx) {
    this.c = ctx;
    this.wH = 0;                  // weight of the hands-on-the-edge contact
    this.wF = 0;                  // weight of the feet-on-the-top contact (blends from the hands)
    this.edge = 0;                // the edge's y (screen px)
    this.seq = null;              // running pull sequence {kind, steps, i, t}
    this.grip = null;             // per hand: how far to her left of the grip's middle its knuckles are (metres)
    this.up = { left: GRIP_UP, right: GRIP_UP };   // where each hand's knuckles go, above the edge (metres)
    this.under = 0; this.underV = 0;               // 1: holding a bar's lower edge, 0: a window's top (eased)
    this.lockX = null;            // feet contact x (screen px)
    this.gap = null;              // (tests) knuckles' distance from the edge before the fix, px
    this.prevSole = null;
  }

  get av() { return this.c.av(); }
  get anim() { return this.c.anim(); }

  // --- points on her pose (screen px) ---
  // a hand's knuckle (the hand bone if a model has no finger bones)
  knuckle(s) { const h = this.av.vrm.humanoid; return h.getNormalizedBoneNode(s + 'MiddleProximal') || h.getNormalizedBoneNode(s + 'Hand'); }
  // knuckle midpoint
  knuckles(out) {
    let n = 0; out.set(0, 0, 0);
    for (const s of SIDES) {
      const b = this.knuckle(s);
      if (!b) continue; b.getWorldPosition(_v); out.add(_v); n++;
    }
    return n ? out.multiplyScalar(1 / n) : null;
  }
  // How high each hand's knuckles go: over a window's top edge, or below a bar's lower edge so that only the tips
  // of her fingers hook over it (how far they reach up depends on the clip's hand and the model).
  updateUp(dt, p) {
    const h = this.av.vrm.humanoid, to = p?.ledge ? 1 : 0;
    if (this.wH < 0.05) { this.under = to; this.underV = 0; } else [this.under, this.underV] = spring(this.under, this.underV, to, 14, dt);
    for (const s of SIDES) {
      const k = this.knuckle(s); if (!k) continue;
      let top = 0;
      if (this.under > 0) {
        k.getWorldPosition(_k);
        for (const t of TIPS) { const b = h.getNormalizedBoneNode(s + t); if (b) top = Math.max(top, b.getWorldPosition(_v).y - _k.y); }
        top += FINGER;
      }
      this.up[s] = GRIP_UP + (HOOK - top - GRIP_UP) * this.under;
    }
  }
  get upMid() { return (this.up.left + this.up.right) / 2; }

  // Where each hand holds on, in her frame. While the hang fades in (and she turns) it is where the clip puts the
  // hand; then it stays, so the hands don't slide along the edge. Always on the hand's own side, and at least as
  // far apart as her shoulders (some clips hold the hands close together).
  updateGrip(g, loopW) {
    const a = this.anim, h = this.av.vrm.humanoid, G = this.grip ||= { left: null, right: null, loop: null, set: false };
    if (G.loop !== a.loop) { G.loop = a.loop; G.set = false; }
    if (G.set) return;
    const c = Math.cos(this.av.root.rotation.y), sn = Math.sin(this.av.root.rotation.y);
    const ul = h.getNormalizedBoneNode('leftUpperArm'), ur = h.getNormalizedBoneNode('rightUpperArm');
    const min = ul && ur ? ul.getWorldPosition(_k).distanceTo(ur.getWorldPosition(_h)) * 0.5 : 0.08;
    for (const s of SIDES) {
      const k = this.knuckle(s); if (!k) continue;
      k.getWorldPosition(_k).sub(g);
      const own = s === 'left' ? 1 : -1, lat = _k.x * c - _k.z * sn;      // her left is +x when she faces you
      G[s] = own * Math.max(min, own * lat);
    }
    G.set = loopW > 0.99 && Math.abs(a.yaw - (a.yawTarget ?? a.yaw)) < 0.02;
  }
  // world x of a hand's grip spot when the middle of the grip is at x (metres)
  gripX(s, x) { return x + (this.grip?.[s] ?? 0) * Math.cos(this.av.root.rotation.y); }
  // soles: [mid x, lowest y] in world metres
  soles() {
    const h = this.av.vrm.humanoid, ankle = this.anim.restAnkle || 0.07;
    let x = 0, n = 0, low = Infinity;
    for (const b of ['leftFoot', 'rightFoot']) {
      const node = h.getNormalizedBoneNode(b); if (!node) continue;
      node.getWorldPosition(_v); x += _v.x; n++; low = Math.min(low, _v.y - ankle);
    }
    return n ? [x / n, low] : null;
  }

  // --- which clip plays (main asks; null = its own choice) ---
  loopFor(state) {
    const b = this.c.body;
    if (state === 'hang') return b.hangSide && this.anim.has('hang_braced') ? 'hang_braced' : 'hang';
    if (state === 'pull') return this.seq?.steps[this.seq.i]?.name ?? (b.hangSide ? 'hang_braced' : 'hang');
    if (state === 'climb' && b.climbDir > 0) {
      const m = b.wall?.mode;
      if (m === 'slide') return b.wall?.face ? 'hang' : this.anim.has('slide') ? 'slide' : 'hang_braced';
      return this.anim.has('climb_down') ? 'climb_down' : this.anim.has('slide') ? 'slide' : 'climb';
    }
    return null;
  }
  fadeFor(state) { return state === 'pull' ? this.seq?.steps[this.seq.i]?.fade ?? 0.25 : 0.3; }
  get holdStep() { return this.c.body.state === 'pull' && !!this.seq; }

  // --- sequences ---
  startSeq() {
    const b = this.c.body, a = this.anim, kind = b.pull?.kind, S = this.c.settings();
    const steps = [];
    const braced = () => {
      if (a.has('hang_braced')) steps.push({ name: 'hang_braced', fade: 0.3, hold: 0.35, feet: false });
      steps.push({ name: 'pull_up', fade: 0.2, pull: true }, { name: 'crouch_up', fade: 0.22, feetOnly: true });
    };
    if (kind === 'drop') {
      if (a.has('drop')) steps.push({ name: 'drop', fade: 0.25, drop: true });
    } else if (kind === 'front') {
      // automatic: braced (feet on the window under her) on a window top, a free-hang climb where there is
      // nothing under the edge to put her feet on
      const p = b.plat(b.platform), wallUnder = p && !p.ledge && (p.wy2 ?? p.y) > p.y + this.c.H() * 0.6;
      const style = S.avatar.pull_up || (wallUnder ? 'braced' : 'free');
      if (style === 'free' && a.has('pull_free')) steps.push({ name: 'pull_free', fade: 0.25, pull: true });
      else braced();
    } else braced();
    this.seq = { kind, steps, i: 0, t: 0 };
    this.lockX = null;
    this.c.log('ledge', { seq: kind, steps: steps.map((s) => s.name) });
  }

  // Advance the sequence: returns the loop to play now (main plays it, held on its last frame).
  stepSeq(dt) {
    const b = this.c.body, s = this.seq, a = this.anim;
    if (b.state !== 'pull') { this.seq = null; return; }
    if (!s || s.kind !== b.pull?.kind) this.startSeq();
    const q = this.seq, st = q.steps[q.i];
    if (!st) { this.finish(); return; }
    q.t += dt;
    if (a.loopName !== st.name) return;                  // main switches to it this frame
    const left = a.loopLeft, clipT = a.loopTime, v = a.loop?.v;
    if (st.hold !== undefined) { if (q.t >= st.hold + st.fade) this.next(); return; }
    if (st.drop && clipT >= (v?.tRelease ?? 0.6)) { this.release(); return; }
    // the next step starts while this one fades out over its last frames
    const nextFade = q.steps[q.i + 1]?.fade ?? 0.25;
    if (left <= nextFade) this.next();
  }
  next() {
    const q = this.seq; q.i++; q.t = 0;
    if (q.i >= q.steps.length) this.finish();
  }

  // The pull-up is over: she stands (or sits / lies) on the top where her feet are. Her feet stay exactly
  // there (the feet contact goes on) until the clips that carried her up have faded out, then it lets go
  // slowly: the cross-fade to standing moves her body over her feet, never her feet.
  finish() {
    const b = this.c.body, ppm = this.c.ppm();
    const x = this.lockX ?? this.drawn?.feetX ?? b.x;
    b.finishPull(x);
    // physics keeps her a little inside the top; if that moved her, she is drawn where she was and steps over
    if (Math.abs(b.x - x) > 0.5) { b.lag[0] += x - b.x; b.lagTau = 0.45; }
    this.after = { x: b.x, t: 0 };
    this.lockX = x;
    this.seq = null;
    this.c.log('ledge', { done: 'pull', x: Math.round(x), ppm: +ppm.toFixed(1) });
  }

  // The drop: her hands let go here. The drop clip plays in place, so she falls on from where she is drawn
  // (her drawn origin becomes her physics position: nothing jumps), pushed a little away from the wall.
  release() {
    const b = this.c.body, d = this.drawn;
    const x = d?.rootX ?? b.x, y = d?.rootY ?? b.y;
    b.dropFrom(x, y, -b.facing * this.c.H() * 0.6, 0);
    this.seq = null; this.lockX = null;
    this.wH = this.wF = this.vH = this.vF = 0;        // the contact offset is in her physics position now
    this.c.log('ledge', { done: 'drop', x: Math.round(x), y: Math.round(y) });
  }

  // Early in the frame (after physics, before main picks the clip and places her): advance the sequence. When
  // it ends, the hand-over to physics uses where she was drawn last frame (body.lag carries the difference).
  tick(dt) {
    const b = this.c.body;
    if (b.state === 'pull') this.stepSeq(dt); else if (this.seq) this.seq = null;
  }

  // --- per frame: the contact offset (screen px) for her drawn position (dx, dy = where the root is now) ---
  update(dt, dx, dy) {
    const b = this.c.body, a = this.anim, av = this.av, ppm = this.c.ppm(), H = this.c.world.h;
    const holding = b.state === 'hang' || b.state === 'pull';
    if (holding) {
      const p = b.plat(b.platform);
      if (p) {
        // a re-grip onto another edge (the bar showed or hid under her hands): her hands move there quickly
        // but smoothly (a spring on the offset); an edge that moves (a dragged window) is followed exactly
        if (this.edgePlat && this.edgePlat !== p.id && this.wH > 0.5) { this.edgeOff = (this.edgeOff || 0) + this.edge - p.y; this.edgeV = 0; }
        this.edgePlat = p.id;
        if (this.edgeOff) {
          this.edgeV = (this.edgeV || 0) + (196 * -this.edgeOff - 28 * (this.edgeV || 0)) * Math.min(dt, 0.05);
          this.edgeOff += this.edgeV * Math.min(dt, 0.05);
          if (Math.abs(this.edgeOff) < 0.2 && Math.abs(this.edgeV) < 2) this.edgeOff = 0;
        }
        this.edge = p.y + (this.edgeOff || 0);
      }
    } else this.edgePlat = null;
    // after a pull-up: the feet contact goes on (on the top, at her physics x: she may be carried by the window)
    // until the pull clips are gone, then it fades out
    const af = this.after;
    if (af && (b.state !== 'ground' || af.t > 4)) this.after = null;
    else if (af) {
      af.t += dt;
      const p = b.plat(b.platform); if (p) this.edge = p.y;
      this.lockX = b.x + b.lag[0];
    }
    // contact weights
    const q = this.seq, st = q?.steps[q.i], loopW = Math.min(1, a.loop?.w ?? 1);
    let hands = 0, feet = 0;
    let anchor = null;                    // a pull clip past its cross-fade: its own root motion, anchored (below)
    // Climbing down from a hang: her hands stay on the edge while the climbing clip fades in (physics waits,
    // wall.wait); then where she is drawn becomes her physics position, and the contact is done (nothing moves).
    const w = b.wall;
    if (b.state === 'climb' && b.climbDir > 0 && w && this.prev === 'hang' && !w.handed) {
      w.wait = w.wait ?? 0.3;
      if (w.wait > 0) { w.wait -= dt; hands = 1; }
      else {
        const o = this.lastOff || [0, 0];
        b.x += o[0]; b.y += o[1]; b.climbX = w.x = b.x;
        w.handed = true; this.wH = this.vH = 0; this.lastOff = null;
        this.c.log('ledge', { done: 'handover', off: o.map(Math.round) });
        return o;                         // (this frame was placed from her old physics position)
      }
    }
    if (b.state === 'hang') hands = a.loopName === this.loopFor('hang') ? loopW : 0;
    else if (b.state === 'pull' && st) {
      const v = a.loopName === st.name ? a.loop?.v : null, t = a.loopName === st.name ? a.loopTime : 0;
      if (st.feetOnly) { hands = 0; feet = 1; }
      else if (st.pull && v) {
        // the clip's hands hold the edge, then push on the top; her feet come up and land at tLand
        const tl = v.tLand ?? v.clip.duration;
        hands = 1 - smooth((t - tl) / 0.25);
        feet = smooth((t - tl + 0.05) / 0.2);
        if (t > st.fade + 0.02) anchor = { t, v, tl, st };
      } else hands = 1;
    } else if (this.after) {
      // hold the feet until only the standing loop is left, then let go over ~0.5 s
      const settled = a.layers.length === 1 && !a.shot;
      feet = settled ? 0 : 1;
      if (settled && this.wF < 0.01) this.after = null;
    }
    // hands onto the edge: at once when she catches it falling (the catch is the snap), quickly but smoothly
    // when she arrives there climbing (the climb clip's hands end near it, not on it)
    if (b.state !== this.prev && !(b.state === 'climb' && b.wall && !b.wall.handed && this.prev === 'hang')) {
      this.fromClimb = this.prev === 'climb' || (this.prev === 'hang' && this.fromClimb); this.prev = b.state;
    }
    // Weights move on a critically damped spring (they start and stop moving smoothly: an exponential fade
    // would start at full speed, and the offset it scales would kick her body); a catch snaps on at once.
    if (hands > this.wH && !this.fromClimb) { this.wH = hands; this.vH = 0; }
    else [this.wH, this.vH] = spring(this.wH, this.vH || 0, hands, 13, dt);
    if (feet > this.wF) { this.wF = feet; this.vF = 0; }
    else [this.wF, this.vF] = spring(this.wF, this.vF || 0, feet, this.after ? 8 : 13, dt);
    if (!holding && !this.after && !(w && w.wait > 0)) { this.wF = 0; this.lockX = null; if (this.wH < 0.01) { this.wH = 0; this.grip = null; this.gap = null; this.drawn = null; return null; } }
    const lift = SHOULDER_LIFT * this.wH * (1 - this.wF);
    if (lift > 0.002) { a.add('leftShoulder', 0, 0, lift); a.add('rightShoulder', 0, 0, -lift); }
    av.root.updateMatrixWorld(true);
    const g = this.knuckles(_g); if (!g) return null;
    if (this.wH > 0) this.updateGrip(g, loopW); else this.grip = null;
    this.updateUp(dt, b.plat(b.platform));
    const so = this.soles();
    const gx = g.x * ppm, gy = H - g.y * ppm;
    // where the knuckles go: front hang: centred on her (physics x); side: on the corner of the window
    const p = b.plat(b.platform);
    let ex = dx;
    if (b.state === 'hang' || b.state === 'pull') this.side = b.hangSide;          // (climbing down: the side she hung on)
    const side = b.state === 'climb' ? this.side || 0 : b.hangSide;
    if (side && p && p.wx1 !== undefined) ex = (side < 0 ? p.wx1 : p.wx2) - side * 0.015 * ppm;
    const ey = this.edge - this.upMid * ppm;
    this.gap = gy - ey;
    const oH = [(ex - gx), (ey - gy) - this.reachUp(g, (ex - gx) / ppm) * ppm];
    let ox = oH[0] * this.wH, oy = oH[1] * this.wH;
    // A pull clip, once it has faded in, is placed by one fixed offset (the hands-on-the-edge offset of the
    // frame it took over), so its root motion plays exactly as recorded and nothing fights it. The clip's own
    // ledge is not quite at our edge (it ends with her soles path.soleEnd above where her knuckles started), so
    // that difference is eased in on the way up, and from tLand her soles are put on the top exactly.
    if (anchor) {
      const st = anchor.st;
      if (!st.anchor) {
        // the offset that puts the clip's *first* knuckles on the edge (they have moved a little by now)
        const d = this.knuckleMoved(anchor.v, anchor.t);
        st.anchor = { ox: oH[0] + (d ? d[0] : 0), oy: oH[1] + (d ? d[1] : 0), t: anchor.t, up: this.upMid };
        // (what that differs from where she was placed up to now eases out: switching at once popped her hips)
        const l = this.lastOff || [st.anchor.ox, st.anchor.oy];
        st.anchor.from = [l[0] - st.anchor.ox, l[1] - st.anchor.oy];
      }
      const A = st.anchor, sEnd = anchor.v.path?.soleEnd ?? 0;
      const corr = (sEnd + A.up) * ppm * smooth((anchor.t - A.t) / Math.max(0.1, anchor.tl - A.t));
      const e = 1 - smooth((anchor.t - A.t) / 0.35);
      ox = A.ox + A.from[0] * e; oy = A.oy + corr + A.from[1] * e;
      this.handsY = true;                 // the arm IK keeps the hands on the edge's height, where the clip puts them
    } else this.handsY = false;
    if (so && this.wF > 0) {
      const fx = so[0] * ppm, fy = H - so[1] * ppm;
      // while the pull clip still moves her, her feet go where it takes them (sideways); once she stands on them
      // (crouch_up, then standing), they stay where they are
      const locked = st?.feetOnly || this.after;
      if (locked && this.lockX === null) this.lockX = this.drawn?.feetX ?? fx + ox;
      const oF = [locked ? this.lockX - fx : ox, this.edge - fy];
      const k = this.wF, kh = 1 - k;
      if (anchor) { ox = ox * kh + oF[0] * k; oy = oy * kh + oF[1] * k; }
      else { ox = oH[0] * this.wH * kh + oF[0] * k; oy = oH[1] * this.wH * kh + oF[1] * k; }
    }
    // remember where things are drawn (the hand-overs at the end of a sequence use them)
    const feetX = so ? so[0] * ppm + ox : dx + ox, soleY = so ? H - so[1] * ppm + oy : dy + oy;
    const d = this.drawn || {};
    if (d.soleY !== undefined && dt > 0) { d.vx = (feetX - d.feetX) / dt; d.vy = (soleY - d.soleY) / dt; }
    d.feetX = feetX; d.soleY = soleY; d.rootX = dx + ox; d.rootY = dy + oy;
    this.drawn = d;
    this.lastOff = [ox, oy];
    // learn the hang reach from the picture (origin to knuckles), so physics and the next frames agree
    if (b.state === 'hang' && this.wH > 0.9) {
      const reach = (av.root.position.y - g.y) * -ppm + this.upMid * ppm;
      if (reach > this.c.H() * 0.5 && reach < this.c.H() * 1.6) b.hangReach += (reach - b.hangReach) * Math.min(1, dt * 4);
    }
    return [ox, oy];
  }

  // How much higher she has to hang (metres) for both arms to reach their grip spots: the clip may hold one hand
  // lower than the other with its arm already straight. g: the knuckles' middle, dx: where it will be moved to.
  reachUp(g, dx) {
    const h = this.av.vrm.humanoid; let up = 0;
    for (const s of SIDES) {
      const k = this.knuckle(s), [u, l, e] = ARM[s].map((b) => h.getNormalizedBoneNode(b));
      if (!k || !u || !l || !e) continue;
      k.getWorldPosition(_k); e.getWorldPosition(_h); u.getWorldPosition(_s);
      const L = (l.position.length() + e.position.length()) * u.getWorldScale(_v).x * 0.99;
      // the wrist's target against the shoulder, once she has been moved (the hand keeps its turn)
      const tx = this.gripX(s, g.x) - _k.x + _h.x - _s.x, ty = g.y + this.up[s] - this.upMid - _k.y + _h.y - _s.y, tz = _h.z - _s.z;
      const flat = tx * tx + tz * tz;
      up = Math.max(up, ty - Math.sqrt(Math.max(0, L * L - flat)));
    }
    return up;
  }

  // How far (screen px) the clip's knuckles have moved from its first frame by clip time t, as drawn now.
  knuckleMoved(v, t) {
    const P = v?.gPath; if (!P) return null;
    const n = P.length / 3 - 1, f = Math.max(0, Math.min(n, t / v.gStep)), i = Math.min(n - 1, Math.floor(f)), u = f - i;
    const sc = this.av.vrm.scene;
    _v.set(P[i * 3] + (P[i * 3 + 3] - P[i * 3]) * u, P[i * 3 + 1] + (P[i * 3 + 4] - P[i * 3 + 1]) * u, P[i * 3 + 2] + (P[i * 3 + 5] - P[i * 3 + 2]) * u);
    sc.localToWorld(_v); sc.localToWorld(_k.set(0, 0, 0)); _v.sub(_k);
    const ppm = this.c.ppm();
    return [_v.x * ppm, -_v.y * ppm];
  }

  // After the final placement (and before three-vrm copies the pose to the model and updates the springs): each
  // hand onto its own grip spot on the edge (arm IK, elbows back and down), weighted. The hand keeps the turn the
  // clip gives it, so its knuckles land exactly on the spot.
  handsIK() {
    const w = this.wH * (1 - this.wF * 0.6);
    if (w < 0.02 || !this.grip) return;
    const av = this.av, h = av.vrm.humanoid, ppm = this.c.ppm(), H = this.c.world.h;
    av.root.updateMatrixWorld(true);
    const g = this.knuckles(_g); if (!g) return;
    const gx = g.x, ey = (H - this.edge) / ppm;              // the grip's middle, the height of the edge
    for (const s of SIDES) {
      const k = this.knuckle(s), hand = h.getNormalizedBoneNode(s + 'Hand'); if (!k || !hand) continue;
      k.getWorldPosition(_k); hand.getWorldPosition(_h); hand.getWorldQuaternion(_hq);
      // (a pull clip that is placed by its own root motion: only onto the edge's height, where the clip has it)
      _v.set(this.handsY ? _k.x : this.gripX(s, gx), ey + this.up[s], _k.z).sub(_k).add(_h);
      _hint.set(s === 'left' ? 0.4 : -0.4, -1, -0.6).applyQuaternion(av.root.quaternion);
      twoBone(h, ARM[s], _v, _hint, w);
      hand.parent.getWorldQuaternion(_pq);
      hand.quaternion.copy(_pq.invert().multiply(_hq));
      hand.updateMatrixWorld(true);
    }
  }
}
