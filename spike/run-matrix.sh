#!/usr/bin/env bash
# Phase 0 measurement matrix for the Electron candidate. Each run: 6 s warm-up, 12 s measured.
set -u
cd "$(dirname "$0")"
wait_dgpu() { for _ in $(seq 30); do [[ $(cat /sys/bus/pci/devices/0000:01:00.0/power/runtime_status) == suspended ]] && return; sleep 1; done; }
run() { local name=$1 gpu=$2; shift 2; wait_dgpu; env "$@" python3 bench.py "$name" --gpu "$gpu" --warmup 6 --seconds 12 -- electron electron/ | python3 -c "import json,sys;d=json.load(sys.stdin);print(' '.join(f'{k}={d[k]}' for k in ('name','fps_avg','frame_p99_worst_ms','late_frames_total','app_cpu_pct','hyprland_cpu_pct','igpu_busy_pct','dgpu_pm_during','renderer') if k in d), d.get('nvidia_smi_util_power_mem',''))"; }
wait_dgpu; python3 bench.py baseline --baseline --warmup 0 --seconds 10 | python3 -c "import json,sys;d=json.load(sys.stdin);print('baseline', d)"
run e-full-igpu-60        igpu      SPIKE_CLICK=none SPIKE_FPS=60
run e-small-igpu-60       igpu      SPIKE_CLICK=none SPIKE_FPS=60  SPIKE_SMALL=1
run e-small-igpuonly-60   igpu-only SPIKE_CLICK=none SPIKE_FPS=60  SPIKE_SMALL=1
run e-small-igpuonly-72   igpu-only SPIKE_CLICK=none SPIKE_FPS=72  SPIKE_SMALL=1
run e-small-igpuonly-144  igpu-only SPIKE_CLICK=none SPIKE_FPS=0   SPIKE_SMALL=1
run e-small-dgpu-60       dgpu      SPIKE_CLICK=none SPIKE_FPS=60  SPIKE_SMALL=1
run e-full-dgpu-60        dgpu      SPIKE_CLICK=none SPIKE_FPS=60
