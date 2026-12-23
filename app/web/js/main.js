// Alice overlay page. The GTK host gives us a transparent, full-screen layer surface (logical px);
// we draw her on a canvas moved with a CSS transform and report her body box, which the host makes
// the surface's input region (clicks elsewhere pass through to the desktop).
// This file starts everything and runs the frame; the parts: state.js, stage.js, wear.js, touch.js, look.js, face.js, pose.js, signals.js, stats.js, testhooks.js.
import { boot, send } from './bridge.js';
import { G, ROOT, canvas, hud, bubble } from './state.js';
import { Body } from './physics.js';
import { Scheduler } from './scheduler.js';
import { Brain } from './brain.js';
import { Act } from './act.js';
import { Talk } from './talk.js';
import { React } from './react.js';
import { Ledge } from './ledge.js';
import { UpperBody } from './upper.js';
import { HandHold } from './handhold.js';
import { Panel } from './panel.js';
import { Follow } from './follow.js';
import { startChat } from './chat.js';
import { startLife } from './life.js';
import { startFeelings } from './feelings.js';
import { Gait } from './gait.js';
import { renderer, scene, cam, big, bigFrame, buf, fitCanvas, placeCanvas, updateRect, takePicture, portrait } from './stage.js';
import { lifeProfile, setModel, walkPace, applyMetrics, applySettings } from './wear.js';
import { sway, lookThere, grooveStep, lookTarget, followYaw, swayStep, pointer } from './look.js';
import { moods, tired, mood, setMood, faceFor } from './face.js';
import { startTouch, lastMouse, patStep, sparkle, sizeTarget, resizeStep, endPress, pointerLeft, drag, pinGrab, dragSwingStep, snapCheck } from './touch.js';
import { startSignals, sayIt } from './signals.js';
import { sitLegs, edgeSitWeight, WALKS, ACTIVE_SHOTS, loopFor, yawFor, drapeOn, springStep, pinClimb, hangSwing, flightLean } from './pose.js';
import { shade } from './shade.js';
import { startStats, stats, prevBone, cutStep, motionPx, hipTrail, boneBox } from './stats.js';
import { parts, startParts } from './parts.js';
import { checkGrip, stripStep, traceStep, checkHold } from './testhooks.js';

G.sched = new Scheduler(frame);

// --- clip map (state -> files) ---
G.animDefs = { states: {} };
try { G.animDefs = await (await fetch(new URL('app/defaults/animations.json', ROOT))).json(); }
catch (e) { send('error', { where: 'animations.json', msg: String(e) }); }
G.springRules = null;                       // what a hanging part is, by its name (springs.js)
G.talk = null;                              // speech bubbles (talk.js), made once the bubble element exists
try { G.talk = new Talk(bubble, await (await fetch(new URL('app/defaults/messages.json', ROOT))).json()); }
catch (e) { send('error', { where: 'messages.json', msg: String(e) }); G.talk = new Talk(bubble, {}); }

G.springRules = await (await fetch(new URL('app/defaults/springs.json', ROOT))).json();
G.LIFE = lifeProfile();
G.follow = new Follow();                             // how she follows your cursor
G.gait = new Gait({ anim: () => G.anim, get body() { return G.body; }, settings: () => G.S, ppm: () => G.PPM, pace: () => walkPace, log: (k, d) => send('evt', { kind: k, ...d }) });
await setModel(boot.model);
G.body = new Body(G.S, G.H);
applyMetrics();
G.brain = new Brain(G.S, { body: G.body, anim: G.anim, log: (k, d) => send('evt', { kind: k, ...d }), ppm: () => G.PPM, settings: () => G.S });
// every order to her comes through here (act.js): the menus and D-Bus ('do' commands), later an AI
G.act = new Act({ brain: () => G.brain, mood: setMood, say: (o) => sayIt(o), look: (at, ms) => lookThere(at, ms), log: (k, d) => send('evt', { kind: k, ...d }) });
G.brain.api.act = G.act;
G.body.setWorld(G.world);
G.body.place(G.world.w * G.S.avatar.start_x, G.world.h);
G.body.state = 'ground'; G.body.platform = 'floor';
G.ledge = new Ledge({ av: () => G.av, anim: () => G.anim, body: G.body, ppm: () => G.PPM, H: () => G.H, world: G.world, settings: () => G.S,
  log: (k, d) => send('evt', { kind: k, ...d }) });
