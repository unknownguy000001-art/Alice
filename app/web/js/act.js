// The one command interface to her body: everything that makes her do something comes through here: Tray > Do, her
// right-click menu, D-Bus, her own choices (brain.js), and later an AI mind. docs/actions.md lists it for people;
// ACTIONS below is the list the code checks against (tools/acttest.py compares the two).
//
//   do(action, options)        one of ACTIONS
//   go_to(surface, options)    'floor' | 'bar' | 'active' (the focused window) | 'left' | 'right' (the screen's sides)
//                              | a window (its Hyprland address or its class)
//   set_mood(name, options)    one of MOODS; options: level 0..1, seconds
// `say` and `look` happen at once, over whatever she is doing; the rest are things her body does, one at a time.
//
// Each returns { ok, error }: ok means she took the order, not that she has done it. What happens then is in the log:
// 'brain' events { start, by, options } and { done } or { abort }, or a reason why not ({ climb: 'nothing to climb' }).
export const ACTIONS = {
  rest: ['seconds'], stand: ['seconds'], stroll: ['dir'], gesture: ['clip'], emote: ['clip'], greet: ['clip'], react: ['clip'], dance: ['clip'],
  sit: ['seconds'], sitfloor: ['seconds'], dangle: ['seconds'], lie: ['seconds'], lean: ['seconds', 'dir'], peek: ['seconds', 'dir'],
  sleep: ['minutes'], wake: [], holdhand: [],
  jump: ['to'], climb: ['to', 'route'], climbdown: ['how'], hang: ['to'], fly: ['to'], visit: ['seconds'], go_to: ['surface'],
  bed: ['minutes'], wakeup: ['from'], desk: ['seconds'], sulk: ['seconds'], shelf: ['item'], close: ['seconds', 'pose'], nudge: [], high: ['seconds'], goodmorning: ['n'],                    // her own corner
  say: ['text', 'line', 'ja', 'how'], look: ['at', 'seconds'],
  // on the computer (parts/control.js; what is really allowed: app/alice/parts/control.py)
  open_app: ['app'], media: ['press'], tidy: [], minimize: ['to'], restore: [], bring: ['to'], shove: ['to'], workspace: ['number'], prank: ['which'],
};
// what each option may be: a number range or a list of words (anything else: free text)
export const VALUES = { seconds: [1, 3600], minutes: [1, 600], level: [0, 1], dir: ['left', 'right'], route: ['side', 'front', 'screen'],
  how: ['clip', 'slide', 'drop'], press: ['play', 'pause', 'next', 'previous', 'louder', 'quieter'], number: [1, 10],
  which: ['carry', 'push', 'hide', 'close', 'cursor', 'wifi'] };
export const MOODS = ['happy', 'smug', 'teasing', 'pout', 'angry', 'shy', 'love', 'surprised', 'shocked', 'worried', 'sad', 'crying', 'bored', 'sleepy', 'relaxed', 'tired'];

// wrong or unknown options are refused with a reason (an AI can read it and try again)
function check(allowed, options, free = false) {
  const out = {};
  for (const [k, v] of Object.entries(options || {})) {
    if (v === undefined || v === null || v === '') continue;
    if (!allowed.includes(k)) return { error: `unknown option "${k}" (${allowed.join(', ') || 'none'})` };
    const want = free || allowed.includes('line') ? null : VALUES[k];       // (say: how is in her own words)
    if (!want) out[k] = String(v);
    else if (typeof want[0] === 'number') {
      const n = Number(v);
      if (!Number.isFinite(n)) return { error: `${k} must be a number` };
      out[k] = Math.max(want[0], Math.min(want[1], n));
    } else if (!want.includes(v)) return { error: `${k} must be one of ${want.join(', ')}` };
    else out[k] = v;
  }
  return { options: out };
}

export class Act {
  // c: { brain(), mood(name, level, holdMs): one of MOODS or neutral, say({ text, line }) false: no such line, look(at, ms) false: no such place, log(kind, data) }
  constructor(c) { this.c = c; }

  do(action, options = {}, by = 'you') {
    if (action === 'set_mood') return this.set_mood(options.name, { level: options.level, seconds: options.seconds }, by);
    if (!Object.hasOwn(ACTIONS, action)) return this._no(action, `unknown action "${action}"`);
    const c = check(ACTIONS[action], options, action === 'say');        // (what she says is free text; its `how` is not climbdown's)
    if (c.error) return this._no(action, c.error);
    if (action === 'go_to' && !c.options.surface) return this._no(action, 'go_to needs a surface');
    if (action === 'say') {
      const { text, line } = c.options;                             // (text: the English subtitle; ja, how: what she speaks and how)
      if (!text && !line) return this._no(action, 'say needs a text or a line');
      if (!this.c.say(c.options)) return this._no(action, `there is no line "${line}"`);
      this.c.log('say', { line: line ?? null, by });              // (never the text: it may hold something private)
      return { ok: true };
    }
    if (action === 'look') {
      const at = c.options.at || 'you';
      if (!this.c.look(at, (c.options.seconds ?? 3) * 1000)) return this._no(action, `there is no "${at}" to look at`);
      this.c.log('look', { at, by });
      return { ok: true };
    }
    // her own choice starts at once (she only chooses when she is free); an order waits until her body is free for it
    const brain = this.c.brain();
    if (by === 'her') brain.start(action, performance.now(), false, c.options, by); else brain.request(action, c.options, by);
    return { ok: true };
  }

  go_to(surface, options = {}, by = 'you') { return this.do('go_to', { ...options, surface }, by); }

  set_mood(name, options = {}, by = 'you') {
    const c = check(['level', 'seconds'], options);
    if (c.error) return this._no('set_mood', c.error);
    if (name !== 'neutral' && !MOODS.includes(name)) return this._no('set_mood', `mood must be one of ${MOODS.join(', ')}, neutral`);
    this.c.mood(name, c.options.level ?? 0.8, (c.options.seconds ?? 4) * 1000);
    this.c.log('mood', { name, ...c.options, by });
    return { ok: true };
  }

  _no(action, error) { this.c.log('act-refused', { action, error }); return { ok: false, error }; }
}
