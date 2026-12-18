// Phase 0 spike, stack (a): Electron overlay on Hyprland.
// Env knobs:
//   SPIKE_CLICK   = shape | poll | none | nofocus   (how click-through is done; default shape)
//                   nofocus: poll the cursor and toggle Hyprland's no_focus window prop. Hyprland
//                   hit-tests normal windows by bounding box (input regions ignored), but skips
//                   no_focus windows entirely, so this is the working method for xdg windows.
//   SPIKE_FPS     = 60 | 72 | 144 | 0     (render cap; 0 = every vsync; default 60)
//   SPIKE_SECONDS = N                     (auto-quit after N s; default 0 = run until killed)
//   SPIKE_LOG     = path                  (JSON-lines log; default ../results/electron-<ts>.jsonl)
//   SPIKE_LOAD    = N                     (instances drawn, to simulate a heavier model; default 1)
//   SPIKE_PAGE    = vrm                   (load ../web/index.html with a real VRM instead of the torus)
//   SPIKE_MODEL   = path to .vrm          (default ../../models/samples/VRM1_Constraint_Twist_Sample.vrm)
//   SPIKE_HEIGHT  = N                     (avatar height in logical px; default 300)
const { app, BrowserWindow, ipcMain, screen } = require('electron');
const fs = require('fs');
const net = require('net');
const path = require('path');

const CLICK = process.env.SPIKE_CLICK || 'shape';
const FPS = Number(process.env.SPIKE_FPS ?? 60);
const SECONDS = Number(process.env.SPIKE_SECONDS || 0);
const LOAD = Number(process.env.SPIKE_LOAD || 1);
const STILL = process.env.SPIKE_STILL === '1';
const SMALL = process.env.SPIKE_SMALL === '1';
const PAGE = process.env.SPIKE_PAGE === 'vrm' ? path.join(__dirname, '..', 'web', 'index.html') : path.join(__dirname, 'index.html');
const MODEL = process.env.SPIKE_MODEL || path.join(__dirname, '..', '..', 'models', 'samples', 'VRM1_Constraint_Twist_Sample.vrm');
const HEIGHT = Number(process.env.SPIKE_HEIGHT || 300);
const LOG = process.env.SPIKE_LOG ||
  path.join(__dirname, '..', 'results', `electron-${Date.now()}.jsonl`);

app.setName(process.env.SPIKE_CLASS || 'alice-spike');
fs.mkdirSync(path.dirname(LOG), { recursive: true });
const logStream = fs.createWriteStream(LOG, { flags: 'a' });
const t0 = Date.now();
function log(type, data) {
  const line = JSON.stringify({ t: (Date.now() - t0) / 1000, type, ...data });
  logStream.write(line + '\n');
  if (type !== 'evt' || data.kind !== 'mousemove') console.log(line);
}

// Hyprland request socket. It is served synchronously, so open, write, read, close.
const HYPR_SOCK = path.join(process.env.XDG_RUNTIME_DIR || '/run/user/1000', 'hypr',
  process.env.HYPRLAND_INSTANCE_SIGNATURE || '', '.socket.sock');
function hypr(cmd) {
  return new Promise((resolve, reject) => {
    const s = net.createConnection(HYPR_SOCK);
    let buf = '';
    s.setTimeout(200, () => { s.destroy(); reject(new Error('hypr timeout')); });
    s.on('connect', () => s.write(cmd));
    s.on('data', (d) => { buf += d; });
    s.on('end', () => resolve(buf));
    s.on('error', reject);
  });
}

let win;
let bodyRect = null;   // {x,y,width,height} in window (= logical desktop) coords
let ignoring = null;
let dragging = false;

let noFocus = null;
const CLASS_SEL = 'class:^(alice-spike)$';
async function setNoFocus(v) {
  if (noFocus === v) return;
  noFocus = v;
  const r = await hypr(`/dispatch hl.dsp.window.set_prop({ prop = "no_focus", value = "${v ? 1 : 0}", window = "${CLASS_SEL}" })`);
  if (!r.startsWith('ok')) log('error', { where: 'set_prop', msg: r.slice(0, 200) });
}

function setIgnore(v) {
  if (ignoring === v) return;
  ignoring = v;
  win.setIgnoreMouseEvents(v);
}

