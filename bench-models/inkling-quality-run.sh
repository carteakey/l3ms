#!/usr/bin/env bash
# inkling-quality-run.sh - every inkling-quality.sh arm, interleaved, router stopped for the run.
# require_router_down owns the unit lifecycle (stop plus a restore on EXIT that only restarts a
# router this run actually stopped). Each arm child takes the shared heavy-job slot itself.
set -uo pipefail
REPO="$(cd -- "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
source "$REPO/bench-models/bench-env.sh"
require_router_down || exit 1
for arm in ${ARMS:-lean main lean2 main2 mainasync0 mainall0}; do
  bash "$REPO/bench-models/inkling-quality.sh" "$arm" || { echo "arm $arm failed"; exit 1; }
done
"$REPO/.venv-comfy/bin/python" "$REPO/bench-models/inkling-quality.py" --ref lean ${COMPARE:-lean lean2 main main2 mainasync0 mainall0} \
  --out "$REPO/logs/results/inkling-quality-20261210/kld.jsonl"
