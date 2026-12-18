// Procedural animation with smooth cross-fades (no snapping between clips).
//
// Each clip writes Euler rotations (radians, VRM normalized bones, T-pose = all zero) into a pose.
// Layers fade in/out over `fade` seconds and are blended by weight; one-shot reactions (land, poke)
// are added on top. Real clips (.vrma / retargeted Mixamo) can replace these later per state.
//
// Axes (normalized humanoid, model facing +Z toward the camera):
//   upperArm z: left -1.2 / right +1.2 = arms down; x + = swing back
//   lowerArm y: left - / right + = elbow bends forward
//   upperLeg x: - = leg forward, + = back;  lowerLeg x + = knee bends;  spine/chest/head x + = lean/nod forward

export const BONES = ['hips', 'spine', 'chest', 'upperChest', 'neck', 'head',
  'leftShoulder', 'rightShoulder', 'leftUpperArm', 'rightUpperArm', 'leftLowerArm', 'rightLowerArm',
  'leftHand', 'rightHand', 'leftUpperLeg', 'rightUpperLeg', 'leftLowerLeg', 'rightLowerLeg', 'leftFoot', 'rightFoot'];

const TAU = Math.PI * 2;
const smooth = (t) => t * t * (3 - 2 * t);

function newPose() {
  const p = { hips: [0, 0, 0] };
  for (const b of BONES) p[b] = [0, 0, 0];
  return p;
}
function clear(p) { for (const k in p) { const v = p[k]; v[0] = v[1] = v[2] = 0; } }
function add(p, bone, x, y, z) { const v = p[bone]; v[0] += x; v[1] += y; v[2] += z; }

// --- clips: (pose, ctx) -> void. ctx: { t, walkPhase, vx, vy, swing, held } ---

function base(p, ctx, armDown = 1.22) {
  const br = Math.sin(ctx.t * TAU / 4.2);              // breathing
  add(p, 'spine', 0.015 * br, 0, 0);
  add(p, 'chest', -0.02 * br, 0, 0);
  add(p, 'leftUpperArm', 0.04, 0, -armDown + 0.02 * br);
  add(p, 'rightUpperArm', 0.04, 0, armDown - 0.02 * br);
  add(p, 'leftShoulder', 0, 0, 0.012 * br);
  add(p, 'rightShoulder', 0, 0, -0.012 * br);
  add(p, 'leftLowerArm', 0, -0.28, 0);
  add(p, 'rightLowerArm', 0, 0.28, 0);
  add(p, 'leftHand', 0, 0, -0.12);
  add(p, 'rightHand', 0, 0, 0.12);
}

