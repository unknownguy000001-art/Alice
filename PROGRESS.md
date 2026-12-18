# Progress

## Current phase: 0, feasibility spike (branch `phase-0-spike`)

### Done
- Repo connected to GitHub; CLAUDE.md + .gitignore on `main`.
- Spike harness: `spike/bench.py` (CPU/iGPU/dGPU/frame pacing), `spike/run-matrix.sh`,
  `spike/manual-test.sh` (click-through needs real mouse input).
- Stack (a) Electron measured with a stand-in torus and with a real VRM (three-vrm, MToon,
  spring bones). Results and findings: `docs/phase0-report.md`.
- `setup.sh` + `DEPENDENCIES.md` (fresh checkout: npm deps, godot-vrm addon, sample VRM).

### Next
1. User: `sudo pacman -S --needed gtk4-layer-shell webkitgtk-6.0 godot`
2. User: run `spike/manual-test.sh electron-wayland`, `electron-x11`, `gtk-control` and report
   whether clicks pass through away from her body.
3. Build stack (b): Python GTK4 host + gtk4-layer-shell (overlay layer) + WebKitGTK running the shared
   `spike/web` scene; input region follows `bodyRect`. Measure with bench.py.
4. Build stack (c): Godot 4.8 project with godot-vrm, transparent window, mouse passthrough; measure.
5. Write the recommendation in `docs/phase0-report.md`; user tests; merge to `main`.

### Known bugs / caveats
- Electron on native Wayland: click-through appears not to work (events reach the overlay everywhere).
- Electron on native Wayland renders at 1× and is upscaled (soft edges at scale 1.5).
- Electron + PRIME dGPU crashes under Wayland.
- Launching the overlay from a terminal triggers Hyprland window swallowing; use `systemd-run --user`.
- Procedural pose: arms are only roughly lowered from T-pose (real clips come in Phase 1).
