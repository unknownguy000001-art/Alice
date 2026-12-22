// Test hooks: 'test:<cmd> <args>' through the D-Bus Do method, and what the tests measure in a frame.
import { boot, send } from './bridge.js';
import { G, canvas, _gv } from './state.js';
import { solePoints } from './gait.js';
import { cam, BUFFER_MS, buf, holdPoint } from './stage.js';
import { sizeTarget, endPress, pickGrab } from './touch.js';
import { stats, prevBone, hipTrail } from './stats.js';
import { prevRoot, _hd } from './pose.js';
import { headYaw } from './look.js';

// Test hooks (tools/stucktest.py, edgetest.py; through the D-Bus Do method as 'test:<cmd> <args>'):
//   place X Y   put her at (X, Y) (her feet), falling from there
//   catch X Y   put her there and let go as if dropped: she catches an edge at her chest if there is one
//   hover X Y   flying, hovering at (X, Y)
//   blush L     cheeks at level L (0..1)
//   lips S      made-up lips for S seconds, as her voice moves them
//   reactfree   her reactions forget when the last ones were (no waiting for the strength's limit and cooldowns)
//   fall        she loses her hold: falls from whatever she does (climbing, hanging, ...)
//   shot STATE NAME   play a one-shot clip of that state, the one whose file name has NAME in it
//   slow K      she moves at K times her speed (0.3: slow motion; 1: normal again)
//   walk DX     walk DX px from where she is (right: +)
//   trace S     S seconds of her walking, frame by frame: where she is, her turn, her soles on the screen, her look ('trace' events)
//   strip S N   a picture of her every S seconds, N of them on one sheet (saved like a picture of her; ALICE_PICTURES: where)
//   film S FPS  pictures of her for S seconds (film.js); from then on the desktop is only what 'world JSON' says (a made-up one)
//   jump DX     a jump on the spot, DX px to the side
//   her WHAT    she does that by herself (as if she had chosen it)
//   mouse X Y   a made-up cursor at (X, Y) (with film: yours is not used)
//   drag DX S   picked up by the chest without a mouse, swung DX px to each side for S seconds, let go
//   dead 0|1, drape 0|1   dead blending, the hair-and-skirt ledge off or on (to compare)
//   springs bench         springbench.js: the same movement at 16, 36, 72, 144 frames per second ('springs' event)
//   springs hang          hangbench.js: how far her long strands hang from straight down once she is still ('hang' event and a picture)
//   springs cover         hangbench.js: how much of her hips her skirt leaves bare in the pose she is in ('cover' event and a picture)
//   arms [LABEL PHASE ..]  armbench.js: a made-up cursor round her, how deep her hands and forearms go into her ('arms' event and a picture)
//   hands [plain|measure|film SCENE ..]  handbench.js: a cursor that moves like a real hand, and what she makes of it ('hands' event)
//   seams [now own nobody noarm nomodel nothing]  seambench.js: do her clothes tear with an arm up or across? (without: her body, her arms, the model's shapes; 'seams' event and a picture)
//   ui NAME     where that part of the settings panel is (a 'ui' event; panel.js probe)
//   set KEY V    change a setting as the panel does (V: JSON)
//   hold S      her brain does nothing for S seconds (she stays where she is: a hang goes on)
//   wheel MS N N ..   mouse wheel over her, a notch every MS ms: -8 14 = 8 notches smaller, then 14 bigger (an 'evt' sized at the end)
//   slide LO HI S END   the Size slider dragged up and down between LO and HI px for S seconds, let go at END ('sized')
function testDrag(dx, secs) {
  const x0 = G.rect.x + G.rect.width / 2, y0 = G.rect.y + G.rect.height * 0.4, t0 = performance.now();
  pickGrab(x0, y0); G.body.grabAt(x0, y0);
  const step = () => {
    const t = (performance.now() - t0) / 1000; G.lastActivity = performance.now();
    if (t >= secs || G.body.state !== 'held') { if (G.body.state === 'held') G.body.release(); G.sched.wake(); return; }
    G.body.dragTo(x0 + dx * Math.sin(Math.max(0, t - 1) * 2.4) * Math.min(1, t), y0 - Math.min(1, t * 1.5) * G.H * 1.2);
    G.sched.wake(); requestAnimationFrame(step);
  };
  step();
}
export function testCommand([cmd, a, b, ...more]) {
  if (cmd === 'wheel') {
    const notches = [b, ...more].map(Number).flatMap((n) => Array(Math.abs(n)).fill(Math.sign(n)));
    const id = setInterval(() => {
      if (!notches.length) { if (!sizeTarget && !buf.due) { clearInterval(id); send('evt', { kind: 'sized', height: G.S.avatar.height, buffers: buf.made }); } return; }
      canvas.dispatchEvent(new WheelEvent('wheel', { deltaY: -100 * notches.shift(), clientX: G.rect.x + G.rect.width / 2, clientY: G.rect.y + G.rect.height / 2, bubbles: true, cancelable: true }));
    }, Math.max(10, +a || 70));
    return;
  }
  if (cmd === 'slide') {
    const [lo, hi, secs, end] = [a, b, ...more].map(Number), t0 = performance.now();
    const step = () => {
      const t = (performance.now() - t0) / 1000, f = (t / 2.5) % 1;
      if (t < secs) { G.panel.try('avatar.height', Math.round(lo + (hi - lo) * (f < 0.5 ? f * 2 : 2 - f * 2))); requestAnimationFrame(step); return; }
      G.panel.save('avatar.height', end);
      setTimeout(() => send('evt', { kind: 'sized', height: G.S.avatar.height, buffers: buf.made }), BUFFER_MS * 2);
    };
    step();
    return;
  }
  if (cmd === 'click') { G.press = { x: G.rect.x + G.rect.width / 2, y: G.rect.y + G.rect.height * (a === 'head' ? 0.1 : 0.6) }; endPress(true); return; }   // (tests: a click on her, no mouse)
  if (cmd === 'reactfree') { G.react.last = -1e9; G.react.at.clear(); return; }      // (tests: no waiting for the strength's limit)
  if (cmd === 'blush') { G.av.blush?.set(+a || 0); G.lastActivity = performance.now(); return; }
  if (cmd === 'lips') {
    const t0 = performance.now(), id = setInterval(() => {
      const t = (performance.now() - t0) / 1000, v = ['aa', 'ih', 'ou', 'ee', 'oh'], i = Math.floor(t * 6) % 5, open = Math.sin((t * 6 % 1) * Math.PI);
      G.anim.lips = t < (+a || 3) ? Object.fromEntries(v.map((n, j) => [n, j === i ? open : 0])) : null; if (!G.anim.lips) clearInterval(id); G.sched.wake();
    }, 16); return;
  }
  if (cmd === 'fall') { G.brain.abort('test'); G.body.fall('test'); G.lastActivity = performance.now(); return; }
  if (cmd === 'shot') { G.anim.once(a, { fade: 0.3, fadeOut: 0.5, match: b && new RegExp(b) }); G.lastActivity = performance.now(); return; }
  if (cmd === 'slow') { G.slow = Math.max(0.05, Math.min(1, +a || 1)); return; }
  if (cmd === 'walk') { const to = +a || 0; G.brain.abort('test'); G.body.walkTo(G.body.x + to); G.lastActivity = performance.now(); return; }
  if (cmd === 'trace') { G.trace = { left: +a || 5, t: 0, rows: [] }; return; }
  if (cmd === 'strip') { G.strip = { every: +a || 0.1, n: +b || 20, i: 0, t: 0, c: null }; return; }
  if (cmd === 'world') { window.aliceReceive({ type: 'world', made: true, world: JSON.parse(a) }); return; }
  if (cmd === 'film') { import('./film.js').then((m) => { G.film = m.film({ secs: +a, fps: +b, canvas, send, where: () => ({ text: G.talk.text.slice(0, G.talk.shown), head: G.headAt, task: G.brain.taskName, loop: G.anim.shotName || G.anim.loopName, clip: G.brain.clip, bubble: G.talk.at, mouse: G.cursor && [G.cursor.x, G.cursor.y], blush: G.av.blush?.level }) }); G.sched.wake(); }); return; }
  if (cmd === 'her') { G.brain.start(a, performance.now(), false, {}, 'her'); G.lastActivity = performance.now(); return; }
  if (cmd === 'mouse') { G.cursor = { x: +a, y: +b, t: performance.now() }; canvas.dispatchEvent(new MouseEvent('mousemove', { clientX: +a, clientY: +b, bubbles: true })); G.sched.wake(); return; }
  if (cmd === 'dead') { G.anim.deadBlend = a !== '0'; return; }
  if (cmd === 'drape') { G.av.drape.enabled = a !== '0'; return; }
  if (cmd === 'jump') {
    G.brain.abort('test'); G.anim.once('crouch', { fade: 0.12, fadeOut: 0.12 });
    setTimeout(() => { const p = G.body.plat(G.body.platform); if (p && G.body.state === 'ground') G.body.jumpTo(p, G.body.x + (+a || 0)); G.sched.wake(); }, 260 / G.slow);
    G.lastActivity = performance.now(); return;
  }
  if (cmd === 'springs') {
    if (a === 'bench') Promise.all([import('./springbench.js'), import('./whipbench.js')]).then(([m, w]) => { const whip = w.whip(G.av); if (b === 'whip') { send('evt', { kind: 'springs', whip }); return; } send('evt', { kind: 'springs', ...m.bench(G.av, G.PPM, b), whip }); prevRoot.copy(G.av.root.position); G.hairOf = null; })
      .catch((e) => send('error', { where: 'springbench', msg: String(e?.stack || e) }));
    else if (a === 'hang') import('./hangbench.js').then((m) => { const { img, ...r } = m.hang(G.av); send('evt', { kind: 'hang', ...r }); send('picture', { data: img }); prevRoot.copy(G.av.root.position); G.hairOf = null; })
      .catch((e) => send('error', { where: 'hangbench', msg: String(e?.stack || e) }));
    else if (a === 'cover') import('./hangbench.js').then((m) => { const { img, ...r } = m.cover(G.av); send('evt', { kind: 'cover', loop: G.anim.loopName, ...r }); send('picture', { data: img }); }).catch((e) => send('error', { where: 'hangbench', msg: String(e?.stack || e) }));
    else if (a === 'hangs') import('./hangs.js').then(async (m) => {        // (her clip held at its first pose: hair falls in front of an arm or behind it, as she happens to stand)
      const act = G.anim.loop?.action; if (act) { act.time = 0; act.paused = true; } const hold = setInterval(() => { G.lastActivity = performance.now(); G.sched.wake(); }, 100);
      await new Promise((r) => setTimeout(r, 2500)); const rows = await m.hangs(G.av); if (b) send('picture', { data: (await import('./hangbench.js')).picture(G.av, [], [b, ...more].join(' ')) }); clearInterval(hold); if (act) act.paused = false; send('evt', { kind: 'hangs', url: boot.model, measured: m.measured(G.av), rows });
    }).catch((e) => send('error', { where: 'hangs', msg: String(e?.stack || e) }));
    G.lastActivity = performance.now(); return;
  }
  if (cmd === 'arms') { armTest(a || '', [b, ...more].filter(Boolean)).catch((e) => send('error', { where: 'armbench', msg: String(e?.stack || e) })); G.lastActivity = performance.now(); return; }
  if (cmd === 'hands') { armTest(a || 'measure', [b, ...more].filter(Boolean), true).catch((e) => send('error', { where: 'handbench', msg: String(e?.stack || e) })); G.lastActivity = performance.now(); return; }
  if (cmd === 'seams') { import('./seambench.js').then((m) => m.run(G.av, [a, b, ...more].filter(Boolean).length ? [a, b, ...more].filter(Boolean) : undefined)).then(({ res, img }) => { prevRoot.copy(G.av.root.position); G.hairOf = null; send('evt', { kind: 'seams', res }); send('picture', { data: img }); }).catch((e) => send('error', { where: 'seambench', msg: String(e?.stack || e) })); G.lastActivity = performance.now(); return; }
  if (cmd === 'hold') { G.brain.abort('test'); G.brain.holdUntil = performance.now() + (+a || 0) * 1000; return; }
  const x = +a, y = +b;
  if (!Number.isFinite(x) || !Number.isFinite(y)) return;
  if (cmd !== 'drag') G.brain.abort('test');
  G.body.place(x, y);
  hipTrail.length = 0; prevBone.clear();      // a teleport, not a pop
  if (cmd === 'drag') { testDrag(x, y); return; }
  if (cmd === 'catch') { G.body.grabAt(x, y); G.body.samples = []; G.body.release(); }
  else if (cmd === 'hover') G.body.flyTo(x, y);
  G.lastActivity = performance.now();
}
// The tests' check: each drawn hand (raw bones, after everything) against where it should hold: how far its knuckles
// are from there (px), and how far to her own side of the middle of the grip they are (px; below 0: her hands are crossed).
export function checkGrip() {
  const p = [];
  for (const side of ['left', 'right']) {
    const b = G.av.vrm.humanoid.getRawBoneNode(side + 'MiddleProximal') || G.av.vrm.humanoid.getRawBoneNode(side + 'Hand');
    if (!b) return;
    b.getWorldPosition(_gv); p.push([_gv.x * G.PPM, G.world.h - _gv.y * G.PPM, _gv.z * G.PPM]);
  }
  const [l, r] = p, y = G.ledge.edge, gaps = [l[1] - y + G.ledge.up.left * G.PPM, r[1] - y + G.ledge.up.right * G.PPM];
  const worst = Math.abs(gaps[0]) > Math.abs(gaps[1]) ? gaps[0] : gaps[1];
  if (stats.hangGap === undefined || Math.abs(worst) > Math.abs(stats.hangGap)) stats.hangGap = +worst.toFixed(1);
  const own = ((l[0] - r[0]) * Math.cos(G.anim.yaw) - (l[2] - r[2]) * Math.sin(G.anim.yaw)) / 2;
  if (stats.hangOwn === undefined || own < stats.hangOwn) stats.hangOwn = +own.toFixed(1);
  stats.hangEdge = G.ledge.edge; stats.hangHands = [l.slice(0, 2).map(Math.round), r.slice(0, 2).map(Math.round)];
}
// test:arms, test:hands: her hands and a made-up cursor (armbench.js, handbench.js: `real`, with your own settings)
async function armTest(label, phases, real = false) {
  const { ArmBench } = await import('./armbench.js'), HandBench = real && (await import('./handbench.js')).HandBench, mouse = (type, x, y) => canvas.dispatchEvent(new MouseEvent(type, { clientX: x, clientY: y, button: 0, bubbles: true }));
  const was = { S: G.S, look: G.LIFE.look_at_cursor }, x0 = G.body.x, floor = G.world.h; let last = [0, 0];
  const done = (e) => { G.S = was.S; G.LIFE.look_at_cursor = was.look; G.armBench = null; G.cursor = null; if (G.hands.active) G.hands.letGo(null); send('evt', { model: G.av.info?.name, ...e }); };
  G.armBench = new (real ? HandBench : ArmBench)({ yaw: () => [G.anim.yaw, G.body.state === 'ground' && !G.gait.mode && !G.anim.shotName?.startsWith('land'), (G.anim.look.ey ?? 0) + G.anim.yaw, G.anim.look.yaw + G.anim.yaw], av: G.av, H: G.H, ppm: G.PPM, chest: () => [G.hipsAt[0], G.hipsAt[1] - G.H * 0.16], head: () => G.headAt, hand: (s) => G.hands.knucklePx(s),
    cursor: (x, y) => { last = [x, y]; G.cursor = { x, y, t: performance.now() }; mouse('mousemove', x, y); }, press: (x, y) => { last = [x, y]; mouse('mousedown', x, y); if (G.press) G.press.t -= 1000; }, release: () => mouse('mouseup', ...last), clip: () => G.anim.shotName || `${G.anim.loopName} ${G.hands.active ? G.hands.state : ''}`,
    only: (look, hold, pats) => { G.LIFE.look_at_cursor = look; G.S = { ...was.S, interact: { ...was.S.interact, hand_holding: hold, head_pat: pats, shy_hover: pats, window_sit_drag: false, edge_hide_drag: false, random_messages: false } }; },
    settle: () => { if (G.hands.active) G.hands.letGo(null); G.hands.coolUntil = 0; G.hands.armed = true; G.cursor = null; G.mouseAt = null; G.hovering = false; G.brain.holdUntil = performance.now() + 60000; if (G.body.state !== 'ground' || (real && Math.abs(G.body.x - x0) > 2)) { G.body.place(x0, floor); G.body.state = 'ground'; G.body.platform = 'floor'; } },
    canvas: () => [canvas, ...G.canvasAt, G.CW / canvas.width], state: () => (G.hands.active ? `${G.hands.side} ${G.hands.state}` : G.body.walkDir ? 'walks' : '-'), look: () => [headYaw() + (G.av.vrm.lookAt?.yaw ?? 0) / 57.3, headYaw(), G.anim.yaw], picture: (data, n) => send('picture', { data, n }),
    done: (res, img, more) => { done({ kind: real ? 'hands' : 'arms', res, ...more }); if (img) send('picture', { data: img }); } }, label, phases);
}
export function stripStep(dt, cx, cy) {
  const s = G.strip, w = Math.round(G.H * 1.1), hh = Math.round(G.H * 1.25), cols = 10, k = canvas.width / G.CW;
  s.t += dt; if (s.t < s.i * s.every) return;
  if (!s.c) { s.c = document.createElement('canvas'); s.c.width = w * cols; s.c.height = hh * Math.ceil(s.n / cols); s.g = s.c.getContext('2d'); s.g.fillStyle = '#30353c'; s.g.fillRect(0, 0, s.c.width, s.c.height); s.g.font = '11px sans-serif'; }
  const x = (s.i % cols) * w, y = Math.floor(s.i / cols) * hh, off = G.body.state === 'held' || G.body.state === 'hang' || G.body.state === 'pull', X = off && G.hipsAt ? G.hipsAt[0] : G.body.x, Y = off && G.hipsAt ? G.hipsAt[1] + G.H * 0.5 : G.body.y, sx = X - w / 2 - cx, sy = Y - G.H * 1.15 - cy;
  s.g.save(); s.g.beginPath(); s.g.rect(x, y, w - 1, hh - 1); s.g.clip();
  s.g.drawImage(canvas, x - sx, y - sy, canvas.width / k, canvas.height / k);
  s.g.fillStyle = '#667'; s.g.fillRect(x, y + G.H * 1.15, w, 1);
  for (let g = Math.ceil((G.body.x - w / 2) / 20) * 20; g < G.body.x + w / 2; g += 20) s.g.fillRect(x + g - G.body.x + w / 2, y + G.H * 1.15, 1, 5);      // the floor, a mark every 20 px
  s.g.fillStyle = '#fff'; s.g.fillText(`${s.t.toFixed(2)} ${G.gait.mode || G.anim.loopName}`, x + 4, y + 12);
  s.g.restore();
  if (++s.i >= s.n) { send('picture', { data: s.c.toDataURL('image/png'), w: s.c.width, h: s.c.height }); G.strip = null; }
}
export function traceStep(dt) {
  G.trace.t += dt; G.trace.left -= dt;
  const la = G.av.vrm.lookAt, r2 = (x) => Math.round(x * 100) / 100, hd = G.av.vrm.humanoid.getNormalizedBoneNode('head').getWorldDirection(_gv), m = G.av.vrm.meta?.metaVersion === '0' ? -1 : 1;
  const q = G.av.vrm.humanoid.getNormalizedBoneNode('hips').getWorldPosition(_hd);
  G.trace.rows.push([+G.trace.t.toFixed(4), r2(G.body.x), r2(G.body.vx), +G.anim.yaw.toFixed(4), G.gait.mode, G.anim.loopName, +(G.anim.loop?.action.time ?? 0).toFixed(3), r2(la?.yaw ?? 0), +Math.atan2(hd.x * m, hd.z * m).toFixed(3),
    r2(G.world.h - q.y * G.PPM), solePoints(G.av.vrm).map((p) => [r2(p.x * G.PPM), r2(G.world.h - p.y * G.PPM)]), G.body.walkTarget === null ? null : r2(G.body.walkTarget), +(G.anim.loop?.w ?? 0).toFixed(3)]);
  if (G.trace.rows.length >= 120 || G.trace.left <= 0) { send('evt', { kind: 'trace', rows: G.trace.rows, done: G.trace.left <= 0, ppm: G.PPM, y: G.body.y }); G.trace.rows = []; if (G.trace.left <= 0) G.trace = null; }
}

