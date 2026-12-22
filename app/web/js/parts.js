// Her newer abilities, each in a file of its own: js/parts/NAME.js, with app/alice/parts/NAME.py on the host's side (that folder's __init__.py
// says what each one is). A file exports start(G) (state.js), which returns whichever of these it needs, called in the frame (main.js):
//   before(dt, now)      before her brain and body move              face(f)      changes her face's levels { happy: 0.3, ... } (or returns new ones)
//   after(dt, now)       after her pose, before she is drawn         drawn(now)   after she is drawn
//   busy()               true while it needs every frame at 36 fps (something of it moves on the screen)
// From the host: on('NAME', ...); to it: send('NAME', {...}). One that fails is logged and left out.
import { send } from './bridge.js';
import { G } from './state.js';

const NAMES = ['voice', 'control', 'corner', 'claude', 'days'];
const all = [];
export async function startParts() {
  for (const n of NAMES) {
    try { all.push([n, (await import(`./parts/${n}.js`)).start(G) || {}]); } catch (e) { send('error', { where: `parts/${n}`, msg: String(e?.stack || e) }); }
  }
}
export function parts(how, ...args) {
  for (const p of all) {
    const f = p[1][how]; if (!f) continue;
    try { const v = f(...args); if (how === 'face' && v) args[0] = v; else if (how === 'busy' && v) return true; }
    catch (e) { send('error', { where: `parts/${p[0]} ${how}`, msg: String(e?.stack || e) }); p[1][how] = null; }       // (off from now on: once in the log, not every frame)
  }
  return how === 'face' ? args[0] : false;
}
