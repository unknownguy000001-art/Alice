#!/usr/bin/env bash
# Install her voice into this folder: .venv (Python 3.12, PyTorch), src (Irodori-TTS, MIT) and weights (MIT). Nothing system-wide. Needs uv,
# git and an NVIDIA card with 6 GB. Safe to run again. docs/voice.md says how it works. On a phone hotspot it stops before any download.
#   setup.sh          what she needs to speak: the INT8 model (1.4 GB), a fast decoder (0.15 GB) for what she says live and a clearer one (0.4 GB)
#                     for lines made ahead of time, the packages; then her voices, designed here once from the descriptions in voices.py
#   setup.sh judge    also what chooses the best of several takes: a speech-to-text (1 GB), a judge of naturalness and one of likeness (0.8 GB)
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
IRODORI=149d17f3a45d6c81c132c79c5f17d7bd4780af2b
for t in uv git; do command -v "$t" >/dev/null || { echo "missing: $t" >&2; exit 1; }; done
step=weights/.complete${1:+-$1}
if [[ ! -e $step && -z ${ANYWAY:-} ]] && nmcli -t -f GENERAL.METERED dev show 2>/dev/null | grep -q ':yes'; then
  echo "this is a phone hotspot or another metered connection, and there are gigabytes to download: run it again on Wi-Fi, or with ANYWAY=1" >&2; exit 4
fi
mkdir -p src weights
[[ -d src/Irodori-TTS/.git ]] || git clone -q https://github.com/Aratako/Irodori-TTS.git src/Irodori-TTS
[[ "$(git -C src/Irodori-TTS rev-parse HEAD)" == "$IRODORI" ]] || { git -C src/Irodori-TTS fetch -q; git -C src/Irodori-TTS checkout -q "$IRODORI"; }
[[ -x .venv/bin/python ]] || uv venv -q --python 3.12 .venv
# the packages and the weights at the same time (NVIDIA's server can be slow: long timeouts)
export UV_HTTP_TIMEOUT=600 UV_HTTP_RETRIES=8
uv pip install -q --python .venv/bin/python -r requirements.txt & packages=$!
export HF_HOME="$PWD/weights/hf" HF_HUB_DISABLE_TELEMETRY=1
# (a connection that drops can leave a short file behind that looks finished: a .safetensors knows its own length)
whole() { python3 - "$@" <<'P'
import glob, json, os, sys
for f in glob.glob(sys.argv[1] + '/**/*.safetensors', recursive=True):
    with open(f, 'rb') as h:
        n = int.from_bytes(h.read(8), 'little'); d = json.loads(h.read(n))
    if os.path.getsize(f) != 8 + n + max(v['data_offsets'][1] for k, v in d.items() if k != '__metadata__'):
        os.unlink(f); sys.exit(f'{f} is not whole: run setup.sh again')
P
}
get() { [[ -e "weights/$1/.done-$3" ]] || { uvx -q --from huggingface-hub==1.23.0 hf download "$2" --revision "$3" --local-dir "weights/$1" "${@:4}" >/dev/null && whole "weights/$1" && touch "weights/$1/.done-$3"; }; }
get int8 Aratako/Irodori-TTS-v5-Small-Quantized 2863dc44857293adfc90f3a54fb1480f38d6adea int8-weight-only/model.safetensors tokenizer/tokenizer.json tokenizer/tokenizer_config.json
get codec-fast Aratako/Semantic-DACVAE-Japanese-32dim-Fast-Decoder 07a777cadedefe89c69a542abf3299b9f90e98c0 weights.pth
get codec Aratako/Semantic-DACVAE-Japanese-32dim 2ad9673b0a5e8c81a387e50fe5a83b5d9af97444 weights.pth
if [[ ${1:-} == judge ]]; then
  get whisper openai/whisper-small 973afd24965f72e36ca33b3055d56a652f456b4d model.safetensors config.json generation_config.json merges.txt normalizer.json preprocessor_config.json special_tokens_map.json added_tokens.json tokenizer.json tokenizer_config.json vocab.json
  get judge-voice microsoft/wavlm-base-plus-sv feb593a6c23c1cc3d9510425c29b0a14d2b07b1e pytorch_model.bin config.json preprocessor_config.json
  [[ -d src/SpeechMOS/.git ]] || git clone -q https://github.com/tarepan/SpeechMOS.git src/SpeechMOS
  git -C src/SpeechMOS checkout -q ed25eacbfa42b99156c36ebec67a733b5dbb9b79
  mkdir -p weights/judge-mos; mos=weights/judge-mos/utmos22_strong.pt
  [[ "$(stat -c %s $mos 2>/dev/null)" == 411179119 ]] || curl -fL --retry 9 -C - -o $mos https://github.com/tarepan/SpeechMOS/releases/download/v1.0.0/utmos22_strong_step7459_v1.pt
fi
wait "$packages"
touch "$step"
.venv/bin/python -c 'import torch, transformers, pyopenjtalk; print("ready:", torch.__version__, torch.cuda.get_device_name(0) if torch.cuda.is_available() else "no NVIDIA card: subtitles only")'
.venv/bin/python voices.py clips      # her voices, designed from their descriptions (the first time)
