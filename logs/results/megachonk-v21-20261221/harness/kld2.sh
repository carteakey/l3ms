#!/usr/bin/env bash
# After kld.sh: rerun the 1K gate at the ubatch the recorded baseline appears to have used.
cd "$(dirname "$0")"
while pgrep -f 'gpu/kld.sh' >/dev/null; do sleep 5; done
export V21_PIN_LAYERS=26
exec 9>../.build.lock; flock 9
for a in old:1k:1024 new:1k:1024 new:1k:1024:LLAMA_CHONK_FUSED_CLAMPED_RELU2=1; do
  python3 -u bench.py kld r1 "$a" 9>&- 2>&1 | tail -3
done
