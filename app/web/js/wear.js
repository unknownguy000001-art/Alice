// What she wears and how she is set up: loading a model, sizes measured from the clips, settings coming in, coming back after a crash.
import { boot, send } from './bridge.js';
import { G, ROOT, hud } from './state.js';
import { loadAvatar, disposeAvatar } from './avatar.js';
import { Animator } from './motion.js';
import { Springs } from './springs.js';
import { WALK_YAW } from './gait.js';
import { scene, applyLights, layout } from './stage.js';
import { mood } from './face.js';
import { sparkle } from './touch.js';
import { dancing } from './signals.js';
import { clampN } from './look.js';

export function lifeProfile() {
  const L = G.S.life;
  if (G.power.full) return { ...L, life_fps: Math.max(L.life_fps, L.plugged_life_fps), life_fps_min: Math.max(L.life_fps_min, L.plugged_life_fps_min),
    smooth_px: Math.min(L.smooth_px, L.plugged_smooth_px) };
  return { ...L, liveliness: L.liveliness * L.battery_liveliness, cursor_fps: Math.max(20, L.cursor_fps * L.battery_fps_scale) };
}
export function applyLife() {
  G.LIFE = lifeProfile();
  G.av?.springs.set({ hair: G.LIFE.hair_weight, clothes: G.LIFE.clothes_weight, breeze: G.LIFE.breeze * Math.min(1, G.LIFE.liveliness) });
  if (G.anim) {
    G.anim.liveliness = G.LIFE.liveliness; G.anim.idleSwitch = G.LIFE.idle_switch_time; G.anim.idleFade = G.LIFE.idle_transition_time;
    G.anim.danceSwitch = G.S.dance.switch ? G.S.dance.switch_seconds : 0; G.anim.danceFade = G.S.dance.transition_seconds;
    const style = G.S.avatar.style === 'masculine' ? 'm' : '';
    if (G.anim.style !== style) { G.anim.style = style; const n = G.anim.loopName; if (n) { G.anim.loopName = null; G.anim.play(n, 0.6); } }
    G.anim.lookBlend = { head: G.LIFE.head_blend / 0.7, spine: G.LIFE.spine_blend / 0.5, eye: G.LIFE.eye_blend };
  }
}

// Her page crashed and was loaded again: she is back where she was (boot.back, from the host), without her entrance. She is
// not drawn before the host has told us about the desktop, so that she doesn't show up somewhere else first.
G.back = boot.back?.at ? { ...boot.back, since: performance.now() } : null;
export function comeBack() {
  const b = G.back; G.back = null;
  const p = G.body.plat(b.platform), [x, y] = b.at;
  G.body.place(clampN(x, 0, G.world.w), Math.min(y, G.world.h));
  if (b.state === 'ground' && p && !p.ledge) G.body.y = p.y - 1;          // a pixel above it: she lands at once, and sits or lies if there is no room to stand
  else if ((b.state === 'hang' || b.state === 'pull') && p) G.body.hangFrom(p, 'hanging', 0);
  send('evt', { kind: 'back', at: [Math.round(G.body.x), Math.round(G.body.y)], state: G.body.state, platform: b.platform });
}

// joints of this model whose names don't say what they are (app/defaults/springs/<file>.json, made by tools/hairjoints.py)
async function springNames(url) {
  try { const j = await (await fetch(new URL(`app/defaults/springs/${url.split('/').pop().replace(/\.vrm$/i, '')}.json`, ROOT))).json(); return new Map(Object.entries(j.joints).flatMap(([k, ns]) => ns.map((n) => [n, k]))); } catch { return new Map(); }
}
let modelAsk = 0;
// returns false when another model was asked for meanwhile: that one comes, this one is thrown away
export async function setModel(url) {
  const returns = !!G.back, ask = ++modelAsk, asked = performance.now();
  const next = await loadAvatar(url), names = await springNames(url);
  if (ask !== modelAsk) { disposeAvatar(next.vrm); return false; }
  // Her clothes are measured from the shape she was made in, so before anybody poses, places or turns her. From here on nothing waits:
  // no frame may see a half-made model.
  next.springs = new Springs(next.vrm, G.springRules, next.height, names);
  if (G.av) { if (G.hands.active) G.hands.letGo(null); G.gait.end(); G.softTurn = false; G.anim?.dispose(); disposeAvatar(G.av.vrm); }
  G.av = next; G.av.asked = asked;
  G.av.shell = G.av.springs.shell; G.av.info.springs = G.av.springs.count();
  G.anim = new Animator(G.av.vrm, (k, d) => send('evt', { kind: k, ...d }));
  G.anim.onInterrupt = (d) => { if (G.S.debug?.jumps) G.cutLog = { ...d, px: 0, bone: null, at: 0, t: 0 }; };
  G.anim.force('fly', G.S.avatar.fly_clip);
  G.anim.force('climb', G.S.avatar.climb_clip);
  for (const [state, label] of Object.entries(G.S.clips || {})) G.anim.force(state, label);
  applyLife();
  scene.add(G.av.root);
  layout();
  send('evt', { kind: 'model', url, ...G.av.info });
  const a = G.anim, t0 = performance.now();
  // Mate Engine's intro: once when she starts or a model loads, as soon as its clip is in (not after all of
  // them), then idle with a 1 s blend; the brain waits meanwhile
  a.onLoaded = (state) => {
    if (state !== 'intro' || a !== G.anim || returns || !G.S.avatar.intro || (G.body && (G.body.state !== 'ground' || G.brain?.task))) return;
    a.once('intro', { fade: 0.2, fadeOut: 1.0 });
    send('evt', { kind: 'intro', ms: Math.round(performance.now() - t0) });
    G.sched.wake();
  };
  a.load(G.animDefs, ROOT).then((r) => {
    if (a !== G.anim) return;                              // the model changed meanwhile
    applyMetrics(); G.gait.prepare();
    send('evt', { kind: 'clips', ms: Math.round(performance.now() - t0), loaded: r.loaded, missing: r.missing,
      metrics: JSON.parse(JSON.stringify(a.metrics, (k, v) => typeof v === 'number' ? +v.toFixed(3) : v)) });
    G.sched.wake();
  });
  if (G.brain) G.brain.api.anim = G.anim;
}

