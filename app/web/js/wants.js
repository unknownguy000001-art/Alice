// Why she does what she does (home-3): no dice. She has wants (tired, bored, curious, proud, missing you, cross, late, just up); the strongest one she can
// act on now wins, and its reason stands in the log beside the start (`why`). In between, most of the time, she is just there: calm, a different way each time.
// She remembers the last hour: what a want has made her do she doesn't do the same way again in it. After a big move she rests.
// Also here: the rooms (what you use on this workspace; she comes along when you switch), coming back, and the morning.
// parts/corner.py tells the room, the way you switched and the first minute after a login; brain.js asks choose() when she is free.
import { G, ROOT, canvas } from './state.js';
import { on, send } from './bridge.js';
import * as THREE from 'three';

const HOUR = 3600e3, MIN = 60e3, BIG = new Set(['climb', 'jump', 'fly', 'hang', 'dance', 'music', 'high']);
const rand = (a, b) => a + Math.random() * (b - a), clamp = (v, a, b) => Math.max(a, Math.min(b, v));
// how long she sits with you, by what you do
const STAYS = { code: [110, 200], browse: [50, 90], music: [60, 110], game: [80, 140] };
const ABOUT = { code: 'you are working: she keeps you company, quietly', browse: 'she wants to see what you are reading', music: 'she likes this song', game: 'she watches you play' };

