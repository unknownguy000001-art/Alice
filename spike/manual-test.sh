#!/usr/bin/env bash
# Phase 0 manual click-through test. Needs your hands: real mouse input can't be faked without root.
#
#   spike/manual-test.sh electron-wayland   Electron, native Wayland, setShape input region
#   spike/manual-test.sh electron-x11       Electron under XWayland, X11 input shape
#   spike/manual-test.sh gtk-control        GTK4 window with a real Wayland input region (known-good API)
#
# Each runs for 45 s (or Ctrl+C). The Hyprland rule is applied at runtime with `hyprctl eval`
# (memory only; nothing in ~/.config/hypr is touched; a config reload removes it).
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
variant="${1:-}"
secs="${2:-45}"
log="$here/results/manual-$variant.jsonl"
mkdir -p "$here/results"

rule='hl.window_rule({ name = "alice-spike-overlay", match = { class = "^(alice-spike|alice\\.spike\\.gtk)$" }, float = true, pin = true, no_initial_focus = true, move = { 0, 0 }, size = { "monitor_w", "monitor_h" }, border_size = 0, rounding = 0, no_shadow = true, no_blur = true, no_dim = true, no_anim = true, no_wobble = true, no_glow = true, decorate = false, opacity = "1.0 override 1.0 override" })'
hyprctl eval "$rule" >/dev/null

igpu_only=(--setenv=__EGL_VENDOR_LIBRARY_FILENAMES=/usr/share/glvnd/egl_vendor.d/50_mesa.json
           --setenv=__GLX_VENDOR_LIBRARY_NAME=mesa --setenv=VK_DRIVER_FILES=/usr/share/vulkan/icd.d/intel_icd.json)
common=(--user --collect --quiet --unit="alice-manual-$$" "--working-directory=$here"
        --setenv=SPIKE_LOG="$log" --setenv=SPIKE_SECONDS="$secs" "${igpu_only[@]}")
rm -f "$log"

case "$variant" in
  electron-wayland)
    systemd-run "${common[@]}" --setenv=SPIKE_PAGE=vrm --setenv=SPIKE_CLICK=shape --setenv=SPIKE_FPS=72 \
      electron "$here/electron" ;;
  electron-x11)
    systemd-run "${common[@]}" --setenv=SPIKE_PAGE=vrm --setenv=SPIKE_CLICK=shape --setenv=SPIKE_FPS=72 \
      --setenv=SPIKE_HEIGHT=450 electron "$here/electron" --ozone-platform=x11 ;;
  gtk-control)
    systemd-run "${common[@]}" -p StandardOutput=file:"$log" \
      python3 "$here/gtk/input_region_test.py" alice.spike.gtk "$secs" ;;
  *) sed -n '2,8p' "$0"; exit 1 ;;
esac

cat <<EOF

Running '$variant' for ${secs}s. Please try:
  1. Click and drag to select text in this terminal AWAY from the character/red circle.
     -> PASS if the selection works (clicks go through the overlay).
  2. Scroll this terminal away from the character.  -> PASS if it scrolls.
  3. Click ON the character and drag, then release while moving (throw).
     -> PASS if she follows the cursor and flies off with momentum.   (gtk-control: just click the circle)
Events are logged to $log
EOF
sleep "$secs"
python3 - "$log" <<'EOF'
import json, sys
ev = []
for line in open(sys.argv[1]):
    try: ev.append(json.loads(line))
    except ValueError: pass
mm = [e for e in ev if e.get('kind') in ('mousemove', 'mousedown')]
print(f"overlay received: {sum(1 for e in mm if e.get('inBody'))} events on the body, "
      f"{sum(1 for e in mm if not e.get('inBody'))} off the body "
      f"(off-body should be ~0 if click-through works)")
print('drags:', sum(1 for e in ev if e.get('kind') == 'dragend'))
EOF
