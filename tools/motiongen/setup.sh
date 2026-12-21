#!/usr/bin/env bash
# Install the text-to-motion tool into this folder: .venv (Python 3.12, PyTorch), src (Kimodo and its Qwen adapter) and weights.
# About 6 GB of downloads, 10 GB on disk, nothing system-wide. Needs uv, git, g++ and an NVIDIA card. Safe to run again.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
KIMODO=e1c219c99b4b94ba48be1fb6a1cbc64ecee4c954 ADAPTER=9d78389a1478e1e622adf80adf9448e449cb5973
for t in uv git g++; do command -v "$t" >/dev/null || { echo "missing: $t" >&2; exit 1; }; done
mkdir -p src
fetch() { [[ -d "src/$2/.git" ]] || git clone -q "https://github.com/$1/$2.git" "src/$2"; [[ "$(git -C "src/$2" rev-parse HEAD)" == "$3" ]] || git -C "src/$2" checkout -q "$3"; }
fetch nv-tlabs kimodo $KIMODO; fetch ubaada kimodo-qwen-adapter $ADAPTER
[[ -x .venv/bin/python ]] || uv venv -q --python 3.12 .venv
uv pip install -q --python .venv/bin/python -r requirements.txt pybind11==2.13.6 wheel
# Kimodo itself, with its C++ foot-skate cleanup: cmake and pybind11 from the venv, Eigen (headers only) from its release archive,
# because the build would clone Eigen's whole history
if ! .venv/bin/python -c 'import compat, kimodo, motion_correction' 2>/dev/null; then
  export PATH="$PWD/.venv/bin:$PATH" CMAKE_POLICY_VERSION_MINIMUM=3.5
  if [[ ! -f src/eigen/share/eigen3/cmake/Eigen3Config.cmake ]]; then
    tmp="$(mktemp -d)"; trap 'rm -rf "$tmp"' EXIT
    curl -sfL --retry 3 https://gitlab.com/libeigen/eigen/-/archive/3.4.0/eigen-3.4.0.tar.gz | tar xz -C "$tmp"
    cmake -S "$tmp/eigen-3.4.0" -B "$tmp/build" -DCMAKE_INSTALL_PREFIX="$PWD/src/eigen" -DBUILD_TESTING=OFF -DEIGEN_BUILD_DOC=OFF >/dev/null 2>&1
    cmake --install "$tmp/build" >/dev/null
  fi
  CMAKE_PREFIX_PATH="$(python -c 'import pybind11; print(pybind11.get_cmake_dir())'):$PWD/src/eigen" \
    uv pip install -q --python .venv/bin/python --no-deps --no-build-isolation ./src/kimodo
fi
./fetch_weights.sh
.venv/bin/python -c 'import compat, torch, kimodo, motion_correction; print("ready:", torch.__version__, torch.cuda.get_device_name(0))'
