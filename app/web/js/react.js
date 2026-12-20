// What she shows of what she notices: the host's senses (app/alice/senses.py) send each event here, and the few kinds
// in REACTIONS get a face, a clip and sometimes a line, all through act.js like everything else she does.
//
// So that it never gets annoying:
//   - one limit for all of them together (GAP) and a cooldown for each kind
//   - never while you drag her, hold her hand or have the settings open, nor while she sleeps. What still matters a
//     moment later waits for that (`keep`), the rest is dropped
//   - in quiet hours, and while she sleeps, only what is urgent
//   - the clip only when she stands around with nothing to do; otherwise just the face and the line
export const REACTIONS = {
  charger: { when: (e) => e.value === true, mood: ['happy', 5], clip: ['emote', 'Happy (Sachi, CC0)'], cooldown: 30, keep: 10 },
  battery: { when: () => true, mood: ['tired', 10], clip: ['gesture', 'Hand on her cheek (CC0)'], cooldown: 300, keep: 600,
    line: (e) => (e.value === 'very low' ? 'battery_very_low' : 'battery_low'), urgent: (e) => e.value === 'very low' },
};
const GAP = 10;                     // s between any two reactions

export class React {
  // c: { act, settings(), busy(urgent) why she can't show anything right now or null, calm() free for a whole clip,
  //      asleep(), log(kind, data) }
  constructor(c) { this.c = c; this.last = -1e9; this.at = new Map(); this.waiting = null; }

  notice(e, quiet, now = performance.now()) {
    const r = REACTIONS[e.what];
    if (e.what === 'charger') this.waiting = null;            // (plugged in or out: what waited is out of date)
    if (!r || !r.when(e)) return;
    const urgent = !!r.urgent?.(e), no = (why) => this.c.log('react', { to: e.what, not: why });
    if (!this.c.settings().awareness.react) return no('switched off');
    if (quiet && !urgent) return no('quiet hours');
    if (!urgent && now - (this.at.get(e.what) ?? -1e9) < r.cooldown * 1000) return no('not again so soon');
    this.waiting = { e, r, urgent, until: now + r.keep * 1000 };
    this.tick(now);
    if (this.waiting) no(`waits: ${this.c.busy(urgent) || 'just did another'}`);
  }

  // called when something new came, and once a second
  tick(now = performance.now()) {
    const w = this.waiting;
    if (!w) return;
    if (now > w.until || !this.c.settings().awareness.react) { this.waiting = null; return; }
    if (this.c.busy(w.urgent) || (!w.urgent && now - this.last < GAP * 1000)) return;
    this.waiting = null; this.last = now; this.at.set(w.e.what, now);
    const { act } = this.c, { r, e } = w, asleep = this.c.asleep(), calm = !asleep && this.c.calm();
    if (asleep) act.do('wake', {}, 'sense');
    act.set_mood(r.mood[0], { seconds: r.mood[1] }, 'sense');
    if (calm) act.do(r.clip[0], { clip: r.clip[1] }, 'sense');
    const speaks = r.line && (w.urgent || this.c.settings().interact.random_messages !== false);
    if (speaks) act.do('say', { line: r.line(e) }, 'sense');
    this.c.log('react', { to: e.what, clip: calm, line: speaks ? r.line(e) : null });
  }
}