const clips = {
  idle(p, ctx) {
    base(p, ctx);
    const t = ctx.t;
    // slow weight shift between the feet
    const ws = Math.sin(t * TAU / 9) * 0.6 + Math.sin(t * TAU / 23) * 0.4;
    p.hips[0] += 0.012 * ws;
    add(p, 'hips', 0, 0, -0.025 * ws);
    add(p, 'spine', 0, 0, 0.02 * ws);
    add(p, 'chest', 0, 0, 0.012 * ws);
    add(p, 'leftUpperLeg', 0, 0, 0.025 * ws + 0.03);
    add(p, 'rightUpperLeg', 0, 0, 0.025 * ws - 0.03);
    add(p, 'leftLowerLeg', 0.02 + Math.max(0, -ws) * 0.06, 0, 0);
    add(p, 'rightLowerLeg', 0.02 + Math.max(0, ws) * 0.06, 0, 0);
    // idle look-around
    add(p, 'neck', 0.03 * Math.sin(t * 0.31), 0.05 * Math.sin(t * 0.23), 0);
    add(p, 'head', 0.04 * Math.sin(t * 0.7 + 1), 0.12 * Math.sin(t * 0.43), 0.03 * Math.sin(t * 0.37));
  },

  walk(p, ctx) {
    base(p, ctx, 1.25);
    const ph = ctx.walkPhase, s = Math.sin(ph), c = Math.cos(ph);
    const A = 0.42;                                       // thigh swing
    add(p, 'leftUpperLeg', -A * s, 0, 0.02);
    add(p, 'rightUpperLeg', A * s, 0, -0.02);
    // knee folds while the leg swings forward, nearly straight at heel strike
    add(p, 'leftLowerLeg', 0.12 + 0.75 * Math.max(0, c) ** 1.5, 0, 0);
    add(p, 'rightLowerLeg', 0.12 + 0.75 * Math.max(0, -c) ** 1.5, 0, 0);
    add(p, 'leftFoot', 0.25 * s - 0.1, 0, 0);
    add(p, 'rightFoot', -0.25 * s - 0.1, 0, 0);
    // arms opposite to legs
    add(p, 'leftUpperArm', 0.38 * s, 0, 0);
    add(p, 'rightUpperArm', -0.38 * s, 0, 0);
    add(p, 'leftLowerArm', 0, -0.15 - 0.15 * Math.max(0, -s), 0);
    add(p, 'rightLowerArm', 0, 0.15 + 0.15 * Math.max(0, s), 0);
    // pelvis twist + bob (lowest at heel strike), torso counter-twist, slight forward lean
    add(p, 'hips', 0, 0.09 * s, 0.03 * c);
    p.hips[1] += -0.022 * Math.abs(s);
    add(p, 'spine', 0.05, -0.06 * s, -0.02 * c);
    add(p, 'chest', 0.02, -0.04 * s, 0);
    add(p, 'head', -0.02, 0.05 * s, 0);
  },

  fall(p, ctx) {
    // The camera looks at her from the front, so the pose has to read in the screen plane:
    // arms up and flailing, forearms bent, legs apart, knees kicking (she is turned a little, see yaw).
    const t = ctx.t, up = ctx.vy < -150;                    // rising after a throw vs falling
    const fl = Math.sin(t * 10), fl2 = Math.sin(t * 8.3 + 1.3), fl3 = Math.sin(t * 6.1 + 0.4);
    const armUp = up ? 1.25 : 0.95;
    add(p, 'leftUpperArm', -0.15, 0.1 * fl3, armUp + 0.28 * fl);
    add(p, 'rightUpperArm', -0.15, -0.1 * fl3, -armUp - 0.28 * fl2);
    add(p, 'leftLowerArm', 0, -0.35, 0.45 + 0.25 * fl2);
    add(p, 'rightLowerArm', 0, 0.35, -0.45 - 0.25 * fl);
    add(p, 'leftHand', 0, 0, 0.3 * fl);
    add(p, 'rightHand', 0, 0, -0.3 * fl2);
    add(p, 'leftUpperLeg', -0.45 + 0.3 * fl2, 0, 0.22 + 0.06 * fl);
    add(p, 'rightUpperLeg', -0.05 - 0.3 * fl2, 0, -0.18 - 0.06 * fl3);
    add(p, 'leftLowerLeg', 0.75 + 0.3 * fl, 0, 0);
    add(p, 'rightLowerLeg', 0.45 - 0.3 * fl, 0, 0);
    add(p, 'leftFoot', 0.3, 0, 0);
    add(p, 'rightFoot', 0.3, 0, 0);
    add(p, 'spine', up ? -0.15 : 0.05, 0, 0.06 * fl3);
    add(p, 'chest', 0, 0, 0.04 * fl);
    add(p, 'head', up ? -0.12 : 0.25, 0, -0.08 * fl3);   // looks down at the ground when falling
  },

  held(p, ctx) {
    // Picked up: "paws" up by the shoulders, legs dangling and a little apart, the body swinging
    // against the drag direction like a pendulum.
    const sw = ctx.swing, t = ctx.t, k = Math.sin(t * 2.4), k2 = Math.sin(t * 2.4 + 2.1);
    add(p, 'leftUpperArm', 0.1, 0, -0.75 + 0.05 * k);
    add(p, 'rightUpperArm', 0.1, 0, 0.75 - 0.05 * k2);
    add(p, 'leftLowerArm', 0, -0.4, 1.25);
    add(p, 'rightLowerArm', 0, 0.4, -1.25);
    add(p, 'leftHand', 0, 0, 0.35);
    add(p, 'rightHand', 0, 0, -0.35);
    add(p, 'hips', 0, 0, sw * 0.5);
    add(p, 'spine', 0.08, 0, -sw * 0.2);
    add(p, 'chest', 0.04, 0, -sw * 0.1);
    // legs dangle: thighs slightly forward and apart, shins hanging, small kicks
    add(p, 'leftUpperLeg', -0.25 + 0.12 * k, 0, 0.12 - sw * 0.25);
    add(p, 'rightUpperLeg', -0.15 + 0.12 * k2, 0, -0.12 - sw * 0.25);
    add(p, 'leftLowerLeg', 0.55 - 0.15 * k, 0, -0.08);
    add(p, 'rightLowerLeg', 0.45 - 0.15 * k2, 0, 0.08);
    add(p, 'leftFoot', 0.45, 0, 0);
    add(p, 'rightFoot', 0.45, 0, 0);
    add(p, 'neck', 0.05, 0, -sw * 0.15);
    add(p, 'head', 0.12, 0, -sw * 0.25 + 0.05 * k);
  },
};

