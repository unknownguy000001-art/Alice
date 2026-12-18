#!/usr/bin/env python3
"""One-line summary of a bench.py JSON result read from stdin."""
import json, sys
d = json.load(sys.stdin)
g = d.get
print(f"{d['name']:<22} fps {g('fps_avg')!s:>5}  p99 {g('frame_p99_worst_ms')!s:>5}  late {g('late_frames_total')!s:>4}  "
      f"app {d['app_cpu_pct']:>5}%  hypr {d['hyprland_cpu_pct']:>5}%  igpu {d['igpu_busy_pct']:>5}%  dgpu {d['dgpu_pm_during']}", flush=True)
