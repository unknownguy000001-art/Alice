#!/usr/bin/env bash
# Phase 0 hands-on test. (spike/clicktest.py does the same checks automatically with a virtual pointer.)
#
#   spike/manual-test.sh webkit             stack (b): GTK4 layer-shell + WebKit, real input region  <- recommended
#   spike/manual-test.sh layershell-control GTK4 layer-shell control (red circle)
#   spike/manual-test.sh electron-nofocus   stack (a): Electron + Hyprland no_focus toggling
#   spike/manual-test.sh godot              stack (c): Godot 4.8 + godot-vrm + no_focus toggling
#
# Runs for 45 s (or pass a duration). Hyprland rules for the window-based stacks are applied at runtime
# with `hyprctl eval` (memory only; ~/.config/hypr is never touched; `hyprctl reload` removes them).
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
variant="${1:-}"
secs="${2:-45}"
log="$here/results/manual-$variant.jsonl"
mkdir -p "$here/results"
rm -f "$log"

rule='hl.window_rule({ name = "alice-spike-overlay", match = { class = "^(alice-spike)$" }, float = true, pin = true, no_initial_focus = true, move = { 0, 0 }, size = { "monitor_w", "monitor_h" }, border_size = 0, rounding = 0, no_shadow = true, no_blur = true, no_dim = true, no_anim = true, no_wobble = true, no_glow = true, decorate = false, opacity = "1.0 override 1.0 override" })'
hyprctl eval "$rule" >/dev/null

common=(--user --collect --quiet --unit="alice-manual-$$" "--working-directory=$here"
        --setenv=SPIKE_LOG="$log" --setenv=SPIKE_SECONDS="$secs" --setenv=SPIKE_FPS=72
        --setenv=__EGL_VENDOR_LIBRARY_FILENAMES=/usr/share/glvnd/egl_vendor.d/50_mesa.json
        --setenv=__GLX_VENDOR_LIBRARY_NAME=mesa --setenv=VK_DRIVER_FILES=/usr/share/vulkan/icd.d/intel_icd.json)

case "$variant" in
  webkit)
    systemd-run "${common[@]}" python3 "$here/webkit/host.py" ;;
  layershell-control)
    systemd-run "${common[@]}" -p StandardOutput=file:"$log" python3 "$here/gtk/layershell_control.py" "$secs" ;;
  electron-nofocus)
    systemd-run "${common[@]}" --setenv=SPIKE_PAGE=vrm --setenv=SPIKE_CLICK=nofocus electron "$here/electron" ;;
  godot)
    systemd-run "${common[@]}" --setenv=SPIKE_CLICK=nofocus godot --path "$here/godot" --display-driver wayland \
      --rendering-method mobile --rendering-driver vulkan ;;
  *) sed -n '2,10p' "$0"; exit 1 ;;
esac

cat <<EOF

Running '$variant' for ${secs}s. Please try:
  1. Select text and scroll in this terminal AWAY from her (or the red circle).  PASS = terminal responds.
  2. Click ON her and drag, then let go while moving.  PASS = she follows and flies off.
  3. Type in this terminal right after touching her.  PASS = your typing lands in the terminal.
  4. Look: is she sharp or soft-edged? any see-through patches, trails or flicker?
EOF
sleep "$secs"
python3 - "$log" <<'EOF'
import json, sys
ev = []
for line in open(sys.argv[1]):
    try: ev.append(json.loads(line))
    except ValueError: pass
mm = [e for e in ev if e.get('kind') in ('mousemove', 'mousedown')]
print(f"overlay received: {sum(1 for e in mm if e.get('inBody'))} events on her body, "
      f"{sum(1 for e in mm if not e.get('inBody'))} off it (should be ~0)")
print('drags:', sum(1 for e in ev if e.get('kind') == 'dragend'))
EOF
