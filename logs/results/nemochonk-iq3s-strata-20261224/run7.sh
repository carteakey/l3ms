#!/usr/bin/env bash
# Round 7: tuning around the live IQ3_S settings: CPU help fixed on/off, more expert slots, drafting depth/cut-off, PR 11136 at 120K.
# maintenance/gpu-slot.sh run --who nemochonk-iq3s-round7 --why "ncx tuning" --router-down -- bash THIS_FILE
set -uo pipefail
cd "$(dirname "$0")/../../.."
out=logs/results/nemochonk-iq3s-strata-20261224; P=vendor/strata-ncx-patched/build-ada/ncx; K=vendor/strata-ncx-topk/build-ada
iq=/mnt/dev/models/ISTA-DASLab/NemoChonk-Nano-95B-A7B-Preview-GSQ-RCO-GGUF/NemoChonk-Nano-95B-A7B-Preview-GSQ-RCO-IQ3_S.gguf
mtp=/mnt/dev/models/strata-engine/NemoChonk-Nano-95B-A7B-Preview-Strata/NemoChonk-Nano-95B-A7B-DMTP5.strata
maintenance/cpu-power-state.sh check || exit 1
t0=$SECONDS
nice ninja -C $K -j 4 ncx ncx_topk_test > "$out/r7-build.log" 2>&1; echo "== build rc=$? $((SECONDS-t0))s"
[ -x $K/ncx_topk_test ] && { timeout 60 $K/ncx_topk_test 2>&1 | tail -4 | cut -c1-200; }
python3 -I - "$out" <<'P'
import json,sys
o=sys.argv[1]; i=json.load(open(o+'/ids-bench.json'))[0]['ids']; json.dump([dict(id='deep',ids=(i+i[1:])[:122880])],open(o+'/ids-deep.json','w'))
P
sleep 15
arm() { # name envs flags...
  local n=$1 e=$2 log="$out/r7-$1.log" a t=$SECONDS; shift 2
  a=$(awk '/MemAvailable/{print int($2/1024)}' /proc/meminfo); [ "$a" -ge 45000 ] || { echo "== $n skipped: only $a MiB RAM"; return; }
  # shellcheck disable=SC2086
  env NCX_SPEC_CPU=0 $e timeout 240 $P spec2 --model "$iq" --ctx 131072 --kv q8_0 --prompts "$out/ids-spec.json" --max-prompts 4 --gen 384 --dmtp5 "$mtp" "$@" > "$log" 2>&1
  echo "== $n rc=$? $((SECONDS-t))s"; grep -hoE 'host link [0-9.]+|split cpu_max_pinned=[0-9]+|POOL [0-9]+ exact|SPEC2 TOTAL.*of [0-9] prompts|tau [0-9.]+, draft.*' "$log" | tr '\n' ';'; echo
  grep -hE '^SPEC2 (code|math|prose|long4k)' "$log" | sed -E 's/ \| identical.*mtp used/ | mtp/' | cut -c1-150; grep -hiE 'out of memory|alloc.*fail|rror' "$log" | head -2
}
arm off1 "NCX_CPU_MAX_PINNED=0"
arm cpu4 "NCX_CPU_MAX_PINNED=4"
arm cpu2 "NCX_CPU_MAX_PINNED=2"
arm vram "NCX_CPU_MAX_PINNED=0 NCX_SCRATCH_MAX=64 NCX_RESERVE_GIB=0.25" --tmax 512
arm depth3 "NCX_CPU_MAX_PINNED=0 NCX_MTP_DEPTH=3"
arm cut35 "NCX_CPU_MAX_PINNED=0 NCX_DCUT=0.35"
arm off2 "NCX_CPU_MAX_PINNED=0"
for b in now:$P topk:$K/ncx; do
  NCX_CPU_MAX_PINNED=0 NCX_BENCH_DEEP=1 timeout 280 ${b#*:} bench --model "$iq" --ctx 131072 --kv q8_0 --prompts "$out/ids-deep.json" --ids 122880 --gen 512 > "$out/r7-deep-${b%%:*}.log" 2>&1
  echo "== 120K ${b%%:*} rc=$?"; grep -hE '^\[bench\] (prefill|decode)' "$out/r7-deep-${b%%:*}.log" | cut -c1-160
done
