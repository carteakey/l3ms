#!/usr/bin/env bash
# bench-inkling-main-confirm.sh - 2026-12-10 follow-up to bench-inkling-main-rollbacks.sh: every promoted
# default off at once (does main fall back to lean?), plus ASYNC_RETURN=0 (only arm that restored pp2k)
# and BELL_MULTI=0 (largest single decode drop) repeated.
set -uo pipefail
REPO="$(cd -- "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LEAN="$REPO/vendor/polystrata-lean"
ALL0="env:STRATA_POLY_ASYNC_RETURN=0,STRATA_POLY_BELL_MULTI=0,STRATA_POLY_CPU_IQ8=0,STRATA_POLY_FDEC_XOR=0,STRATA_POLY_MOE_FUSED=0,STRATA_POLY_DF2_EARLY_COMMIT=0,STRATA_POLY_DF2_FUSED_TOPK=0,STRATA_POLY_TRIM_STACK=0,STRATA_POLY_GR_FAST=0,STRATA_POLY_GR_FUSED=0,STRATA_POLY_DENSE_TC=0,STRATA_POLY_GDN_PROMPT=0"
arms="base b:base b:$ALL0 b:env:STRATA_POLY_ASYNC_RETURN=0 b:env:STRATA_POLY_BELL_MULTI=0 b:$ALL0 b:env:STRATA_POLY_ASYNC_RETURN=0 b:env:STRATA_POLY_BELL_MULTI=0 b:base base"
trap 'systemctl --user start llama-swap.service' EXIT
systemctl --user stop llama-swap.service; sleep 5
ENGINE="$LEAN/build/strata-poly" ENGINE_B="$REPO/vendor/polystrata-main/build-cuda/strata-poly" \
  SRC_CFG="$LEAN/polystrata-inkling2-iq3s-256k.json" PP_SIZES="${PP_SIZES:-2048}" ARMS="$arms" \
  bash "$REPO/bench-models/bench-strata-tuning-ab.sh"