// --- one-shot additive reactions: (pose, k = 0..1 envelope, strength) ---
const oneshots = {
  land: { dur: 0.5, attack: 0.07, fn(p, k, s) {
    add(p, 'leftUpperLeg', -0.55 * k * s, 0, 0);
    add(p, 'rightUpperLeg', -0.55 * k * s, 0, 0);
    add(p, 'leftLowerLeg', 1.05 * k * s, 0, 0);
    add(p, 'rightLowerLeg', 1.05 * k * s, 0, 0);
    add(p, 'leftFoot', -0.5 * k * s, 0, 0);
    add(p, 'rightFoot', -0.5 * k * s, 0, 0);
    p.hips[1] -= 0.11 * k * s;
    add(p, 'spine', 0.3 * k * s, 0, 0);
    add(p, 'leftUpperArm', -0.3 * k * s, 0, 0.35 * k * s);
    add(p, 'rightUpperArm', -0.3 * k * s, 0, -0.35 * k * s);
    add(p, 'head', -0.15 * k * s, 0, 0);
  } },
  poke: { dur: 0.6, attack: 0.06, fn(p, k, s) {
    add(p, 'spine', -0.18 * k * s, 0, 0.05 * k * s);
    add(p, 'chest', -0.1 * k * s, 0, 0);
    add(p, 'head', -0.18 * k * s, 0, 0.12 * k * s);
    add(p, 'leftUpperArm', -0.4 * k * s, 0, 0.5 * k * s);
    add(p, 'rightUpperArm', -0.4 * k * s, 0, -0.5 * k * s);
    add(p, 'leftLowerArm', 0, -0.6 * k * s, 0);
    add(p, 'rightLowerArm', 0, 0.6 * k * s, 0);
  } },
};

export class Animator {
  constructor(vrm) {
    this.vrm = vrm;
    this.nodes = {};
    for (const b of BONES) this.nodes[b] = vrm.humanoid.getNormalizedBoneNode(b);
    this.hipsRest = this.nodes.hips.position.clone();         // pose hips as rest + offset, never absolute
    this.layers = [{ name: 'idle', w: 1 }];
    this.current = 'idle';
    this.fade = 0.25;
    this.shots = [];
    this.out = newPose(); this.tmp = newPose();
    this.expr = { happy: [0, 0], surprised: [0, 0], blink: [0, 0] };   // [current, target]
    this.blinkAt = 2; this.blinkT = -1;
    this.yaw = 0; this.yawTarget = 0;
  }

  play(name, fade = 0.25) {
    if (name === this.current) return;
    this.current = name; this.fade = fade;
    if (!this.layers.find((l) => l.name === name)) this.layers.push({ name, w: 0 });
  }

