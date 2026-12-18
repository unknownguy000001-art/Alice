# Progress

## Status

**Phase 0 (feasibility spike): done and accepted.** Merged into `main`.
**Next: Phase 1 (Body)** on a new branch `phase-1-body`. Not started.

**Decided stack: (b), a GTK4 + gtk4-layer-shell host (Python/PyGObject) running a three.js +
@pixiv/three-vrm page inside WebKitGTK 6.** Evidence: `docs/phase0-report.md`.

The user's hands-on test of (b) (2026-12-18): click-through PASS (select, scroll and type in the terminal while
she's up; 669 events on her body, 2 off), drag + throw PASS, sharp, no see-through patches or trails.

---

## Start here (new session)

1. Read `CLAUDE.md` (project brief + rules), then this file, then `docs/phase0-report.md`.
2. `./setup.sh` installs project-local deps (npm, godot-vrm addon, sample VRM) and prints any missing pacman packages.
3. Prove the machine still works before changing anything:
   ```
   python3 spike/clicktest.py webkit      # expect 4x PASS; moves the real cursor for ~10 s
   spike/manual-test.sh webkit            # 45 s hands-on run
   ```
4. Create `phase-1-body` from `main`. Build the real app outside `spike/` (the spike is reference code;
   keep it working for regression checks).

## How to run the test tools

All of these launch the overlay via `systemd-run --user`, never as a terminal child (see "Swallowing" below).

| Command | What it does |
|---|---|
| `python3 spike/clicktest.py CANDIDATE [--keep]` | Automated click-through test with **real input**. Opens a probe window (`spike/tools/probe.py`), puts the candidate on top, then a virtual pointer: (1) clicks the probe through the overlay, (2) scrolls it, (3) clicks her body, (4) drags + throws her. Prints PASS/FAIL and appends to `spike/results/clicktest-summary.jsonl`. Candidates: `webkit`, `layershell-gtk`, `electron-nofocus`, `godot`, plus the known-failing `gtk-control`, `electron-wayland`, `electron-x11`, `electron-layer`, `godot-layer`. `--keep` leaves both windows running for inspection (stop them with `systemctl --user stop 'alice-probe-*' 'alice-cand-*'`). **The user's cursor moves during the test**, so warn them first. |
| `python3 spike/tools/vpointer.py move\|click\|drag\|scroll …` | Stdlib-only Wayland client for `zwlr_virtual_pointer_v1`. Coordinates are logical (what `hyprctl` reports). No root, no packages. Use it for any input automation in later phases. |
| `python3 spike/bench.py NAME --gpu igpu-only [--clicktest] -- CMD…` | Measures a candidate: app CPU (cgroup), Hyprland CPU, iGPU busy (RC6), dGPU runtime-PM state, frame pacing from the app's JSON log. Summary in `spike/results/summary.jsonl`. `--baseline` measures the idle desktop. |
| `spike/run-final.sh` | The same-conditions matrix for all three stacks (~5 min). |
| `spike/manual-test.sh webkit\|layershell-control\|electron-nofocus\|godot [secs]` | Hands-on test with a checklist. |

Apps log JSON lines (`start`, `evt` {webgl, model, mousemove, mousedown, dragstart, dragend}, `rect`,
`stats` once per second with fps/p50/p99/late). Keep this format in Phase 1 so the tools keep working.
`spike/results/` is git-ignored. Screenshots for checking go in the session scratchpad, never the repo.

## Hyprland 0.57.2 facts (verified on this machine; don't re-derive)

- **Click-through:** `src/desktop/state/ViewHitTester.cpp` hit-tests **normal windows (xdg or XWayland,
  floating or pinned) by bounding box only**, so their input regions are ignored. **Layer-shell surfaces are
  hit-tested against `effectiveInputRegion()`.** So: she must be a **layer surface** and set her input
  region to her body (`Gdk.Surface.set_input_region(cairo.Region(...))`, updated whenever she moves).
