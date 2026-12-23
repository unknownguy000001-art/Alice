// Her animation: Mixamo clips (or code-generated fallbacks) on one AnimationMixer, cross-faded.
//
// - A *loop* state (idle, walk, sit, ...) plays continuously; play(name) cross-fades to another.
// - A *one-shot* (land, poke, sit_down, gesture, ...) plays once over the loop and fades back out;
//   `then` switches the loop underneath it, so e.g. sit_down ends in the sit loop.
// - Weights are normalized every frame, so a fade never blends toward the T-pose.
// - rest(true) slows the loop to a stop (a held frame) for the cheap low-fps rest mode, with a little
//   breathing added on top; rest(false) lets it run again.
// - Life layer: loops with several variants (idle, sit, sit_floor) change variant every 10-25 s with a
//   slow blend, so the idle never repeats or freezes (liveliness > 0); look-at (head, neck, upper body and
//   eyes turn toward a target, e.g. the cursor); a sway spring (the body leans against acceleration and
//   the arms lag, which also moves hair and skirt springs); a face layer (expressions per state).
// - Small additive layers after the mixer: breathing at rest, the held swing, a sleepy head.
// - Interruptions (grabbed mid-walk, poked during a clip, a fall out of a climb): dead blending. The old clips stop
//   at once; the pose she had goes on by itself, at the speed every bone had, slowing down, while the new clip
//   takes over. A cross-fade would keep playing the thing that was just interrupted.
// - Expressions, blinks and her body yaw (side-on while walking or climbing) are handled here too.
import * as THREE from 'three';
import { loadSource, retarget, placeClip } from './clips.js';
import { bake, POSES } from './procedural.js';
import { measureWalk } from './gait.js';

const smooth = (t) => t * t * (3 - 2 * t);
// loops that change variant now and then
const CYCLE = new Set(['idle', 'sit', 'sit_floor', 'lie', 'lean', 'held', 'float', 'dance', 'big', 'saver']);
// fallback when a state has neither a clip nor a pose of its own
const FALLBACK = { land_hard: 'land', gesture: null, sit_down: null, stand_up: null, floor_stand_up: null, floor_sit_down: null,
  fly: 'float', sleep_sit: 'sit_floor', sleep_lie: 'sit_floor', poke_annoyed: 'poke', emote: 'gesture', greet: null,
  sit_gesture: null, pull_up: null, headpat: 'poke', lean: 'idle', peek_left: 'idle', peek_right: 'idle', lie: 'sit_floor',
  hover: null, fly_land: null, dance: null };
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));

// Dead blending (the idea: Daniel Holden, theorangeduck.com/page/dead-blending), on the normalized bones.
const LN2 = Math.LN2, SPIN_MAX = 12;          // rad/s: the fastest a bone goes on
const _dv = new THREE.Vector3(), _dq = new THREE.Quaternion(), _dq2 = new THREE.Quaternion();
// rotation q as axis * angle (the short way round), into v; and back
function toVec(q, v) {
  const s = q.w < 0 ? -1 : 1, l = Math.hypot(q.x, q.y, q.z), a = l > 1e-7 ? 2 * Math.atan2(l, q.w * s) * s / l : 2 * s;
  return v.set(q.x * a, q.y * a, q.z * a);
}
function toQuat(x, y, z, q) {
  const a = Math.hypot(x, y, z), k = a > 1e-7 ? Math.sin(a / 2) / a : 0.5;
  return q.set(x * k, y * k, z * k, Math.cos(a / 2));
}
// how fast a speed dies down (1/s): a half-life of half the time it would need to the new pose, so moving toward it
// goes on for long and moving away from it stops almost at once
const decay = (diff, vel) => LN2 / clamp(Math.abs(vel) > 1e-4 ? 0.5 * diff / vel : 0.4, 0.07, 0.4);
const coast = (vel, k, t) => vel / k * (1 - Math.exp(-k * t));

const _qI = new THREE.Quaternion(), _q = new THREE.Quaternion(), _e = new THREE.Euler(), _v = new THREE.Vector3(), _v2 = new THREE.Vector3();

// states she stands in: every clip of them is put on her own feet (clips.js placeClip), or she floats in one and sinks in the next
const UPRIGHT = /^(idle|greet|gesture|emote|poke|poke_annoyed|dance|shy|lean)(_m)?$/;

export class Animator {
  constructor(vrm, log = () => {}) {
    this.vrm = vrm;
    this.log = log;
    this.mixer = new THREE.AnimationMixer(vrm.scene);
    this.node = (b) => vrm.humanoid.getNormalizedBoneNode(b);
    this.variants = new Map();        // state -> [{clip, weight, real, speed, reverse}]
    for (const name of Object.keys(POSES)) this.variants.set(name, [{ clip: bake(name, vrm), weight: 1, real: false }]);
    this.layers = [];                 // {name, action, w, target, fade, once, def}
    this.loopName = null;
    this.shot = null;                 // the one-shot layer, if any
    this.timeScale = 1; this.scaleTarget = 1;
    this.walkPace = 1;
    this.t = 0;
    this.extra = { swing: 0, sleepy: 0, breath: 0, tired: 0, groove: 0 };
    this.metrics = {};
    // every bone: clean = the pose the clips gave it (what the mixer goes on from); out, prev = the pose after dead
    // blending, this frame's and the last one's, before anything is added on top (see update)
    this.bones = [];
    const copies = (v) => ({ clean: v.clone(), out: v.clone(), prev: v.clone(), from: v.clone(), vel: new THREE.Vector3(), k: new THREE.Vector3() });
    for (const b of Object.keys(vrm.humanoid.humanBones)) { const n = this.node(b); if (n) this.bones.push({ n, ...copies(n.quaternion) }); }
    this.hips = { n: this.node('hips'), ...copies(this.node('hips').position) };
    this.dead = null; this.deadBlend = true; this.frameDt = 0; this.gapNow = 0;
    this.moods = {};                  // name -> { v, at }: what events put on her face (touch, landing, ...)
    this.order = null;                // { name, v, at, until }: a mood somebody set (act.js set_mood); it wins over both others
    this.lips = null;                 // { aa, ih, ou, ee, oh } while her voice sounds (parts/voice.js)
    this.dart = { x: 0, y: 0, at: 0 }; this.lift = 0; this.liftTo = 0; this.liftAt = 0; this.blinkFor = 0.15;
    this.faceBase = {};               // per-state expression levels (face layer); moods add on top
    this.liveliness = 1;              // 0: old behaviour (the clip stops at rest); >0: clips keep playing and cycle
    this.cycleAt = 12;
    this.look = { yaw: 0, pitch: 0, w: 0 };     // current look offsets (radians) and weight, eased
    if (vrm.lookAt) vrm.lookAt.target = null;  // we set yaw/pitch ourselves
    this.blinkAt = 2; this.blinkT = -1;
    this.eyesClosed = 0;             // 0..1 target, eased (sleep)
    this.eyes = 0;
    this.yaw = 0; this.yawV = 0;
    this.measure();
    this.play('idle', 0);
  }