  trigger(name, strength = 1) { this.shots.push({ name, t: 0, s: Math.min(1, strength) }); }

  setExpression(name, v) { if (this.expr[name]) this.expr[name][1] = v; }

  // true while something is changing that needs smooth frames (fades, reactions, expressions)
  get busy() {
    return this.layers.length > 1 || this.shots.length > 0 || this.yaw !== this.yawTarget ||
      Object.entries(this.expr).some(([n, [c, t]]) => n !== 'blink' && Math.abs(c - t) > 0.01);
  }

  get blinking() { return this.blinkT >= 0; }

  // seconds until the next blink starts (the scheduler wakes for it when resting)
  get nextBlinkIn() { return this.blinkT >= 0 ? 0 : this.blinkAt; }

  update(dt, ctx) {
    // fades
    const rate = dt / Math.max(0.01, this.fade);
    for (const l of this.layers) l.w = l.name === this.current ? Math.min(1, l.w + rate) : Math.max(0, l.w - rate);
    this.layers = this.layers.filter((l) => l.w > 0 || l.name === this.current);

    // blend clips
    const out = this.out; clear(out);
    let total = 0;
    for (const l of this.layers) {
      const w = smooth(l.w);
      if (w <= 0) continue;
      clear(this.tmp); clips[l.name](this.tmp, ctx);
      for (const k in out) { const o = out[k], v = this.tmp[k]; o[0] += v[0] * w; o[1] += v[1] * w; o[2] += v[2] * w; }
      total += w;
    }
    if (total > 0 && total !== 1) for (const k in out) { const o = out[k]; o[0] /= total; o[1] /= total; o[2] /= total; }

    // one-shots
    for (const s of this.shots) {
      const def = oneshots[s.name]; s.t += dt;
      const k = s.t < def.attack ? s.t / def.attack : Math.max(0, 1 - (s.t - def.attack) / (def.dur - def.attack));
      def.fn(out, smooth(k), s.s);
    }
    this.shots = this.shots.filter((s) => s.t < oneshots[s.name].dur);

    // apply
    for (const b of BONES) {
      const n = this.nodes[b]; if (!n) continue;
      const v = out[b]; n.rotation.set(v[0], v[1], v[2]);
    }
    this.nodes.hips.position.set(this.hipsRest.x + out.hips[0], this.hipsRest.y + out.hips[1], this.hipsRest.z + out.hips[2]);

    // body yaw: side-on while walking, a little turned in the air (so bent knees read), else facing the user
    const yawFor = { fall: 0.35, held: 0.25 };
    const targetYaw = this.yawTarget = (ctx.walking ? 1.05 : yawFor[this.current] || 0) * ctx.facing;
    this.yaw += (targetYaw - this.yaw) * Math.min(1, dt * 7);
    if (Math.abs(targetYaw - this.yaw) < 0.002) this.yaw = targetYaw;
    this.vrm.scene.rotation.y = this.yaw;

    // blink
    if (this.blinkT < 0) {
      this.blinkAt -= dt;
      if (this.blinkAt <= 0) this.blinkT = 0;
    }
    if (this.blinkT >= 0) {
      this.blinkT += dt;
      const b = Math.max(0, 1 - Math.abs(this.blinkT - 0.055) / 0.055);   // 0.11 s: ~4 frames at 30 fps
      this.expr.blink[0] = this.expr.blink[1] = b;
      if (this.blinkT > 0.115) {
        this.blinkT = -1; this.expr.blink[0] = this.expr.blink[1] = 0;
        this.blinkAt = 2.5 + Math.random() * 4 - (Math.random() < 0.15 ? 2.3 : 0);   // sometimes a double blink
      }
    }
    // expressions ease toward their targets
    const em = this.vrm.expressionManager;
    for (const [name, v] of Object.entries(this.expr)) {
      if (name !== 'blink') { v[0] += (v[1] - v[0]) * Math.min(1, dt * 8); if (Math.abs(v[1] - v[0]) < 0.01) v[0] = v[1]; }
      em?.setValue(name, v[0]);
    }
  }
}