- Windows with the `no_focus` prop are skipped by the hit test. Toggling it from a cursor poll is the
  fallback for normal windows (`hl.dsp.window.set_prop({ prop = "no_focus", value = "1", window = "class:^(alice-spike)$" })`).
- `liblayer-shell-preload.so` doesn't work for Electron (bundled libwayland) or Godot (crashes).
- Layer surface in use: layer OVERLAY, anchored to all four edges, exclusive zone -1, keyboard mode NONE,
  namespace `alice-spike`. It never takes keyboard focus. For the 26 px Noctalia bar, either use exclusive
  zone 0 (sits below the bar) or keep -1 and treat y < 26 as the bar in her physics.
- Config is **Lua** (`hl.window_rule`, `hl.layer_rule`; no `windowrulev2`). Runtime-only changes:
  `hyprctl eval '<lua on one line>'` (strip `--` comments first; hyprctl reads them as flags). A same-`name`
  rule replaces the old one. `hyprctl reload` drops runtime rules. Dispatchers are Lua too, e.g.
  `hyprctl dispatch 'hl.dsp.cursor.move({ x = 1, y = 2 })'` (a warp, which is **not** real input; don't use it for tests).
- Globals offered: `zwlr_layer_shell_v1` v5, `zwlr_virtual_pointer_manager_v1` v2, `wp_pointer_warp_v1`.
- **Swallowing:** `misc.enable_swallow` is on for kitty and other terminals. Anything launched from the
  terminal hides it. Always launch her with `systemd-run --user` (Phase 1: a systemd user service).
- The user's config has blur, 0.85 inactive opacity, wobble and shadows; they affect normal windows only.
  A layer surface needs no rules. If a layer rule is ever needed, use `hl.layer_rule({ match = { namespace = "^alice" }, … })`.
- Coordinates: logical 1280x720 at scale 1.5. `hyprctl` and layer surfaces use logical px.

## Stack (b) implementation notes (carry these into Phase 1)

- gtk4-layer-shell must load **before** libwayland-client: the Python host re-execs itself with
  `LD_PRELOAD=/usr/lib/libgtk4-layer-shell.so` (see `spike/webkit/host.py`).
- WebView: transparent background (`set_background_color(RGBA 0,0,0,0)`), WebGL on, hardware acceleration
  ALWAYS, file access from file URLs on. Page ↔ host messages via
  `UserContentManager.register_script_message_handler('spike')` (page: `window.webkit.messageHandlers.spike.postMessage(json)`).
- **WebKit frame pacing:** WebKit targets the rate "nearest 60" (144 Hz → 72) and **halves it in the
  power-saver profile** (→ 36). The user is usually in power-saver. Fix in use: disable the WebKit feature
  `PreferPageRenderingUpdatesNear60FPS` (`Settings.get_all_features()` → `set_feature_enabled(f, False)`),
  which gives 144 (72 in power-saver), and cap in the page. Env vars and hiding the system bus did not help
  (the web process is sandboxed).
- WebKit reports `devicePixelRatio` 2 at the 1.5 output scale (renders 2x: sharp but more pixels). Lowering the
  three.js pixel ratio barely changes cost; the cost is WebKit/GTK compositing the full surface.
- Body-sized surface moved with layer-shell margins (`SPIKE_SURFACE=body`) works but saved little and costs
  Hyprland more. Full-screen surface + input region is the default.
- **GPU:** run on the Intel iGPU with NVIDIA hidden so the RTX 3050 stays suspended for AI:
  `__EGL_VENDOR_LIBRARY_FILENAMES=/usr/share/glvnd/egl_vendor.d/50_mesa.json`, `__GLX_VENDOR_LIBRARY_NAME=mesa`,
  `VK_DRIVER_FILES=/usr/share/vulkan/icd.d/intel_icd.json`.
- **Frame-rate target 72, not 60:** 60 on the 144 Hz panel alternates 14/21 ms frames (judder); 72 = 144/2
  paces evenly. 144 is an option only; the iGPU can't hold it.
- The page (`spike/web/vrm-scene.js`) already has: runtime VRM load (VRM 1.0 + `rotateVRM0` for 0.x), MToon,
  spring bones (model world position follows screen position so hair reacts), blink, procedural idle/walk,
  drag/throw, body rect reporting. Note the hips bug fixed there: pose the hips as **rest + offset**, never absolute.
- `spike/web/index.html` is generated by `build-html.mjs` (import map + CSP hash). Inline `<style>` and
  inline scripts are blocked by the CSP: put CSS in files. That inline-style block once caused a blank page.

## Open issues for Phase 1

1. **FPS drop seen by the user:** during the hands-on WebKit test the HUD showed **fps 41–46, late 28–37**
   instead of 72. `wf-recorder` was recording the screen at the same time, which likely costs iGPU and
   compositor time (screencopy). To do: re-measure with and without `wf-recorder` (`spike/bench.py … -- python3 spike/webkit/host.py`)
   and check whether the power-saver halving came back. If it's recording load, decide whether she should
   drop to a lower rate when a screencast is active (Hyprland emits `screencast>>` events on socket2).
2. **Idle cost is too high:** at 30 fps standing still, stack (b) uses ~35% of a core and ~53% iGPU busy
   (desktop baseline: Hyprland 2.5% CPU, iGPU 15%). Walking at 72: ~73% CPU, ~74% iGPU. Most of it is
   compositing the fullscreen transparent surface, not the 3D work. Phase 1 needs a frame-rate policy:
   render only when something changes, 10–30 fps when idle, a near-0 sleeping mode, and full stop when
   a fullscreen app is up. Measure each with `bench.py`.
3. **Throw physics (user's notes):** throws bounce like a rubber ball and bounce too much off the top edge.
   Lower restitution (especially on the top and sides), add damping, and land her on her feet.
4. Real animation clips (idle/walk/fall/land) instead of the procedural pose; arms are only roughly lowered.
5. WebKit frame pacing: p99 ~25 ms with a few late frames per 12 s at 72 (Electron and Godot were ~15 ms).
6. Throttle the JSON `mousemove` logging in production (it logs every event).

## Phase 1 scope (from CLAUDE.md)

Load a VRM, idle + walk + fall, window tops as platforms via Hyprland IPC (socket2 events:
openwindow/closewindow/movewindowv2/changefloatingmode/workspacev2/fullscreen; no `resizewindow` event was
found, so re-query `j/clients` on events), drag and throw, tray icon, settings file. Respect the 26 px bar.

## Repo map

- `spike/webkit/host.py`: stack (b) host (the base for Phase 1)
- `spike/web/`: shared three.js/three-vrm scene (`vrm-scene.js`, `host.js`, `build-html.mjs`), `raf.html` rAF probe
- `spike/electron/`, `spike/godot/`: the other two stacks, kept for reference/regression
- `spike/gtk/`: GTK controls (`layershell_control.py` = minimal working click-through)
- `spike/tools/`: `vpointer.py`, `probe.py`, `fmt_bench.py`
- `spike/bench.py`, `spike/clicktest.py`, `spike/run-final.sh`, `spike/run-matrix.sh`, `spike/manual-test.sh`
- `docs/phase0-report.md`: full Phase 0 evidence and tables
- `models/samples/` (git-ignored): `VRM1_Constraint_Twist_Sample.vrm` by pixiv Inc., VRM Public License 1.0
  (redistribution allowed, no credit required). A VRM 0.x test model is still needed.

## Git / environment notes

- Repo-local git identity is `unknownguy000001-art` with the GitHub noreply email (global identity is the
  other account; never use it here). Branch per phase; merge to `main` after the user tests.
- `.gitignore`: `/memory/`, `/models/`, `/voices/` are anchored to the repo root; the example pack never
  commits model/voice files; `spike/results/`, `spike/godot/{_vendor,addons,.godot}/` are ignored.
- Runtime Hyprland rules from tests (`alice-spike-*`) live in memory until `hyprctl reload`.
