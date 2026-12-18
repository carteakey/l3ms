#!/usr/bin/env bash
# Bracketed steady-state Strata NemoChonk bench using the engine's own --bench mode.
# Usage (repo root, router idle): bash nbench.sh ARM [ARM...]
#   ARM = name=BIN::FLAGS::ENV   e.g. 'base=vendor/strata-nemochonk-ab/strata-nemochonk-w256::--promote 3::'
#   ENV is space-separated KEY=VAL pairs. BIN may be empty for the frozen w256 build.
# Each arm prints the engine's bench table; results go to a fresh temp directory.
set -euo pipefail
here=$(dirname "$0")
source bench-models/bench-env.sh
(( $# )) || { echo "usage: bash $0 'name=BIN::FLAGS::ENV' ..." >&2; exit 2; }
model=${NEMO_MODEL:-/mnt/media/models/NemoChonk-Nano-95B-A7B-Preview-MXFP4_MOE-00001-of-00002.gguf}
common=(--model "$model" --bench --ctx 2048 --chunk 128 --vram-reserve-gb 0.75 --cpu-threads 6
        --pp "${NB_PP:-512}" --tg "${NB_TG:-256}" --repeats "${NB_REPEATS:-3}")
out=$(mktemp -d "${TMPDIR:-/tmp}/nemo-nbench.XXXXXXXX")
echo "Results in $out"
export NC_SPILL_DIR=${NC_SPILL_DIR:-$HOME}
maintenance/cpu-power-state.sh check
exec 8>/tmp/inference-hillclimb.lock
flock -n 8
export L3MS_GPU_IGNORE="steamwebhelper hex"
require_heavy_slot
require_router_down
bench_gpu_slot_free
bench_emit_frontmatter > "$out/env.md"
trap 'bench_router_restore' EXIT
i=0
for spec in "$@"; do
    name=${spec%%=*}; rest=${spec#*=}
    bin=${rest%%::*}; rest=${rest#*::}
    flags=${rest%%::*}; envs=${rest#*::}
    bin=${bin:-vendor/strata-nemochonk-ab/strata-nemochonk-w256}
    test -x "$bin"
    (( $(awk '/MemAvailable/{print int($2/1024)}' /proc/meminfo) >= 24576 )) || { echo "need 24 GiB available" >&2; exit 1; }
    maintenance/cpu-power-state.sh check >/dev/null
    log="$out/$i-$name.log"
    echo "== $i $name: $bin ${flags} [${envs}]" | tee "$log"
    t0=$(date +%s)
    # shellcheck disable=SC2086
    env $envs "$bin" "${common[@]}" $flags >>"$log" 2>&1 || echo "arm $name failed rc=$?" | tee -a "$log"
    echo "wall_s=$(( $(date +%s) - t0 ))" | tee -a "$log"
    grep -E "PCIe H2D probe|Loaded in|slots/MoE|tg|pp" "$log" | grep -v "^\[nc\] Tekken" | tail -12
    i=$((i + 1))
done
bench_emit_frontmatter > "$out/end.md"