  // Load the clips listed in animations.json (`defs.states`), relative to `root` (URL ending in /).
  async load(defs, root) {
    const missing = [], loaded = [];
    await Promise.all(Object.entries(defs.states || {}).map(async ([state, list]) => {
      const out = [];
      for (const d of list || []) {
        try {
          const src = await loadSource(new URL(d.file, root).href);
          const clip = retarget(src, this.vrm, { from: d.from, to: d.to, inPlaceY: !!d.inPlaceY, inPlace: d.inPlace, name: `${state}:${d.file}` });
          const place = d.place || (UPRIGHT.test(state) && 'feet');
          if (place) placeClip(clip, this.vrm, place);
          const drift = clip.userData?.drift || [0, 0, 0], sp = d.speed ?? 1;
          out.push({ clip, weight: d.weight ?? 1, speed: sp, reverse: !!d.reverse, pingpong: !!d.pingpong, real: true,
            file: d.file, prefer: !!d.prefer, extra: !!d.extra, calm: !!d.calm, yaw: d.yaw, label: d.label, mood: d.mood,
            // how fast the clip itself travels when played (m/s): a climb moves her at this speed, so hands and
            // feet stay where they grip
            rate: Math.abs(drift[1]) / Math.max(0.05, clip.duration) * sp, rateX: Math.abs(drift[0]) / Math.max(0.05, clip.duration) * sp });
        } catch (e) { if (!d.optional) missing.push(`${state}: ${d.file} (${String(e?.message || e).slice(0, 80)})`); }
      }
      // preferred variants (the Mate Engine clips, when you have converted them) replace the others; the ones with a
      // label stay, for when you pick them in a menu (weight 0: never by themselves), and `extra` ones keep their weight
      const pref = out.some((v) => v.prefer);
      const use = pref ? out.filter((v) => v.prefer || v.label || v.extra) : out;
      if (pref) for (const v of use) if (!v.prefer && !v.extra) v.weight = 0;
      if (use.length) { this.variants.set(state, use); loaded.push(state); this.onLoaded?.(state); }
    }));
    this.measure();
    // restart whatever is playing with the real clip
    const loop = this.loopName; this.loopName = null; this.play(loop, 0.3);
    return { loaded: loaded.sort(), missing };
  }

  has(state) { return (this.variants.get(state) || []).some((v) => v.real); }

  // Always play this variant of a state (picked in a menu, by its label); '' = by weight again.
  // A playing loop of that state switches over at once. True if that changed anything (her measures, such as the
  // walking pace or the reach of a hang, belong to the clip: measure() again).
  force(state, label) {
    if (((this.forced ||= {})[state] || '') === (label || '')) return false;
    this.forced[state] = label || '';
    if (this.loopName === state) { const name = this.loopName; this.loopName = null; this.play(name, 0.4); }
    return true;
  }


  // style 'm' (masculine): a state's `<state>_m` variants (Mate Engine's husbando clips) replace its own
  list(state) { return (this.style === 'm' && this.variants.get(state + '_m')) || this.variants.get(state); }

  // match: prefer a variant whose file matches this RegExp, or the one with this label (if there is one)
  pick(state, match = null) {
    let list = this.list(state);
    const m = match && (list || []).filter((v) => typeof match === 'string' ? v.label === match : v.weight && match.test(v.file || ''));
    if (m?.length) return m[Math.floor(Math.random() * m.length)];
    if (!list?.length) {
      const fb = FALLBACK[state];
      if (fb === undefined || fb === null) return null;
      list = this.variants.get(fb);
      if (!list?.length) return null;
    }
    const quiet = this.calm && state === 'idle' && list.filter((v) => v.calm && v.weight);
    if (quiet?.length) return quiet[Math.floor(Math.random() * quiet.length)];
    const want = this.forced?.[state];
    if (want) { const v = list.find((x) => x.label === want); if (v) return v; }
    let r = Math.random() * list.reduce((s, v) => s + this.odds(v), 0);
    for (const v of list) { if (!v.weight) continue; r -= this.odds(v); if (r <= 0) return v; }
    return list.find((v) => v.weight) || list[list.length - 1];
  }
  // how likely a variant is now: some belong to a mood (this.mood, a face name)
  odds(v) { return v.weight * (v.mood ? (v.mood.includes(this.mood) ? 6 : 0.25) : 1); }

  duration(state) { const v = this.variants.get(state)?.[0]; return v ? v.clip.duration / (v.speed || 1) : 0; }
  // the variant this state would play now (a forced one if set), without picking at random
  peek(state) {
    const list = this.list(state); if (!list?.length) return null;
    const want = this.forced?.[state];
    return (want && list.find((x) => x.label === want)) || list.find((x) => x.weight) || list[0];
  }

