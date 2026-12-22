#!/usr/bin/env bash
# Install her voice into this folder: .venv (Python 3.12, PyTorch), src (Irodori-TTS, MIT) and weights (MIT). About 9 GB of downloads,
# 17 GB on disk, nothing system-wide. Needs uv, git and an NVIDIA card with 6 GB. Safe to run again. docs/voice.md says how it works.
#   setup.sh          everything she needs, and her voices (designed here once, from the descriptions in voices.py)
#   setup.sh judge    also the speech-to-text that voices.py uses to compare voices (1 GB)
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
IRODORI=149d17f3a45d6c81c132c79c5f17d7bd4780af2b
for t in uv git; do command -v "$t" >/dev/null || { echo "missing: $t" >&2; exit 1; }; done
mkdir -p src weights
[[ -d src/Irodori-TTS/.git ]] || git clone -q https://github.com/Aratako/Irodori-TTS.git src/Irodori-TTS
[[ "$(git -C src/Irodori-TTS rev-parse HEAD)" == "$IRODORI" ]] || { git -C src/Irodori-TTS fetch -q; git -C src/Irodori-TTS checkout -q "$IRODORI"; }
[[ -x .venv/bin/python ]] || uv venv -q --python 3.12 .venv
# the packages and the weights at the same time (NVIDIA's server can be slow: long timeouts)
export UV_HTTP_TIMEOUT=600 UV_HTTP_RETRIES=8
uv pip install -q --python .venv/bin/python -r requirements.txt & packages=$!
export HF_HOME="$PWD/weights/hf" HF_HUB_DISABLE_TELEMETRY=1
get() { [[ -e "weights/$1/.done-$3" ]] || { uvx -q --from huggingface-hub==1.23.0 hf download "$2" --revision "$3" --local-dir "weights/$1" "${@:4}" >/dev/null && touch "weights/$1/.done-$3"; }; }
get int8 Aratako/Irodori-TTS-v5-Small-Quantized 2863dc44857293adfc90f3a54fb1480f38d6adea int8-weight-only/model.safetensors tokenizer/tokenizer.json tokenizer/tokenizer_config.json
get codec-fast Aratako/Semantic-DACVAE-Japanese-32dim-Fast-Decoder 07a777cadedefe89c69a542abf3299b9f90e98c0 weights.pth
get mf Aratako/Irodori-TTS-v5-Small-MF c11b228953b63bd2d6eaaa214045988ed954c42e model.safetensors tokenizer/tokenizer.json tokenizer/tokenizer_config.json
[[ ${1:-} != judge ]] || get whisper openai/whisper-small 973afd24965f72e36ca33b3055d56a652f456b4d model.safetensors config.json generation_config.json merges.txt normalizer.json preprocessor_config.json special_tokens_map.json added_tokens.json tokenizer.json tokenizer_config.json vocab.json
wait "$packages"
.venv/bin/python -c 'import torch, transformers, pyopenjtalk; print("ready:", torch.__version__, torch.cuda.get_device_name(0) if torch.cuda.is_available() else "no NVIDIA card: subtitles only")'
