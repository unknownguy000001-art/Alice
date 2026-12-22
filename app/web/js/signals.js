// What the host tells the page: the desktop, senses, music, alarms, focus, settings, orders.
import { send, on } from './bridge.js';
import { G } from './state.js';
import { applyLife, comeBack, applySettings } from './wear.js';
import { setBig } from './stage.js';
import { mood } from './face.js';
import { testCommand } from './testhooks.js';

// The desktop changed under her (the host diffs its worlds): the bar shown or hidden, the workspace, the
// monitors. Up at the top when the bar goes or comes, she notices (the hang itself moves in physics.js).
let barLine = '';
// up at the top of the screen: hanging from the bar or a top edge, or on a window top close under it
function nearTop() {
  const top = G.world.top || 0;
  if (G.body.state === 'hang' || G.body.state === 'pull') return (G.body.plat(G.body.platform)?.y ?? 999) < top + G.H * 0.5;
  return (G.body.state === 'ground' || G.body.state === 'climb') && G.body.y - G.H * 1.1 < top + G.H * 0.3;
}
function reactLine(state) {
  if (G.S.interact?.random_messages === false || G.talk.talking) return;
  G.talk.say(G.talk.pick(state, G.S.interact?.message_language || 'en'));
}
// act.js: say a line of messages.json, or a text
export function sayIt({ text, line, ja = '', how = '' }) {
  // a line of her mind is { en, ja, how } (docs/architecture.md), and still a text for whoever only shows it
  const t = text ? Object.assign(new String(text), { en: text, ja, how }) : G.talk.pick(line, G.S.interact?.message_language || 'en');
  if (t) { G.talk.say(t, performance.now(), { firm: true, own: !!text }); G.sched.wake(); }
  return !!t || G.talk.mind();       // (with her mind on most ready-made lines are left out: talk.js)
}
export const RING_GUARD_MS = 1500;                   // a click this soon after it starts is still a poke (it was on its way already)
const CALL_LINE = { alarm: 'alarm_ring', timer: 'timer_done', focus_done: 'focus_done', focus_break: 'focus_break', focus_back: 'focus_back' };
export function dancing() { return G.musicOn && G.musicTier === 'beat' && G.S.dance.to_music; }
// She calls you: an alarm or timer (waves, then calls out), a break (stretches, then calls), back to work (over to your window)
function callYou(what, first) {
  if (G.brain.asleep) G.act.do('wake', {}, 'you');
  if (what === 'focus_back') { /* the 'focus' message already sent her over to your window */ }
  else if (what === 'focus_break' && first) G.act.do('gesture', { clip: 'Stretches her arms (Mixamo)' }, 'you').ok || G.act.do('gesture', { clip: 'Stretch (Sachi, CC0)' }, 'you');
  else if (first && G.anim.has('greet')) G.act.do('greet', {}, 'you');
  else G.act.do('gesture', { clip: 'Calls out (Quaternius)' }, 'you').ok || G.act.do('greet', {}, 'you');
  G.act.do('say', { line: CALL_LINE[what] }, 'you');
  G.act.do('look', { at: 'you', seconds: 3 }, 'you');
  mood(what === 'focus_back' || what === 'focus_done' ? 'happy' : 'surprised', 0.7, 2500, 0);
}