export function startWants() {
  let D = null; fetch(new URL('app/defaults/day.json', ROOT)).then((r) => r.json()).then((d) => { D = d; }, (e) => send('error', { where: 'day.json', msg: String(e) }));
  const br = G.brain, b = G.body, done = [], said = [], began = performance.now();
  let room = 'empty', hour = null, away = null, touched = began, calmUntil = 0, bigAt = -1e9, upAt = -1e9, cameAt = -1e9, how = 0, saidWhy = null, morning = null;
  const now_ = () => performance.now(), cursor = () => G.cursor;
  const h = () => hour ?? new Date().getHours() + new Date().getMinutes() / 60;
  const part = () => br.night() ? 'night' : h() < 11 && h() >= 4 ? 'morning' : h() >= 18 || h() < 4 ? 'evening' : 'day';
  const active = () => { const id = br.activeId; return id && (G.world.windows || []).some((w) => w.id === id) ? id : null; };      // (the window you use, also a tiled one she can't sit on)
  const tappable = () => { const id = active(), w = id && (G.world.windows || []).find((q) => q.id === id); return !!w && w.w < G.world.w * 0.85; };      // (one that fills the screen has no side to tap at)
  const beside = () => { const id = active(), w = id && (G.world.windows || []).find((q) => q.id === id); return !!w && b.x > w.x - G.H * 0.5 && b.x < w.x + w.w + G.H * 0.5; };      // (she is at the window you use)
  const talks = () => G.S.interact.random_messages !== false && !G.focusing && G.S.awareness?.strength !== 'focus';
  const minds = () => G.S.mind?.talk_first > 0 && !['off', undefined].includes(G.S.mind?.provider);        // (then the words are her mind's: mind/first.py, and here she only comes)
  const clip = (state, label) => br.api.anim.list(state)?.some((v) => v.label === label);
  function say(list) {                                // a line she hasn't said lately
    const all = D?.lines?.[list]; if (!all?.length || !talks()) return;
    const fresh = all.filter((l) => !said.includes(l.en)), l = (fresh.length ? fresh : all)[Math.floor(Math.random() * (fresh.length || all.length))];
    said.push(l.en); if (said.length > 12) said.shift();
    G.act.do('say', { text: l.en, ja: l.ja, how: l.how }, 'her');
  }
  const last = (key) => done.findLast((d) => d.key === key)?.at ?? -1e9;
  const since = (what) => now_() - (done.findLast((d) => d.what === what)?.at ?? -1e9);

  // the highest window top she could sit on and isn't on
  function high() {
    const ps = br.platforms().filter((p) => !p.floor && !p.underBar && b.fits(p, 'sit') && p.x2 - p.x1 > G.H * 0.6 && p.id !== b.platform);
    return ps.sort((p, q) => p.y - q.y)[0] || null;
  }

  // --- her wants: { name, much 0..1, why, ways: [{ do, how, options, ok }] } ---
  function wants(now) {
    const c = G.corner, can = !!c?.can(), B = br.B, night = br.night(), p = part(), e = br.energy, floor = b.platform === 'floor', win = active(), out = [];
    const want = (name, much, why, ways) => { if (much > 0) out.push({ name, much, why, ways: ways.filter((w) => w && w.ok !== false) }); };
    const yawn = { do: 'gesture', how: 'yawn', options: { clip: 'Yawn (Mixamo)' }, ok: clip('gesture', 'Yawn (Mixamo)') };
    const bed = B.sleep && (can ? { do: 'bed', how: 'bed' } : { do: 'sleep', how: 'here' });
    if (away) {
      const gone = (Date.now() - away) / MIN;
      want('alone', 1, 'you are away: she passes the time', [gone > 15 || e < 0.4 || night ? bed && { ...bed, options: { minutes: 90 } } : null, can && { do: 'desk', how: 'diary', options: { seconds: 240 } }]);      // (one long sitting, not three short ones)
      return out;
    }
    want('cross', c?.sulky ? 0.95 : 0, 'she is cross with you', [can && { do: 'sulk', how: 'bed' }, win && { do: 'watch', how: 'away', options: { at: win, away: true } }]);
    want('tired', B.sleep ? (e < 0.25 ? 0.9 : night && last('late:bedtime') < now - 14 * MIN && now - last('late:bedtime') < HOUR ? 0.85 : 0) : 0, night ? 'it is late and you have been told: she goes to bed' : 'she is tired', [bed]);
    want('late', night ? 0.8 : 0, 'it is late and you are still up', [{ do: 'close', how: 'bedtime', options: { say: 'bedtime', seconds: 45, pose: 'sit' } }]);
    want('sleepy', night ? 0.6 : p === 'evening' && h() > 21 ? 0.35 : 0, 'it is getting late', [yawn]);
    want('just up', now - upAt < 40 * MIN ? 0.6 : 0, 'she got up not long ago', [{ do: 'gesture', how: 'stretch', options: { clip: 'Stretches her arms (Mixamo)' }, ok: clip('gesture', 'Stretches her arms (Mixamo)') }, yawn]);
    const seat = STAYS[room], secs = seat && Math.round(rand(...seat));
    const there = win && room !== 'private' && (br.activePlatform() ? { do: 'visit', options: { seconds: secs } } : { do: 'watch', options: { at: win, sit: true, seconds: secs } });
    want('curious', there && br.attention > 0.3 && br.activePlatform()?.id !== b.platform ? 0.4 + 0.3 * br.attention : 0, 'you have just changed to another window', [there && { ...there, how: 'look:' + win }]);
    want('polite', room === 'private' ? 0.55 : 0, 'that is private: she looks the other way', [{ do: 'aside', how: 'aside', options: { seconds: 50 } }]);
    want('proud', ['thrilled', 'glad'].includes(G.feelings?.mood) && p !== 'night' && high() ? 0.5 : 0, 'she is pleased with herself: up where you can see her', [{ do: 'high', how: 'high', options: { seconds: 70 } }]);
    const missed = (now - touched) / (20 * MIN), here = cursor() && now - cursor().t < 20000;
    want('misses you', here && room !== 'game' ? Math.min(0.7, missed * 0.6) : 0, `you have not looked at her for ${Math.round((now - touched) / MIN)} minutes`,
      [{ do: 'close', how: 'sit', options: { pose: 'sit', seconds: 50 } }, { do: 'close', how: 'stand', options: { pose: 'stand', seconds: 14, ...(minds() ? {} : { say: 'close' }) } }, win && room === 'browse' && { do: 'nudge', how: 'miss', ok: tappable() }]);
    want('diary', can && since('desk') > 100 * MIN && now - began > 12 * MIN ? (p === 'evening' ? 0.5 : 0.3) : 0, p === 'evening' ? 'the day is over: she writes it down' : 'she writes down what happened', [{ do: 'desk', how: 'diary' + Math.round(now / HOUR), options: { seconds: 75 } }]);
    want('bored', br.boredom > 0.55 && !night ? 0.45 * br.boredom : 0, 'nothing has happened for a while', [
      ...(can && c.shelved ? c.shelved().map((id) => ({ do: 'shelf', how: 'thing ' + id, options: { item: String(id) } })) : []),
      win && ['browse', 'music'].includes(room) && { do: 'nudge', how: 'bored', ok: tappable() },
      floor && room !== 'code' && { do: 'peek', how: 'hide', ok: br.peekSpots().length > 0 && !!br.api.anim.has('peek_left'), options: { seconds: 14 } },
      e > 0.5 && room !== 'code' && high() && { do: 'high', how: 'view', options: { seconds: 60 } }]);
    return out;
  }
  // just being there: the one she did longest ago
  function calm(now) {
    const here = b.plat(b.platform), floor = b.platform === 'floor', best = b.bestPose(here), a = br.api.anim, win = active(), s = STAYS[room];
    const secs = (x, y) => ({ seconds: Math.round(rand(x, y)) }), about = ABOUT[room], night = br.night();
    const ways = [
      { do: 'rest', how: 'stands', options: secs(25, 45), why: 'content' },
      s && win && (br.activePlatform() ? { do: br.activePlatform().id === b.platform ? 'sit' : 'visit', how: 'with you', options: secs(...s), why: about } : { do: 'watch', how: 'with you', options: { at: win, sit: true, ...secs(...s) }, why: about }),
      floor && a.has('sit') && { do: 'dangle', how: 'edge', options: secs(60, 130), why: 'a place to sit' },
      floor && a.has('sit_floor') && { do: 'sitfloor', how: 'floor', options: secs(60, 120), why: night ? 'she is getting sleepy' : 'she sits down for a bit' },
      !floor && best && best !== 'lie' && { do: 'sit', how: 'window', options: secs(60, 130), why: 'a nice place' },
      !floor && b.fits(here, 'lie') && a.has('lie') && { do: 'lie', how: 'window', options: secs(60, 120), why: 'lazy' },
      a.has('lean') && br.leanSpots().some((t) => Math.abs(t.x - b.x) < G.H * 2) && { do: 'lean', how: 'side', options: secs(30, 60), why: 'something to lean on is near' },
    ].filter(Boolean).filter((w) => w.how !== 'with you' || !floor || !!win);
    // standing is every other one; of the rest the one longest ago
    const other = ways.slice(1).sort((x, y) => last('calm:' + x.do) - last('calm:' + y.do));
    const w = done.at(-1)?.what === 'rest' && other.length ? other[0] : ways[0];
    return { ...w, key: 'calm:' + w.do };
  }

  const hers = { watch: 1, peek: 1 }, may = (w) => (hers[w.do] ? true : G.chat?.allowed(w.do) !== false);
  const api = {
    get room() { return room; }, get why() { return saidWhy; }, part, hour: () => hour === null ? null : Math.floor(hour), done,
    // what now: { what, options, why }
    choose(now) {
      for (let i = done.length - 1; i >= 0; i--) if (now - done[i].at > HOUR) done.splice(i, 1);
      const rests = now < calmUntil;
      for (const w of wants(now).sort((x, y) => y.much - x.much)) {
        if (w.much < 0.25 || (rests && w.much < 0.8)) continue;
        const way = w.ways.map((x) => ({ ...x, key: `${w.name}:${x.how}` })).filter((x) => may(x) && (x.do === 'bed' || x.do === 'sleep' || now - last(x.key) > HOUR) && !(BIG.has(x.do) && now - bigAt < 15 * MIN))
          .sort((x, y) => since(y.do) - since(x.do))[0];
        if (!way) continue;
        calmUntil = now + rand(2.5, 4.5) * MIN / Math.max(0.3, br.B.activity) * (br.night() ? 1.6 : 1);
        return { what: way.do, options: way.options || {}, why: `${w.name}: ${w.why}`, key: way.key };
      }
      const c = calm(now);
      return { what: c.do, options: c.options, why: `calm: ${c.why}`, key: c.key };
    },
    // a step of her mind's plan (life.js): why she would do it now, in a sentence; null: no reason, so she doesn't. (Greeting, hiding, climbing, looking from high up: wants of her own, above)
    reason(what, { says = false } = {}) {
      const at = br.activePlatform();
      if (what === 'look') return 'something to look at';
      if (what === 'visit') return !at || at.id === b.platform || room === 'private' ? null : br.attention > 0.3 ? 'you have just changed to this window' : ABOUT[room] || 'you are using this window: she keeps you company';
      if (what === 'dance') return br.music ? 'music is playing' : null;
      if (what === 'gesture' || what === 'emote') return says ? 'it goes with what she says' : null;
      if (['sitfloor', 'dangle', 'lean'].includes(what) && at && at.id === b.platform) return null;            // (she sits on your window: she doesn't climb down to sit there)
      if (['sit', 'sitfloor', 'dangle', 'lie', 'lean', 'stand'].includes(what)) return br.energy < 0.4 ? 'she is tired: she sits quietly' : (beside() && ABOUT[room]) || 'nothing is going on: she stays near you, quietly';
      return null;
    },
    // (brain.js: everything she starts, whoever wanted it)
    did(what, key) { const now = now_(); done.push({ what, key: key || what, at: now }); if (done.length > 200) done.shift(); if (BIG.has(what)) { bigAt = now; calmUntil = Math.max(calmUntil, now + 2 * MIN); } },
    // ms of just standing there before the next one
    small: () => { small = 0; little(); },
    pause: () => (now_() - bigAt < 3 * MIN ? rand(60, 90) : rand(20, 40)) * 1000 / clamp(br.B.activity, 0.4, 1.5),
    high: () => !!high(), nudges: () => tappable(),
  };

  // --- what only this file makes her do ---
  // over to your cursor: sits down beside it, or stands there and looks at you
  br.do_close = function* (_f, o = {}) {
    const P = cursor(), x = P ? P.x + (Math.sign(b.x - P.x) || 1) * G.H * 0.5 : G.world.w / 2;
    if (Math.abs(x - b.x) > G.H * 0.3) yield* this.walkTo(clamp(x, b.x - b.room(-1), b.x + b.room(1)));
    if (b.state !== 'ground') return;
    G.act.do('look', { at: 'you', seconds: 5 }, 'her'); yield 900;
    G.act.set_mood(o.say === 'bedtime' ? 'sleepy' : 'happy', { level: 0.6, seconds: 8 }, 'her');
    if (o.say) say(o.say);
    if (o.pose !== 'sit') { yield (o.seconds ?? 14) * 1000; return; }
    yield* this.sitDown(); yield (o.seconds ?? 45) * 1000; yield* this.getUp();
  };
  // taps at the edge of your window, then looks whether you noticed
  br.do_nudge = function* () {
    const at = active(); if (!at || !tappable()) return;
    yield* this.do_watch(false, { at, seconds: 0.4 });
    if (b.state !== 'ground' || !active()) return;
    G.act.set_mood('teasing', { level: 0.7, seconds: 9 }, 'her');
    for (const ms of [900, 420, 420]) { G.react.arm = { at, until: now_() + ms }; yield ms + 260; }
    G.act.do('look', { at: 'you', seconds: 4 }, 'her'); yield 4200;
  };
  br.do_high = function* (_f, o = {}) {
    const p = high(); if (!p) return;
    yield* this.travel(p, false);
    if (b.state !== 'ground' || b.platform !== p.id) return;
    G.act.do('look', { at: 'you', seconds: 3 }, 'her'); G.act.set_mood('smug', { level: 0.6, seconds: 6 }, 'her'); yield 1500;
    yield* this.sitDown(); yield (o.seconds ?? 60) * 1000; yield* this.getUp();
  };
  // turns away from what is yours alone
  br.do_aside = function* (_f, o = {}) {
    const w = (G.world.windows || []).find((q) => q.id === br.activeId), left = w ? b.x < w.x + w.w / 2 : b.x > G.world.w / 2, until = now_() + (o.seconds ?? 40) * 1000;
    while (now_() < until) { G.act.do('look', { at: left ? 'left' : 'right', seconds: 9 }, 'her'); yield Math.min(10500, Math.max(500, until - now_())); }
  };

  // --- she comes along when you switch the workspace: out of sight with the old one, then in from that side, down from above, or a peek first ---
  br.do_enter = function* (_f, o = {}) {
    const W = G.world.w, from = o.dir === 'right' ? 1 : -1, edge = from < 0 ? 0 : W, hide = () => { b.place(edge + from * G.H * 0.75, G.world.h); b.state = 'ground'; b.platform = 'floor'; b.peek = { edge }; };
    try {
      hide(); yield 900;
      if (o.how === 'above') {
        b.place(clamp(W * (0.35 + 0.3 * Math.random()), G.H, W - G.H), 2); b.flyTo(b.x, G.world.h, 'floor'); this.expectFall = true;
        yield { until: () => b.state === 'ground', timeout: 15000 }; this.expectFall = false;
      } else {
        if (o.how === 'peek') {
          const open = -from, lean = (br.api.anim.metrics.peekLean?.[open > 0 ? 'left' : 'right'] || 0.25) * G.PPM;
          b.walkTo(edge + open * (G.H * 0.07 - lean), true); yield { until: () => b.walkTarget === null || b.state !== 'ground', timeout: 8000 };
          if (b.state !== 'ground') return;
          this.pose = 'peek'; this.peekDir = open; G.act.do('look', { at: 'you', seconds: 3 }, 'her'); yield 3200; this.pose = 'stand'; this.peekDir = 0; yield 800;
        }
        b.walkTo(edge - from * Math.min(W * 0.3, G.H * (1 + Math.random())), true); yield { until: () => b.walkTarget === null || b.state !== 'ground', timeout: 15000 };
      }
    } finally { b.peek = null; }
    G.act.do('look', { at: 'you', seconds: 2.5 }, 'her'); yield 1200;
  };
  function moved(m) {
    const now = now_(), task = br.task && !['rest', 'stand', 'dangle', 'sitfloor', 'sit', 'visit', 'watch', 'lean', 'lie', 'gesture', 'aside', 'close', 'nudge', 'high', 'enter'].includes(br.taskName);
    if (!m.dir || !br.B.wander || br.stayPut || br.asleep || br.focus || away || morning || task || (br.task && br.taskBy === 'you') || G.corner?.using || G.hands.active || G.press || G.hidden || !G.chat || G.world.fullscreen?.length || !['ground', 'air'].includes(b.state)) return;
    if (br.taskName === 'enter' && br.task) { if (now - cameAt < 900) { cameAt = now; go('enter', { dir: m.dir, how: ways() }, 'you went on to the next workspace'); } return; }      // (still out of sight: she waits for where you stop)
    if (now - cameAt < 75000) return;                 // (you go back and forth: she stays)
    cameAt = now; go('enter', { dir: m.dir, how: ways() }, 'you changed the workspace: she comes along');
  }
  // quiet rooms: she looks in first; an empty one: she walks in; where it is lively: from above. Not the same twice
  let came = '';
  const ways = () => { const l = room === 'code' || room === 'private' || room === 'game' ? ['peek', 'side'] : room === 'empty' ? ['side', 'above', 'peek'] : ['above', 'peek', 'side']; came = l.find((x) => x !== came && (x !== 'above' || br.B.fly) && (x !== 'peek' || br.api.anim.has('peek_left'))) || 'side'; return came; };
  function go(what, options, why, by = 'her') { br.request(what, options, by, why); G.sched.wake(); }

  // --- you come back ---
  const free = () => !(G.hands.active || br.focus || G.press || G.hidden);
  api.greets = (e) => !e.value && e.gone_s >= 600 && free();          // (else react.js does: a wave and a line)
  function back(s, own = !minds()) {                  // own: the words are ready-made ones, not her mind's
    touched = now_(); away = null;
    const m = s / 60; if (!free()) return;
    if (m >= 300) { go('goodmorning', { n: how++ }, `you were gone for ${Math.round(m / 60)} hours`); return; }
    if (m < 10 && !br.asleep) { G.act.do('look', { at: 'you', seconds: 4 }, 'her'); G.act.set_mood('happy', { level: 0.5, seconds: 5 }, 'her'); return; }      // (a glance is enough)
    if (m < 10) return;
    go('welcome', { long: m >= 60, say: own }, `you are back after ${Math.round(m)} minutes`);
  }
  // back after a while: up, over to you if it was long, a wave
  br.do_welcome = function* (_f, o = {}) {
    G.act.do('look', { at: 'you', seconds: 6 }, 'her'); G.act.set_mood('happy', { level: o.long ? 0.9 : 0.7, seconds: 9 }, 'her'); yield 500;
    if (o.long && cursor()) { const x = cursor().x; if (Math.abs(x - b.x) > G.H) yield* this.walkTo(clamp(x + (Math.sign(b.x - x) || 1) * G.H * 0.5, b.x - b.room(-1), b.x + b.room(1))); }
    if (b.state !== 'ground') return;
    if (o.say) say(o.long ? 'back_long' : 'back');
    yield* this.playOnce('greet', { fade: 0.35, fadeOut: 0.7 });
  };

  // --- the first minute of your day: asleep in her bed, she wakes, sees you, comes to say good morning and tidies her hair. n: which of its ways ---
  br.do_goodmorning = function* (_f, o = {}) { try { yield* firstMinute.call(this, o); } finally { canvasShown(true); send('corner', { what: 'greeted' }); } };      // (then today's surprise: parts/days.py)
  function* firstMinute(o) {
    const n = Math.floor(+o.n || 0), a = br.api.anim, waves = (a.list('greet') || []).filter((v) => v.real && v.weight > 0), tidy = ['Through her hair (Mate Engine)', 'Hand on her cheek (CC0)'].filter((l) => clip('gesture', l));
    if (G.corner?.can()) yield* G.corner.wakeup(this, { from: 'bed', quiet: true }); else if (clip('gesture', 'Yawn (Mixamo)')) yield* this.playOnce('gesture', { fade: 0.5, fadeOut: 0.7, match: 'Yawn (Mixamo)' });
    this.taskName = 'goodmorning'; morning = null; upAt = now_(); canvasShown(true);
    if (b.state !== 'ground') return;
    const P = cursor(), x = P && n % 2 === 0 ? P.x + (Math.sign(b.x - P.x) || 1) * G.H * 0.55 : G.world.w * (n % 3 === 1 ? 0.5 : 0.62);
    if (Math.abs(x - b.x) > G.H * 0.4) yield* this.walkTo(clamp(x, b.x - b.room(-1), b.x + b.room(1)));
    if (b.state !== 'ground') return;
    G.act.do('look', { at: 'you', seconds: 9 }, 'her'); G.act.set_mood('happy', { level: 0.8, seconds: 9 }, 'her'); yield 700;
    say(part() === 'morning' ? 'morning' : part() === 'day' ? 'midday' : part() === 'evening' ? 'evening' : 'night');
    const v = waves[n % (waves.length || 1)]; if (v) yield* this.playOnce('greet', { fade: 0.4, fadeOut: 0.8, match: new RegExp(v.file.split('/').pop().replace(/[^\w.]/g, '.')) });
    yield 1500;
    if (tidy.length && b.state === 'ground') yield* this.playOnce('gesture', { fade: 0.6, fadeOut: 0.8, match: tidy[n % tidy.length] });      // (only now: you don't wait for her hair)
  }
  const canvasShown = (yes) => { canvas.style.opacity = yes ? '' : '0'; };
  function login(m, tries = 60) {                     // (her bed and her clips take a moment to load: until then nothing of her is seen)
    morning = m; canvasShown(false);
    const ready = br.api.anim.has('sleep_bed') && br.api.anim.has('greet') && G.corner?.can() && D;
    if (!ready && tries > 0) { setTimeout(() => login(m, tries - 1), 250); return; }
    go('goodmorning', { n: m.n }, 'you have just come: your first minute today'); setTimeout(() => { canvasShown(true); morning = null; }, 500);
  }

  // --- from the host ---
  on('day', (m) => {
    if (m.hour !== undefined) hour = m.hour;
    if (m.room) { if (m.room !== room) send('evt', { kind: 'room', room: m.room }); room = m.room; }
    if (m.test) cameAt = -1e9;
    if (m.what === 'moved') moved(m);
    if (m.what === 'login') login(m);
    if (m.back) back(m.back);
  });
  on('sense', (m) => { const e = m.event; if (e.what === 'away') { if (e.value) away = Date.now(); else back(e.gone_s || 0, !e.mind); } });
  // small things while she just stands or sits there: a sigh when it has been quiet for long, her sleeve pulled straight. Never the same twice in a row
  const _p = new THREE.Vector3(), _l = new THREE.Vector3(), _r = new THREE.Vector3(); let small = now_() + 40000, lastSmall = '';
  function little() {
    const now = now_(), a = br.api.anim, up = G.upper;
    if (now < small || G.hidden || G.paused) return;
    small = now + rand(80, 170) * 1000;
    if (b.state !== 'ground' || b.walkDir || !['stand', 'sit'].includes(br.pose) || a.shot || G.hands.active || G.corner?.using || br.asleep || G.press || G.react.arm || up.active || (br.task && !['rest', 'stand', 'sit', 'dangle', 'visit'].includes(br.taskName))) return;
    if (lastSmall === 'sleeve' && br.boredom <= 0.25) return;            // (her sleeve is straight, and nothing to sigh about)
    lastSmall = lastSmall === 'sleeve' ? 'sigh' : 'sleeve';
    if (lastSmall === 'sigh') { up.lean({ x: 0.13 }); G.act.set_mood('bored', { level: 0.35, seconds: 4 }, 'her'); setTimeout(() => up.lean({}), 1700); }
    else {
      const hips = G.av.vrm.humanoid.getNormalizedBoneNode('hips'); if (!hips) return;
      hips.getWorldPosition(_p); const m = G.H / G.PPM, y = a.yaw, at = (v, side, high, front) => v.set(_p.x + (Math.cos(y) * side + Math.sin(y) * front) * m, _p.y + high * m, _p.z + (Math.cos(y) * front - Math.sin(y) * side) * m);
      up.reach('left', at(_l, 0.05, 0.10, 0.15), { curl: 0.25, follow: 5 }); up.reach('right', at(_r, 0.10, 0.125, 0.16), { curl: 0.45, follow: 5 });
      setTimeout(() => { if (!G.hands.active) up.reach('right', at(_r, 0.045, 0.115, 0.165), { curl: 0.5, follow: 4 }); }, 1000);
      setTimeout(() => { if (!G.hands.active) up.drop(); }, 1900);
    }
    G.sched.wake(); send('evt', { kind: 'small', what: lastSmall });
  }
  setInterval(little, 1000);
  // you have time for her: a click, your hand, the chat
  setInterval(() => { if (G.hovering || G.hands.active || G.press || G.panel?.open) touched = now_(); }, 1000);
  br.api.wants = api;
  return api;
}