let attachedTo = undefined;
let walkV = null, lifeFps = 10, leanRoll = 0, clipKey = '';
G.flyFast = false; G.faceKey = '';

// --- the settings panel (panel.js), beside her ---
// While it is open she stays where she is (Mate Engine does the same) unless you ask her for something or move her.
G.panel = new Panel({ send, settings: () => G.S, preview: () => applySettings(G.S), world: G.world, box: () => G.rect, height: () => G.H, head: () => G.headAt,
  held: () => G.press !== null || G.body.state === 'held', power: () => G.power, wearing: () => G.wearing, portrait: (path) => { G.portraitOf = path; G.portraitAt = performance.now(); G.sched.wake(); },
  model: () => ({ name: /\p{L}/u.test(G.av?.info.name || '') ? G.av.info.name : G.wearing.split('/').pop().replace(/\.vrm$/i, ''), tris: G.av?.info.tris }),       // (a file may call itself "0")
  opened: () => { G.brain.stayPut = true; if (G.brain.task && G.body.state === 'ground' && ['stroll', 'visit'].includes(G.brain.taskName)) G.brain.abort('panel'); G.sched.wake(); },
  closed: () => { G.brain.stayPut = false; G.brain.next = Math.max(G.brain.next, performance.now() + 4000); G.portraitOf = null; } });
// what she notices (the host's senses), and what she shows of it (react.js)
G.react = new React({ act: G.act, settings: () => G.S, log: (k, d) => send('evt', { kind: k, ...d }), asleep: () => G.brain.asleep,
  sound: (kind) => send('sound', { kind }), strength: () => G.focusing ? 'focus' : G.S.awareness.strength,
  greets: (e) => !!G.brain.api.wants?.greets(e),
  busy: (urgent) => (G.paused || G.hidden ? 'hidden' : G.press !== null || G.body.state === 'held' ? 'held' : G.hands.active ? 'your hand' : G.panel.open ? 'the panel is open'
    : big.on ? 'big screen' : G.anim.shotName === 'intro' ? 'intro' : !G.av || (G.body.state !== 'ground' && G.body.state !== 'hang') ? 'on the move' : G.brain.asleep && !urgent ? 'asleep' : null),
  calm: () => G.body.state === 'ground' && G.brain.pose === 'stand' && (!G.brain.task || ['rest', 'stand', 'stroll', 'gesture', 'emote'].includes(G.brain.taskName)) });

// --- frame ---
let lastFrame = performance.now();
G.prevX = G.body.x;
G.upper = new UpperBody();
G.hands = new HandHold({ av: () => G.av, anim: () => G.anim, body: G.body, brain: () => G.brain, upper: G.upper, talk: G.talk, settings: () => G.S, ppm: () => G.PPM, H: () => G.H, world: G.world,
  pointer, head: () => G.headAt, canStart: (active) => (active || (!G.press && !G.panel.hot)) && !G.hidden && !big.on && G.LIFE.liveliness > 0,
  mood, blush: (level, ms) => G.av.blush?.set(level, ms), log: (k, d) => send('evt', { kind: k, ...d }) });
G.brain.api.hands = G.hands;
G.feelings = startFeelings({ act: G.act, anim: () => G.anim, body: G.body, brain: () => G.brain, hands: G.hands, talk: G.talk, settings: () => G.S, mood, blush: (level, ms) => G.av.blush?.set(level, ms), cursor: () => G.cursor, head: () => G.headAt, hips: () => G.hipsAt, H: () => G.H,
  hovering: () => G.hovering, busy: () => !!G.press || G.body.state === 'held' || G.hidden || G.paused || big.on || G.brain.asleep || G.panel.open || G.anim.shotName === 'intro' || !!G.armBench || G.LIFE.liveliness <= 0, log: (k, d) => send('evt', { kind: k, ...d }) });

