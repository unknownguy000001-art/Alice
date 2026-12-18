# Progress

## Status

**Phase 0 (feasibility spike): done and accepted.** Merged into `main`. Stack (b): GTK4 + gtk4-layer-shell
host (Python/PyGObject) running a three.js + @pixiv/three-vrm page in WebKitGTK 6. Evidence: `docs/phase0-report.md`.

**Phase 1 (Body): done, tested by the user (2026-12-18) and merged into `main`.**
User test: tray PASS (icon, left-click hide/show, menu), click-through PASS (typed next to her), live settings PASS
(height). Window tops work (lands, rides, falls when closed). **Not good enough yet: how she moves.** Standing pose
looks weird; floating/falling/walking and the throw look stiff (head, arms, legs). Seen in the user's recording:
rigid arms-down stance, legs locked together, arms-out held/fall poses, and she stays rigid while the window she
rides wobbles (the user's Hyprland wobble effect). → real animation clips are the Phase 2 top priority.

Done in Phase 1:
- The real app in `app/` (the spike stays in `spike/` as reference/regression code).
- **Idle cost:** standing still costs **4.4–4.9% CPU** (Phase 0: 35%), Hyprland +1%, iGPU +3% over the bare
  desktop; the RTX stays suspended. Frame policy in `app/web/js/scheduler.js`. Details: `docs/phase1-perf.md`.
- **41–46 fps cause:** screen recording (`wf-recorder`) makes Hyprland's frame callbacks late. Reproduced
  exactly (45 fps, ~30 late/s). She now detects recording (`screencast>>` events) and caps herself at 36 fps:
  steady, 0 late frames.
- Idle, walk, fall, held (dragged), land and poke animations (procedural, cross-faded, readable from the
  front camera), blink, happy/surprised expressions.
- Platforms: screen bottom + visible top edges of windows on the active workspace (occluded parts cut out),
  only where she fits under the bar; from Hyprland IPC events + adaptive polling. She rides a window that
  moves and falls when it closes or the workspace changes.
- Drag, throw (lower restitution, one small hop at most, she stops at the bar), poke (click without drag).
- Tray icon (StatusNotifierItem + dbusmenu): Hide/Show, Pause/Resume, Reset position, Open settings file,
  Reload settings, Quit.
- Settings file `~/.config/alice/settings.toml` (copied from `app/defaults/settings.toml` on first start),
  applied live on save; bad values are logged and ignored.
- `./alice` launcher (systemd user unit), `setup.sh`/`DEPENDENCIES.md` updated.
- Tests: `python3 spike/clicktest.py alice` (4/4 PASS) and `python3 tools/worldtest.py` (all PASS).

---

## Start here (new session)

1. Read `CLAUDE.md`, then this file, then `docs/phase1-perf.md` (and `docs/phase0-report.md` if needed).
2. `./setup.sh` (npm deps for `app/web`, sample VRM; prints any missing pacman packages).
3. Check the machine still works before changing anything (both move the real cursor; warn the user):
   ```
   python3 spike/clicktest.py alice     # 4x PASS
   python3 tools/worldtest.py           # platforms, riding, falling, throws
   ```
4. Run her: `./alice` (`./alice stop`, `./alice restart`, `./alice log`).

## How the app is put together

| Path | What |
|---|---|
| `alice` | launcher: `systemd-run --user --unit=alice … app/run.py` (env passed through); never run her as a terminal child |
| `app/run.py` | re-execs with `LD_PRELOAD=libgtk4-layer-shell.so` and (if `render.gpu = "igpu"`) NVIDIA hidden from EGL/GLX/Vulkan |
| `app/alice/host.py` | layer surface (OVERLAY, all edges, exclusive -1, no keyboard, namespace `alice`), WebView, page bridge, input region, world refresh + poll policy, screencast detection, settings watcher, tray actions, JSON log |
| `app/alice/hypr.py` | Hyprland sockets: `request('j/clients')`, event stream on the GLib loop (reconnects) |
| `app/alice/world.py` | platforms from clients + monitor (stacking order: tiled < floating < fullscreen, then focus history) |
| `app/alice/settings.py` | defaults + user TOML merge with type checks; paths (`~/.config/alice`, `~/.local/state/alice`) |
| `app/alice/tray.py` | SNI + dbusmenu on Gio D-Bus; icon drawn with cairo |
| `app/web/js/main.js` | renderer, sizing, input (drag/throw/poke/hover), host messages, frame loop + frame policy, input box, stats |
| `app/web/js/scheduler.js` | rAF (capped to a divisor of the rAF rate) / timer / none |
| `app/web/js/physics.js` | `Body`: ground/air/held, platforms, riding (with eased visual lag), landing, bounces, walls, bar ceiling |
| `app/web/js/motion.js` | `Animator`: procedural clips (idle, walk, fall, held), cross-fades, one-shots (land, poke), blink, expressions, body yaw |
| `app/web/js/behavior.js` | `Wander`: stand, sometimes walk along the current platform (placeholder for the Phase 2 brain) |
| `app/web/js/avatar.js` | VRM load (0.x and 1.0), height, dispose (model hot-swap on settings change) |
| `app/web/build-html.mjs` | writes `index.html` (import map + CSP hash; no inline CSS/JS) |
| `tools/worldtest.py` | automated world test (see above) |

Messages: page → host `ready`, `rect` (input box, logical px), `evt` {webgl, model, mousedown, dragstart, dragend,
release, land {platform}, fall, bounce, poke, command, mousemove if `debug.log_mouse`}, `stats` (once a second while
frames are drawn: fps, modes, rafHz, p50/p99, late, timerLate, jsMsP50), `error`. Host → page (`aliceReceive`):
`world` {w, h, top, platforms[{id, x1, x2, y, floating, cls}], fullscreen}, `settings`, `command`
{pause|resume|hidden|shown|reset}, `screencast` {active}.
Log: `~/.local/state/alice/alice.jsonl` (previous run kept as `.1`), or `$ALICE_LOG`. Test overrides:
`ALICE_SETTINGS`, `ALICE_SECONDS`, `ALICE_UNIT` (launcher).

## Known issues / notes

1. Animations are procedural and look stiff (user test). Real clips are the Phase 2 top priority (below).
2. Riding an *animated* window move: `j/clients` reports the target position immediately, so she arrives a bit
   before the window. Mouse-dragged windows are fine (polled at 10 Hz while she stands on a floating window,
   eased over ~80 ms; latency ~0.35 s in the test).
3. Platforms are approximate where Hyprland's stacking is unknown (floating windows ordered by focus history).
4. Her input box is a rectangle around her posed bones (+ padding), not her exact silhouette.
5. Only one monitor (the focused one at start) is handled.
6. Fullscreen detection is in the world data (`fullscreen`) but she doesn't hide yet (Phase 2).
7. WebKit frame pacing p99 at 72 fps is ~25 ms (Phase 0 issue 5, unchanged).
8. Timers in WebKit fire ~10–20 ms late; compensated, so idle runs at ~10 fps, rest at ~2.
9. No autostart yet. A systemd user service in `~/.config/systemd/user/` would need the user's OK.

## Next: Phase 2 (Movement): TOP PRIORITY = real animation clips

**1. Replace the code-generated poses with real clips** for idle, walk, fall, held, land, sit and float
(then the rest of Phase 2 uses clips too). The user downloads the clips (Mixamo FBX, list given in the session
on 2026-12-18) into `assets/animations/mixamo/` (`*.fbx` is git-ignored; record each clip in
`assets/animations/CREDITS.md`). Plan:
- Loader: port pixiv's three-vrm example `examples/humanoidAnimation/loadMixamoAnimation.js` + `mixamoVRMRigMap.js`
  (MIT): `FBXLoader` (already in `three/examples/jsm`, no new deps), clip named `mixamo.com`, `mixamorig*` bones →
  VRM humanoid bones, hips translation scaled by hip height, x/z negated for VRM 0.x. Optionally `.vrma` via
  `@pixiv/three-vrm-animation` later.
- Play with `THREE.AnimationMixer` on the normalized bones; cross-fade (`crossFadeTo`) between states; keep
  one-shots (land, poke) as additive or short clips; mapping state → clip file(s) in a JSON file
  (later per character: `characters/<id>/animations.json`). Several idle clips → random variants.
- Root motion: use "In Place" clips; physics owns her position. Walk speed must match the clip's stride.
- Keep the procedural code only as a fallback when a clip file is missing.
- **Mind the idle cost:** a real idle clip moves continuously. Keep the frame policy: play idle at `fps_idle`,
  and for `rest` either play a very subtle breathing idle at 2–4 fps or hold a frame and play short clip bursts
  (look-around, stretch) at full rate. Re-measure rest cost after (target stays < 10% CPU).
- Test with VRM 0.x models too (the user is adding some to `models/`).
- Check with screenshots/recordings (`ffmpeg -i rec.mp4 -vf fps=2,tile=…`) that poses read from the front camera.

**2. Then the rest of Phase 2:** jump between windows, climb window sides, hang from ledges, fly/float, sit on
edges with legs over the front, sleep, the body-brain behaviour system (replaces `behavior.js`), hide on fullscreen
apps (`world.fullscreen`, plus `fullscreen>>` events). Possibly follow the riding window's wobble. Keep each new
movement inside the frame policy (`fps_active` only while moving).

## Switching her model

Set `model` in `[avatar]` of `~/.config/alice/settings.toml` (path relative to the repo root, absolute, or `~/…`)
and save: she reloads live. A missing file is logged (`./alice log`) and she keeps the current model.

## Hyprland 0.57.2 facts (verified on this machine; don't re-derive)

- **Click-through:** `src/desktop/state/ViewHitTester.cpp` hit-tests **normal windows (xdg or XWayland,
  floating or pinned) by bounding box only**, so their input regions are ignored. **Layer-shell surfaces are
  hit-tested against `effectiveInputRegion()`.** So: she must be a **layer surface** and set her input
  region to her body (`Gdk.Surface.set_input_region(cairo.Region(...))`, updated whenever she moves).
- Windows with the `no_focus` prop are skipped by the hit test. Toggling it from a cursor poll is the
  fallback for normal windows (`hl.dsp.window.set_prop({ prop = "no_focus", value = "1", window = "class:^(alice-spike)$" })`).
- `liblayer-shell-preload.so` doesn't work for Electron (bundled libwayland) or Godot (crashes).
- Layer surface in use: layer OVERLAY, anchored to all four edges, exclusive zone -1, keyboard mode NONE,
  namespace `alice` (spike: `alice-spike`). It never takes keyboard focus. Exclusive zone -1 covers the bar
  area; her physics treats y < 26 as the bar (ceiling, and no platforms she can't fit under).
- Config is **Lua** (`hl.window_rule`, `hl.layer_rule`; no `windowrulev2`). Runtime-only changes:
  `hyprctl eval '<lua on one line>'` (strip `--` comments first; hyprctl reads them as flags). A same-`name`
  rule replaces the old one. `hyprctl reload` drops runtime rules. Dispatchers are Lua too, e.g.
  `hyprctl dispatch 'hl.dsp.cursor.move({ x = 1, y = 2 })'` (a warp, which is **not** real input; don't use it for tests).
- Globals offered: `zwlr_layer_shell_v1` v5, `zwlr_virtual_pointer_manager_v1` v2, `wp_pointer_warp_v1`.
- **Swallowing:** `misc.enable_swallow` is on for kitty and other terminals. Anything launched from the
  terminal hides it. Always launch her with `systemd-run --user` (Phase 1: a systemd user service).
- The user's config has blur, 0.85 inactive opacity, wobble and shadows; they affect normal windows only.
  A layer surface needs no rules. If a layer rule is ever needed, use `hl.layer_rule({ match = { namespace = "^alice" }, … })`.
- Coordinates: logical 1280x720 at scale 1.5. `hyprctl` and layer surfaces use logical px. `j/monitors`
  `reserved` = [0, 26, 0, 0] (the Noctalia bar).
- **No socket2 event for window move/resize** (and no Lua event). `screencast>>STATE,OWNER` + `screencastv2>>STATE,OWNER,NAME`
  exist; wlr-screencopy clients (wf-recorder, grim) toggle them around every captured frame.
- `j/clients` `at` is the **target** position (no animation in-between).
- Window move dispatcher: `hl.dsp.window.move({ x = 120, y = -50, relative = true, window = "address:0x…" })`.
- Hyprland spends ~3–4 ms CPU per committed frame of any layer surface, however small the damage.

## Stack (b) implementation notes (in use in app/alice/host.py)

- gtk4-layer-shell must load **before** libwayland-client: the Python host re-execs itself with
  `LD_PRELOAD=/usr/lib/libgtk4-layer-shell.so` (`app/run.py`).
- WebView: transparent background (`set_background_color(RGBA 0,0,0,0)`), WebGL on, hardware acceleration
  ALWAYS, file access from file URLs on. Page ↔ host messages via
  `UserContentManager.register_script_message_handler('alice')` (page: `window.webkit.messageHandlers.alice.postMessage(json)`);
  host → page with `evaluate_javascript('aliceReceive({...})')`.
- **WebKit frame pacing:** WebKit targets the rate "nearest 60" (144 Hz → 72) and **halves it in the
  power-saver profile** (→ 36). The user is usually in power-saver. Fix in use: disable the WebKit feature
  `PreferPageRenderingUpdatesNear60FPS` (`Settings.get_all_features()` → `set_feature_enabled(f, False)`),
  which gives 144 (72 in power-saver), and cap in the page. Env vars and hiding the system bus did not help
  (the web process is sandboxed).
- WebKit reports `devicePixelRatio` 2 at the 1.5 output scale (renders 2x: sharp but more pixels). Lowering the
  three.js pixel ratio barely changes cost: the cost is per frame (WebKit + GTK + Hyprland), see `docs/phase1-perf.md`.
- Body-sized surface moved with layer-shell margins (`SPIKE_SURFACE=body`) works but saved little and costs
  Hyprland more. Full-screen surface + input region is the default.
- **GPU:** run on the Intel iGPU with NVIDIA hidden so the RTX 3050 stays suspended for AI:
  `__EGL_VENDOR_LIBRARY_FILENAMES=/usr/share/glvnd/egl_vendor.d/50_mesa.json`, `__GLX_VENDOR_LIBRARY_NAME=mesa`,
  `VK_DRIVER_FILES=/usr/share/vulkan/icd.d/intel_icd.json`.
- **Frame-rate target 72, not 60:** 60 on the 144 Hz panel alternates 14/21 ms frames (judder); 72 = 144/2
  paces evenly. 144 is an option only; the iGPU can't hold it.
- Pose the hips as **rest + offset**, never absolute (`motion.js`). Spring bones react because the model's world
  position follows her screen position.
- The camera looks at her from the front: forward/back bends (knees, leg swings) are invisible unless she is
  turned. Poses that must read (held, falling) use frontal-plane rotations and a small body yaw.
- `app/web/index.html` (like `spike/web/index.html`) is generated by `build-html.mjs` (import map + CSP hash). Inline `<style>` and
  inline scripts are blocked by the CSP: put CSS in files. That inline-style block once caused a blank page.


## Git / environment notes

- Repo-local git identity is `unknownguy000001-art` with the GitHub noreply email (global identity is the
  other account; never use it here). Branch per phase; merge to `main` after the user tests.
- `.gitignore`: `/memory/`, `/models/`, `/voices/` are anchored to the repo root; the example pack never
  commits model/voice files; `spike/results/` (also used by the Phase 1 tests), `spike/godot/{_vendor,addons,.godot}/` are ignored.
- Runtime Hyprland rules from tests (`alice-spike-*`, `alice-test-probe`) live in memory until `hyprctl reload`.
- `models/samples/` (git-ignored): `VRM1_Constraint_Twist_Sample.vrm` by pixiv Inc., VRM Public License 1.0.
  A VRM 0.x test model is still needed.