// The tests' check: the part of her that is held (soles; seat: the height of her hips and where her body is, for her hips
// sway in some clips; hanging: her knuckles) against the point that holds her, as % of her height, taken from where the canvas really is on the page. Its spread must not grow while her size changes.
export function checkHold() {
  const hangs = G.body.state === 'hang' && G.ledge.wH > 0.99;
  if (!hangs && (G.body.state !== 'ground' || G.body.walkDir || G.body.lag[0] || G.body.lag[1])) return;
  let n = 0; _hd.set(0, 0, 0); let low = Infinity;
  for (const b of hangs ? ['leftMiddleProximal', 'rightMiddleProximal'] : G.brain.seat ? ['hips'] : ['leftFoot', 'rightFoot']) {
    const k = G.av.vrm.humanoid.getRawBoneNode(b); if (!k) return;
    k.getWorldPosition(_gv); _hd.add(_gv); low = Math.min(low, _gv.y); n++;
  }
  const [, tx, ty] = /translate\((\S+)px, (\S+)px\)/.exec(canvas.style.transform).map(Number), hp = holdPoint();
  const x = tx + ((G.brain.seat && !hangs ? G.av.root.position.x : _hd.x / n) - cam.position.x - cam.left) / (cam.right - cam.left) * parseFloat(canvas.style.width);
  const y = ty + (cam.position.y + cam.top - (G.brain.seat || hangs ? _hd.y / n : low)) / (cam.top - cam.bottom) * parseFloat(canvas.style.height);
  const v = [(x - hp[0]) / G.H * 100, (y - hp[1]) / G.H * 100], h = stats.hold ||= [v[0], v[0], v[1], v[1]];
  h[0] = Math.min(h[0], v[0]); h[1] = Math.max(h[1], v[0]); h[2] = Math.min(h[2], v[1]); h[3] = Math.max(h[3], v[1]);
}
