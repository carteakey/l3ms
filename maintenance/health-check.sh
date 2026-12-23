#!/usr/bin/env bash
# health-check.sh - every read-only L3MS check in one result.
#
#   maintenance/health-check.sh
#
# Runs the checks side by side and prints one line each: OK, WARN or FAIL, with
# the output of anything that is not OK. Ends with free RAM and what /tmp is
# holding. Changes nothing and never loads a model. Exit 1 when a check fails.
set -uo pipefail
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT" || exit 1
out="$(mktemp -d)" || exit 1
trap 'rm -rf -- "$out"' EXIT

names=()
check() {
  local n="${#names[@]}"
  names+=("$1"); shift
  { timeout 60 "$@" >"$out/$n.log" 2>&1; echo "$?" >"$out/$n.rc"; } &
}
check "Router answers"         bash maintenance/l3ms-ctl.sh health
check "Serving configs"        python3 maintenance/check-serving-configs.py --local-paths
check "Bench matches serving"  bash maintenance/check-serve-bench-drift.sh
check "CPU ready for a bench"  bash maintenance/cpu-power-state.sh check
check "Host tuning"            bash maintenance/host-tuning-check.sh
python3 maintenance/inference-mode.py status >"$out/ram.log" 2>&1 &
python3 maintenance/inference-mode.py clean-tmp >"$out/tmp.log" 2>&1 &
wait

failed=0; warned=0
for n in "${!names[@]}"; do
  rc="$(cat "$out/$n.rc")"
  if [ "$rc" != 0 ]; then
    failed=$((failed + 1)); echo "FAIL  ${names[$n]} (exit $rc)"; tail -n 15 "$out/$n.log" | sed 's/^/        /'
  elif grep -q '\[WARN\]' "$out/$n.log"; then
    warned=$((warned + 1)); echo "WARN  ${names[$n]}"; grep '\[WARN\]' "$out/$n.log" | sed 's/^ */        /'
  else
    echo "OK    ${names[$n]}"
  fi
done
echo; echo "RAM"; sed 's/^/  /' "$out/ram.log"
echo; echo "/tmp (held in RAM)"; sed 's/^/  /' "$out/tmp.log"
echo; echo "$failed failed, $warned with warnings, $((${#names[@]} - failed - warned)) ok"
[ "$failed" = 0 ]
