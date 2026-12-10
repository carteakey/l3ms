#!/usr/bin/env bash
# bench-inkling-main-rollbacks.sh - 2026-12-10: upstream main (94c421f4c) turned its CUDA opt-ins into
# defaults with =0 rollbacks, so "env:X=1" arms on main were no-ops. This ladder rolls each one back on
# main for Inkling 2 Mini to find where main's +6% decode over polystrata-lean comes from, with
# everything off at once as the "does it fall back to lean" check. Lean first and last.
set -uo pipefail
REPO="$(cd -- "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LEAN="$REPO/vendor/polystrata-lean"
ALL0="STRATA_POLY_ASYNC_RETURN=0,STRATA_POLY_BELL_MULTI=0,STRATA_POLY_CPU_IQ8=0,STRATA_POLY_FDEC_XOR=0,STRATA_POLY_MOE_FUSED=0,STRATA_POLY_DF2_EARLY_COMMIT=0,STRATA_POLY_DF2_FUSED_TOPK=0,STRATA_POLY_TRIM_STACK=0,STRATA_POLY_GR_FAST=0,STRATA_POLY_GR_FUSED=0,STRATA_POLY_DENSE_TC=0,STRATA_POLY_GDN_PROMPT=0"
arms="base b:base"
for x in ASYNC_RETURN BELL_MULTI CPU_IQ8 FDEC_XOR MOE_FUSED DF2_EARLY_COMMIT TRIM_STACK DENSE_TC; do arms="$arms b:env:STRATA_POLY_$x=0"; done
arms="$arms b:env:$ALL0 b:base base"
trap 'systemctl --user start llama-swap.service' EXIT
systemctl --user stop llama-swap.service; sleep 5
ENGINE="$LEAN/build/strata-poly" ENGINE_B="$REPO/vendor/polystrata-main/build-cuda/strata-poly" \
  SRC_CFG="$LEAN/polystrata-inkling2-iq3s-256k.json" PP_SIZES="${PP_SIZES:-2048}" ARMS="$arms" \
  bash "$REPO/bench-models/bench-strata-tuning-ab.sh"
