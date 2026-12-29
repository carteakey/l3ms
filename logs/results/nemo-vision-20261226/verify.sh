#!/usr/bin/env bash
set -euo pipefail
: "${L3MS_HEAVY_SLOT_HELD:?run via maintenance/gpu-slot.sh with --router-down}"
D=$(realpath "$(dirname "$0")")
K=/mnt/dev/kld-tmp/nemo-iq3s
W=$(mktemp -d "$K/test-11861-XXXXXX")
echo "$W"
function check_ram() { free -m | awk 'NR==2{exit ($7<12288)}'; }
check_ram
python3 "$D/stop.py" "$D/iq/super1/config.json" > "$D/stop.txt" 2> "$D/stop.log"
iq=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["args"][1])' "$D/iq/live1/config.json")
for arm in ref candidate floor; do
  check_ram
  e=0244
  if [[ $arm = candidate ]]; then e=11861; fi
  NCX_SPEC_CPU=0 NCX_IMG_SUPER=1 vendor/strata-ncx-$e/build-ada/ncx golden --model "$iq" --ctx 8192 --kv q8_0 \
    --prompts "$K/prompts.json" --teacher-dir "$K" --max-prompts 2 --out "$W/$arm" > "$D/$arm.log" 2>&1
  .venv-comfy/bin/python logs/results/nemochonk-iq3s-strata-20261224/kld.py score .local/nemochonk-recovery/context-128k-20261221/kld-4096/ref-nemo-f16.kld "$K" "$W/$arm"
done
sha256sum "$W"/*/*.bin
