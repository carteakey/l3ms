#!/usr/bin/env bash
# Round 4: Strata v0.2.42 `ncx` with IQ3_S at 128K, q8_0 KV. Patched = PRs 11440, 11442, 11446.
# maintenance/gpu-slot.sh run --who nemochonk-iq3s-round4 --why "Strata ncx IQ3_S and DMTP-5" --router-down -- bash THIS_FILE
set -uo pipefail
cd "$(dirname "$0")/../../.."
out=logs/results/nemochonk-iq3s-strata-20261224
iq=/mnt/dev/models/ISTA-DASLab/NemoChonk-Nano-95B-A7B-Preview-GSQ-RCO-GGUF/NemoChonk-Nano-95B-A7B-Preview-GSQ-RCO-IQ3_S.gguf
mtp=/mnt/dev/models/strata-engine/NemoChonk-Nano-95B-A7B-Preview-Strata/NemoChonk-Nano-95B-A7B-DMTP5.strata
maintenance/cpu-power-state.sh check || exit 1
ncx() { # name tree cmd flags...
  local n=$1 t=$2 c=$3 log="$out/r4-$1.log"; shift 3
  local a; a=$(awk '/MemAvailable/{print int($2/1024)}' /proc/meminfo)
  [ "$a" -ge 45000 ] || { echo "== $n skipped: only $a MiB RAM"; return; }
  timeout 420 vendor/$t/build-ada/ncx "$c" --model "$iq" --ctx 131072 --kv q8_0 "$@" > "$log" 2>&1; echo "== $n rc=$?"
  grep -hE '^\[bench\]|^SPEC|host link|CPU expert timing|routing prior|deadlock|rror' "$log" | cut -c1-260
  grep -hiE 'slots|pinned' "$log" | head -4 | cut -c1-220
}
B=(--prompts "$out/ids-bench.json" --ids 4096,14336 --gen 256)
S=(--prompts "$out/ids-spec.json" --max-prompts 4 --gen 384 --dmtp5 "$mtp")
ncx bench-patched strata-ncx-patched bench "${B[@]}"
ncx bench-stock strata-ncx bench "${B[@]}"
ncx spec-patched strata-ncx-patched spec "${S[@]}"
NCX_BENCH_DEEP=1 ncx deep-patched strata-ncx-patched bench --prompts "$out/ids-bench.json" --ids 49152 --gen 256
