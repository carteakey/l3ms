#!/usr/bin/env bash
# bench-polystrata-main-ab.sh - before/after: served polystrata-lean vs upstream PolyStrata main
# (vendor/polystrata-main, build-cuda/), same run configs, paired ladders (lean first and last).
# require_router_down (bench-env.sh) stops llama-swap for the whole run and restores it on exit,
# whatever happens, and only when it was active.
#   WHICH="qwen38 inkling" (default both)
set -uo pipefail
REPO="$(cd -- "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
MAIN="$REPO/vendor/polystrata-main/build-cuda"
LEAN="$REPO/vendor/polystrata-lean"
source "$REPO/bench-models/bench-env.sh"
require_router_down || exit 1
for which in ${WHICH:-qwen38 inkling}; do
  case "$which" in
    qwen38)
      # strata (Qwen): the QSA select/score opt-ins, and STRATA_DEFAULTS=026 (main's code with v0.2.6's defaults)
      ENGINE="$LEAN/build/strata" ENGINE_B="$MAIN/strata" SRC_CFG="$LEAN/strata-ud-iq2_xs-ple_q8.json" \
      PP_SIZES="${PP_SIZES:-2048,8192}" \
      ARMS="base b:base b:env:STRATA_QSA_SELECT_V2=1 b:env:STRATA_QSA_TILED=1 b:env:STRATA_DEFAULTS=026 base" \
        bash "$REPO/bench-models/bench-strata-tuning-ab.sh" ;;
    inkling)
      # strata-poly (Inkling 2 Mini): AVX-VNNI CPU experts, HD256 XOR decode attention, DFlash2 trio
      ENGINE="$LEAN/build/strata-poly" ENGINE_B="$MAIN/strata-poly" SRC_CFG="$LEAN/polystrata-inkling2-iq3s-256k.json" \
      PP_SIZES="${PP_SIZES:-2048,8192}" \
      ARMS="base b:base b:env:STRATA_POLY_CPU_IQ8=1 b:env:STRATA_POLY_FDEC_XOR=1 b:env:STRATA_POLY_DF2_PDL=1,STRATA_POLY_DF2_EARLY_COMMIT=1,STRATA_POLY_DF2_FUSED_TOPK=1 base" \
        bash "$REPO/bench-models/bench-strata-tuning-ab.sh" ;;
  esac
done
