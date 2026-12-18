// Page <-> host (Python/GTK) bridge.
// Page -> host: window.webkit.messageHandlers.alice.postMessage(JSON string).
// Host -> page: the host evaluates `aliceReceive({...})`.
// Boot config (settings, model URL, screen size) arrives in the URL query as JSON.

const q = new URLSearchParams(location.search);
export const boot = JSON.parse(q.get('boot') || '{}');

const handler = window.webkit?.messageHandlers?.alice;
export function send(type, data = {}) {
  handler?.postMessage(JSON.stringify({ type, ...data }));
}

const listeners = new Map();
export function on(type, fn) {
  if (!listeners.has(type)) listeners.set(type, []);
  listeners.get(type).push(fn);
}

window.aliceReceive = (msg) => {
  for (const fn of listeners.get(msg.type) || []) {
    try { fn(msg); } catch (e) { send('error', { where: `on ${msg.type}`, msg: String(e?.stack || e) }); }
  }
};

addEventListener('error', (e) => send('error', { where: 'window', msg: `${e.message} @${e.filename}:${e.lineno}` }));
addEventListener('unhandledrejection', (e) => send('error', { where: 'promise', msg: String(e.reason?.stack || e.reason) }));
