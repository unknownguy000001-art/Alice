#!/usr/bin/env bash
# Phase 0 final comparison: the three stacks, each in its working click-through mode, iGPU only.
set -u
cd "$(dirname "$0")"
wait_dgpu() { for _ in $(seq 30); do [[ $(cat /sys/bus/pci/devices/0000:01:00.0/power/runtime_status) == suspended ]] && return; sleep 1; done; }
run() { local name=$1; shift; wait_dgpu; env "$@" python3 bench.py "$name" --gpu igpu-only --warmup 7 --seconds 12 -- "${CMD[@]}" | python3 tools/fmt_bench.py; }
wait_dgpu; python3 bench.py final-baseline --baseline --warmup 0 --seconds 10 | python3 tools/fmt_bench.py
CMD=(electron electron/)
run final-electron-72   SPIKE_PAGE=vrm SPIKE_CLICK=nofocus SPIKE_FPS=72
run final-electron-30i  SPIKE_PAGE=vrm SPIKE_CLICK=nofocus SPIKE_FPS=30 SPIKE_STILL=1
run final-electron-144  SPIKE_PAGE=vrm SPIKE_CLICK=nofocus SPIKE_FPS=0
CMD=(python3 webkit/host.py)
run final-webkit-72     SPIKE_FPS=72
run final-webkit-30i    SPIKE_FPS=30 SPIKE_STILL=1
run final-webkit-144    SPIKE_FPS=0
CMD=(godot --path godot --display-driver wayland --rendering-method mobile --rendering-driver vulkan)
run final-godot-72      SPIKE_CLICK=nofocus SPIKE_FPS=72
run final-godot-30i     SPIKE_CLICK=nofocus SPIKE_FPS=30 SPIKE_STILL=1
run final-godot-144     SPIKE_CLICK=nofocus SPIKE_FPS=0
