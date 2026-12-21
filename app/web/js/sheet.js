// Contact sheets: render clips on models to PNG, for checking poses by eye (tools/clipsheet.py).
// Job (URL query `job`, JSON):
//   { models: [{label, url}], clips: [{label, url, from?, to?, n?, times?, inPlaceY?, yaw?}], cell: [w, h], yaw: radians,
//     spring: bool (run spring bones between samples), out: 'name' }
//   video: { fps, seconds, zoom?, slow? }: instead of a sheet, a film: a row per clip, all at once, each on its own copy of the first
//     model, with its travel kept (inPlace: false) and marks on the floor every 10 cm; sent frame by frame (type 'frame').
// One PNG per model: a row per clip, `n` evenly spaced samples (or the given `times`).
import * as THREE from 'three';
import { loadAvatar, disposeAvatar } from './avatar.js';
import { loadSource, retarget, placeClip } from './clips.js';

const job = JSON.parse(new URLSearchParams(location.search).get('job'));
const handler = window.webkit?.messageHandlers?.alice;
const send = (m) => handler?.postMessage(JSON.stringify(m));
addEventListener('error', (e) => send({ type: 'error', msg: `${e.message} @${e.filename}:${e.lineno}` }));
addEventListener('unhandledrejection', (e) => send({ type: 'error', msg: String(e.reason?.stack || e.reason) }));

const [CW, CH] = job.cell || [160, 220];
const canvas = document.getElementById('c');
const renderer = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: true, preserveDrawingBuffer: true });
renderer.setPixelRatio(1);
renderer.setSize(CW, CH, false);
renderer.outputColorSpace = THREE.SRGBColorSpace;
const scene = new THREE.Scene();
scene.add(new THREE.AmbientLight(0xffffff, 1.2));
const sun = new THREE.DirectionalLight(0xffffff, 2.2); sun.position.set(1, 2, 3); scene.add(sun);
const cam = new THREE.OrthographicCamera(-1, 1, 1, -1, 0.1, 20);

async function film() {
  const V = job.video, m = job.models[0], rows = [];
  const out = document.createElement('canvas'); out.width = CW; out.height = CH * job.clips.length;
  const g = out.getContext('2d');
  for (const c of job.clips) {
    const av = await loadAvatar(m.url); av.root.rotation.y = c.yaw || 0; av.root.position.x = c.x || 0;
    const clip = retarget(await loadSource(c.url), av.vrm, { inPlace: false }), mixer = new THREE.AnimationMixer(av.vrm.scene);
    const a = mixer.clipAction(clip); a.setLoop(THREE.LoopOnce); a.clampWhenFinished = true; a.play();
    rows.push({ av, c, clip, mixer });
  }
  const h = rows[0].av.height * 1.12 / (V.zoom || 1), w = h * CW / CH;
  cam.top = h * 0.93; cam.bottom = -h * 0.07; cam.left = -w / 2; cam.right = w / 2; cam.position.set(0, 0, 5); cam.updateProjectionMatrix();
  for (const r of rows) { r.mixer.setTime(0); for (let i = 0; i < 30; i++) r.av.vrm.update(1 / 30); }       // let the hair settle first
  const N = Math.round(V.seconds * V.fps);
  for (let f = 0; f < N; f++) {
    rows.forEach((r, i) => {
      const t = f / V.fps, y = i * CH;
      r.mixer.setTime(Math.min(t, r.clip.duration - 1e-3)); r.av.vrm.update(1 / V.fps);
      scene.add(r.av.root); renderer.render(scene, cam); scene.remove(r.av.root);
      g.fillStyle = i % 2 ? '#353a42' : '#2d3138'; g.fillRect(0, y, CW, CH);
      const fy = y + CH * 0.93; g.strokeStyle = '#6b7280'; g.beginPath(); g.moveTo(0, fy); g.lineTo(CW, fy);
      for (let k = Math.ceil(-w / 2 / 0.1); k * 0.1 < w / 2; k++) { const x = (k * 0.1 / w + 0.5) * CW; g.moveTo(x, fy); g.lineTo(x, fy + (k % 5 ? 5 : 11)); }
      g.stroke(); g.drawImage(canvas, 0, y);
      const mark = (r.c.marks || []).filter((q) => t >= q[0]).pop();
      g.fillStyle = '#fff'; g.font = 'bold 20px sans-serif'; g.fillText(r.c.label, 12, y + 28);
      g.fillStyle = mark && mark[2] ? '#fbbf24' : '#9ca3af'; g.font = '16px sans-serif'; g.fillText(`${mark ? mark[1] : ''}  ${t.toFixed(2)} s`, 12, y + 50);
    });
    send({ type: 'frame', data: out.toDataURL('image/jpeg', 0.92) });
    if (f % 4 === 3) await new Promise((ok) => setTimeout(ok, 0));
  }
  send({ type: 'done' });
}