  _layer(name, v, once, fade, hold = false, at = null) {
    const action = this.mixer.clipAction(v.clip);   // one action per clip: a layer may already have it
    const old = this.layers.find((l) => l.action === action);
    if (old && !once && !old.once && !hold && !old.hold) {
      // the same loop again while it is still fading out: fade it back in where it is (no jump)
      old.target = 1; old.fade = fade; old.name = name;
      return old;
    }
    let w0 = 0;
    if (old) {                                      // restart: take over its weight, so nothing pops
      this.layers.splice(this.layers.indexOf(old), 1);
      if (old === this.shot) this.shot = null;
      w0 = old.w;
    }
    action.reset();
    action.setLoop(once || hold ? THREE.LoopOnce : v.pingpong ? THREE.LoopPingPong : THREE.LoopRepeat, Infinity);
    action.clampWhenFinished = true;
    action.timeScale = (v.reverse ? -1 : 1) * (v.speed || 1);
    if (v.reverse) action.time = v.clip.duration;
    else if (at !== null) action.time = Math.min(at, v.clip.duration - 1e-3);
    else if (!once && !hold) action.time = Math.random() * v.clip.duration * 0.5;   // variety between loops
    action.setEffectiveWeight(0);
    action.play();
    const layer = { name, action, v, w: fade > 0 ? w0 : 1, target: 1, fade, once, hold };
    this.layers.push(layer);
    return layer;
  }

  // Cut everything that plays (keepLoop: the loop stays underneath, for a one-shot), and let the pose she has go on
  // by itself while the next clip takes over within T seconds. False if it can't (no frame yet): cross-fade then.
  _cut(T, keepLoop) {
    if (!this.deadBlend || !(this.frameDt > 0)) return false;
    const r = 1 / this.frameDt;
    for (const b of this.bones) {
      b.from.copy(b.out);
      toVec(_dq.copy(b.out).multiply(_dq2.copy(b.prev).invert()), b.vel).multiplyScalar(r).clampLength(0, SPIN_MAX);
    }
    const h = this.hips; h.from.copy(h.out); h.vel.subVectors(h.out, h.prev).multiplyScalar(r).clampLength(0, 3);
    this.dead = { t: 0, T, fresh: true, gap: this.gapNow };
    const keep = keepLoop ? this.loop : null;
    for (const l of this.layers) if (l !== keep) l.action.stop();
    this.layers = this.layers.filter((l) => l === keep);
    this.shot = null;
    return true;
  }

  // After the mixer: from where she was, going on by itself, into the clip's pose.
  _deadStep(dt) {
    const d = this.dead; if (!d) return;
    d.t += dt;
    if (d.t >= d.T) { this.dead = null; return; }
    const w = smooth(d.t / d.T), h = this.hips;
    for (const b of this.bones) {
      const q = b.n.quaternion, v = b.vel, k = b.k;
      if (d.fresh) {
        toVec(_dq.copy(q).multiply(_dq2.copy(b.from).invert()), _dv);
        k.set(decay(_dv.x, v.x), decay(_dv.y, v.y), decay(_dv.z, v.z));
      }
      toQuat(coast(v.x, k.x, d.t), coast(v.y, k.y, d.t), coast(v.z, k.z, d.t), _dq).multiply(b.from);
      q.copy(_dq.slerp(q, w));
    }
    if (d.fresh) { _dv.subVectors(h.n.position, h.from); h.k.set(decay(_dv.x, h.vel.x), decay(_dv.y, h.vel.y), decay(_dv.z, h.vel.z)); }
    _dv.set(coast(h.vel.x, h.k.x, d.t), coast(h.vel.y, h.k.y, d.t), coast(h.vel.z, h.k.z, d.t)).add(h.from);
    h.n.position.copy(_dv.lerp(h.n.position, w));
    d.fresh = false;
  }

  // Cross-fade to a looping state. opts.dead: this interrupts what plays: dead blend into it instead, over that many
  // seconds. opts.hold: play it once and hold its last frame (a step of a sequence,
  // e.g. the pull-up onto a window top: the next step cross-fades from where this one ended).
  // opts.v, opts.at: this variant, from this time of it on (gait.js); a layer's own `at` then holds it at a time, every frame.
  play(name, fade = 0.3, opts = {}) {
    if (!name || name === this.loopName) return;
    const v = opts.v || this.pick(name) || this.pick('idle');
    const was = this.shotName ?? this.loopName;
    this.loopName = name;
    if (opts.dead) { const cut = this._cut(opts.dead, false); if (cut) fade = 0; this.onInterrupt?.({ from: was, to: name, dead: cut }); }
    for (const l of this.layers) if (!l.once) { l.target = 0; l.fade = fade; }
    this.loop = this._layer(name, v, false, fade, !!opts.hold, opts.at ?? null);   // stays hidden under a one-shot until it ends (update)
    this.scaleTarget = 1;
    this.cycleAt = this.t + this._cycleGap();
  }

  // a new idle every idleSwitch seconds (Mate Engine: 10), a little uneven, sooner when livelier
  // dancing: a new dance every danceSwitch seconds (Mate Engine: 15; 0 = keep the same one), not by liveliness
  _cycleGap() {
    if (this.loopName === 'dance') return this.danceSwitch > 0 ? this.danceSwitch : 1e9;
    if (this.loopName === 'big' || this.loopName === 'saver') return 20;       // Mate Engine's BlendTreeLooper: 20 s
    return (this.idleSwitch ?? 10) * (0.85 + Math.random() * 0.3) / Math.max(0.3, this.liveliness);
  }

  // Something holds on to her (your hand in hers): she stands in a calm idle and loops don't change variant
  setCalm(on) {
    if (!!this.calm === on) return;
    this.calm = on;
    if (on && this.loopName === 'idle' && !this.loop?.v?.calm) { this.loopName = null; this.play('idle', 0.5); }
    if (!on) this.cycleAt = this.t + this._cycleGap();
  }

