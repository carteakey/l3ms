#!/usr/bin/env bash
# NemoChonk runtime-switch sweep. Same mechanics as logs/results/nemochonk-20261218/run.sh's
# strata arm (GPU lock, router stop/restore, ephemeral loopback port, warm-up + the six scored
# prompts, ledger), but for a bracketed list of single-switch arms.
#
# Per arm: the six scored prompts are the correctness gate; the decode metric is tg_steady_mean
# from TG_PROBES greedy probes of TG_TOKENS tokens after TG_WARMUP discarded ones (steady.py), the
# same shape as bench-models/bench-strata-tuning-ab.sh. Override with TG_WARMUP/TG_PROBES/TG_TOKENS.
#
#   bash sweep.sh --dry-run                 # print every command, touch nothing
#   bash sweep.sh                           # bracketed: base arm1 base arm2 ... base
#   bash sweep.sh --no-bracket --runs 1     # base, arms..., base  (cheaper: one bracket)
#   bash sweep.sh --only lookup,profile     # subset
#
# Run from the L3MS root with an idle router, like run.sh. Never run two sweeps at once.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../../../.." && pwd)
arms_file=${SWEEP_ARMS:-$here/arms.txt}
dry=0
bracket=1
runs=1
only=""
skip_unit=0
allow_missing=0
eprof=""
out=""

while (($#)); do
    case "$1" in
        --dry-run) dry=1 ;;
        --bracket) bracket=1 ;;
        --no-bracket) bracket=0 ;;
        --runs) shift; runs=$1 ;;
        --only) shift; only=$1 ;;
        --skip-unit) skip_unit=1 ;;
        --allow-missing-profile) allow_missing=1 ;;
        --eprof-out) shift; eprof=$1 ;;
        --out) shift; out=$1 ;;
        -h|--help) sed -n '2,18p' "$0"; exit 0 ;;
        *) echo "unknown argument: $1" >&2; exit 2 ;;
    esac
    shift
done

(( runs >= 1 )) || { echo "--runs must be >= 1" >&2; exit 2; }

