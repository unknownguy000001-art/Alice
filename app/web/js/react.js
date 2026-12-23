// What she shows of what she notices. The host sends every event of her senses (app/alice/senses.py) and the list of
// reactions (app/defaults/reactions.toml with your own file over it, checked by app/alice/reactions.py). This picks the
// reaction and plays it through act.js like everything else she does: a face, a look, a clip, a line.
//
// So that it never gets annoying:
//   - the strength ([awareness] strength): at most one reaction in `gap` seconds; Focus without speech bubbles
//   - a cooldown for each reaction
//   - never while you drag her, hold her hand or have the settings open, nor while she sleeps: what still matters a
//     moment later waits for that (`keep` seconds), the rest is dropped
//   - in quiet hours only what is urgent; urgent also gets past the strength's limit and wakes her
//   - what is on your screen (the event 'screen', app/alice/screen.py) has a limit of its own (`screen` seconds): see notice_screen()
//   - the clip only when she stands around with nothing to do; otherwise just the face, the look and the line
import { MOODS } from './act.js';

export const STRENGTH = { focus: { gap: 600, screen: 1200, lines: false }, cozy: { gap: 120, screen: 300, lines: true }, playful: { gap: 30, screen: 150, lines: true } };

// a face of hers (docs/architecture.md) on a model or a version that doesn't have it: what comes nearest
const NEAREST = { smug: { happy: 0.45, relaxed: 0.3 }, teasing: { happy: 0.6 }, pout: { angry: 0.55, sad: 0.35 }, shy: { happy: 0.4 }, love: { happy: 0.9 }, shocked: { surprised: 1 }, worried: { sad: 0.55, surprised: 0.2 },
  crying: { sad: 1 }, bored: { relaxed: 0.5, sad: 0.25 }, sleepy: { relaxed: 0.7 } };
const POINT_MS = 4000, LEAN_MS = 4500;

export class React {
  // c: { act, settings(), busy(urgent) why she can't show anything right now or null, calm() free for a whole clip,
  //      asleep(), sound(kind) one of her sounds (the host decides whether she may), strength() the strength now, log(kind, data) }
  constructor(c) { this.c = c; this.list = []; this.last = -1e9; this.at = new Map(); this.waiting = null; this.lately = []; this.then = null;
    this.scr = null; this.scrLast = -1e9; this.kinds = new Map(); this.steps = []; this.arm = null; this.lean = null; }

  setList(list) { this.list = list || []; }
  strength() { return STRENGTH[this.c.strength?.() || this.c.settings().awareness.strength] || STRENGTH.cozy; }

  matches(r, e) {
    if (r.on !== e.what || ('value' in r && r.value !== e.value)) return false;
    return Object.entries(r.at_least || {}).every(([k, v]) => e[k] >= v);
  }

  notice(e, quiet, now = performance.now()) {
    if (e.what === 'screen') return this.notice_screen(e, quiet, now);
    // (what waits is out of date: the charger went in or out, or the same kind of thing happened again)
    if (this.waiting && (e.what === 'charger' || e.what === this.waiting.e.what) && !this.waiting.r.urgent) this.waiting = null;
    const hits = this.list.filter((r) => this.matches(r, e));
    if (!hits.length) return;
    const no = (r, why) => this.c.log('react', { to: r.name, not: why });
    if (!this.c.settings().awareness.react) return no(hits[0], 'switched off');
    const r = hits.find((x) => x.urgent || now - (this.at.get(x.name) ?? -1e9) >= x.cooldown * 1000);
    if (!r) return no(hits[0], 'not again so soon');
    if (quiet && !r.urgent) return no(r, 'quiet hours');
    if (this.waiting?.r.urgent && !r.urgent) return no(r, 'an urgent one waits');
    if (e.what === 'away' && this.c.greets?.(e)) e = { ...e, own: true };          // (you were gone for long: she comes over, waves and says it herself, wants.js)
    this.waiting = { e, r, until: now + r.keep * 1000 };
    const why = this.blocked(r, now);
    if (!why) return this.show(now);
    if (!r.keep) this.waiting = null;
    no(r, `${r.keep ? 'waits' : 'not now'}: ${why}`);
  }

