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
//   - the clip only when she stands around with nothing to do; otherwise just the face, the look and the line
export const STRENGTH = { focus: { gap: 600, lines: false }, cozy: { gap: 120, lines: true }, playful: { gap: 30, lines: true } };

export class React {
  // c: { act, settings(), busy(urgent) why she can't show anything right now or null, calm() free for a whole clip,
  //      asleep(), sound(kind) one of her sounds (the host decides whether she may), strength() the strength now, log(kind, data) }
  constructor(c) { this.c = c; this.list = []; this.last = -1e9; this.at = new Map(); this.waiting = null; this.lately = []; this.then = null; }

  setList(list) { this.list = list || []; }
  strength() { return STRENGTH[this.c.strength?.() || this.c.settings().awareness.strength] || STRENGTH.cozy; }

  matches(r, e) {
    if (r.on !== e.what || ('value' in r && r.value !== e.value)) return false;
    return Object.entries(r.at_least || {}).every(([k, v]) => e[k] >= v);
  }

  notice(e, quiet, now = performance.now()) {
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
    this.waiting = { e, r, until: now + r.keep * 1000 };
    const why = this.blocked(r, now);
    if (!why) return this.show(now);
    if (!r.keep) this.waiting = null;
    no(r, `${r.keep ? 'waits' : 'not now'}: ${why}`);
  }

  blocked(r, now) {
    return this.c.busy(r.urgent) || (!r.urgent && now - this.last < this.strength().gap * 1000 ? 'too soon after another' : null);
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
    const clip = calm && r.clip;
    if (clip) act.do(clip[0], clip[1] ? { clip: clip[1] } : {}, 'sense');
    this.then = r.then && (calm || !r.clip) ? { clip: r.then, at: now + (r.then_after ?? 3) * 1000 } : null;
    if (r.sound) this.c.sound?.(r.sound);
    const speaks = !!r.line && (r.urgent || (this.strength().lines && this.c.settings().interact.random_messages !== false));
    if (speaks) act.do('say', { line: r.line }, 'sense');
    this.lately = [{ name: r.name, at: Date.now() }, ...this.lately].slice(0, 5);
    this.c.log('react', { to: r.name, clip: !!clip, line: speaks ? r.line : null, look: at ? r.look : null });
  }
}
