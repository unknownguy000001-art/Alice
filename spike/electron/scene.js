// Stand-in "body": a lit torus that walks along the bottom of the screen and can be dragged
// and thrown. No three.js, so this runs with zero installs. It measures frame pacing.
(async () => {
  const cfg = await window.spike.config();
  const canvas = document.getElementById('c');
  const hud = document.getElementById('hud');
  const gl = canvas.getContext('webgl2', { alpha: true, premultipliedAlpha: true, antialias: true });
  const dbg = gl.getExtension('WEBGL_debug_renderer_info');
  const renderer = dbg ? gl.getParameter(dbg.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER);
  window.spike.event({ kind: 'webgl', renderer, dpr: devicePixelRatio, css: [innerWidth, innerHeight] });

  // --- mesh: torus, ~20k triangles ---
  const R = 1, r = 0.38, SU = 160, SV = 64;
  const pos = [], nor = [], idx = [];
  for (let i = 0; i <= SU; i++) {
    const u = (i / SU) * Math.PI * 2;
    for (let j = 0; j <= SV; j++) {
      const v = (j / SV) * Math.PI * 2;
      const cx = Math.cos(u), sx = Math.sin(u), cv = Math.cos(v), sv = Math.sin(v);
      pos.push((R + r * cv) * cx, (R + r * cv) * sx, r * sv);
      nor.push(cv * cx, cv * sx, sv);
    }
  }
  for (let i = 0; i < SU; i++) for (let j = 0; j < SV; j++) {
    const a = i * (SV + 1) + j, b = a + SV + 1;
    idx.push(a, b, a + 1, b, b + 1, a + 1);
  }
  const vs = `#version 300 es
  in vec3 p; in vec3 n; uniform mat4 M; uniform vec2 S; uniform vec3 T; out vec3 vn;
  void main(){ vec4 w = M*vec4(p,1.); vn = mat3(M)*n;
    vec2 px = T.xy + w.xy*T.z; gl_Position = vec4(px.x/S.x*2.-1., 1.-px.y/S.y*2., w.z*0.1, 1.); }`;
  const fs = `#version 300 es
  precision mediump float; in vec3 vn; uniform vec3 col; out vec4 o;
  void main(){ vec3 n=normalize(vn); float d=max(dot(n,normalize(vec3(.4,-.6,.7))),0.);
    float rim=pow(1.-abs(n.z),3.); vec3 c=col*(.25+.75*d)+rim*.35; o=vec4(c,1.); }`;
  const sh = (t, s) => { const o = gl.createShader(t); gl.shaderSource(o, s); gl.compileShader(o);
    if (!gl.getShaderParameter(o, gl.COMPILE_STATUS)) throw gl.getShaderInfoLog(o); return o; };
  const prog = gl.createProgram();
  gl.attachShader(prog, sh(gl.VERTEX_SHADER, vs)); gl.attachShader(prog, sh(gl.FRAGMENT_SHADER, fs));
  gl.linkProgram(prog); gl.useProgram(prog);
  const buf = (data, loc, n) => { const b = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, b);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(data), gl.STATIC_DRAW);
    gl.enableVertexAttribArray(loc); gl.vertexAttribPointer(loc, n, gl.FLOAT, false, 0, 0); };
  buf(pos, gl.getAttribLocation(prog, 'p'), 3); buf(nor, gl.getAttribLocation(prog, 'n'), 3);
  const ib = gl.createBuffer(); gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, ib);
  gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, new Uint32Array(idx), gl.STATIC_DRAW);
  const uM = gl.getUniformLocation(prog, 'M'), uS = gl.getUniformLocation(prog, 'S'),
        uT = gl.getUniformLocation(prog, 'T'), uC = gl.getUniformLocation(prog, 'col');
  gl.enable(gl.DEPTH_TEST);

  // --- body state (logical px) ---
  const SIZE = 70;                       // torus radius scale in px
  const HALF = SIZE * (R + r) + 4;       // half-extent of the hit box
  const STILL = cfg.still;
  const body = { x: 200, y: innerHeight - HALF, vx: STILL ? 0 : 90, vy: 0, held: false, hue: 0 };
  let dragOff = [0, 0], last = [], hovering = false;

  // SMALL: canvas is only body-sized and moved with a CSS transform, so the compositor only
  // damages that rect each frame instead of the whole screen.
  const SMALL = cfg.small;
  const CW = Math.ceil(HALF * 2);
  function cssSize() { return SMALL ? [CW, CW] : [innerWidth, innerHeight]; }
  function resize() {
    const [cw, ch] = cssSize();
    if (SMALL) { canvas.style.width = cw + 'px'; canvas.style.height = ch + 'px'; }
    const w = Math.round(cw * devicePixelRatio), h = Math.round(ch * devicePixelRatio);
    if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
  }
  addEventListener('resize', resize); resize();

  const inBody = (e) => Math.abs(e.clientX - body.x) <= HALF && Math.abs(e.clientY - body.y) <= HALF;
  addEventListener('mousemove', (e) => {
    window.spike.event({ kind: 'mousemove', x: e.clientX, y: e.clientY, inBody: inBody(e) });
    if (body.held) { body.x = e.clientX - dragOff[0]; body.y = e.clientY - dragOff[1];
      last.push([performance.now(), body.x, body.y]); if (last.length > 6) last.shift(); }
    hovering = inBody(e);
  });
  addEventListener('mousedown', (e) => {
    window.spike.event({ kind: 'mousedown', x: e.clientX, y: e.clientY, inBody: inBody(e), button: e.button });
    if (!inBody(e)) return;
    body.held = true; body.vx = body.vy = 0; dragOff = [e.clientX - body.x, e.clientY - body.y]; last = [];
    window.spike.event({ kind: 'dragstart' });
  });
  addEventListener('mouseup', (e) => {
    if (!body.held) return;
    body.held = false;
    if (last.length >= 2) { const a = last[0], b = last[last.length - 1], dt = (b[0] - a[0]) / 1000 || 1;
      body.vx = (b[1] - a[1]) / dt; body.vy = (b[2] - a[2]) / dt; }
    window.spike.event({ kind: 'dragend', vx: Math.round(body.vx), vy: Math.round(body.vy) });
  });
  addEventListener('mouseleave', () => window.spike.event({ kind: 'mouseleave' }));
  addEventListener('mouseenter', () => window.spike.event({ kind: 'mouseenter' }));

  // --- physics (very small: floor + walls + gravity) ---
  function step(dt) {
    if (body.held) return;
    const floor = innerHeight - HALF;
    body.vy += 1800 * dt;
    body.x += body.vx * dt; body.y += body.vy * dt;
    if (body.y > floor) { body.y = floor; body.vy = Math.abs(body.vy) > 200 ? -body.vy * 0.35 : 0;
      body.vx *= 0.9; if (!STILL && Math.abs(body.vx) < 60) body.vx = Math.sign(body.vx || 1) * 90; }
    if (body.x < HALF) { body.x = HALF; body.vx = Math.abs(body.vx); }
    if (body.x > innerWidth - HALF) { body.x = innerWidth - HALF; body.vx = -Math.abs(body.vx); }
  }

  // --- frame pacing stats ---
  const target = cfg.fps > 0 ? 1000 / cfg.fps : 0;
  let lastRaf = performance.now(), acc = 0, lastDraw = performance.now();
  let drawIntervals = [], rafCount = 0, statT = performance.now(), lastRectSent = '';
  function sendStats(now) {
    const s = drawIntervals.slice().sort((a, b) => a - b);
    const q = (p) => s.length ? +s[Math.min(s.length - 1, Math.floor(p * s.length))].toFixed(2) : 0;
    const expected = target || (s.length ? q(0.5) : 0);
    const late = s.filter((x) => x > expected * 1.5).length;
    const st = { fps: s.length, rafHz: rafCount, p50: q(0.5), p95: q(0.95), p99: q(0.99), max: q(1), late,
                 cap: cfg.fps, click: cfg.click };
    window.spike.stats(st);
    hud.textContent = `fps ${st.fps}  raf ${st.rafHz}Hz  p50 ${st.p50}ms  p99 ${st.p99}ms  late ${late}\n` +
      `cap ${cfg.fps || 'vsync'}  click ${cfg.click}  ${renderer.slice(0, 48)}`;
    drawIntervals = []; rafCount = 0; statT = now;
  }

  function frame(now) {
    requestAnimationFrame(frame);
    rafCount++;
    const dtRaf = now - lastRaf; lastRaf = now;
    if (target) { acc += dtRaf; if (acc < target - 1) { if (now - statT >= 1000) sendStats(now); return; }
      acc = Math.min(acc - target, target); }
    const dt = Math.min((now - lastDraw) / 1000, 0.05);
    drawIntervals.push(now - lastDraw); lastDraw = now;
    step(dt);

    resize();
    gl.viewport(0, 0, canvas.width, canvas.height);
    gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    const [cw, ch] = cssSize();
    gl.uniform2f(uS, cw, ch);
    const ox = SMALL ? body.x - cw / 2 : 0, oy = SMALL ? body.y - ch / 2 : 0;
    if (SMALL) canvas.style.transform = `translate(${ox}px, ${oy}px)`;
    const t = now / 1000;
    for (let k = 0; k < cfg.load; k++) {
      const a = t * 1.3 + k * 0.7, b = t * 0.8;
      const ca = Math.cos(a), sa = Math.sin(a), cb = Math.cos(b), sb = Math.sin(b);
      // rotation Y(a) * X(b), column-major
      gl.uniformMatrix4fv(uM, false, [ca, sa * sb, -sa * cb, 0, 0, cb, sb, 0, sa, -ca * sb, ca * cb, 0, 0, 0, 0, 1]);
      gl.uniform3f(uT, body.x - ox, body.y - oy, SIZE);
      gl.uniform3f(uC, hovering || body.held ? 1.0 : 0.95, hovering || body.held ? 0.55 : 0.45, 0.75);
      gl.drawElements(gl.TRIANGLES, idx.length, gl.UNSIGNED_INT, 0);
    }

    const rect = { x: body.x - HALF, y: body.y - HALF, width: HALF * 2, height: HALF * 2 };
    const key = `${Math.round(rect.x)},${Math.round(rect.y)}`;
    if (key !== lastRectSent) { lastRectSent = key; window.spike.bodyRect(rect); }
    hud.style.left = Math.max(0, rect.x) + 'px'; hud.style.top = Math.max(0, rect.y - 40) + 'px';
    if (now - statT >= 1000) sendStats(now);
  }
  requestAnimationFrame(frame);
})();
