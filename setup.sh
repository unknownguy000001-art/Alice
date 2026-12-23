#!/usr/bin/env bash
# Set up the project on a fresh checkout. Safe to re-run.
# Never installs system packages: it prints the pacman command for you to run.
set -euo pipefail
root="$(cd "$(dirname "$0")" && pwd)"
cd "$root"

# Needed to run Alice (stack b)
need_pkgs=(hyprland nodejs npm python python-gobject python-cairo python-numpy gtk4 gtk4-layer-shell webkitgtk-6.0 mesa vulkan-intel libpulse ffmpeg)
# Only for the Phase 0 comparison spikes and test tools
spike_pkgs=(electron godot grim)
# Only for importing and editing animation clips (tools/blender, tools/import_clips.py)
clip_pkgs=(blender)
missing=(); missing_spike=(); missing_clip=()
for p in "${need_pkgs[@]}"; do pacman -Q "$p" &>/dev/null || missing+=("$p"); done
for p in "${spike_pkgs[@]}"; do pacman -Q "$p" &>/dev/null || missing_spike+=("$p"); done
for p in "${clip_pkgs[@]}"; do pacman -Q "$p" &>/dev/null || missing_clip+=("$p"); done
if ((${#missing[@]})); then
  echo "Missing system packages: ${missing[*]}"
  echo "Install them with:  sudo pacman -S --needed ${missing[*]}"
  echo
fi
if [[ ${1:-} == --spikes ]] && ((${#missing_spike[@]})); then
  echo "Optional (Phase 0 spikes / tests only): sudo pacman -S --needed ${missing_spike[*]}"
  echo
fi
if ((${#missing_clip[@]})); then
  echo "Optional (importing and editing animation clips): sudo pacman -S --needed ${missing_clip[*]}"
  echo
fi

echo "== npm packages (app/web)"
(cd app/web && npm ci --no-audit --no-fund 2>/dev/null || npm install --no-audit --no-fund)
(cd app/web && node build-html.mjs)

if [[ ${1:-} == --spikes ]]; then      # the old comparison of Phase 0: nothing she needs
echo "== npm packages (spike/web, Phase 0 reference)"
(cd spike/web && npm ci --no-audit --no-fund 2>/dev/null || npm install --no-audit --no-fund)
(cd spike/web && node build-html.mjs)

echo "== godot-vrm addon"
if [[ ! -d spike/godot/_vendor/godot-vrm ]]; then
  mkdir -p spike/godot/_vendor
  git clone -q --depth 1 https://github.com/V-Sekai/godot-vrm.git spike/godot/_vendor/godot-vrm
fi

echo "== Godot project links (stack c)"
mkdir -p spike/godot/addons spike/godot/models
ln -sfn ../_vendor/godot-vrm/addons/vrm spike/godot/addons/vrm
ln -sfn ../_vendor/godot-vrm/addons/Godot-MToon-Shader spike/godot/addons/Godot-MToon-Shader
ln -sfn ../../../models/samples/VRM1_Constraint_Twist_Sample.vrm spike/godot/models/sample.vrm
fi

echo "== sample VRM (pixiv Inc., VRM Public License 1.0, redistribution allowed)"
mkdir -p models/samples
if [[ ! -s models/samples/VRM1_Constraint_Twist_Sample.vrm ]]; then
  curl -fsSL -o models/samples/VRM1_Constraint_Twist_Sample.vrm \
    https://raw.githubusercontent.com/pixiv/three-vrm/dev/packages/three-vrm/examples/models/VRM1_Constraint_Twist_Sample.vrm
fi

if [[ ${1:-} == --spikes ]] && command -v godot >/dev/null && [[ ! -d spike/godot/.godot ]]; then
  echo "== importing Godot project (first run only)"
  godot --headless --path spike/godot --import >/dev/null 2>&1 || echo "godot import failed (only needed for stack c)"
fi

if command -v blender >/dev/null; then
  echo "== Blender: VRM format add-on (saturday06/VRM-Addon-for-Blender, MIT; into your Blender user folder)"
  if compgen -G "$HOME/.config/blender/*/extensions/blender_org/vrm/blender_manifest.toml" >/dev/null; then
    echo "  installed"
  else
    blender --online-mode --command extension install --sync --enable vrm >/dev/null 2>&1 && echo "  installed now" \
      || echo "  could not install it; by hand: blender --online-mode --command extension install --sync --enable vrm"
  fi
fi

echo "== her sounds (Kenney Interface Sounds, CC0, downloaded by you: see app/defaults/sounds.json)"
# kenney_interface-sounds.zip in your Downloads folder: the files sounds.json names, converted once into assets/sounds/
if [ ! -d assets/sounds/kenney-interface ]; then
  python3 tools/import_sounds.py || echo "  not there yet: she works without sounds (download it, then python3 tools/import_sounds.py)"
fi

echo "== her voice (Irodori-TTS, MIT; needs uv, an NVIDIA card and about 2 GB of downloads: docs/voice.md)"
if [[ -x tools/voice/.venv/bin/python && -e tools/voice/weights/.complete ]]; then echo "  installed"
else echo "  not installed: she has subtitles only. To give her a voice: tools/voice/setup.sh"; fi

echo "== animation clips (Mixamo + Booth, downloaded by you: see assets/animations/CREDITS.md)"
# clips in your Downloads folder that belong here (Mixamo .fbx, Quaternius .zip): copied / converted once
python3 tools/import_clips.py || true
python3 - <<'PY'
import json, os
d = json.load(open('app/defaults/animations.json'))
missing = sorted({v['file'] for vs in d['states'].values() for v in vs if not v.get('optional') and not os.path.isfile(v['file'])})
if missing:
    print('  missing (she uses code-made poses for these until you add them):')
    for f in missing:
        print('   ', f)
else:
    print('  all present')
PY

echo "== Mate Engine animations and avatars (© Shiny / the model authors; personal, non-commercial use; local only, never committed)"
me="${MATE_ENGINE_DIR:-$HOME/Projects/mate-engine}"
if [[ -d "$me/Assets/MATE ENGINE - Animations" ]]; then
  node tools/mate_engine/convert.mjs --src "$me" | tail -n 1
  python3 tools/mate_engine/avatars.py --src "$me"
else
  echo "  no clone at $me: to use them, clone Mate Engine outside this repo (2.5 GB; or only the two folders):"
  echo "    git clone https://github.com/shinyflvre/Mate-Engine.git $me"
  echo "  or, smaller:"
  echo "    git clone --filter=blob:none --no-checkout --depth 1 https://github.com/shinyflvre/Mate-Engine.git $me"
  echo "    git -C $me sparse-checkout set --no-cone '/Assets/MATE ENGINE - Animations/' '/Assets/MATE ENGINE - Avatar/' /LICENSE.md && git -C $me checkout main"
  echo "  then re-run ./setup.sh. Without them she uses the other clips and your own models."
fi

echo "Done. Start her with ./alice (stop: ./alice stop). Settings: ~/.config/alice/settings.toml"
