#!/usr/bin/env bash
# inkling-quality-run.sh - every inkling-quality.sh arm, interleaved, router stopped for the run.
# require_router_down owns the unit lifecycle (stop plus a restore on EXIT that only restarts a
# router this run actually stopped). Each arm child takes the shared heavy-job slot itself.
set -uo pipefail
REPO="$(cd -- "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
source "$REPO/bench-models/bench-env.sh"
TARGET_PROFILE="${PROFILE_ID:-inkling-2-mini}"
eval "$(python3 "$REPO/maintenance/profile_resolver.py" --root "$REPO" --profile "$TARGET_PROFILE" --format shell)"
ENGINE_BUILD="$(bench_engine_build "$RESOLVED_EXE_PATH")"
require_router_down || exit 1
FP_FILE="/mnt/dev/kld-tmp/inkling/fingerprint.json"
bench_profile_fingerprint "$RESOLVED_PROFILE_ID" "$FP_FILE" "$REPO"
for arm in ${ARMS:-lean main lean2 main2 mainasync0 mainall0}; do
  bash "$REPO/bench-models/inkling-quality.sh" "$arm" || { echo "arm $arm failed"; exit 1; }
done
"$REPO/.venv-comfy/bin/python" "$REPO/bench-models/inkling-quality.py" --ref lean ${COMPARE:-lean lean2 main main2 mainasync0 mainall0} \
  --profile "$RESOLVED_PROFILE_ID" --profile-arm "${PROFILE_ARM:-lean}" \
  --profile-signature "$RESOLVED_SIGNATURE" \
  ${ENGINE_BUILD:+--engine-build "$ENGINE_BUILD"} \
  --fingerprint-file "$FP_FILE" \
  --out "$REPO/logs/results/inkling-quality-20261210/kld.jsonl"