# ---- arm list ---------------------------------------------------------------
# arms.tsv rows: name <TAB> flags <TAB> env, comments and blanks dropped, order preserved.
arms_tsv=$here/.arms.tsv
: > "$arms_tsv"
while IFS='|' read -r name flags env; do
    name=$(printf '%s' "${name:-}" | sed 's/^[[:space:]]*//; s/[[:space:]]*$//')
    flags=$(printf '%s' "${flags:-}" | sed 's/^[[:space:]]*//; s/[[:space:]]*$//')
    env=$(printf '%s' "${env:-}" | sed 's/^[[:space:]]*//; s/[[:space:]]*$//')
    [[ -z "$name" || "$name" == \#* ]] && continue
    [[ "$name" =~ ^[a-z][a-z0-9_]*$ ]] || { echo "bad arm name: $name" >&2; exit 2; }
    if [[ -n "$only" && ",$only," != *",$name,"* ]]; then continue; fi
    # A profile arm needs a real file; skip it rather than burn a startup on a no-op.
    if [[ "$flags" == *'$EPROF'* ]]; then
        if [[ -z "$eprof" || ! -f "$eprof" ]]; then
            if (( allow_missing )); then flags=${flags//'$EPROF'/none}; else
                echo "skip $name: no eprof file (pass --eprof-out <path> once make-profile.py has one)" >&2
                continue
            fi
        else
            flags=${flags//'$EPROF'/$eprof}
        fi
    fi
    printf '%s\t%s\t%s\n' "$name" "$flags" "$env" >> "$arms_tsv"
done < "$arms_file"

mapfile -t arm_names < <(cut -f1 "$arms_tsv")
(( ${#arm_names[@]} > 0 )) || { echo "no arms selected" >&2; exit 2; }

# Bracketed order: base, a1, base, a2, base, ... base. Warp the base arm name uniquely so the
# summarizer can pair an arm with its flanking controls.
order=()
for ((r = 1; r <= runs; r++)); do
    (( bracket )) || break
    order+=(base)
    for name in "${arm_names[@]}"; do order+=("$name"); order+=(base); done
done
if (( ! bracket )); then
    order=(base)
    for name in "${arm_names[@]}"; do order+=("$name"); done
    order+=(base)
fi

echo "arms:   ${arm_names[*]}"
echo "order:  ${order[*]}"
export TG_WARMUP=${TG_WARMUP:-2} TG_PROBES=${TG_PROBES:-4} TG_TOKENS=${TG_TOKENS:-384}
echo "steady: ${TG_WARMUP} warm-up + ${TG_PROBES} probes x ${TG_TOKENS} tokens per arm"
echo "cost:   ${#order[@]} x (~64-159 s startup + ~40 s scored + ~$(( (TG_WARMUP + TG_PROBES) * TG_TOKENS / 24 )) s steady)"

flags_of() { awk -F'\t' -v n="$1" '$1 == n {print $2}' "$arms_tsv"; }
env_of()   { awk -F'\t' -v n="$1" '$1 == n {print $3}' "$arms_tsv"; }

if (( dry )); then
    echo "--- DRY RUN: printing the exact sequence, touching no GPU and no service ---"
    echo "cd $root"
    echo "export NC_SPILL_DIR=\${NC_SPILL_DIR:-\$HOME}"
    echo "exec 8>/tmp/inference-hillclimb.lock && flock -n 8"
    echo "L3MS_GPU_ALLOW=python require_heavy_slot"
    echo "require_router_down && bench_gpu_slot_free"
    (( skip_unit )) || echo "vendor/strata-nemochonk-cand/build/nc_unit_test > \"\$out/unit.log\" 2>&1"
    i=0
    for name in "${order[@]}"; do
        printf 'ARM %02d %-11s args=[%s] env=[%s]\n' "$i" "$name" "$(flags_of "$name")" "$(env_of "$name")"
        printf '  python3 -u %s/sweep_runner.py %s "$out/%d" %q %q   # + steady probe\n' \
            "$here" "$name" "$i" "$(flags_of "$name")" "$(env_of "$name")"
        i=$((i + 1))
    done
    echo "bench_router_restore && maintenance/l3ms-ctl.sh health"
    exit 0
fi

# ---- real run: mirror run.sh's guards --------------------------------------
cd "$root"
source bench-models/bench-env.sh
test -x vendor/strata-nemochonk-cand/build/strata-nemochonk
if (( ! skip_unit )); then test -x vendor/strata-nemochonk-cand/build/nc_unit_test; fi

if [[ -z "$out" ]]; then out=$(mktemp -d "${TMPDIR:-/tmp}/nemo-sweep.XXXXXXXX"); else mkdir -p "$out"; fi
echo "Results in $out"
export NC_SPILL_DIR=${NC_SPILL_DIR:-$HOME}
maintenance/cpu-power-state.sh check
tailscale ip -4
exec 8>/tmp/inference-hillclimb.lock
flock -n 8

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
printf 'index\tarm\tflags\tenv\n' > "$out/manifest.tsv"

trap 'bench_router_restore || true' EXIT

(( skip_unit )) || vendor/strata-nemochonk-cand/build/nc_unit_test >"$out/unit.log" 2>&1
i=0
for name in "${order[@]}"; do
    require_heavy_slot
    maintenance/cpu-power-state.sh check
    mkdir "$out/$i"
    printf '%s\t%s\t%s\t%s\n' "$i" "$name" "$(flags_of "$name")" "$(env_of "$name")" >> "$out/manifest.tsv"
    python3 -u "$here/sweep_runner.py" "$name" "$out/$i" "$(flags_of "$name")" "$(env_of "$name")"
    maintenance/cpu-power-state.sh check
    i=$((i + 1))
done

bench_emit_frontmatter > "$out/end.md"
bench_router_restore
trap - EXIT
if bench_router_active; then
    for attempt in {1..30}; do
        if maintenance/l3ms-ctl.sh health; then break; fi
        sleep 2
    done
fi
python3 "$here/summarize_sweep.py" "$out"
echo "Results in $out"
