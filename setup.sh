#!/usr/bin/env bash
# Set up the project on a fresh checkout. Safe to re-run.
# Never installs system packages: it prints the pacman command for you to run.
set -euo pipefail
root="$(cd "$(dirname "$0")" && pwd)"
cd "$root"

need_pkgs=(hyprland electron nodejs npm python python-gobject gtk4 gtk4-layer-shell webkitgtk-6.0 godot grim mesa vulkan-intel)
missing=()
for p in "${need_pkgs[@]}"; do pacman -Q "$p" &>/dev/null || missing+=("$p"); done
if ((${#missing[@]})); then
  echo "Missing system packages: ${missing[*]}"
  echo "Install them with:  sudo pacman -S --needed ${missing[*]}"
  echo
fi

echo "== npm packages (spike/web)"
(cd spike/web && npm ci --no-audit --no-fund 2>/dev/null || npm install --no-audit --no-fund)
(cd spike/web && node build-html.mjs)

echo "== godot-vrm addon"
if [[ ! -d spike/godot/_vendor/godot-vrm ]]; then
  mkdir -p spike/godot/_vendor
  git clone -q --depth 1 https://github.com/V-Sekai/godot-vrm.git spike/godot/_vendor/godot-vrm
fi

echo "== sample VRM (pixiv Inc., VRM Public License 1.0, redistribution allowed)"
mkdir -p models/samples
if [[ ! -s models/samples/VRM1_Constraint_Twist_Sample.vrm ]]; then
  curl -fsSL -o models/samples/VRM1_Constraint_Twist_Sample.vrm \
    https://raw.githubusercontent.com/pixiv/three-vrm/dev/packages/three-vrm/examples/models/VRM1_Constraint_Twist_Sample.vrm
fi

echo "Done."
