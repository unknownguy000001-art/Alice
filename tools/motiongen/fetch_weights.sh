#!/usr/bin/env bash
# Download the three models tools/motiongen needs (~2.4 GB) into weights/, pinned to the revisions this was tested with.
# Safe to run again: finished files are checked by size and skipped, half files are resumed.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"; mkdir -p weights
get() {  # repo revision folder
  python3 -I - "$1" "$2" <<'P' | while read -r size file; do
import json, sys, urllib.request
r, v = sys.argv[1:]
for f in json.load(urllib.request.urlopen(f'https://huggingface.co/api/models/{r}/revision/{v}?blobs=true'))['siblings']:
    n = f['rfilename']
    if not n.startswith(('assets/', '.')) and not n.endswith('.svg') and '..' not in n: print(f['size'], n)
P
    out="weights/$3/$file"; mkdir -p "$(dirname "$out")"
    [[ -f "$out" && $(stat -c %s "$out") == "$size" ]] && continue
    curl -sfL --retry 5 -C - -o "$out" "https://huggingface.co/$1/resolve/$2/$file"
    [[ $(stat -c %s "$out") == "$size" ]] || { echo "wrong size: $out" >&2; exit 1; }
  done
}
get nvidia/Kimodo-SOMA-RP-v1.2 0e3c89024d896064b6851201373f7834784a386b Kimodo-SOMA-RP-v1.2 & a=$!
get Qwen/Qwen3-Embedding-0.6B 97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3 Qwen3-Embedding-0.6B & b=$!
get ubaada/kimodo-qwen3-0.6b-adapter 96a6b9eb31a396d2c3600e874cada0a82a0ea94d kimodo-qwen3-0.6b-adapter & c=$!
wait $a; wait $b; wait $c
echo "weights ready: $(du -sh weights | cut -f1)"
