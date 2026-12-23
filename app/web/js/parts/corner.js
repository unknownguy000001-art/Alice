// Her own place on the desktop: a bed, a desk with a chair, a lamp, a shelf with the things she keeps. (js/parts.js says how a part works; docs/corner.md)
//
// The furniture is drawn once (corner/draw.js, corner/furniture.js) into still pictures under her canvas. What stands in front of her hides her
// through its unseen shape in her own picture (`solid`), so nothing is drawn twice and nothing runs per frame while she is elsewhere.
// She "walks into" the room by its shapes coming nearer (`deep`, metres) while she stays where the camera has her, and by the floor going up a little (`up`).
import * as THREE from 'three';
import { send, on } from '../bridge.js';
import { ROOT, canvas } from '../state.js';
import { scene, renderer, big } from '../stage.js';
import { loadSource, retarget, placeClip } from '../clips.js';
import { picture, SLANT } from './corner/draw.js';
import * as F from './corner/furniture.js';

const MADE_FOR = 1.434;                               // the height of the girl the furniture is measured for
const LOOK = { soft: 0.55, line: 1 };                 // of the two ways it was tried (hard two tones, soft like a painting): between, nearer to soft
const EASE = (t) => t * t * (3 - 2 * t);
const _v = new THREE.Vector3(), _a = new THREE.Vector3(), _b = new THREE.Vector3(), _q = new THREE.Quaternion(), UP = new THREE.Vector3(0, 1, 0);

