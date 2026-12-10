#!/usr/bin/env bash
# bench-inkling-bisect.sh - 2026-12-10: where in upstream PolyStrata does Inkling 2 Mini's +6% decode
# (upstream main vs served polystrata-lean, 3 pairs on 2026-12-09) come from?
#   CAND=<strata-poly binary> runs lean / CAND / main interleaved, REPS times (default 2).
# Stops llama-swap for the run and starts it again at the end, whatever happens.
set -uo pipefail
REPO="$(cd -- "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LEAN="$REPO/vendor/polystrata-lean"
: "${CAND:?CAND=<strata-poly binary to place between lean and main>}"
arms=""; for _ in $(seq 1 "${REPS:-2}"); do arms="$arms base c:base b:base"; done
trap 'systemctl --user start llama-swap.service' EXIT
systemctl --user stop llama-swap.service; sleep 5
ENGINE="$LEAN/build/strata-poly" ENGINE_B="$REPO/vendor/polystrata-main/build-cuda/strata-poly" ENGINE_C="$CAND" \
  SRC_CFG="$LEAN/polystrata-inkling2-iq3s-256k.json" PP_SIZES="${PP_SIZES:-2048}" ARMS="$arms" \
  bash "$REPO/bench-models/bench-strata-tuning-ab.sh"
