#!/usr/bin/env bash
# After serve.sh: MTP at the 640 MiB margin, and single-bank streaming on the current vendor build.
cd "$(dirname "$0")"
while pgrep -f 'gpu/serve\.sh' >/dev/null; do sleep 5; done
export V21_PIN_LAYERS=26
exec 9>../.build.lock; flock 9
run() { python3 -u bench.py "$1" "$2" "$3" 9>&- 2>&1 | tail -3; }
for a in overlap_old mtp640 mtp_share640 mtp_share_q8d640 overlap_relu; do run serve r1 $a; done
for a in overlap_relu mtp_share_q8d640 mtp_share640 mtp640 overlap_old; do run serve r2 $a; done
run kld r1 old:4k:2048:LLAMA_MOE_PREFILL_STAGE_OVERLAP=1
echo SERVE2_DONE
