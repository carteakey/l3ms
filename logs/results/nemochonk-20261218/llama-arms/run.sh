#!/usr/bin/env bash
# llama-arms/run.sh [--dry-run] [--brackets N] [ARM...] - run the llama.cpp NemoChonk arm list.
#
# Same guards as ../run.sh (the wave-1 harness): one heavy job at a time, the router stopped for the whole
# run, power state checked before and after each arm, frontmatter captured. Each invocation gets a fresh
# output directory; pass arms to run a subset, or nothing to run the whole list.
#
# Order is INTERLEAVED with the control, because a fixed arm order carries OS page cache from arm to arm
# (nemo-review: identical bases read 47.35 and 45.58 t/s). `--brackets N` (default 2) runs the base before
# and after each arm, N times over:
#
#   base mtp3 base mtp3        # BRACKETS=2, arms="mtp3"
#
#   bash .../run.sh --dry-run                    # print commands, touch nothing
#   bash .../run.sh --brackets 2 base mtp3       # two interleaved brackets of one pair
#   bash .../run.sh                              # all 10 arms, bracketed against the base
#   TG_PROBES=10 PROMPTS=all bash .../run.sh      # env knobs, see llama_arm.py's docstring
#
# Arms live in configs/<arm>.json ({"engine": "llama", "args": [...]}); the base command comes from
# ../probe.py, so the correctness phase is byte-identical to wave 1. ARMS may also be set in the env.
set -euo pipefail
here="$(cd -- "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
repo="$(cd -- "$here/../../../.." && pwd)"
cd "$repo"
source bench-models/bench-env.sh

dry=0
brackets="${BRACKETS:-2}"
arms=()
while [ $# -gt 0 ]; do
  case "$1" in
    --dry-run|-n) dry=1 ;;
    --brackets) brackets="${2:?--brackets needs a count}"; shift ;;
    --brackets=*) brackets="${1#*=}" ;;
    -h|--help) sed -n '2,24p' "${BASH_SOURCE[0]}"; exit 0 ;;
    *) arms+=("$1") ;;
  esac
  shift
done
if [ ${#arms[@]} -eq 0 ]; then
  # shellcheck disable=SC2206  # word splitting is intended for the env override
  arms=(${ARMS:-base mtp1 mtp2 mtp3 mtp3_draftcpu cache_max threads8 threads10 shexp_gpu pcore})
fi
for arm in "${arms[@]}"; do
  [ -f "$here/configs/$arm.json" ] || { echo "no such arm: $here/configs/$arm.json" >&2; exit 2; }
done
test -x vendor/llama.cpp-master-next/build/bin/llama-server || {
  echo "missing vendor/llama.cpp-master-next/build/bin/llama-server" >&2; exit 2; }

# The execution order: each arm bracketed by the control (control, arm, ... , control), repeated `brackets`
# times, with adjacent duplicate runs collapsed so no control is ever run twice in a row.
has_nonbase=0
for arm in "${arms[@]}"; do [ "$arm" != base ] && has_nonbase=1; done
order=()
if [ "$has_nonbase" = 0 ]; then
  # Only the control was asked for: run it `brackets` times so the spread is a noise estimate.
  for ((b = 1; b <= brackets; b++)); do order+=(base); done
else
  seq_raw=()
  for ((b = 1; b <= brackets; b++)); do
    seq_raw+=(base)
    for arm in "${arms[@]}"; do
      [ "$arm" = base ] && continue
      seq_raw+=("$arm" base)
    done
  done
  for entry in "${seq_raw[@]}"; do
    if [ ${#order[@]} -eq 0 ] || [ "${order[-1]}" != "$entry" ]; then order+=("$entry"); fi
  done
fi

if [ "$dry" = 1 ]; then
  echo "# order (${#order[@]} runs, $brackets bracket(s)): ${order[*]}"
  python3 "$here/llama_arm.py" --dry-run "${arms[@]}"
  exit 0
fi

out=$(mktemp -d "${TMPDIR:-/tmp}/nemo-llama.XXXXXXXX")
echo "Results in $out"
maintenance/cpu-power-state.sh check
export L3MS_GPU_IGNORE="steamwebhelper hex"
require_heavy_slot || exit 1
if pgrep -x speech >/dev/null || [ "$(nvidia-smi --query-gpu=utilization.gpu --format=csv,noheader,nounits)" -gt 5 ]; then
  echo "Speech or GPU busy, leaving router alone" >&2
  exit 1
fi
require_router_down
bench_gpu_slot_free
bench_emit_frontmatter > "$out/env.md"

# Harness provenance (audit item 5): the exact scripts and engine binary this run used, alongside the rows.
python3 - "$here" "$out" "${order[@]}" <<'PY' > "$out/manifest.json"
import hashlib, json, subprocess, sys, time
from pathlib import Path
here, out = Path(sys.argv[1]), sys.argv[2]
def sha(p):
    try:
        return hashlib.sha256(Path(p).read_bytes()).hexdigest()[:16]
    except OSError:
        return None
def git(*args):
    try:
        return subprocess.check_output(["git", *args], text=True, stderr=subprocess.DEVNULL).strip()
    except (OSError, subprocess.CalledProcessError):
        return None
files = {
    "llama_arm.py": here / "llama_arm.py",
    "run.sh": here / "run.sh",
    "probe.py": here.parent / "probe.py",
    "steady.py": here.parent / "sweep" / "steady.py",
    "llama-server": here.parents[3] / "vendor/llama.cpp-master-next/build/bin/llama-server",
}
print(json.dumps({
    "date": time.strftime("%Y-%m-%dT%H:%M:%S"),
    "order": sys.argv[3:],
    "out": out,
    "git_head": git("rev-parse", "HEAD"),
    "git_status_dirty": bool(git("status", "--porcelain")),
    "sha256_16": {name: sha(p) for name, p in files.items()},
    "tg_probes": __import__("os").environ.get("TG_PROBES"),
    "prompts": __import__("os").environ.get("PROMPTS", "fixed"),
}, indent=2))
PY

i=0
for arm in "${order[@]}"; do
  require_heavy_slot
  maintenance/cpu-power-state.sh check
  mkdir "$out/$i"
  python3 -u "$here/llama_arm.py" "$arm" "$out/$i"
  maintenance/cpu-power-state.sh check
  i=$((i + 1))
done

bench_emit_frontmatter > "$out/end.md"
bench_router_restore
if bench_router_active; then
  for _ in {1..30}; do
    if maintenance/l3ms-ctl.sh health; then exit 0; fi
    sleep 2
  done
  exit 1
fi