function applyShape() {
  if (!bodyRect) return;
  const r = {
    x: Math.round(bodyRect.x), y: Math.round(bodyRect.y),
    width: Math.max(1, Math.round(bodyRect.width)), height: Math.max(1, Math.round(bodyRect.height)),
  };
  win.setShape([r]);
}

async function pollLoop() {
  // Poll the cursor and only accept mouse input while it is over the body.
  let n = 0, totalMs = 0;
  while (!win.isDestroyed()) {
    const a = performance.now();
    try {
      const pos = JSON.parse(await hypr('j/cursorpos'));
      const b = win.getBounds();
      const x = pos.x - b.x, y = pos.y - b.y;
      const r = bodyRect;
      const inside = r && x >= r.x && x <= r.x + r.width && y >= r.y && y <= r.y + r.height;
      if (CLICK === 'nofocus') await setNoFocus(!(inside || dragging));
      else setIgnore(!(inside || dragging));
    } catch (e) { if (win.isDestroyed()) return; log('error', { where: 'poll', msg: String(e) }); }
    totalMs += performance.now() - a; n++;
    if (n === 600) { log('poll', { avgRoundTripMs: +(totalMs / n).toFixed(3) }); n = 0; totalMs = 0; }
    await new Promise((r) => setTimeout(r, 16));
  }
}

app.whenReady().then(async () => {
  const d = screen.getPrimaryDisplay();
  log('start', {
    click: CLICK, fps: FPS, load: LOAD, small: SMALL, page: path.basename(path.dirname(PAGE)), electron: process.versions.electron,
    chrome: process.versions.chrome, display: { bounds: d.bounds, scale: d.scaleFactor },
    env: {
      prime: process.env.__NV_PRIME_RENDER_OFFLOAD || null,
      egl: process.env.__EGL_VENDOR_LIBRARY_FILENAMES || null,
      ozone: app.commandLine.getSwitchValue('ozone-platform') || 'default',
    },
  });

  win = new BrowserWindow({
    x: 0, y: 0, width: d.bounds.width, height: d.bounds.height,
    transparent: true, frame: false, backgroundColor: '#00000000', hasShadow: false,
    resizable: false, skipTaskbar: true, alwaysOnTop: true, focusable: true, show: false,
    title: 'alice-spike',
    webPreferences: { preload: path.join(__dirname, 'preload.js'), backgroundThrottling: false },
  });
  win.setAlwaysOnTop(true, 'screen-saver');

  ipcMain.handle('config', () => ({ fps: FPS, load: LOAD, click: CLICK, still: STILL, small: SMALL, heightPx: HEIGHT }));
  ipcMain.handle('model', () => fs.readFileSync(MODEL));
  ipcMain.on('body-rect', (_e, r) => {
    bodyRect = r;
    log('rect', r);
    if (CLICK === 'shape') applyShape();
  });
  ipcMain.on('stats', (_e, s) => log('stats', s));
  ipcMain.on('evt', (_e, ev) => {
    if (ev.kind === 'dragstart') dragging = true;
    if (ev.kind === 'dragend') dragging = false;
    log('evt', ev);
  });

  win.once('ready-to-show', () => win.showInactive());
  win.webContents.on('console-message', (e) => {
    if (e.level === 'warning' || e.level === 'error') log('console', { level: e.level, msg: String(e.message).slice(0, 400), src: e.sourceId ? path.basename(e.sourceId) + ':' + e.lineNumber : '' });
  });
  await win.loadFile(PAGE);

  if (CLICK === 'poll') { setIgnore(true); pollLoop(); }
  if (CLICK === 'nofocus') { await setNoFocus(true); pollLoop(); }
  if (CLICK === 'none') setIgnore(true);

  app.getGPUInfo('complete').then((g) => {
    const dev = (g.gpuDevice || []).map((x) => ({ vendor: x.vendorId, device: x.deviceId, active: x.active, driver: x.driverVendor }));
    log('gpuinfo', { devices: dev, glRenderer: g.auxAttributes?.glRenderer, glImpl: g.auxAttributes?.glImplementationParts });
  }).catch((e) => log('error', { where: 'gpuinfo', msg: String(e) }));

  if (SECONDS > 0) setTimeout(() => { log('quit', {}); logStream.end(() => app.quit()); }, SECONDS * 1000);
});

app.on('window-all-closed', () => app.quit());