async function run() {
  const LABEL = 150;
  for (const m of job.models) {
    const av = await loadAvatar(m.url);
    scene.add(av.root);
    av.root.rotation.y = job.yaw || 0;
    const h = av.height * 1.25;
    const fr = job.frame || [0.88, -0.12], fw = h * (fr[0] - fr[1]) * CW / CH / 2; cam.top = h * fr[0]; cam.bottom = h * fr[1]; cam.left = -fw + (job.cx || 0) * h; cam.right = fw + (job.cx || 0) * h;
    cam.position.set(0, 0, 5); cam.updateProjectionMatrix();
    const cols = Math.max(...job.clips.map((c) => c.times?.length || c.n || 6));
    const sheet = document.createElement('canvas');
    sheet.width = LABEL + cols * CW; sheet.height = 24 + job.clips.length * CH;
    const g = sheet.getContext('2d');
    g.fillStyle = '#2b2f36'; g.fillRect(0, 0, sheet.width, sheet.height);
    g.fillStyle = '#fff'; g.font = '14px sans-serif';
    g.fillText(`${m.label}  (VRM ${av.info.version}, ${av.info.heightM} m)`, 6, 17);
    const mixer = new THREE.AnimationMixer(av.vrm.scene);
    for (let r = 0; r < job.clips.length; r++) {
      const c = job.clips[r], y = 24 + r * CH;
      g.fillStyle = r % 2 ? '#353a42' : '#30353c'; g.fillRect(0, y, sheet.width, CH);
      g.fillStyle = '#fff'; g.font = '13px sans-serif';
      let clip;
      try {
        clip = retarget(await loadSource(c.url), av.vrm, { from: c.from, to: c.to, inPlaceY: !!c.inPlaceY, inPlace: c.inPlace });
        if (c.place) c.label += `\nplace ${c.place} ${placeClip(clip, av.vrm, c.place).toFixed(2)}`;
        av.root.rotation.y = c.yaw ?? job.yaw ?? 0;
      } catch (e) { g.fillText(`${c.label}: ${e.message}`, 6, y + 20); continue; }
      c.label.split('\n').forEach((line, i) => g.fillText(line, 6, y + 20 + i * 16));
      g.fillStyle = '#aab'; g.fillText(`${clip.duration.toFixed(2)} s`, 6, y + CH - 8);
      const action = mixer.clipAction(clip); action.play();
      const n = c.times?.length || c.n || 6;
      const times = c.times || Array.from({ length: n }, (_, i) => clip.duration * i / Math.max(1, n - (c.loop === false ? 1 : 0)));
      av.vrm.springBoneManager?.reset();
      let prev = 0;
      for (let i = 0; i < n; i++) {
        const t = Math.min(times[i], clip.duration - 1e-3);
        if (job.spring) {               // step the clip up to t so hair/skirt follow
          for (let s = prev; s < t; s += 1 / 30) { mixer.setTime(s); av.vrm.update(1 / 30); }
          prev = t;
        }
        mixer.setTime(t);
        av.vrm.update(job.spring ? 1 / 30 : 0);
        renderer.render(scene, cam);
        g.drawImage(canvas, LABEL + i * CW, y);
        g.fillStyle = '#889'; g.font = '11px sans-serif'; g.fillText(t.toFixed(2), LABEL + i * CW + 3, y + 12);
      }
      action.stop(); mixer.uncacheAction(clip); mixer.uncacheClip(clip);
    }
    send({ type: 'png', name: `${job.out || 'sheet'}-${m.label}`, data: sheet.toDataURL('image/png') });
    disposeAvatar(av.vrm);
  }
  send({ type: 'done' });
}
if (job.video) film(); else run();