export function startSignals() {
  on('panel', (m) => G.panel.show(m));
  on('panel-state', (m) => G.panel.setState(m.state));
  on('models', (m) => G.panel.setModels(m.models));
  on('suggest', (m) => G.panel.suggest(m));
  on('note', (m) => G.panel.refused(m));

  // --- host messages ---
  on('world', (m) => {
    if (G.film && !m.made) return;                // (test:film: a made-up desktop)
    Object.assign(G.world, m.world);
    G.body.setWorld(G.world);
    if (G.back) comeBack();
    G.brain.onEvent({ kind: 'world', world: G.world });
    G.sched.wake();
  });
  on('desktop', (m) => {
    G.brain.onEvent({ kind: 'desktop', ...m });
    if (m.what === 'bar' && barLine && G.talk.text === barLine) G.talk.clear();        // (it says the opposite of what is there now)
    if (m.what === 'bar' && !m.moved && nearTop()) {
      mood('surprised', 0.75, 1400, 0);
      reactLine(m.visible ? 'bar_shown' : 'bar_hidden'); barLine = G.talk.text;
    }
    send('evt', { kind: 'desktop-seen', what: m.what, near: nearTop(), state: G.body.state });
    G.sched.wake();
  });
  on('sense', (m) => { G.react.notice(m.event, m.quiet); G.sched.wake(); });
  on('reactions', (m) => G.react.setList(m.list));
  G.panel.c.reacted = () => G.react.lately;
  on('aware', (m) => G.panel.setAware(m));
  on('screencast', (m) => { G.screencast = !!m.active; });
  on('power', (m) => {
    G.power = { ac: !!m.ac, full: !!m.full }; applyLife();
    send('evt', { kind: 'power', ...G.power, liveliness: G.LIFE.liveliness }); G.sched.wake();
  });
  on('bigscreen', (m) => setBig(!!m.on, !!m.saver));
  on('music', (m) => { if (m.playing && !G.musicOn) G.musicSince = performance.now(); G.musicOn = !!m.playing; G.musicTier = G.musicOn ? m.tier || 'beat' : 'none'; G.musicBpm = m.bpm || 0; G.brain.onEvent({ kind: 'music', playing: dancing() }); G.sched.wake(); });

  // --- alarms, timers, focus sessions (the host's timers.py keeps the time; here only what she does) ---
  on('timers', (m) => G.panel.setTimers?.(m));
  on('sound-actions', (m) => G.panel.setSound?.(m));
  on('sound-library', (m) => G.panel.setSoundLib?.(m));
  on('sound-said', (m) => G.panel.say(m.text, { bad: true }));
  on('focus', (m) => {
    G.focusing = G.brain.focus = !!m.on;
    if (G.focusing) {
      if (G.brain.asleep) G.act.do('wake', {}, 'you');
      G.act.do('visit', {}, 'you');                     // over to your window (if there is one she can sit on), then she sits there
      if (m.start) G.act.do('say', { line: 'focus_start' }, 'you');
    }
    G.sched.wake();
  });
  on('ring', (m) => {
    clearInterval(G.ringing?.timer);
    if (!m.on) {
      if (G.ringing && ['click', 'you'].includes(m.how)) mood('happy', 0.8, 1800, 0);
      G.ringing = null; return;
    }
    G.ringing = { what: m.what, since: performance.now() };
    callYou(m.what, true);
    if (m.what !== 'focus_back')                      // again now and then while it rings, when she is free
      G.ringing.timer = setInterval(() => { if (G.ringing && !G.brain.busyTask && G.body.state === 'ground') callYou(G.ringing.what, false); }, 9000);
  });
  on('missed', () => { G.act.do('say', { line: 'alarm_missed' }, 'you'); mood('sad', 0.5, 3000, 0); });
  on('cursor', (m) => { if (!G.armBench && !G.film) G.cursor = { x: m.x, y: m.y, t: G.cursor ? performance.now() : -1e9 }; });   // the first report isn't a move
  on('settings', async (m) => { await applySettings(m.settings, m.model); G.panel.settings(); });
  on('command', (m) => {
    if (m.name === 'hidden' || m.name === 'panel-close') G.panel.close();
    if (m.name === 'pause') { G.paused = true; G.body.stopWalking(); }
    else if (m.name === 'resume') { G.paused = false; G.lastActivity = performance.now(); }
    else if (m.name === 'hidden') G.hidden = true;
    else if (m.name === 'shown') { G.hidden = false; G.lastActivity = performance.now(); }
    else if (m.name === 'reset') { G.brain.abort('reset'); G.body.place(G.world.w * G.S.avatar.start_x, G.world.top + G.H + 10); G.lastActivity = performance.now(); }
    if (m.name === 'picture') G.pictureWanted = true;
    if (m.name === 'picture-saved') G.talk.say(G.S.interact.message_language === 'ja' ? 'はい、チーズ！（写真を保存したよ）' : 'Say cheese~ (saved to Pictures/Alice)');
    if (m.name === 'hint') G.talk.say(m.text);
    if (m.name === 'do' && G.anim.shotName === 'intro') G.anim.endShot(0.4);       // asked to do something: intro ends
    if (m.name === 'do' && m.what?.startsWith('test:ui ')) send('evt', { kind: 'ui', ...G.panel.probe(m.what.slice(8)), panel: G.panel.rect() });
    else if (m.name === 'do' && m.what?.startsWith('test:set ')) { const [, k, v] = /^test:set (\S+) (.*)$/.exec(m.what); G.panel.save(k, JSON.parse(v)); }
    else if (m.name === 'do' && m.what?.startsWith('test:')) testCommand(m.what.slice(5).trim().split(/\s+/));
    else if (m.name === 'do') G.act.do(m.what, m.options || {});
    send('evt', { kind: 'command', name: m.name, what: m.what });
    G.sched.wake();
  });
}