  // Blend the current loop into another of its variants (idle, sit, sit_floor), slowly.
  _cycle() {
    if (this.calm || this.forced?.[this.loopName]) return;             // holding hands, or you picked this one: it stays
    const list = (this.list(this.loopName) || []).filter((v) => v.real && v.weight > 0);
    const cur = this.loop?.v;
    const others = list.filter((v) => v !== cur);
    if (!others.length) return;
    let r = Math.random() * others.reduce((sum, v) => sum + this.odds(v), 0), v = others[others.length - 1];
    for (const o of others) { r -= this.odds(o); if (r <= 0) { v = o; break; } }
    const fade = this.loopName === 'dance' ? (this.danceFade ?? 2) : this.loopName === 'big' || this.loopName === 'saver' ? 4 :
      (this.idleFade ?? 1);                                        // Mate Engine: dances 2 s, big screen 4 s, idles 1 s
    for (const l of this.layers) if (!l.once) { l.target = 0; l.fade = fade; }
    this.loop = this._layer(this.loopName, v, false, fade);
    this.cycleUntil = this.t + fade;
    this.log('anim-cycle', { state: this.loopName, file: v.file?.split('/').pop() });
  }

  // Play a one-shot over the loop. opts: { fade, dead (seconds: interrupt what plays, see play), fadeOut, then (loop to switch to underneath), match (RegExp: which variant) }
  // Returns its duration in seconds (0 if there is nothing to play).
  once(name, opts = {}) {
    const v = this.pick(name, opts.match);
    if (opts.then) this.play(opts.then, opts.fade ?? 0.2);
    if (!v) return 0;
    if (!opts.dead && this.shot && this.shot.action.getClip() !== v.clip) { this.shot.target = 0; this.shot.fade = 0.15; }
    const was = this.shotName ?? this.loopName, cut = !!opts.dead && this._cut(opts.dead, true);
    if (opts.dead) this.onInterrupt?.({ from: was, to: name, dead: cut });
    const fade = cut ? 0 : opts.fade ?? 0.2;
    this.shot = this._layer(name, v, true, fade);
    this.lastShot = v.file?.split('/').pop() ?? null;      // (stats, tools/cliptest.py)
    this.shot.fadeOut = opts.fadeOut ?? 0.35;
    this.scaleTarget = 1; this.timeScale = 1;
    return v.clip.duration / (v.speed || 1);
  }

  get shotName() { return this.shot?.name ?? null; }
  // the loop's clip time (seconds into the clip, at clip speed) and its length: for sequence steps
  get loopTime() { return this.loop ? this.loop.action.time : 0; }
  get loopDuration() { return this.loop ? this.loop.v.clip.duration : 0; }
  // seconds of real time left in a held step (0 when it has reached its last frame)
  get loopLeft() {
    const l = this.loop; if (!l) return 0;
    const sp = Math.abs(l.action.timeScale) || 1;
    return Math.max(0, (l.v.reverse ? l.action.time : l.v.clip.duration - l.action.time) / sp);
  }
  // Cut the one-shot short (blend back to the loop over `fade` seconds).
  endShot(fade = 0.4) { if (this.shot) { this.shot.target = 0; this.shot.fade = this.shot.fadeOut = fade; } }

  // Stop the loop on its current frame (rest) or let it run again.
  rest(on) { this.scaleTarget = on ? 0 : 1; }
  get resting() { return this.scaleTarget === 0; }

  trigger(name) { return this.once(name); }
  setExpression(name, v) {
    const m = this.moods[name] ||= { v: 0, at: 0 };
    if (v > m.v + 0.01) m.at = this.t;                  // (a pat says "happy" every frame: it began once)
    m.v = v;
  }
  setMood(name, v = 0, seconds = Infinity) { this.order = name ? { name, v, at: this.t, until: this.t + seconds } : null; }
  // something catches her attention: her brows go up for a moment
  notice(much = 0.7) { this.liftTo = much; this.liftAt = this.t + 0.35; }
  // The one face she shows: the mood that was set; else the newest event; else what goes with what she is doing. An event that begins
  // well after the mood was set is something new and shows first (a pat during a sulk); what was still going on then does not.
  get faceNow() {
    if (this.eyesClosed > 0.5) return [null, 0];
    if (this.order && this.t > this.order.until) this.order = null;
    let e = null, b = [null, 0];
    for (const n in this.moods) { const m = this.moods[n]; if (m.v > 0.02 && (!e || m.at > this.moods[e].at)) e = n; }
    for (const n in this.faceBase) if (this.faceBase[n] > b[1]) b = [n, this.faceBase[n]];
    const o = this.order;
    if (o && (!e || this.moods[e].at < o.at + 1.6)) return [o.name, o.v];
    return e && !(this.moods[e].v <= 0.3 && b[1] > this.moods[e].v) ? [e, this.moods[e].v] : b;       // (a trace of a smile gives way)
  }
  // face layer: the expression levels that belong to what she is doing (moods add on top)
  setFace(levels) { this.faceBase = levels || {}; }
  closeEyes(v) { this.eyesClosed = v; }

  // true while something is changing that needs smooth frames (the rest slow-down doesn't count:
  // it must not count as activity, or rest would undo itself)
  get busy() {
    return this.fading || !!this.shot || this.talking || this.mouth > 0 || Math.abs(this.eyes - this.eyesClosed) > 0.01 || !!this.lips || !!this.vrm.face?.busy;
  }
  // a variant change in an idle loop is slow and needs no extra frames (it isn't 'fading')
  get fading() { return !!this.dead || this.layers.length > 1 && !(this.t < (this.cycleUntil || 0) && !this.shot); }
  get blinking() { return this.blinkT >= 0; }
  get nextBlinkIn() { return this.eyesClosed > 0.5 ? Infinity : this.blinkT >= 0 ? 0 : this.blinkAt; }