  blocked(r, now) {
    return this.c.busy(r.urgent) || (!r.urgent && now - this.last < this.strength().gap * 1000 ? 'too soon after another' : null);
  }

  // --- what is on your screen: a card { kind, n, line, face, move, every, big, dull, night } (app/alice/screen.py) ---
  // Quiet in calls, over a fullscreen window and in a focus session, except for something big (a scam). At night softly and a third as often.
  notice_screen(e, quiet, now) {
    const c = e.card, no = (why) => this.c.log('react', { to: `screen: ${c?.kind}`, not: why }), S = this.strength();
    if (!c) return;
    if (!this.c.settings().awareness.react) return no('switched off');
    const since = now - (this.kinds.get(c.kind) ?? -1e9);
    if (since < c.every * 60000) return no('not again so soon');
    if (!c.big) {
      if (e.call) return no('a call');
      if (this.c.fullscreen?.()) return no('fullscreen');
      if (!S.lines) return no('focus');
      const soft = quiet && !c.night ? 3 : 1;
      if (now - this.scrLast < S.screen * 1000 * soft * (c.dull ? 2 : 1)) return no('too soon after another');
    }
    this.play({ ...c, at: e.at }, now, c.big ? 15000 : 5000);
  }

  // Shows a card: now, or as soon as she can within `keep` ms.   card.urgent: also wakes her
  play(card, now = performance.now(), keep = 5000) {
    if (this.scr?.card.big && !card.big) return false;
    this.scr = { card, until: now + keep };
    return this.trying(now);
  }
  trying(now) {
    const { card, until } = this.scr;
    // (climbing or flying she can look, pull a face and speak; only her body has to wait)
    const why = this.c.busy(!!card.urgent);
    if (why && why !== 'on the move') {
      if (now > until) { this.scr = null; this.c.log('react', { to: `screen: ${card.kind}`, not: why }); }
      return false;
    }
    this.scr = null; this.last = now; if (!card.apart) this.scrLast = now;       // (Claude Code has nothing to do with how often she may speak of your screen)
    this.kinds.set(card.kind, now);
    this.enact(card, now);
    return true;
  }
  face(name, seconds) {
    const { act } = this.c;
    if (name === 'neutral' || MOODS.includes(name)) return act.set_mood(name, { level: 0.9, seconds }, 'sense');
    act.set_mood('neutral', {}, 'sense');
    for (const [k, v] of Object.entries(NEAREST[name] || { happy: 0.5 })) this.c.mood?.(k, v, seconds * 1000, 0);
    if (name === 'shy' || name === 'love') this.c.blush?.(0.7, seconds * 1000);
  }
  // Her eyes first, then her face, then the line, then she goes: what she does has a cause you can see.
  enact(card, now) {
    const { act } = this.c, away = card.move === 'sulk';
    if (this.c.asleep()) act.do('wake', {}, 'sense');
    this.look = { at: this.c.place?.(card.at) ? card.at : card.at ? 'active' : 'you', until: now + 6000 };
    if (!this.c.place?.(this.look.at)) this.look.at = 'you';
    act.do('look', { at: this.look.at, seconds: card.line ? 2.2 : 4 }, 'sense');
    this.face(card.face, 6);
    this.steps = [{ at: now + 350, do: () => this.speak(card) }];
    if (this.look.at !== 'you' && !away) this.steps.push({ at: now + 2300, do: () => act.do('look', { at: 'you', seconds: 2 }, 'sense') });        // (does he notice?)
    const [how, action, label] = String(card.move || 'stay').split(':');
    if (how === 'point' || how === 'lean') this.steps.push({ at: now + 700, until: now + 6000, free: true, do: () => this.c.watch?.(card.at, { sit: false, seconds: 5 }) });      // (over to it, if she isn't there)
    if (how === 'point') this.steps.push({ at: now + 1200, do: (t) => { this.arm = { at: this.look.at, until: t + POINT_MS }; } });
    else if (how === 'lean') this.steps.push({ at: now + 1200, do: (t) => { this.lean = { at: this.look.at, until: t + LEAN_MS }; } });
    else if (how !== 'stay') this.steps.push({ at: now + (how === 'clip' ? 450 : 1500), until: now + 12000, free: true, do: () => {
      const w = this.c.where?.(card.at);
      if (how === 'visit') { if (w === null || w === undefined) this.c.watch?.(card.at, { sit: true, seconds: 22 }); else act.do('visit', { seconds: 22 }, 'sense'); }
      else if (how === 'sulk') {
        this.face('pout', 16); this.c.watch?.(card.at, { away: true, seconds: 14 });
      } else act.do(action, { clip: label }, 'sense');
    } });
    this.lately = [{ name: card.kind, at: Date.now() }, ...this.lately].slice(0, 5);
    this.c.log('react', { to: `screen: ${card.kind}`, n: card.n, face: card.face, move: card.move || null, look: this.look.at.startsWith('0x') ? 'window' : this.look.at });
    this.c.shown?.(card);
  }
  speak(card) {
    const S = this.c.settings().interact;
    if (card.line && S.random_messages !== false && (this.strength().lines || card.big || card.urgent)) this.c.say?.(card.line);
  }
  // each frame (parts/claude.js): the steps that are due, her pointing arm, leaning in. True while she needs every frame.
  frame(now) {
    if (this.scr) this.trying(now);
    for (const s of this.steps) {
      if (now < s.at) continue;
      const br = this.c.free?.() ?? true;
      if (s.free && !br && now < s.until) continue;
      s.done = true;
      if (!s.free || br) s.do(now);
    }
    if (this.steps.some((s) => s.done)) this.steps = this.steps.filter((s) => !s.done);
    this.arm = this.c.point?.(this.arm && now < this.arm.until ? this.arm : null) ? this.arm : null;
    const l = this.lean && now < this.lean.until ? this.lean : null;
    if (l || this.lean) this.c.leanTo?.(l);
    this.lean = l;
    return !!(this.steps.length || this.arm || this.lean || this.scr);
  }