function frame(now) {
  const t0 = performance.now();
  const rawDt = (now - lastFrame) / 1000 * G.slow;
  lastFrame = now;
  if (G.rescaled) { hipTrail.length = 0; prevBone.clear(); }      // another size is no pop
  if ((G.paused && G.drawn && !(buf.due && now >= buf.due)) || G.hidden) { G.sched.set('none', 0); return; }
  if (G.back) { if (now - G.back.since < 3000) { G.sched.set('timer', 20); return; } G.back = null; }
  const dt = Math.min(rawDt, 0.25);

  resizeStep(dt, now);
  patStep(now);
  if ((G.anim.shotName === 'dance' || G.anim.loopName === 'dance') && now > G.sparkAt) { sparkle(3); G.sparkAt = now + 1400 + Math.random() * 800; }
  G.anim.talking = G.talk.update(now, talkState(), G.S.interact);
  for (let i = moods.length - 1; i >= 0; i--) if (now >= moods[i].at) { G.anim.setExpression(moods[i].name, moods[i].value); moods.splice(i, 1); }

  parts('before', dt, now);
  // brain + physics (fixed substeps so a long timer frame stays stable)
  if (big.on) G.brain.idleSince = now;
  else if (G.anim.shotName !== 'intro') G.brain.update(now); else G.brain.idleSince = now;     // the intro isn't idle time
  const wasState = G.body.state;
  let left = big.on ? 0 : Math.min(rawDt, 0.1);
  G.gait.step(left);
  while (left > 1e-6) { const h = Math.min(left, 1 / 120); G.body.step(h); left -= h; }
  G.ledge.tick(dt);
  // climbing down: at the pace of the clip she climbs down with
  if (G.body.state === 'climb' && G.body.climbDir > 0) G.body.climbDownSpeed = G.body.wall?.mode !== 'slide' && G.anim.has('climb_down') ? G.body.climbDownSpeedClip : G.body.climbSpeed;
  snapCheck(now);
  for (const ev of G.body.events) onBodyEvent(ev);
  G.body.events.length = 0;
  // tell the host what she is attached to (it polls window geometry faster while that is a floating window)
  const att = G.body.state === 'fly' ? G.body.fly?.platform ?? null : ['ground', 'hang', 'climb', 'pull'].includes(G.body.state) ? G.body.platform : null;
  if (att !== attachedTo) { attachedTo = att; send('attach', { platform: att, state: G.body.state }); }

  // holding hands: where her hand goes, and walking along with you (before the walk loop is picked)
  G.hands.update(dt, now);

  // animation
  const walking = G.body.state === 'ground' && (G.body.walkDir !== 0 || Math.abs(G.body.vx) > 25);
  const loop = loopFor(walking);
  const sleepy = loop.startsWith('sleep_') || G.anim.loopName?.startsWith('sleep_');
  // Mate Engine's drag blends: 0.25 s into the drag clip and 0.25 s back out
  // interrupted (grabbed, or falling out of whatever she did): dead blending, not a cross-fade
  const dead = loop === 'held' ? 0.35 : loop === 'fall' ? 0.3 : 0;
  if (walking && loop === G.gait.loop) G.gait.play(G.anim);
  else G.anim.play(loop, G.body.state === 'pull' ? G.ledge.fadeFor('pull') : loop === 'held' || wasState === 'held' ? 0.25 : sleepy ? 1.6 : loop === 'walk' || WALKS.has(G.anim.loopName) ? 0.25 :
    loop === 'dance' ? 0.5 : G.anim.loopName === 'dance' ? 1.0 : 0.3, { hold: G.ledge.holdStep, dead });   // dance: Mate Engine's 0.5 s in, 1 s out
  if (G.anim.loopName === 'walk' && G.anim.loop.v !== walkV) { walkV = G.anim.loop.v; applyMetrics(); }   // another walk, another pace
  dragSwingStep(dt);
  const sw = swayStep(dt);
  const face = parts('face', faceFor(walking)), fk = JSON.stringify(face);
  if (fk !== G.faceKey) { G.faceKey = fk; G.anim.setFace(face); }
  cutStep(dt);
  // following your hand her body turns slowly, and back again (a walk of her own: gait.js); sliding on as she lands is no walk to turn for
  const slid = walking && !G.body.walkDir && !!G.anim.shotName?.startsWith('land'), side = followYaw(dt, now, walking), yawTo = yawFor(G.body.state, walking && !slid) || side;
  if (G.body.ledSpeed) G.softTurn = true; else if (G.gait.mode || G.body.state !== 'ground' || Math.abs(yawTo - G.anim.yaw) < 0.01) G.softTurn = false;
  if (G.follow.turning && Math.abs(yawTo - G.anim.yaw) < 0.01 && Math.abs(G.anim.yawV) < 0.02) G.follow.turning = false;
  G.anim.update(dt, { swing: 0, yaw: yawTo, yawSet: G.gait.yaw, yawRate: sleepy ? 1.8 : G.softTurn ? 2.4 : G.follow.turning && !walking && ['ground', 'held'].includes(G.body.state) ? G.follow.rate : 7, breathe: true, sleepy: G.brain.asleep && !G.brain.sleepPose, tired: now < tired.until && !G.brain.asleep ? tired.level : 0,
    sway: sw, swayHips: G.body.state === 'air' || G.body.state === 'fly', look: lookTarget(now), groove: grooveStep(dt, walking) });

  // place the model; world position follows the screen so spring bones feel the motion
  const seated = (G.body.state === 'ground' && (G.brain.seat === 'edge' || G.anim.shotName === 'stand_up')) || (G.body.state === 'held' && G.body.snap?.kind === 'sit');
  const drop = (seated ? G.anim.seatDrop() : 0) * G.PPM + (G.body.state === 'ground' ? G.anim.floorGap() * G.PPM : 0);
  const bob = G.body.state === 'fly' && !G.body.fly?.moving ? Math.sin(now / 1000 * 2.2) * G.H * 0.02 : 0;
  let dx = G.body.x + G.body.lag[0], dy = G.body.y + G.body.lag[1] + drop + bob;
  let wx = dx / G.PPM, wy = (G.world.h - dy) / G.PPM;
  G.av.root.position.set(wx, wy, 0);
  G.av.root.rotation.y = G.anim.yaw;
  // seated on an edge: her legs (knees together, small kicks, ankles crossing now and then), over the clip's
  sitLegs.update(dt, G.av.vrm, edgeSitWeight(), G.LIFE?.liveliness ?? 1);
  // leaning on an edge: her whole body tilts about her feet toward it; flying: she leans into the flight
  const leanTo = G.brain.pose === 'lean' && G.body.state === 'ground' ? -G.brain.leanDir * 0.15 : flightLean(dt);
  leanRoll += (leanTo - leanRoll) * Math.min(1, dt * 3);
  if (Math.abs(leanRoll - leanTo) < 1e-3) leanRoll = leanTo;
  G.av.root.rotation.z = leanRoll + hangSwing(now, dt) + drag.swing;
  // hanging and pulling up: her hands on the edge, then her feet on the top (ledge.js; measured from this
  // frame's pose, so it fits every model and clip)
  const pin = G.ledge.update(dt, dx, dy);
  if (pin) { dx += pin[0]; dy += pin[1]; wx = dx / G.PPM; wy = (G.world.h - dy) / G.PPM; G.av.root.position.set(wx, wy, 0); }
  // climbing: her hands on the wall's edge (the screen side or the window side), not past it
  const cpin = pinClimb(dt);
  if (cpin) { dx += cpin; wx = dx / G.PPM; G.av.root.position.set(wx, wy, 0); }
  // dragged: the spot you grabbed stays exactly under the cursor, whatever the clip and the swing do
  const dpin = pinGrab(dx, dy);
  if (dpin) { dx += dpin[0]; dy += dpin[1]; wx = dx / G.PPM; wy = (G.world.h - dy) / G.PPM; G.av.root.position.set(wx, wy, 0); }
  // her arms and spine, where something asks for them (holding hands); not while she hangs, climbs, flies, falls
  G.upper.allowed = G.body.state === 'ground' && !G.brain.asleep && !big.on;
  G.upper.update(dt, G.av, G.anim);
  // no forearm or hand in her own body, whoever posed them (not where ledge.js or a seat has her hands)
  G.upper.guard(dt, G.av, ['ground', 'held', 'air', 'fly'].includes(G.body.state) && !G.brain.asleep && G.brain.pose !== 'peek');
  G.ledge.handsIK();
  parts('after', dt, now);
  G.av.blush?.update(dt, now);
  const lies = drapeOn();
  G.av.drape.update(dt, lies);
  G.av.vrm.update(Math.min(dt, 1 / 30));
  springStep(dt, walking);
  shade(dt, !big.on);
  G.av.root.updateMatrixWorld(true);
  if (!G.armBench?.how) G.armBench?.step(dt);
  if (G.ledge.wH > 0.99 && G.body.state === 'hang') checkGrip();
  if (G.S.debug?.jumps && lies) { const [d, n] = G.av.drape.inside(lies); stats.drape = [Math.round(d * G.PPM), n]; } else stats.drape = null;

  fitCanvas();
  if (G.portraitOf && !big.on) portrait(now);
  if (big.on) bigFrame(dt);
  else {
  // her posed box on screen -> canvas placement (moves only when she nears its edge), camera, input box
  const box = boneBox(dx, dy, wx, wy, dt);
  // Fast moves (falling, thrown, dragged, flying, riding): the canvas follows her every frame, so its
  // picture barely changes and the CSS move carries the motion. With a still canvas she slid across it
  // and the canvas jumped back every few frames; if WebKit shows the new canvas position and the new
  // picture one frame apart, that jump is a visible hitch (the "hard fall lags").
  const fast = G.body.state === 'air' || G.body.state === 'held' || G.body.state === 'fly' || Math.abs(G.body.lag[0]) + Math.abs(G.body.lag[1]) > 2;
  placeCanvas(box, fast);
  const [cx, cy] = G.canvasAt;
  cam.position.set((cx + G.CW / 2) / G.PPM, (G.world.h - (cy + G.CH / 2)) / G.PPM, 5);
  renderer.render(scene, cam);
  canvas.style.transform = `translate(${cx}px, ${cy}px)`;
  if (G.S.debug?.jumps) checkHold();
  if (G.trace) traceStep(rawDt);
  if (G.strip) stripStep(rawDt, cx, cy);
  if (G.armBench?.how) G.armBench.step(dt);
  G.film?.(now, cx, cy, G.CW, G.CH);
  // behind an edge (peeking): hide the part of her past it
  const ck = G.brain.clip ? `${G.brain.clip.hide < 0 ? Math.max(0, Math.round(G.brain.clip.x - cx)) + 'L' : Math.max(0, Math.round(cx + G.CW - G.brain.clip.x)) + 'R'}` : '';
  if (ck !== clipKey) {
    clipKey = ck;
    canvas.style.clipPath = !ck ? '' : G.brain.clip.hide < 0 ? `inset(0 0 0 ${parseInt(ck)}px)` : `inset(0 ${parseInt(ck)}px 0 0)`;
  }
  updateRect(box, dy, cx, cy);
  if (G.pictureWanted) takePicture();
  updateBubble(box);
  if (!hud.hidden) hud.style.transform = `translate(${Math.max(0, box.x1)}px, ${Math.max(0, box.y1 - 18)}px)`;
  }
  G.drawn = true;

  parts('drawn', now);
  G.feelings.tick(now);                             // the cursor rests on her (feelings.js)

  // A release we never saw (shouldn't happen with Wayland's implicit grab): don't stay "pressed" forever.
  if (G.press && now - lastMouse > (G.body.state === 'held' ? 8000 : 2000)) endPress(false);

  // --- frame policy ---
  const shot = G.anim.shotName;
  const moving = G.body.moving || drag.swing !== 0 || sway.a !== 0 || G.press !== null;
  if (moving || G.anim.busy || G.hovering) G.lastActivity = now;      // a task that is only waiting is not activity
  const R = G.S.render, idleFor = now - G.lastActivity;
  const alive = G.LIFE.liveliness > 0 && !G.brain.asleep;     // life layer on: no rest, the idle keeps going
  let kind = 'timer', fps, wait = Infinity;
  if (big.on) {
    kind = 'raf'; fps = R.fps_big;                  // Big Screen / screen saver: the whole screen, smooth
  } else if (G.body.state === 'held') {
    kind = 'raf'; fps = R.fps_drag;                 // dragged: as fast as the cursor (the display rate)
  } else if (G.body.state === 'air' || G.body.state === 'pull' || G.body.lag[0] || G.body.lag[1] || drag.swing !== 0 || ACTIVE_SHOTS.has(shot) || G.gait.clipped || sizeTarget || G.talk.talking || G.upper.active) {
    kind = 'raf'; fps = R.fps_active;
  } else if (walking || G.body.state === 'climb' || G.body.state === 'fly' || G.anim.fading || shot || sway.a !== 0 || G.anim.loopName === 'dance') {
    kind = 'raf'; fps = shot === 'gesture' ? R.fps_gesture : R.fps_walk;
  } else if (G.body.state === 'hang') {
    kind = 'raf'; fps = R.fps_gesture;
  } else if (G.anim.busy || G.anim.blinking || G.hands.active || G.av.blush?.busy || parts('busy') || idleFor < R.settle * 1000) {
    kind = 'raf'; fps = 36;                         // blink, expression fade, hair settling
  } else if (alive) {
    // the idle keeps playing: just enough frames that no bone jumps more than ~smooth_px per frame
    kind = 'raf';                                   // timers are too uneven for a moving idle
    const L = G.LIFE, top = Math.max(L.life_fps_min, Math.min(72, L.life_fps * L.liveliness));
    const want = motionPx / Math.max(0.3, L.smooth_px);
    lifeFps = want > lifeFps ? want : lifeFps + (want - lifeFps) * Math.min(1, dt * 0.8);   // up at once, down slowly
    fps = Math.round(Math.max(L.life_fps_min, Math.min(top, lifeFps)));
  } else if (idleFor < R.rest_after * 1000) {
    fps = R.fps_idle;
  } else {
    fps = G.anim.timeScale > 0.01 ? 12 : G.brain.asleep ? R.fps_sleep : R.fps_rest;   // 12: the clip slowing to a stop
  }
  // the cursor is moving and she follows it (or it is near her): enough frames that her head never stutters
  if (alive && G.LIFE.look_at_cursor && G.cursor && G.headAt && G.body.state !== 'climb' && G.body.state !== 'hang' && G.body.state !== 'pull') {
    const near = Math.hypot(G.cursor.x - G.headAt[0], G.cursor.y - G.headAt[1]) < G.H * 1.5;
    if (G.hovering || G.follow.turning || now - G.cursor.t < 900 || (near && now - G.cursor.t < 2500)) {
      if (kind !== 'raf' || fps < G.LIFE.cursor_fps) { kind = 'raf'; fps = Math.max(fps || 0, Math.round(G.LIFE.cursor_fps)); wait = Infinity; }
    }
  }
  G.anim.rest(!alive && idleFor >= R.rest_after * 1000);
  if (kind === 'timer') wait = Math.min(G.anim.nextBlinkIn * 1000 + 1, G.brain.nextInMs(now) + 1);
  if (G.screencast) fps = Math.min(fps, R.fps_screencast);
  G.sched.set(kind, fps, wait);

  // stats
  const mode = kind === 'raf' ? `raf${Math.round(G.sched.effective(fps))}` : `t${fps}`;
  stats.swayMax = Math.max(stats.swayMax || 0, +Math.abs(sway.a).toFixed(3));
  stats.frames++; stats.modes[mode] = (stats.modes[mode] || 0) + 1;
  stats.intervals.push(rawDt * 1000); stats.js.push(performance.now() - t0);
  stats.lastPlan = mode; stats.lastKind = kind; stats.lastFps = fps;
}

