// Draws a few simple shapes ONCE, with her renderer, into a small canvas of its own: two-tone shade, a cast shadow, soft dark lines, a little
// shade where things touch. Nothing of this runs per frame.
//
// Metres, x right, y up, z toward you. You look at her straight from the front; furniture drawn that way would be flat boards, so it is
// drawn slanted: what is further back is a little higher (SLANT). Solid: the same shapes, unseen, for her own picture: they hide what of
// her is behind them (corner.js).
import * as THREE from 'three';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';

export const SLANT = 0.3;
const FINEST = 3;                                 // drawn this many times bigger, then made small: smooth lines
const SUN = new THREE.Vector3(0.45, 1, 0.75).normalize();

const VERT = `
  varying vec3 vN; varying vec3 vP; varying vec2 vUv; uniform float slant;
  void main() { vec4 p = modelMatrix * vec4(position, 1.0); vP = p.xyz; vN = normalize(mat3(modelMatrix) * normal); vUv = uv;
    p.y -= slant * p.z; gl_Position = projectionMatrix * viewMatrix * p; }`;
const FRAG = `
  precision highp float; varying vec3 vN; varying vec3 vP; varying vec2 vUv;
  uniform vec3 color, shade, sun; uniform float soft, hasMap, hasShadow, lit; uniform sampler2D map, shadow; uniform mat4 sunView;
  void main() {
    vec3 n = normalize(gl_FrontFacing ? vN : -vN), c = color; float a = 1.0;
    if (hasMap > 0.5) { vec4 t = texture2D(map, vUv); c = mix(c, t.rgb, t.a); }
    float l = dot(n, sun), dark = 0.0;
    if (hasShadow > 0.5) { vec4 q = sunView * vec4(vP + n * 0.012, 1.0); vec3 s = q.xyz / q.w * 0.5 + 0.5;
      for (int i = 0; i < 16; i++) { vec2 o = vec2(mod(float(i), 4.0) - 1.5, floor(float(i) / 4.0) - 1.5) * mix(0.0012, 0.005, soft); dark += step(texture2D(shadow, s.xy + o).r + 0.004, s.z) / 16.0; } }
    float w = mix(0.03, 0.38, soft), light = smoothstep(0.30 - w, 0.30 + w, l) * (1.0 - smoothstep(0.35, 0.65, dark) * mix(1.0, 0.85, soft));
    vec3 s2 = c * shade; vec3 o = mix(s2, c, max(light, lit));
    o += vec3(0.05, 0.035, 0.05) * smoothstep(0.75, 0.95, n.y) * light * (1.0 - lit);
    gl_FragColor = vec4(o, a); }`;
const FRAG_ID = `
  precision highp float; varying vec3 vN; varying vec3 vP; uniform float id;
  void main() { vec3 n = normalize(gl_FrontFacing ? vN : -vN); gl_FragColor = vec4(n.x, n.y, id, vP.z + 100.0); }`;
const VERT_POST = `varying vec2 vUv; void main() { vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }`;
const FRAG_POST = `
  precision highp float; varying vec2 vUv; uniform sampler2D pic, ids; uniform vec2 px; uniform float line, soft, metre;
  void main() {
    vec4 c = texture2D(pic, vUv), k = texture2D(ids, vUv); float edge = 0.0, inner = 0.0, occ = 0.0, near = k.w; vec3 nc = c.rgb; float a = c.a;
    for (int i = 0; i < 16; i++) { float t = float(i) * 0.3926991; vec2 o = vec2(cos(t), sin(t)) * line * px; vec4 q = texture2D(ids, vUv + o);
      if (abs(q.z - k.z) > 0.002) edge += 1.0; else if (dot(q.xy - k.xy, q.xy - k.xy) > 0.35) inner += 1.0;
      if (q.w > near) { near = q.w; nc = texture2D(pic, vUv + o).rgb; } if (q.w > 0.5) a = max(a, 1.0); }
    // shade where something stands close in front or above
    for (int i = 0; i < 110; i++) { float t = float(i) * 2.399963, r = sqrt((float(i) + 0.5) / 110.0) * 0.075 * metre; vec4 q = texture2D(ids, vUv + vec2(cos(t), sin(t)) * r * px);
      float d = q.w - k.w; if (k.w > 0.5 && d > 0.012 && abs(q.z - k.z) > 0.002) occ += 1.0 - smoothstep(0.05, 0.35, d); }
    vec3 o = c.rgb * mix(vec3(1.0), vec3(0.70, 0.62, 0.80), min(1.0, occ / 110.0 * 1.5));
    float e = smoothstep(0.5, 4.0, edge), e2 = smoothstep(1.0, 6.0, inner) * 0.45;
    vec3 ink = mix(vec3(0.16, 0.11, 0.21), nc * vec3(0.42, 0.33, 0.50), mix(0.45, 0.75, soft));
    o = mix(o, ink, max(e, e2) * mix(1.0, 0.8, soft));
    gl_FragColor = vec4(o * a, a); }`;