  // once a second: what waits, if it can be shown now
  tick(now = performance.now()) {
    const t = this.then;
    if (t && now >= t.at) {                       // the second clip of a reaction, if she is still free for it
      if (now > t.at + 10000) this.then = null;
      else if (this.c.calm() && !this.c.busy(false)) { this.then = null; this.c.act.do(t.clip[0], t.clip[1] ? { clip: t.clip[1] } : {}, 'sense'); }
    }
    const w = this.waiting;
    if (!w) return;
    if (now > w.until || !this.c.settings().awareness.react) { this.waiting = null; return; }
    if (!this.blocked(w.r, now)) this.show(now);
  }

  show(now) {
    const { e, r } = this.waiting;
    this.waiting = null; this.last = now; this.at.set(r.name, now);
    const { act } = this.c, asleep = this.c.asleep(), calm = !asleep && this.c.calm();
    if (asleep) act.do('wake', {}, 'sense');
    if (r.mood) act.set_mood(r.mood, { level: r.mood_level ?? 0.8, seconds: r.mood_seconds ?? 4 }, 'sense');
    const at = r.look === 'window' ? e.at : r.look === 'notification' ? e.corner || 'top_right' : r.look;
    if (at) act.do('look', { at, seconds: r.look_seconds ?? 2.5 }, 'sense');
    const clip = calm && !e.own && r.clip;
    if (clip) act.do(clip[0], clip[1] ? { clip: clip[1] } : {}, 'sense');
    this.then = r.then && (calm || !r.clip) ? { clip: r.then, at: now + (r.then_after ?? 3) * 1000 } : null;
    if (r.sound) this.c.sound?.(r.sound);
    const speaks = !!r.line && !e.own && !e.mind && (r.urgent || (this.strength().lines && this.c.settings().interact.random_messages !== false));
    if (speaks) act.do('say', { line: r.line }, 'sense');
    this.lately = [{ name: r.name, at: Date.now() }, ...this.lately].slice(0, 5);
    this.c.log('react', { to: r.name, clip: !!clip, line: speaks ? r.line : null, look: at ? r.look : null });
  }
}
