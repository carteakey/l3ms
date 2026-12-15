#!/usr/bin/env bash
# bench-inkling-bisect.sh - 2026-12-10: where in upstream PolyStrata does Inkling 2 Mini's +6% decode
# (upstream main vs served polystrata-lean, 3 pairs on 2026-12-09) come from?
#   CAND=<strata-poly binary> runs lean / CAND / main interleaved, REPS times (default 2).
# require_router_down (bench-env.sh) stops llama-swap for the run and restores it on exit,
# whatever happens, and only when it was active.
set -uo pipefail
REPO="$(cd -- "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
LEAN="$REPO/vendor/polystrata-lean"
: "${CAND:?CAND=<strata-poly binary to place between lean and main>}"
arms=""; for _ in $(seq 1 "${REPS:-2}"); do arms="$arms base c:base b:base"; done
source "$REPO/bench-models/bench-env.sh"
require_router_down || exit 1
ENGINE="$LEAN/build/strata-poly" ENGINE_B="$REPO/vendor/polystrata-main/build-cuda/strata-poly" ENGINE_C="$CAND" \
  SRC_CFG="$LEAN/polystrata-inkling2-iq3s-256k.json" PP_SIZES="${PP_SIZES:-2048}" ARMS="$arms" \
  bash "$REPO/bench-models/bench-strata-tuning-ab.sh"