  update(dt, ctx) {
    this.t += dt;
    // one-shot ending: fade it out over its last `fadeOut` seconds
    const s = this.shot;
    if (s && s.target > 0) {
      const a = s.action, dur = s.v.clip.duration, left = s.v.reverse ? a.time : dur - a.time;
      if (left / Math.abs(a.timeScale) <= s.fadeOut || !a.isRunning()) { s.target = 0; s.fade = s.fadeOut; }
    }
    if (this.loop && this.shot) this.loop.target = this.shot.target > 0 ? 0 : 1;
    if (this.loop && this.shot) this.loop.fade = this.shot.target > 0 ? this.shot.fade : this.shot.fadeOut;

    // weights
    for (const l of this.layers) {
      const step = l.fade > 0 ? dt / l.fade : 1;
      l.w = l.target > l.w ? Math.min(l.target, l.w + step) : Math.max(l.target, l.w - step);
    }
    this.layers = this.layers.filter((l) => {
      if (l.w > 0 || l.target > 0 || l === this.loop) return true;   // the loop waits (weight 0) under a one-shot
      l.action.stop();
      if (l === this.shot) this.shot = null;
      return false;
    });
    const total = this.layers.reduce((sum, l) => sum + smooth(l.w), 0);
    for (const l of this.layers) l.action.setEffectiveWeight(total > 0 ? smooth(l.w) / total : 0);

    // rest: the loop slows to a stop; one-shots always run at full speed
    this.timeScale += (this.scaleTarget - this.timeScale) * Math.min(1, dt * (this.scaleTarget ? 6 : 2.5));
    if (Math.abs(this.timeScale - this.scaleTarget) < 0.01) this.timeScale = this.scaleTarget;
    if (this.liveliness > 0 && CYCLE.has(this.loopName) && !this.shot && this.t >= this.cycleAt && this.layers.length === 1) {
      this._cycle();
      this.cycleAt = this.t + this._cycleGap();
    }
    for (const l of this.layers) {
      if (l.once) continue;
      const base = l.name === 'walk' ? this.walkPace : (l.v.speed || 1) * (this.pace?.[l.name] ?? 1);
      l.action.timeScale = (l.v.reverse ? -1 : 1) * base * this.timeScale;
      if (l.at != null) { l.action.timeScale = 0; l.action.time = Math.min(l.at, l.v.clip.duration - 1e-3); }
    }
    // Additive layers (and the arm and leg IK) must start from the clip's pose every frame. The mixer only writes
    // a bone when its value changed, so with a stopped clip (rest, sleep) it writes nothing and an additive
    // rotation would compound frame after frame (the sleep head spin). So: put the clean pose back
    // before the mixer runs, and keep a copy of what it produced before adding anything on top.
    for (const b of this.bones) b.n.quaternion.copy(b.clean);
    const hp = this.hips; hp.n.position.copy(hp.clean);
    this.mixer.update(dt);
    for (const b of this.bones) b.clean.copy(b.n.quaternion);
    hp.clean.copy(hp.n.position);
    this._deadStep(dt);
    for (const b of this.bones) { b.prev.copy(b.out); b.out.copy(b.n.quaternion); }
    hp.prev.copy(hp.out); hp.out.copy(hp.n.position);
    this.frameDt = dt;

    // additive layers
    const ex = this.extra;
    ex.breath = (1 - this.timeScale) * (ctx.breathe ? 1 : 0);
    if (ex.breath > 0.01) {
      const br = Math.sin(this.t * Math.PI * 2 / 4.2) * ex.breath;
      this._rot('spine', 0.015 * br, 0, 0); this._rot('chest', -0.02 * br, 0, 0);
    }
    ex.swing = ctx.swing || 0;
    if (ex.swing) { this._rot('hips', 0, 0, ex.swing * 0.5); this._rot('spine', 0, 0, -ex.swing * 0.2); this._rot('head', 0, 0, -ex.swing * 0.25); }
    // calm music (main.js grooveStep): a slow sway from side to side and a small nod on every beat; sitting, only the upper body
    const g = ctx.groove; ex.groove = g ? g.w : 0;
    if (g && g.w > 0.01) {
      // g.nod: the first seconds, while her ear decides: only a gentle nod, barely a sway
      const s = Math.sin(g.phase) * g.w * (1 - 0.75 * (g.nod || 0)), nod = Math.max(0, Math.sin(g.phase * 2)) ** 2 * g.w * (1 + 0.4 * (g.nod || 0));
      if (!g.sitting) this._rot('hips', 0, 0, 0.03 * s);
      this._rot('spine', 0, 0, (g.sitting ? 0.035 : -0.02) * s); this._rot('chest', 0, 0.02 * s, 0.025 * s);
      this._rot('neck', 0.03 * nod, 0, 0.02 * s); this._rot('head', 0.04 * nod, 0, 0.03 * s);
    }
    ex.tired += ((ctx.tired || 0) - ex.tired) * Math.min(1, dt * 2);           // awake, but her head droops and her eyes half close
    ex.sleepy += ((ctx.sleepy ? 1 : ex.tired * 0.4) - ex.sleepy) * Math.min(1, dt * 1.5);
    if (ex.sleepy > 0.01) { this._rot('neck', 0.25 * ex.sleepy, 0, 0.05 * ex.sleepy); this._rot('head', 0.35 * ex.sleepy, 0, 0.12 * ex.sleepy); }

    // sway spring: lean against acceleration (radians, in her own frame: x forward/back, z sideways)
    const sw = ctx.sway;
    if (sw && (Math.abs(sw.x) > 1e-4 || Math.abs(sw.z) > 1e-4)) {
      const lower = ctx.swayHips ? 0.5 : 0;               // in the air / held the whole body swings
      if (lower) this._rot('hips', sw.x * lower, 0, sw.z * lower);
      this._rot('spine', sw.x * 0.35, 0, sw.z * 0.35); this._rot('chest', sw.x * 0.3, 0, sw.z * 0.3);
      this._rot('upperChest', sw.x * 0.2, 0, sw.z * 0.2);
      this._rot('neck', -sw.x * 0.25, 0, -sw.z * 0.3);     // the head stays a bit more level
      this._rot('leftUpperArm', sw.x * 0.5, 0, sw.z * 0.8); this._rot('rightUpperArm', sw.x * 0.5, 0, sw.z * 0.8);
      this._rot('leftLowerArm', 0, 0, sw.z * 0.3); this._rot('rightLowerArm', 0, 0, sw.z * 0.3);
    }

    // look-at: head, neck and upper body turn toward the target (yaw/pitch in radians, relative to her
    // facing); eyes do the rest. Eased, so a jumping cursor never snaps her head.
    const L = this.look, lt = ctx.look || { yaw: 0, pitch: 0, w: 0 };
    // lt.leads (seconds since she decided to go there, gait.js): her eyes are there at once, her head follows a moment later
    const leads = lt.leads ?? null, k = Math.min(1, dt * (leads === null ? lt.quick ?? 5 : leads < 0.07 ? 0 : 7)), kw = Math.min(1, dt * (leads === null ? 3 : 7));
    // lt.eyes: something she follows with her eyes (your cursor): they are there first, her head comes after
    const ke = leads !== null ? Math.min(1, dt * 30) : lt.eyes ? Math.min(1, dt * 30) : k, ly = clamp(lt.yaw, -1.1, 1.1), lp = clamp(lt.pitch, -0.6, 0.6);
    L.yaw += (ly - L.yaw) * k; L.pitch += (lp - L.pitch) * k; L.w += ((lt.w || 0) - L.w) * kw;
    L.ey = (L.ey ?? L.yaw) + (ly - (L.ey ?? L.yaw)) * ke; L.ep = (L.ep ?? L.pitch) + (lp - (L.ep ?? L.pitch)) * ke;
    L.ew = (L.ew ?? L.w) + ((lt.w || 0) - (L.ew ?? L.w)) * (leads === null ? kw : ke);
    // the body chain turns 75% of the way (head 45 deg max), the eyes the rest (Mate Engine-like limits); after your cursor more (follow.js: gain)
    L.g = (L.g ?? 0.75) + ((lt.gain ?? 0.75) - (L.g ?? 0.75)) * k;
    const y = clamp(L.yaw, -0.85, 0.85) * L.g * L.w, p = clamp(L.pitch, -0.45, 0.45) * L.g * L.w;
    // per-part blends (settings head_blend / spine_blend / eye_blend; Mate Engine's defaults 0.7 / 0.5 / 1 are 1x)
    const bh = this.lookBlend?.head ?? 1, bs = this.lookBlend?.spine ?? 1, be = this.lookBlend?.eye ?? 1;
    if (L.w > 0.01) {
      // the clip's own head motion gives way (half of it) while she looks at something, so the look wins
      // over idles that look around by themselves
      this._toward('neck', Math.min(1, 0.35 * L.w * bh)); this._toward('head', Math.min(1, 0.55 * L.w * bh));
      this._rot('spine', 0, y * 0.1 * bs, 0); this._rot('chest', 0, y * 0.1 * bs, 0); this._rot('upperChest', p * 0.1 * bs, y * 0.1 * bs, 0);
      this._rot('neck', p * 0.3 * bh, y * 0.3 * bh, 0); this._rot('head', p * 0.6 * bh, y * 0.4 * bh, -y * 0.08 * bh);
    }
    const la = this.vrm.lookAt;
    if (la) {                                              // eyes (degrees): what the body didn't turn
      // small darts, as eyes make them while they rest on something
      const D = this.dart, awake = this.eyesClosed < 0.5 && this.liveliness > 0;
      if (this.t > D.at) { D.x = awake ? (Math.random() * 2 - 1) * 1.8 : 0; D.y = awake ? (Math.random() * 2 - 1) * 1 : 0; D.at = this.t + 0.5 + Math.random() * 2.2; }
      la.yaw = clamp((L.ey * L.ew - y * Math.min(1, (bh + bs) / 2)) * 57.3 * be + D.x, -14, 14);
      la.pitch = clamp(-(L.ep * L.ew - p * Math.min(1, bh)) * 57.3 * be + D.y, -12, 12);
    }

    // body yaw
    // body yaw, on a critically damped spring: a turn starts and ends gently (an exponential approach starts
    // at full speed, which flicks her hips sideways when the clip holds them off her axis)
    const target = ctx.yaw ?? 0, kY = (ctx.yawRate ?? 7) * 1.6;
    const n = Math.max(1, Math.ceil(dt * 120)), h = dt / n, set = ctx.yawSet ?? null;     // yawSet: a turn clip says where she faces
    if (set !== null) { this.yawV = dt > 0 ? clamp((set - this.yaw) / dt, -6, 6) : 0; this.yaw = set; }
    else for (let i = 0; i < n; i++) { this.yawV += (kY * kY * (target - this.yaw) - 2 * kY * this.yawV) * h; this.yaw += this.yawV * h; }
    if (set === null && Math.abs(target - this.yaw) < 0.002 && Math.abs(this.yawV) < 0.02) { this.yaw = target; this.yawV = 0; }
    this.yawTarget = target;

    this.updateFace(dt);
  }