export function start(G) {
  let D = null; fetch(new URL('app/defaults/corner.json', ROOT)).then((r) => r.json()).then((d) => { D = d; G.sched.wake(); }, (e) => send('error', { where: 'corner.json', msg: String(e) }));
  const el = (cls, parent = null) => { const e = document.createElement('div'); e.className = cls; if (parent) parent.append(e); return e; };
  const root = el('corner'), under = el('corner-shadow'), glow = el('corner-glow'), tag = el('corner-tag');
  canvas.before(root); canvas.after(glow, tag); tag.hidden = true;
  const st = { seen: false, hideAt: 0, made: '', want: '', wantAt: 0, k: 1, ppm: 0, X: 0, deep: 0, up: 0, moves: {}, cover: 0, coverTo: 0, tick: 0, wrote: -1e9, near: null, lit: false, arms: null, hug: false, hold: null };
  const own = { id: 'corner', own: true, x1: 0, x2: G.world.w, y: G.world.h };
  G.body.own = [own]; G.body.plats.set(own.id, own);
  let base = null, cover = null, soft = null, solid = null, wall = null, anim = null, things = [], slots = [], pen = null, hugged = null;
  const room3 = new THREE.Group(); scene.add(room3); room3.visible = false;

  // --- where things are ---
  const px = (x) => st.X + x * st.ppm, py = (y, z = 0) => G.world.h - (y - SLANT * z) * st.ppm;
  const place = () => {
    const w = (F.BOX[2] - F.BOX[0]) * st.ppm, left = G.S.corner?.side === 'left';
    st.X = left ? w - F.BOX[2] * st.ppm + G.H * 0.5 : G.world.w - F.BOX[2] * st.ppm - 4;                  // (left: room to walk round the desk)
    root.style.transform = `translate(${Math.round(px(F.BOX[0]))}px, ${Math.round(py(F.BOX[3]))}px)`;
    const [lx, ly, lz] = F.LAMP, r = 1.05 * st.ppm;
    Object.assign(glow.style, { width: 2 * r + 'px', height: 2 * r + 'px', transform: `translate(${px(lx) - r}px, ${py(ly - 0.05, lz) - r}px)` });
    own.x2 = G.world.w; rects();
  };

  // --- the pictures: made when they are first needed, again for another size ---
  function make() {
    const key = `${G.PPM.toFixed(2)} ${devicePixelRatio} ${G.av.height}`; if (key === st.made) return;
    const t0 = performance.now(); st.made = key; st.k = G.av.height / MADE_FOR; st.ppm = G.PPM * st.k;
    const dpr = G.S.render.pixel_ratio || devicePixelRatio, opts = (o = {}) => ({ ...LOOK, ...o });
    root.replaceChildren(); base = cover = soft = null; if (solid) { room3.remove(solid); solid.geometry.dispose(); solid.material.dispose(); }
    const { T, glows } = F.room(), made = F.blanket(false);
    for (const m of [...made.group.children]) { m.userData.id = ++T.n; T.group.add(m); }
    base = picture(renderer, T, F.BOX, st.ppm, dpr, opts()); solid = T.solid(); T.free(); root.append(base); room3.add(solid); room3.scale.setScalar(st.k);
    const cb = [F.COVER.x1 - 0.06, 0.12, F.COVER.x2 + 0.06, 1.1], B = F.blanket(true); cover = picture(renderer, B, cb, st.ppm, dpr, opts()); B.free();
    const local = (x, y) => [(x - F.BOX[0]) * st.ppm, (F.BOX[3] - y) * st.ppm];
    const put = (e, x, y) => { const [a, b] = local(x, y); e.style.left = a + 'px'; e.style.top = b + 'px'; };
    root.append(under); cover.className = 'corner-cover'; put(cover, cb[0], cb[3]); root.append(cover);
    const p = new F.Pillow(); soft = picture(renderer, p, [-0.3, -0.28, 0.3, 0.32], st.ppm, dpr, opts()); p.free(); soft.className = 'corner-soft'; put(soft, F.PILLOW[0] - 0.3, F.PILLOW[1] - SLANT * F.PILLOW[2] + 0.32); under.before(soft);
    for (const [x, y] of glows) { const g = el('corner-bulb', root); g.style.width = g.style.height = 0.2 * st.ppm + 'px'; put(g, x - 0.1, y + 0.1); }
    slots = []; shelve(); place(); showCover(); soft.style.opacity = st.hug ? 0 : 1;
    send('evt', { kind: 'corner', made: Math.round(performance.now() - t0) });
  }
  function shelve() {
    for (const s of slots) s.e.remove(); slots = []; if (!base) return;
    const dpr = G.S.render.pixel_ratio || devicePixelRatio, [a, b] = F.PLACES.shelf, step = (b - a - 0.08) / 6, half = 0.12;
    things.slice(0, 12).forEach((t, i) => {
      const x = a + 0.04 + step * (i % 6 + 0.5), y = F.PLACES.boards[i < 6 ? 0 : 1] - SLANT * -0.60, e = el('corner-item', root), T = F.item(t.item);
      e.append(picture(renderer, T, [-half, -0.03, half, 0.2], st.ppm, dpr, { ...LOOK, line: 0.85 })); T.free();
      Object.assign(e.style, { left: (x - half - F.BOX[0]) * st.ppm + 'px', top: (F.BOX[3] - y - 0.2) * st.ppm + 'px', width: 2 * half * st.ppm + 'px', height: 0.23 * st.ppm + 'px' });
      const s = { e, t, x, y }; slots.push(s);
      e.onmouseenter = () => { if (!G.press) tell(s); }; e.onmouseleave = () => { tag.hidden = true; };
      e.onclick = () => { if (corner.can()) G.act.do('shelf', { item: t.id }, 'you'); };
    });
    rects();
  }
  function tell(s) {
    tag.replaceChildren(); const w = document.createElement('div'); w.textContent = s.t.why; const d = el('corner-date', null); d.textContent = s.t.date; tag.append(w, d); tag.hidden = false;
    const r = tag.getBoundingClientRect(), x = Math.min(G.world.w - r.width - 8, Math.max(8, px(s.x) - r.width / 2)); tag.style.transform = `translate(${Math.round(x)}px, ${Math.round(Math.max(G.world.top + 4, py(s.y + 0.2) - r.height - 4))}px)`;
  }
  let sent = '';
  function rects() {
    const h = 0.085 * st.ppm, list = st.seen && !G.hidden ? slots.map((s) => ({ x: Math.round(px(s.x) - h), y: Math.round(py(s.y + 0.17)), width: Math.round(2 * h), height: Math.round(0.17 * st.ppm) })) : [], k = JSON.stringify(list);
    if (k !== sent) { sent = k; send('corner', { what: 'rects', rects: list }); }
  }

  // --- when it is there ---
  const empty = () => !(G.world.windows || []).length;
  const allowed = () => (G.S.corner?.show ?? 'auto') !== 'never' && !big.on && !G.S.avatar.chibi && !!anim?.variants.has('corner_sit');
  function seen(now) {
    const ready = st.near !== null && Math.abs(G.body.x - st.near) < G.H * 2.2;                  // (on her way there: as she arrives)
    const want = allowed() && (G.S.corner.show === 'always' || empty() || !!corner.using || ready || now < st.stay);
    if (want) {
      make(); if (!st.seen) { st.seen = true; root.hidden = glow.hidden = false; root.getBoundingClientRect(); place(); }
      root.classList.add('on'); st.hideAt = 0;
    } else if (st.seen && !st.hideAt) { root.classList.remove('on'); tag.hidden = true; st.hideAt = now + 900; }
    else if (st.seen && now > st.hideAt) { st.seen = false; st.hideAt = 0; root.hidden = glow.hidden = true; rects(); }
    const h = new Date().getHours(), lit = want && st.seen && (h >= 17 || h < 7 || st.lamp) && !G.brain.asleep;
    if (lit !== st.lit) { st.lit = lit; root.classList.toggle('lit', lit); glow.classList.toggle('on', lit); }
  }

  // --- her clips here ---
  async function clips(a) {
    for (const [state, list] of Object.entries(D.clips || {})) { let why = 'no file'; for (const d of list) {
      try {
        const clip = retarget(await loadSource(new URL(d.file, ROOT).href), G.av.vrm, { from: d.from, to: d.to, name: `${state}:${d.file}` }); if (a !== G.anim) return;
        if (d.place) placeClip(clip, G.av.vrm, d.place);
        if (d.turn) turned(clip, a, d.turn * Math.PI / 180);
        a.variants.set(state, [{ clip, weight: 1, speed: d.speed ?? 1, real: true, file: d.file, pingpong: !!d.pingpong, reverse: !!d.reverse }]); why = null; break;
      } catch (e) { why = String(e?.message || e); }         // the next one of the list: some are only there once downloaded
    } if (why) send('evt', { kind: 'corner', without: state, why }); }
    if (a === G.anim) { anim = a; G.sched.wake(); }
  }
  // the whole clip turned about the vertical
  function turned(clip, a, angle) {
    const hips = a.node('hips').name; _q.setFromAxisAngle(UP, angle); const q = new THREE.Quaternion();
    for (const t of clip.tracks) {
      if (!t.name.startsWith(hips + '.')) continue;
      for (let i = 0; i < t.values.length; i += t.name.endsWith('quaternion') ? 4 : 3) {
        if (t.name.endsWith('quaternion')) q.fromArray(t.values, i).premultiply(_q).toArray(t.values, i); else if (t.name.endsWith('position')) _v.fromArray(t.values, i).applyQuaternion(_q).toArray(t.values, i);
      }
    }
  }

  // --- moving about in there ---
  const go = (what, to, seconds, wait = 0) => { st.moves[what] = { from: st[what], to, t: -wait, T: seconds }; };
  function moves(dt) {
    for (const [k, m] of Object.entries(st.moves)) { m.t += dt; if (m.t <= 0) continue; st[k] = m.from + (m.to - m.from) * EASE(Math.min(1, m.t / m.T)); if (m.t >= m.T) delete st.moves[k]; }
    if (G.body.platform === own.id) { own.y = G.world.h - st.up * st.ppm; G.body.y = own.y; }
    room3.visible = !!corner.using; room3.position.set(st.X / G.PPM, 0, st.deep * st.k);
  }
  const width = () => F.COVER.x2 - F.COVER.x1;
  function showCover() {
    if (!cover) return; const c = st.cover; cover.style.opacity = Math.min(1, c * 6);
    const br = G.brain.asleep ? 1 + 0.018 * Math.sin(performance.now() / 1000 * Math.PI * 2 / 4.6) : 1;
    cover.classList.toggle('asleep', !!G.brain.asleep && c === 1);
    cover.style.transform = `scale(${(0.12 + 0.88 * c).toFixed(4)}, ${(br * (0.55 + 0.45 * c)).toFixed(4)})`;
    if (corner.using === 'desk') { const h = F.DESK.top + 0.075; wall.visible = st.deep > 0.4; wall.position.set(F.DESK.x, h / 2 - 0.1, 1.2); wall.scale.set(F.DESK.w - 0.02, h + 0.2, 1); }       // (its front: no toe comes through)
    else { wall.visible = c > 0.02; wall.position.set(F.COVER.x1 - 0.1 + (width() * (0.12 + 0.88 * c) + 0.1) / 2, 0.6, 1.2); wall.scale.set(width() * (0.12 + 0.88 * c) + 0.1, 1.2, 1); }
  }
  wall = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), new THREE.MeshBasicMaterial({ colorWrite: false, side: THREE.DoubleSide })); wall.renderOrder = -101; wall.visible = false; room3.add(wall);
  function shadow(x, y, w, a = 1) { Object.assign(under.style, { width: w * st.ppm + 'px', height: w * 0.3 * st.ppm + 'px', left: (x - w / 2 - F.BOX[0]) * st.ppm + 'px', top: (F.BOX[3] - y - w * 0.15) * st.ppm + 'px', opacity: a }); }

  const world = (x, y, z, out) => out.set((st.X + x * st.ppm) / G.PPM, (y - SLANT * z) * st.k, (z + st.deep) * st.k);       // a place in the room, where her own picture has it
  const enter = (what) => { corner.using = what; G.body.platform = own.id; own.y = G.body.y; };
  const free = () => { st.arms = null; tag.hidden = true; G.upper.drop(); G.upper.lean({}); if (st.hold) { scene.remove(st.hold.group); st.hold.free(); st.hold.slot.e.style.visibility = ''; st.hold = null; } if (pen) pen.group.visible = false; if (st.hug) { st.hug = false; if (hugged) hugged.group.visible = false; if (soft) soft.style.opacity = 1; } };

  function* come(b, x) {
    const body = G.body, floor = body.plat('floor');
    if (body.platform !== 'floor') yield* b.travel(floor, true);
    if (body.state !== 'ground') return false;
    st.near = px(x); G.sched.wake();
    // the pictures and the place need a moment when nothing of it is there yet
    if (!st.ppm) { const k = G.av.height / MADE_FOR; st.ppm = G.PPM * k; st.k = k; place(); st.near = px(x); }
    yield* b.walkTo(px(x));
    st.stay = performance.now() + 1500; const ok = body.state === 'ground' && Math.abs(body.x - px(x)) < G.H * 0.3; st.near = null;
    return ok && st.seen;
  }
  const shot = (name) => ({ until: () => G.anim.shotName !== name, timeout: 5000 });
  function* sit(b, deep, up) {
    b.pose = 'corner_sit'; b.seat = 'corner'; corner.lies = null;
    if (G.anim.has('corner_down')) { G.anim.once('corner_down', { then: 'corner_sit', fade: 0.25, fadeOut: 0.5 }); go('deep', deep, 1.0, 0.35); go('up', up, 1.0, 0.35); yield shot('corner_down'); }
    else { go('deep', deep, 0.7); go('up', up, 0.7); yield 900; }
  }
  const lay = (y) => { corner.lies = { get y() { return (G.world.h - G.body.y) / G.PPM + y * st.k; }, front: Infinity, mid: 0, face: false }; };
  const SEAT = [0.30, 0.03];                          // sitting on the edge of the bed: how far in, how far up

  const corner = {
    using: null, yaw: null, lies: null,
    get items() { return things.length; },
    get sulky() { return ['annoyed', 'hurt'].includes(G.feelings?.mood); },
    can: () => allowed() && !G.hidden && !G.panel.open,
    // a quiet step of a plan becomes her diary, once in a while
    diary(step) { return ['sitfloor', 'dangle'].includes(step.what) && corner.can() && performance.now() - st.wrote > 35 * 60000 ? { what: 'desk', options: step.options } : step; },

    // off to bed: sits down on its edge, lies down, pulls the blanket up; and up again in the morning
    *bed(b) {
      if (!(yield* come(b, F.PLACES.bed))) return;
      enter('bed'); shadow(F.PLACES.bed, F.TOP + 0.09, 0.62, 0); yield 250;
      yield* sit(b, ...SEAT); under.style.opacity = 1; lay(F.TOP);
      G.act.set_mood('sleepy', { level: 0.8, seconds: 8 }, 'corner'); yield 1500 + Math.random() * 1200;
      b.pose = 'sleep_bed'; lay(0.0); st.deep = 0.05; go('deep', 0.46, 0.4, 1.25);          // (her legs come up in front of the bed)
      go('up', F.TOP + 0.46 * SLANT, 1.5); go('cover', 1, 1.3, 0.8); shadow(-0.75, F.TOP + 0.12, 1.3);
      yield 1900; b.taskName = 'sleep'; b.asleep = true; b.sleepPose = 'sleep_bed'; G.anim.closeEyes(1);
      b.sleepUntil = Date.now() + (b.options?.minutes ?? b.B.nap_min + Math.random() * (b.B.nap_max - b.B.nap_min)) * 60000;
      for (;;) { yield { until: () => Date.now() >= b.sleepUntil, timeout: 13 * 3600000 }; if (!b.night() || b.options?.minutes) break; b.sleepUntil = Date.now() + 10 * 60000; }
      yield* corner.out(b);
    },
    // writes her diary: bent over it, her hand goes along the lines; now and then she looks up and thinks, or at you
    *desk(b) {
      if (!(yield* come(b, F.DESK.x - F.DESK.w / 2 - 0.32))) return;
      st.lamp = true; st.wrote = performance.now(); enter('desk'); go('deep', 0.58, 0.5); go('up', 0.27, 1.3, 0.1); yield 350;
      yield* b.walkTo(px(F.DESK.x)); if (G.body.state !== 'ground') return;
      yield 350; yield* sit(b, 0.58, 0.29); lay(F.TOP);
      if (!pen) { pen = F.pen(); pen.group.traverse((m) => { if (m.isMesh) m.material.uniforms.slant.value = 0; }); scene.add(pen.group); }
      const end = performance.now() + b.stay(45, 90); st.arms = { how: 'write', line: 0, at: 0, still: false }; pen.group.visible = true;
      while (performance.now() < end) {
        st.arms.still = false; G.act.do('look', { at: 'down', seconds: 14 }, 'corner'); yield 5000 + Math.random() * 6000;
        st.arms.still = true; const you = Math.random() < 0.4; G.act.do('look', { at: you ? 'you' : 'up', seconds: 2.4 }, 'corner'); G.act.set_mood(you ? 'shy' : 'relaxed', { level: 0.6, seconds: 3 }, 'corner'); yield 2500;
      }
      yield* corner.out(b);
    },
    // on the bed, her back half to you, the pillow in her arms; every so often a glance: are you looking?
    *sulk(b) {
      if (!(yield* come(b, F.PLACES.bed))) return;
      enter('bed'); G.act.set_mood('pout', { level: 0.95, seconds: 90 }, 'corner'); yield* sit(b, ...SEAT); lay(F.TOP); shadow(F.PLACES.bed, F.TOP + 0.13, 0.75); yield 500;
      if (!hugged) { hugged = new F.Pillow(); hugged.group.traverse((m) => { if (m.isMesh) m.material.uniforms.slant.value = 0; }); scene.add(hugged.group); }
      b.pose = 'sleep_sulk'; corner.yaw = -1.95; lay(0.0); go('deep', 0.44, 1.2); go('up', F.TOP + 0.44 * SLANT, 1.2); yield 900;
      st.hug = true; hugged.group.scale.setScalar(st.k); hugged.group.visible = true; soft.style.opacity = 0; st.arms = { how: 'hug' };
      const end = performance.now() + b.stay(35, 70); let n = 0;
      while (performance.now() < end) {
        G.act.do('look', { at: 'left', seconds: 9 }, 'corner'); yield 4500 + Math.random() * 3500; st.glance = 1; yield 1500; st.glance = 0;
        if (n++ === 1 && G.S.interact.random_messages !== false && D.sulk?.length) G.act.do('say', line(D.sulk), 'corner');
      }
      yield* corner.out(b);
    },
    // takes one of her things from the shelf, looks at it, puts it back
    *shelf(b, id) {
      const low = slots.slice(0, 6), s = low.find((q) => String(q.t.id) === String(id)) || low[Math.floor(Math.random() * low.length)]; if (!s && things.length && !slots.length) { st.near = px(-1); yield 600; }
      const pick = s || slots[0]; if (!pick || !(yield* come(b, pick.x + 0.17))) return;
      enter('shelf'); G.act.do('look', { at: 'up', seconds: 2 }, 'corner'); st.arms = { how: 'reach', s: pick, u: 0 }; go('up', 0.05, 0.5, 0.3); yield 1100;
      const T = F.item(pick.t.item); T.group.traverse((m) => { if (m.isMesh) m.material.uniforms.slant.value = 0; }); T.group.scale.setScalar(st.k); T.slot = pick; scene.add(T.group); st.hold = T; pick.e.style.visibility = 'hidden';
      st.arms.how = 'show'; go('up', 0, 0.5); G.act.do('look', { at: 'down', seconds: 4 }, 'corner'); G.act.set_mood('happy', { level: 0.6, seconds: 5 }, 'corner'); yield 1500;
      tell(pick); yield 3600; tag.hidden = true;
      st.arms.how = 'reach'; go('up', 0.05, 0.5); yield 1000; const h = st.hold; if (h) { scene.remove(h.group); h.free(); st.hold = null; } pick.e.style.visibility = ''; go('up', 0, 0.5); st.arms = null; G.upper.drop(); yield 700;
      corner.done(b);
    },

    // up from wherever she is in there, back onto the floor
    *out(b) {
      const what = corner.using, body = G.body, an = G.anim; if (!what) return;
      const slept = b.sleepPose === 'sleep_bed' || b.pose === 'sleep_bed', sulked = b.pose === 'sleep_sulk';
      free(); st.glance = 0; an.closeEyes(0); b.asleep = false; b.sleepUntil = 0; b.sleepPose = null;
      if (slept || sulked) {
        go('cover', 0, 0.9); corner.yaw = null; yield slept ? 500 : 50;
        b.pose = 'corner_sit'; b.seat = 'corner'; lay(F.TOP); go('deep', SEAT[0], 1.4); go('up', SEAT[1], 1.4); shadow(F.PLACES.bed, F.TOP + 0.09, 0.62); yield 1700;
        if (slept) { G.act.set_mood('sleepy', { level: 0.6, seconds: 3 }, 'corner'); st.arms = { how: 'stretch' }; yield 2300; free(); yield 700; }
      }
      if (b.pose !== 'stand') {
        b.pose = 'stand'; b.seat = null; corner.lies = null; under.style.opacity = 0;
        const d = an.has('corner_up') ? an.once('corner_up', { then: 'idle', fade: 0.3, fadeOut: 0.5 }) : 0; if (what !== 'desk') { go('deep', 0, 0.8, 0.5); go('up', 0, 0.8, 0.5); } else go('up', 0.27, 0.8, 0.4); if (d) yield shot('corner_up'); else yield 700;
      }
      if (what === 'desk' && body.state === 'ground') { yield* b.walkTo(px(F.DESK.x - F.DESK.w / 2 - 0.32)); go('up', 0, 0.6); yield 650; }
      yield { until: () => !st.moves.deep && !st.moves.up, timeout: 1500 };
      corner.done(b);
    },
    done(b) {
      if (G.body.platform === own.id) { G.body.platform = 'floor'; G.body.y = G.world.h; }
      reset(); st.stay = performance.now() + 2500; b.boredom = Math.max(0, b.boredom - 0.35); if (b.sleepPose) b.sleepPose = null;
    },
    // taken out of it (dragged): everything at once
    drop() { reset(); st.stay = performance.now() + 2500; },
  };
  const line = (list) => { const l = list[Math.floor(Math.random() * list.length)]; return { text: l.en, ja: l.ja, how: l.how }; };
  function reset() { free(); st.moves = {}; st.deep = st.up = 0; st.glance = 0; corner.using = corner.yaw = corner.lies = null; st.near = null; st.lamp = false; under.style.opacity = 0; st.cover = 0; showCover(); }
  G.corner = corner; G.brain.api.corner = corner;

  // --- her arms ---
  const bone = (n, out) => G.av.vrm.humanoid.getNormalizedBoneNode(n)?.getWorldPosition(out);
  let head = 0;
  function arms(dt, now) {
    const A = st.arms, k = st.k, up = G.upper; head += ((st.glance ? 1 : 0) - head) * Math.min(1, dt * 5);
    if (head > 0.01) { G.anim.add('neck', 0, 0.45 * head, 0); G.anim.add('head', 0, 0.75 * head, 0); }        // (over her shoulder)
    if (!A) return;
    if (A.how === 'write') {
      const [bx, by, bz] = F.BOOK; if (!A.still) { A.at += dt * 0.055; if (A.at > 0.11) { A.at = 0; A.line = (A.line + 1) % 6; } }
      const j = A.still ? 0 : 1, wx = bx - 0.012 - A.at + 0.006 * j * Math.sin(now / 62), wz = bz - 0.05 + A.line * 0.016;
      world(wx, by + 0.055 + (A.still ? 0.02 : 0.004 * Math.sin(now / 47)), wz, _a); _a.z += 0.04 * k; up.reach('right', _a, { curl: 0.75, follow: 12 });
      world(bx + 0.15, by + 0.035, bz + 0.03, _b); _b.z += 0.04 * k; up.reach('left', _b, { curl: 0.15, follow: 9 });
      up.lean({ x: A.still ? 0.14 : 0.30 }); G.anim.add('head', A.still ? 0 : 0.08, 0, 0);
    } else if (A.how === 'hug') {
      const g = hugged.group; bone('chest', _v) || bone('spine', _v); _q.setFromAxisAngle(UP, G.anim.yaw); _a.set(0, -0.03, 0.19).multiplyScalar(k).applyQuaternion(_q).add(_v); g.position.copy(_a); g.rotation.set(0, G.anim.yaw, 0.12, 'YXZ');
      for (const s of [1, -1]) { _b.set(s * 0.05, s * 0.03, 0.115).multiplyScalar(k).applyQuaternion(_q).add(_a); up.reach(s > 0 ? 'left' : 'right', _b, { curl: 0.3, follow: 10 }); }
      up.lean({ x: 0.16 });
    } else if (A.how === 'stretch') {
      for (const s of ['left', 'right']) { const L = up.shoulder(G.av, s, _a); _a.x += (s === 'left' ? 0.07 : -0.07) * k; _a.y += L * 0.96; _a.z -= 0.03 * k; up.reach(s, _a, { curl: 0.4, follow: 5 }); }
      up.lean({ x: -0.16 });
    } else if (A.how === 'reach') { world(A.s.x, 0, 0, _a); _a.y = (A.s.y + 0.05) * k; const L = up.shoulder(G.av, 'right', _b); _a.z = _b.z + L * 0.3; up.reach('right', _a, { curl: 0.35, follow: 7 }); }
    else if (A.how === 'show') { bone('chest', _v) || bone('spine', _v); _a.set(_v.x - 0.03 * k, _v.y, _v.z + 0.26 * k); up.reach('right', _a, { curl: 0.35, follow: 6 }); _b.copy(_a); _b.x += 0.07 * k; _b.y -= 0.02 * k; up.reach('left', _b, { curl: 0.25, follow: 6 }); }
  }
  // what is in her hand: where her hand is in this frame
  function held() {
    const k = st.k;
    if (pen?.group.visible) { bone('rightIndexIntermediate', _v) || bone('rightHand', _v); pen.group.position.set(_v.x, _v.y - 0.01 * k, _v.z + 0.02 * k); pen.group.rotation.set(0.5, 0, -0.5); pen.group.scale.setScalar(k); }
    if (st.hold) { bone('rightMiddleProximal', _v) || bone('rightHand', _v); st.hold.group.position.set(_v.x + 0.02 * k, _v.y + 0.0 * k, _v.z + 0.045 * k); }
  }

  on('corner', (m) => {
    if (m.what === 'items') { things = (m.items || []).slice().reverse(); if (base) { shelve(); if (m.fresh && slots[0]) { slots[0].e.classList.add('fresh'); setTimeout(() => slots[0]?.e.classList.remove('fresh'), 1600); } } G.sched.wake(); }
  });
  send('corner', { what: 'ready' });
  root.hidden = glow.hidden = true;

  return {
    before(dt, now) {
      if (D && G.anim !== anim && G.anim !== st.asked) { st.asked = G.anim; clips(G.anim); }
      const key = `${G.PPM.toFixed(2)} ${devicePixelRatio} ${G.av.height}`;
      if (key !== st.want) { st.want = key; st.wantAt = now + (st.made ? 500 : 0); }
      if (st.made && key !== st.made && now >= st.wantAt && st.seen) { make(); }
      if (now >= st.tick || st.near !== null || st.hideAt) { st.tick = now + 400; seen(now); if (st.seen) { const w = `${G.world.w} ${G.world.h} ${G.S.corner?.side}`; if (w !== st.at) { st.at = w; place(); } } }
      moves(dt); if (corner.using || st.cover > 0) showCover();
      if (corner.using && G.body.state !== 'ground') corner.drop();
    },
    after(dt, now) { if (!corner.using) { head = 0; return; } arms(dt, now); held(); },
    busy: () => Object.keys(st.moves).length > 0 || st.near !== null || !!st.arms || head > 0.02,
  };
}
