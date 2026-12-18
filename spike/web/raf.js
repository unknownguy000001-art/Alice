// Bare rAF-rate probe: tells whether the host's frame pipeline or the scene is the bottleneck.
let n = 0, t = performance.now(), ivs = [], last = t;
const post = (o) => window.webkit?.messageHandlers?.spike?.postMessage(JSON.stringify(o));
const hud = document.getElementById('hud');
function f(now) {
  requestAnimationFrame(f); n++; ivs.push(now - last); last = now;
  hud.style.transform = `translate(${200 + 100 * Math.sin(now / 500)}px, 400px)`;   // something must change
  if (now - t >= 1000) { ivs.sort((a, b) => a - b);
    post({ type: 'stats', fps: n, rafHz: n, p50: +ivs[ivs.length >> 1].toFixed(2), p95: 0, p99: +ivs[Math.floor(ivs.length * .99)].toFixed(2), max: 0, late: 0, cap: 0 });
    hud.textContent = 'raf ' + n; n = 0; t = now; ivs = []; }
}
requestAnimationFrame(f);