function onBodyEvent(ev) {
  if (ev.kind === 'land') {
    if (!ev.soft && !ev.low && ev.impact > 450) send('sound', { kind: ev.impact > 1100 ? 'landing_hard' : 'landing' });
    if (!ev.soft && !ev.low && ev.impact > 250 && G.brain.pose === 'stand') {
      const hard = ev.impact > 1100 && !G.brain.expectFall && G.anim.has('land_hard');
      G.anim.once(hard ? 'land_hard' : 'land', { fade: ev.slid ? 0.16 : 0.05, dead: ev.slid ? 0 : 0.18, fadeOut: hard ? 0.5 : 0.35 });      // (dead: her arms and hair come down with her, no step at the touch)
      if (hard) mood('surprised', 0.7, 900, 0);
    }
    mood('surprised', 0);
    if (ev.flew && G.brain.pose === 'stand' && G.anim.has('fly_land')) G.anim.once('fly_land', { fade: 0.25, fadeOut: 0.4 });
  } else if (ev.kind === 'regrip') {
    mood('surprised', 0.6, 1000, 0);                    // her hands had to move to another edge
  } else if (ev.kind === 'bounce') {
    G.anim.once('land', { fade: 0.05, fadeOut: 0.2 });
  } else if (ev.kind === 'hit') {                       // a screen edge (wall, ceiling) hit hard: the hard landing's sound and cooldown
    if (ev.impact > 1100) send('sound', { kind: 'landing_hard' });
  } else if (ev.kind === 'fall') {
    if (!G.brain.expectFall) mood('surprised', 0.6);
  } else if (ev.kind === 'jump' || ev.kind === 'takeoff') {
    mood('happy', 0.35, 1200, 0);
  }
  G.brain.onEvent(ev);
  send('evt', { kind: ev.kind, ...ev });
}

