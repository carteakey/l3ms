#!/usr/bin/env bash
# Waits for ops.sh, then runs the KLD arms with compiles locked out and a fixed pin count.
cd "$(dirname "$0")"
while pgrep -f 'gpu/ops.sh' >/dev/null; do sleep 5; done
export V21_PIN_LAYERS=26
exec 9>../.build.lock; flock 9
for a in old:1k:512 new:1k:512 new:1k:512:LLAMA_CHONK_FUSED_CLAMPED_RELU2=1 \
         old:4k:2048 new:4k:2048 new:4k:2048:LLAMA_MOE_PREFILL_STAGE_OVERLAP=1 \
         new:4k:2048:LLAMA_CHONK_SPARSE_MIN_KV=4096; do
  python3 -u bench.py kld r1 "$a" 9>&- 2>&1 | tail -3
done
