#!/usr/bin/env bash
# NemoChonk GSQ-RCO IQ3_S on Strata: kernel tests, then stock / patched / patched / stock speed at 128K.
# Run from the l3ms root, through the GPU slot (stops llama-swap and starts it again afterwards):
#   maintenance/gpu-slot.sh run --who nemochonk-iq3s-strata --why "IQ3_S on Strata" --router-down -- bash THIS_FILE
set -uo pipefail
cd "$(dirname "$0")/../../.."
out=logs/results/nemochonk-iq3s-strata-20261224
model=/mnt/dev/models/ISTA-DASLab/NemoChonk-Nano-95B-A7B-Preview-GSQ-RCO-GGUF/NemoChonk-Nano-95B-A7B-Preview-GSQ-RCO-IQ3_S.gguf
stock=vendor/strata-nemochonk-iq3-src/build-ada; fast=vendor/strata-nemochonk-iq3-fast/build-ada
test -f "$model" || { echo "model not downloaded or not verified"; exit 1; }
maintenance/cpu-power-state.sh check || exit 1
"$fast/nc_unit_test" > "$out/unit-fast.log" 2>&1; rc=$?
grep -E 'FAIL|TC grouped|CPU AVX2' "$out/unit-fast.log"; echo "unit tests rc=$rc"
[ $rc -eq 0 ] || { echo "kernel tests failed, no speed run"; exit 1; }
export NC_BENCH_PROMPT_FILE=$PWD/logs/results/nemochonk-iq3s-strata-20261224/prompt.txt
i=0
for arm in stock fast fast stock; do
  i=$((i+1)); bin=${!arm}/strata-nemochonk; log="$out/$i-$arm.log"
  avail=$(awk '/MemAvailable/{print int($2/1024)}' /proc/meminfo)
  [ "$avail" -ge 41000 ] || { echo "arm $i: only $avail MiB RAM available, need 41000"; exit 1; }
  timeout 600 "$bin" --model "$model" --bench --ctx 131072 --kv q8_0 --pp 4096,14336 --tg 256 --repeats 2 \
    --promote 3 --cpu-threads 10 --cuda-graph 1 > "$log" 2>&1; echo "== $i $arm rc=$? avail=$avail"
  grep -E 'slots|pinned|chunk|pp|tg|experts' "$log" | tail -14
done
