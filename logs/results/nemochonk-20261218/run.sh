#!/usr/bin/env bash
# Run from the L3MS root with an idle router. Each invocation gets its own output directory.
set -euo pipefail
here=$(dirname "$0")
source bench-models/bench-env.sh
if (( $# == 0 )); then echo "usage: bash $0 cpu cache cpu strata" >&2; exit 2; fi
for arm in "$@"; do
    [[ "$arm" =~ ^[a-z_]+$ && -f "$here/configs/$arm.json" ]] || exit 2
    if [[ "$arm" == strata* ]]; then
        test -x vendor/strata-nemochonk-cand/build/strata-nemochonk
        test -x vendor/strata-nemochonk-cand/build/nc_unit_test
    else
        test -x vendor/llama.cpp-master-next/build/bin/llama-server
    fi
done
out=$(mktemp -d "${TMPDIR:-/tmp}/nemo-run.XXXXXXXX")
echo "Results in $out"
export NC_SPILL_DIR=${NC_SPILL_DIR:-$HOME}
maintenance/cpu-power-state.sh check
tailscale ip -4
exec 8>/tmp/inference-hillclimb.lock
flock -n 8
# An idle ASR worker can outlive a completed transcription.
while read -r pid; do
    grep -q '/llama-swap.service$' "/proc/$pid/cgroup" || exit 1
    grep -aq 'lytte-cohere' "/proc/$pid/cmdline" || exit 1
done < <(nvidia-smi --query-compute-apps=pid,process_name --format=csv,noheader | awk -F, '$2 ~ /\/python$/ {print $1}')
export L3MS_GPU_IGNORE="steamwebhelper hex"
L3MS_GPU_ALLOW=python require_heavy_slot
if pgrep -x speech >/dev/null || [[ $(nvidia-smi --query-gpu=utilization.gpu --format=csv,noheader,nounits) -gt 5 ]]; then
    echo "Speech or GPU busy, leaving router alone" >&2
    exit 1
fi
require_router_down
bench_gpu_slot_free
test "$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits)" -lt 768
bench_emit_frontmatter > "$out/env.md"
i=0
for arm in "$@"; do
    require_heavy_slot
    maintenance/cpu-power-state.sh check
    if [[ "$arm" == strata* ]]; then
        "${NC_UNIT_TEST:-vendor/strata-nemochonk-cand/build/nc_unit_test}" >"$out/unit-$i.log" 2>&1
    fi
    mkdir "$out/$i"
    python3 -u "$here/probe.py" "$arm" "$out/$i"
    maintenance/cpu-power-state.sh check
    i=$((i + 1))
done
bench_emit_frontmatter > "$out/end.md"
bench_router_restore
if bench_router_active; then
    for attempt in {1..30}; do
        if maintenance/l3ms-ctl.sh health; then exit 0; fi
        sleep 2
    done
    exit 1
fi