// sizes measured from the clips -> physics
export let walkPace = 1;                            // how fast the walk clip plays on her own walks
export function applyMetrics() {
  const m = G.anim.metrics;
  G.body.hangReach = (m.hangReach || G.av.height * 1.25) * G.PPM - G.H * 0.03;   // hands just over the edge
  const wv = G.anim.loopName === 'walk' ? G.anim.loop?.v : null;           // the walk she is doing now (each has its pace)
  const natural = (wv?.walkSpeed || m.walkSpeed || 0.8) * Math.sin(WALK_YAW) * G.PPM;    // px/s at the clip's own pace, seen from the front
  const want = G.S.behavior.walk_speed > 0 ? G.S.behavior.walk_speed : natural;
  walkPace = G.anim.walkPace = Math.max(0.6, Math.min(1.5, want / natural));
  G.body.walkNatural = natural; G.body.walkSpeed = natural * walkPace;
  // climbing: she rises as fast as the clip climbs, so her hands and feet stay where they grip; climb_speed
  // (px/s, 0 = the clip's own pace) speeds the clip up or down to match
  const cn = (G.anim.peek('climb')?.rate || 0) * G.PPM, cw = G.S.behavior.climb_speed > 0 ? G.S.behavior.climb_speed : cn;
  const cp = cn > 1 ? Math.max(0.5, Math.min(1.8, cw / cn)) : 1;
  G.anim.pace = { climb: cp, climb_down: cp };
  G.body.climbSpeed = cn > 1 ? cn * cp : (G.S.behavior.climb_speed || 45);
  const dn = (G.anim.peek('climb_down')?.rate || 0) * G.PPM;
  G.body.climbDownSpeedClip = dn > 1 ? dn * cp : G.body.climbSpeed;
}
// next: the settings; on top of them what you are changing on the panel right now (a preview: nothing is saved yet)
export async function applySettings(next, model = boot.model) {
  const old = G.S; G.S = G.panel.overlay(next);
  G.brain.configure(G.S);
  G.brain.onEvent({ kind: 'music', playing: dancing() });
  applyLights();
  applyLife();
  hud.hidden = !G.S.debug.hud;
  if (model !== boot.model) {
    const name = G.S.avatar.model; boot.model = model;
    try { if (await setModel(model) !== false) { G.wearing = name; G.panel.modelDone(); } } catch (e) {       // a damaged file: she keeps the one she has
      if (boot.model === model) boot.model = G.av.url;
      send('error', { where: 'model', msg: String(e?.message || e) }); G.panel.modelDone(String(e?.message || e));
    }
    G.body.configure(G.S, G.H);
  }
  else if (old.avatar.height !== G.S.avatar.height || old.render.pixel_ratio !== G.S.render.pixel_ratio || old.avatar.chibi !== G.S.avatar.chibi) {
    layout(old.render.pixel_ratio === G.S.render.pixel_ratio && old.avatar.chibi === G.S.avatar.chibi);
    if (old.avatar.chibi !== G.S.avatar.chibi) { sparkle(); mood('happy', 0.8, 1500, 0); }
  }
  G.body.configure(G.S, G.H);
  if (old.avatar.fly_clip !== G.S.avatar.fly_clip) G.anim.force('fly', G.S.avatar.fly_clip);
  if (old.avatar.climb_clip !== G.S.avatar.climb_clip) G.anim.force('climb', G.S.avatar.climb_clip);
  let picked = false;
  for (const [state, label] of Object.entries(G.S.clips || {})) picked = G.anim.force(state, label) || picked;
  if (picked) { G.anim.measure(); G.gait.prepare(); }      // another walk has another pace, another hang another reach
  applyMetrics();
  G.lastActivity = performance.now(); G.sched.wake();
}