  // ease a normalized bone toward its rest pose (identity) by f
  _toward(bone, f) {
    const n = this.node(bone); if (!n) return;
    n.quaternion.slerp(_qI, f);
  }

  // multiply a small extra rotation onto a normalized bone (in its local frame; gone again next frame)
  add(bone, x, y, z) { this._rot(bone, x, y, z); }
  _rot(bone, x, y, z) {
    const n = this.node(bone); if (!n) return;
    const s = this.vrm.meta?.metaVersion === '0' ? -1 : 1;
    n.quaternion.multiply(_q.setFromEuler(_e.set(s * x, y, s * z)));
  }

  updateFace(dt) {
    // eyes closed for sleep: eased, blinks off
    this.eyes += (this.eyesClosed - this.eyes) * Math.min(1, dt * 2);
    if (Math.abs(this.eyes - this.eyesClosed) < 0.01) this.eyes = this.eyesClosed;
    const F = this.vrm.face, [name, level] = this.faceNow;
    if (this.eyesClosed > 0.5) { this.blinkT = -1; }
    else {
      if (this.blinkT < 0) { this.blinkAt -= dt; if (this.blinkAt <= 0) { this.blinkT = 0; this.blinkFor = F?.slow && Math.random() < 0.4 ? 0.6 : 0.15; } }     // (content or tired: now and then a slow one)
      if (this.blinkT >= 0) {
        this.blinkT += dt;
        if (this.blinkT > this.blinkFor) {
          this.blinkT = -1;
          this.blinkAt = 2.5 + Math.random() * 4 - (Math.random() < 0.15 ? 2.3 : 0);   // sometimes a double blink
        }
      }
    }
    const d = this.blinkFor, b = this.blinkT >= 0 ? clamp(Math.min(this.blinkT / (d * 0.35), (d - this.blinkT) / (d * 0.45)), 0, 1) : 0;
    // her mouth: her voice moves it (lips); a line without a voice opens and closes it at a syllable pace (Mate Engine's Speak layer)
    const em = this.vrm.expressionManager;
    const m = this.talking && !this.lips ? 0.12 + 0.5 * Math.abs(Math.sin(this.t * 10.5)) * (0.65 + 0.35 * Math.sin(this.t * 3.3)) : 0;
    this.mouth = (this.mouth || 0) + (m - (this.mouth || 0)) * Math.min(1, dt * 20);
    if (this.mouth < 0.005) this.mouth = 0;
    const speaks = !!this.lips || this.mouth > 0;
    if (em && (speaks || this._mouthOn)) {
      const l = this.lips || { aa: this.mouth * 0.75, oh: this.mouth * 0.35 * (0.5 + 0.5 * Math.sin(this.t * 4.1)) };
      for (const v of ['aa', 'ih', 'ou', 'ee', 'oh']) em.setValue(v, clamp(l[v] || 0, 0, 1));
      this._mouthOn = speaks;
    }
    // her brows: up for a moment when she notices something, and now and then with a word
    if (speaks && this.t > this.liftAt + 0.3) { this.liftTo = 0.25 + Math.random() * 0.5; this.liftAt = this.t + 0.2 + Math.random() * 0.5; if (Math.random() < 0.4) this.liftTo = 0; }
    if (this.t > this.liftAt) this.liftTo = 0;
    this.lift += (this.liftTo - this.lift) * Math.min(1, dt * 12);
    const la = this.vrm.lookAt;
    F?.update(dt, { name, level, blink: Math.max(b, this.eyes, this.extra.tired * 0.35), lips: speaks, brow: this.lift, look: { x: (la?.yaw || 0) / 14, y: (la?.pitch || 0) / 12 } });
  }