// "z z z" while she sleeps (changes only on the slow rest frames)
let bubbleText = '';
function updateBubble(b) {
  if (G.talk?.visible) { bubbleText = ''; G.talk.place(G.headAt, b, G.world.w, G.world.top ?? 0, [G.panel.rect(), G.chat?.rect(), G.cardAt].filter(Boolean), G.world.h); return; }
  const want = G.brain.asleep && G.anim.eyes > 0.9 ? ['z', 'z z', 'z z Z'][Math.floor(performance.now() / 1500) % 3] : '';
  if (want !== bubbleText) { bubbleText = want; bubble.textContent = want; bubble.hidden = !want; }
  if (want) bubble.style.transform = `translate(${Math.round(b.x2 - G.H * 0.05)}px, ${Math.round(b.y1 - G.H * 0.02)}px)`;
}

// What she is doing, for the speech bubbles (talk.js): held, window_sit, sit, dance, or null.
function talkState() {
  if (G.brain.asleep || !G.LIFE.liveliness || big.on) return null;
  if (G.body.state === 'held') return G.body.snap?.kind === 'sit' ? 'window_sit' : 'held';
  if (G.anim.shotName === 'dance' || G.anim.loopName === 'dance') return 'dance';
  if (G.body.state !== 'ground') return null;
  if (G.brain.seat === 'edge') return G.body.platform === 'floor' ? 'sit' : 'window_sit';
  if (G.brain.seat === 'floor' || G.brain.seat === 'lie') return G.body.platform === 'floor' ? 'sit' : 'window_sit';
  return null;
}

startTouch(); startSignals(); startStats();
G.chat = startChat({ act: G.act, settings: () => G.S, box: () => G.rect, world: G.world, held: () => G.press !== null || G.body.state === 'held', left: pointerLeft, talk: G.talk,
  stay: (ms) => { G.brain.next = performance.now() + ms; G.sched.wake(); } });      // she has time for you: for so long nothing of her own
G.brain.api.life = startLife({ reason: (what, o) => G.brain.api.wants?.reason(what, o), act: G.act, chat: G.chat, talk: G.talk, likes: G.feelings.likes, brain: () => G.brain, settings: () => G.S, focus: () => G.focusing || G.S.awareness.strength === 'focus', log: (k, d) => send('evt', { kind: k, ...d }) });      // her own plans
await startParts();
hud.hidden = !G.S.debug.hud;
send('ready', { w: innerWidth, h: innerHeight, dpr: devicePixelRatio });
G.sched.wake();
