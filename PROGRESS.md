# Progress

## Current phase: 0, feasibility spike (branch `phase-0-spike`), waiting for your test

### Done
- Repo connected; CLAUDE.md + .gitignore on `main`. `.gitignore` fixed: data folders anchored to the
  repo root (`/memory/`, `/models/`, `/voices/`), and the example pack never commits model or voice files.
- Click-through root cause found in Hyprland 0.57.2 source: normal windows are hit-tested by bounding
  box (input regions ignored); layer-shell surfaces honour input regions; `no_focus` windows are skipped.
- Automated, real-input click test: `spike/clicktest.py` + `spike/tools/vpointer.py` (virtual pointer, no root).
- All three stacks built, click-tested and measured. **Recommendation: (b) GTK4 layer-shell + WebKitGTK +
  three-vrm.** Details: `docs/phase0-report.md`.

### Next
1. You: `spike/manual-test.sh webkit` (and optionally `electron-nofocus`, `godot`), then decide on the stack.
2. On approval: merge `phase-0-spike` into `main`, start Phase 1 on `phase-1-body` with the chosen stack.
3. Phase 1 must include: idle frame-rate policy (render on change / 15–30 fps idle), launch via a systemd
   user service with the iGPU-only env, window tops as platforms over Hyprland IPC.

### Known bugs / caveats
- WebKit: renders at 2× for scale 1.5; frame pacing p99 ~25 ms; in power-saver it needs the
  `PreferPageRenderingUpdatesNear60FPS` feature off to reach 72 fps (done in `spike/webkit/host.py`).
- Godot: see-through skin/hair with per-pixel transparency, wrong arm axes, crashes ~1 in 4 starts.
- Electron: no layer-shell possible; must hide NVIDIA or it wakes the dGPU; PRIME dGPU crashes.
- Throw physics bounces like a rubber ball and too much off the top edge (from your test; fix in Phase 1/2).
- Procedural poses only; real animation clips come in Phase 1.
- Runtime Hyprland rules from the tests (`alice-spike-*`) stay in memory until `hyprctl reload`.