const FRAG_SMALL = `
  precision highp float; varying vec2 vUv; uniform sampler2D pic; uniform vec2 px;
  void main() { vec4 c = vec4(0.0); for (int i = 0; i < 9; i++) c += texture2D(pic, vec2(vUv.x, 1.0 - vUv.y) + vec2(mod(float(i), 3.0) - 1.0, floor(float(i) / 3.0) - 1.0) * px); c /= 9.0; gl_FragColor = vec4(c.rgb / max(c.a, 0.004), c.a); }`;       // (upside down and with plain colours: as an image wants it)

const _white = new THREE.DataTexture(new Uint8Array([255, 255, 255, 255]), 1, 1); _white.needsUpdate = true;
const hex = (h) => { const n = parseInt(h.slice(1), 16); return new THREE.Vector3((n >> 16 & 255) / 255, (n >> 8 & 255) / 255, (n & 255) / 255); };       // (as written: her canvas gets these numbers as they are)

// col: { c: '#rrggbb', shade: '#rrggbb' (multiplied in the dark), map, lit: 0..1 (shines by itself) }
export function paint(col, slant = SLANT) {
  return new THREE.ShaderMaterial({ vertexShader: VERT, fragmentShader: FRAG, side: THREE.DoubleSide, uniforms: { color: { value: hex(col.c) }, shade: { value: hex(col.shade || '#b9a6d6') }, sun: { value: SUN }, slant: { value: slant },
    soft: { value: 0 }, lit: { value: col.lit || 0 }, map: { value: col.map || _white }, hasMap: { value: col.map ? 1 : 0 }, shadow: { value: _white }, hasShadow: { value: 0 }, sunView: { value: new THREE.Matrix4() } } });
}

// A picture drawn with 2D commands, as a texture
export function drawn(w, h, fn) {
  const c = document.createElement('canvas'); c.width = w; c.height = h; fn(c.getContext('2d'), w, h);
  const t = new THREE.CanvasTexture(c); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.anisotropy = 8; return t;
}

// Collects shapes; each its own line round it
export class Thing {
  constructor() { this.group = new THREE.Group(); this.n = 0; }
  add(geo, col, x = 0, y = 0, z = 0, { rx = 0, ry = 0, rz = 0, s = 1, ghost = false, same = false, cast = true } = {}) {
    const m = new THREE.Mesh(geo, paint(col)); m.position.set(x, y, z); m.rotation.set(rx, ry, rz); if (Array.isArray(s)) m.scale.set(...s); else m.scale.setScalar(s);
    if (!same) this.n++;
    m.userData = { id: this.n, ghost, cast }; this.group.add(m); return m;       // ghost: hides nothing of her (a rug, the shelf)
  }
  // the unseen shapes for her own picture, already slanted
  solid() {
    this.group.updateMatrixWorld(true); const all = [];
    this.group.traverse((m) => {
      if (!m.isMesh || m.userData.ghost) return;
      const g = (m.geometry.index ? m.geometry.toNonIndexed() : m.geometry.clone()).applyMatrix4(m.matrixWorld), p = g.attributes.position;
      for (let i = 0; i < p.count; i++) p.setY(i, p.getY(i) - SLANT * p.getZ(i));
      const only = new THREE.BufferGeometry(); only.setAttribute('position', p); all.push(only);
    });
    const mesh = new THREE.Mesh(all.length ? mergeGeometries(all) : new THREE.BufferGeometry(), new THREE.MeshBasicMaterial({ colorWrite: false, side: THREE.DoubleSide }));
    mesh.renderOrder = -100; mesh.frustumCulled = false; return mesh;
  }
  free() { this.group.traverse((m) => { if (m.isMesh) { m.geometry.dispose(); m.material.dispose(); } }); }
}