  // Measure the loaded clips on this model (metres, model space):
  //   walkSpeed: how fast the foot on the ground goes back in the walk clip, on average (gait.js; so the body moves at that speed)
  //   standHips / sitHips: hips height standing and sitting; seat: hips above the seat when sitting
  //   hangReach: hands above the feet origin in the hang clip; hangHips
  measure() {
    const m = new THREE.AnimationMixer(this.vrm.scene), scene = this.vrm.scene;
    const pos = (b) => { const n = this.node(b); return n ? scene.worldToLocal(n.getWorldPosition(_v)).clone() : null; };
    const main = (state) => {                        // the variant to measure: the one you picked, or the first
      const list = this.variants.get(state), want = this.forced?.[state];
      return (want && list?.find((v) => v.label === want)) || list?.[0];
    };
    const sample = (state, times, fn, v = main(state)) => {
      if (!v) return;
      const a = m.clipAction(v.clip); a.play();
      for (const t of times) { m.setTime(Math.min(t * v.clip.duration, v.clip.duration - 1e-3)); scene.updateMatrixWorld(true); fn(); }
      a.stop(); m.uncacheClip(v.clip);
    };
    const r = {};
    // every walk she may pick: how fast it goes, at each moment of it (v.curve, v.walkSpeed)
    for (const v of this.variants.get('walk') || []) if (v.walkSpeed === undefined) measureWalk(this.vrm, v);
    r.walkSpeed = main('walk')?.walkSpeed ?? 0.8;
    const hips = () => pos('hips').y;
    let a = [];
    sample('idle', [0, 0.5], () => a.push(hips())); r.standHips = a.length ? Math.max(...a) : 0.9;
    a = []; sample('sit', [0.2, 0.6], () => a.push(hips())); r.sitHips = a.length ? a[0] : r.standHips * 0.6;
    a = []; sample('sit_floor', [0.3], () => a.push(hips())); r.floorHips = a.length ? a[0] : r.standHips * 0.15;
    a = []; const hh = [];
    sample('hang', [0.25, 0.75], () => {
      const l = pos('leftHand'), rr = pos('rightHand');
      if (l && rr) a.push(Math.max(l.y, rr.y)); hh.push(hips());
    });
    r.hangReach = a.length ? a.reduce((x, y) => x + y) / a.length : r.standHips * 2.1;
    r.hangHips = hh.length ? hh[0] : r.standHips;
    // peeking: how far her head leans out to the side (metres; left clip leans right, right clip left)
    r.peekLean = {};
    for (const [st, sign] of [['peek_left', 1], ['peek_right', -1]]) {
      // head relative to her origin (where physics puts her); VRM 0.x scenes are turned half around
      const mir = this.vrm.meta?.metaVersion === '0' ? -1 : 1, xs = [];
      sample(st, [0.2, 0.5, 0.8], () => { const h = pos('head'); if (h) xs.push(h.x * sign * mir); });
      if (xs.length) r.peekLean[st === 'peek_left' ? 'left' : 'right'] = Math.max(0.05, xs.reduce((a2, b2) => a2 + b2) / xs.length);
    }
    // the hips sit ~14% of the stand height above the seat (Mixamo: ~14 cm of 104)
    r.seat = r.sitHips - r.standHips * 0.14;
    // floor loops whose clip holds her in the air (the Mixamo lying clip keeps the hips high): how far her
    // lowest joint is above the ground, minus a body's thickness
    r.gap = {};
    const JOINTS = ['hips', 'spine', 'chest', 'head', 'leftHand', 'rightHand', 'leftFoot', 'rightFoot',
      'leftLowerLeg', 'rightLowerLeg', 'leftLowerArm', 'rightLowerArm'];
    for (const st of ['sleep_lie', 'sleep_sit', 'sit_floor']) {
      if (!main(st)?.real) continue;
      let low = Infinity;
      sample(st, [0.1, 0.4, 0.7], () => { for (const j of JOINTS) { const p = pos(j); if (p && p.y < low) low = p.y; } });
      if (Number.isFinite(low)) r.gap[st] = Math.max(0, low - r.standHips * 0.1);
    }
    // Sequences onto a window top (root motion kept): when her feet get up to where her hands held the edge
    // (tFeet), and when the hands let go of it (tRelease: the drop). Measured per variant, in clip seconds.
    const knuckles = () => {
      let n = 0; const o = new THREE.Vector3();
      for (const s of ['left', 'right']) { const p = pos(s + 'MiddleProximal') || pos(s + 'Hand'); if (p) { o.add(p); n++; } }
      return n ? o.multiplyScalar(1 / n) : null;
    };
    const ankle = this.restAnkle ??= (() => { this.vrm.humanoid.resetNormalizedPose(); scene.updateMatrixWorld(true); return Math.max(0.02, Math.min(pos('leftFoot')?.y ?? 0.08, pos('rightFoot')?.y ?? 0.08)); })();
    for (const st of ['pull_up', 'pull_free', 'drop']) {
      for (const v of this.variants.get(st) || []) {
        if (!v.real || v.tFeet !== undefined) continue;
        const a2 = m.clipAction(v.clip); a2.play();
        const dur = v.clip.duration, N = Math.max(8, Math.round(dur * 30));
        let g0 = null, tFeet = dur, tRelease = dur, path = {};
        const gPath = new Float32Array((N + 1) * 3);       // knuckles from where they start (scene metres), per sample
        for (let i = 0; i <= N; i++) {
          const t = Math.min(dur - 1e-3, dur * i / N);
          m.setTime(t); scene.updateMatrixWorld(true);
          const g = knuckles(), lf = pos('leftFoot'), rf = pos('rightFoot'); if (!g || !lf || !rf) break;
          if (!g0) g0 = g.clone();
          gPath[i * 3] = g.x - g0.x; gPath[i * 3 + 1] = g.y - g0.y; gPath[i * 3 + 2] = g.z - g0.z;
          const sole = Math.min(lf.y, rf.y) - ankle, fz = (lf.z + rf.z) / 2 - g0.z;
          if (tFeet === dur && sole >= g0.y - 0.06) { tFeet = t; path.feetAtFeet = +fz.toFixed(3); }
          if (tRelease === dur && g.distanceTo(g0) > 0.12) { tRelease = t; path.handsAt = +(g.z - g0.z).toFixed(3); path.feetAtRelease = +fz.toFixed(3); }
          path.feetEnd = +fz.toFixed(3); path.soleEnd = +(sole - g0.y).toFixed(3); path.handsEnd = +(g.z - g0.z).toFixed(3);
        }
        // tLand: when her feet are where they end up (on the top: at their last height and nearly their last
        // place); a second pass, now that the end is known
        let tLand = dur;
        for (let i = 0; i <= N; i++) {
          const t = Math.min(dur - 1e-3, dur * i / N);
          m.setTime(t); scene.updateMatrixWorld(true);
          const lf = pos('leftFoot'), rf = pos('rightFoot'); if (!lf || !rf || !g0) break;
          const sole = Math.min(lf.y, rf.y) - ankle - g0.y, fz = (lf.z + rf.z) / 2 - g0.z;
          if (sole >= path.soleEnd - 0.05 && fz >= path.feetEnd - 0.1) { tLand = t; break; }
        }
        a2.stop(); m.uncacheClip(v.clip);
        v.tFeet = tFeet; v.tRelease = tRelease; v.tLand = tLand; v.path = path;
        v.gPath = gPath; v.gStep = dur / N;
        path.tLand = +tLand.toFixed(2);
      }
    }
    // put the normalized rig back in its rest pose (the next mixer update poses it properly)
    this.vrm.humanoid.resetNormalizedPose();
    this.metrics = r;
  }

  // How far to lower her model (metres) for floor loops that float (see measure), by their blend weight.
  floorGap() {
    const g = this.metrics.gap; if (!g) return 0;
    let d = 0;
    for (const l of this.layers) if (!l.once && g[l.name]) d += g[l.name] * l.action.getEffectiveWeight();
    if (this.dead) d = this.dead.gap + (d - this.dead.gap) * smooth(this.dead.t / this.dead.T);
    return this.gapNow = d;
  }

  // How far to lower her model (metres) so she sits *on* the edge she stands on: follows the hips
  // down while she sits, so sit_down/stand_up stay continuous.
  seatDrop() {
    const r = this.metrics, n = this.node('hips'); if (!n || !r.seat) return 0;
    const y = n.position.y, span = r.standHips - r.sitHips;
    if (span <= 0.01) return 0;
    const k = Math.max(0, Math.min(1.25, (r.standHips - y) / span));
    return k * r.seat;
  }

  dispose() { this.mixer.stopAllAction(); this.mixer.uncacheRoot(this.vrm.scene); }
}