// thing -> canvas. box: [x1, y1, x2, y2] metres (as seen, slanted); ppm: px a metre; dpr; soft: 0 clear two tones .. 1 soft, like a painted picture
export function picture(renderer, thing, box, ppm, dpr, { soft = 0, line = 1.0, cast = true } = {}) {
  const [x1, y1, x2, y2] = box, w = Math.ceil((x2 - x1) * ppm), h = Math.ceil((y2 - y1) * ppm), FINE = w * dpr > 1100 ? 2 : FINEST, W = Math.min(4096, Math.round(w * dpr * FINE)), H = Math.min(4096, Math.round(h * dpr * FINE));
  const scene = new THREE.Scene(); scene.add(thing.group); thing.group.updateMatrixWorld(true);
  const cam = new THREE.OrthographicCamera(x1, x1 + w / ppm, y1 + h / ppm, y1, 0.1, 40); cam.position.set(0, 0, 20); cam.updateMatrixWorld(true);
  const near = { minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter };
  const A = new THREE.WebGLRenderTarget(W, H, near), B = new THREE.WebGLRenderTarget(W, H, { ...near, type: THREE.HalfFloatType }), P = new THREE.WebGLRenderTarget(W, H, { ...near, depthBuffer: false });
  const mats = []; thing.group.traverse((m) => { if (m.isMesh) mats.push(m); });
  const was = { rt: renderer.getRenderTarget(), auto: renderer.autoClear };
  renderer.autoClear = true;
  let S = null;
  if (cast) {
    // how far the sun sees: one picture of distances from its side
    const bb = new THREE.Box3().setFromObject(thing.group), mid = bb.getCenter(new THREE.Vector3()), r = bb.getSize(new THREE.Vector3()).length() / 2 + 0.05;
    const sc = new THREE.OrthographicCamera(-r, r, r, -r, 0.1, r * 2 + 1); sc.position.copy(mid).addScaledVector(SUN, r + 0.5); sc.lookAt(mid); sc.updateMatrixWorld(true);
    S = new THREE.WebGLRenderTarget(2048, 2048, { ...near }); S.depthTexture = new THREE.DepthTexture(2048, 2048, THREE.UnsignedIntType);
    for (const m of mats) m.material.uniforms.slant.value = 0;
    for (const m of mats) m.visible = m.userData.cast;                // (a button's shadow is only a speck)
    renderer.setRenderTarget(S); renderer.render(scene, sc); for (const m of mats) m.visible = true;
    const v = new THREE.Matrix4().multiplyMatrices(sc.projectionMatrix, sc.matrixWorldInverse);
    for (const m of mats) { const u = m.material.uniforms; u.slant.value = SLANT; u.shadow.value = S.depthTexture; u.hasShadow.value = 1; u.sunView.value = v; }
  }
  for (const m of mats) m.material.uniforms.soft.value = soft;
  renderer.setRenderTarget(A); renderer.render(scene, cam);
  const own = mats.map((m) => m.material);
  mats.forEach((m) => { m.material = new THREE.ShaderMaterial({ vertexShader: VERT, fragmentShader: FRAG_ID, side: THREE.DoubleSide, uniforms: { slant: { value: SLANT }, id: { value: m.userData.id / 64 } } }); });
  renderer.setRenderTarget(B); renderer.render(scene, cam);
  mats.forEach((m, i) => { m.material.dispose(); m.material = own[i]; m.material.uniforms.hasShadow.value = 0; m.material.uniforms.shadow.value = _white; });
  const post = new THREE.ShaderMaterial({ vertexShader: VERT_POST, fragmentShader: FRAG_POST, depthTest: false, depthWrite: false, blending: THREE.NoBlending,
    uniforms: { pic: { value: A.texture }, ids: { value: B.texture }, px: { value: new THREE.Vector2(1 / W, 1 / H) }, line: { value: line * dpr * FINE * 0.62 }, soft: { value: soft }, metre: { value: ppm * dpr * FINE } } });
  const quad = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), post), qs = new THREE.Scene(); quad.frustumCulled = false; qs.add(quad);
  renderer.setRenderTarget(P); renderer.render(qs, cam);
  // made small: every pixel the middle of FINE x FINE
  const cw = Math.round(w * dpr), ch = Math.round(h * dpr), D = new THREE.WebGLRenderTarget(cw, ch, { ...near, depthBuffer: false });
  const small = new THREE.ShaderMaterial({ vertexShader: VERT_POST, fragmentShader: FRAG_SMALL, depthTest: false, depthWrite: false, blending: THREE.NoBlending, uniforms: { pic: { value: P.texture }, px: { value: new THREE.Vector2(1 / W, 1 / H) } } });
  quad.material = small; renderer.setRenderTarget(D); renderer.render(qs, cam);
  const px = new Uint8Array(cw * ch * 4); renderer.readRenderTargetPixels(D, 0, 0, cw, ch, px);
  renderer.setRenderTarget(was.rt); renderer.autoClear = was.auto;
  scene.remove(thing.group);
  for (const t of [A, B, P, D]) t.dispose(); S?.depthTexture.dispose(); S?.dispose(); post.dispose(); small.dispose(); quad.geometry.dispose();
  const c = document.createElement('canvas'); c.width = cw; c.height = ch;
  c.getContext('2d').putImageData(new ImageData(new Uint8ClampedArray(px.buffer), cw, ch), 0, 0);
  // an image, not the canvas: a hidden canvas comes back empty here (the furniture was gone over windows). Packed in its own time, not in hers.
  const e = new Image(); e.draggable = false; e.style.width = w + 'px'; e.style.height = h + 'px';
  c.toBlob((b) => { const u = URL.createObjectURL(b); e.onload = e.onerror = () => URL.revokeObjectURL(u); e.src = u; });
  return e;
}
