#!/usr/bin/env bash
# bench-lean-v2-ab.sh - 2026-12-10: served polystrata-lean (poly.6 base) vs the re-slice polystrata-lean-v2
# (upstream main + our two patches + Metal/SYCL prune), paired on both lean tiers, then the v2 Inkling
# quality arm. Stops llama-swap for the run and starts it again at the end, whatever happens.
set -uo pipefail
REPO="$(cd -- "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LEAN="$REPO/vendor/polystrata-lean"; V2="$REPO/vendor/polystrata-lean-v2/build"; AB="$REPO/bench-models/bench-strata-tuning-ab.sh"
trap 'systemctl --user start llama-swap.service' EXIT
systemctl --user stop llama-swap.service; sleep 5
ENGINE="$LEAN/build/strata" ENGINE_B="$V2/strata" SRC_CFG="$LEAN/strata-ud-iq2_xs-ple_q8.json" \
  PP_SIZES="${PP_SIZES:-2048,8192}" ARMS="base b:base base b:base" bash "$AB"
ENGINE="$LEAN/build/strata-poly" ENGINE_B="$V2/strata-poly" SRC_CFG="$LEAN/polystrata-inkling2-iq3s-256k.json" \
  PP_SIZES="${PP_SIZES:-2048,8192}" ARMS="base b:env:STRATA_POLY_ASYNC_RETURN=0 base b:env:STRATA_POLY_ASYNC_RETURN=0" bash "$AB"
bash "$REPO/bench-models/inkling-quality.sh" v2async0 || exit 1
"$REPO/.venv-comfy/bin/python" "$REPO/bench-models/inkling-quality.py" --ref lean lean2 mainasync0 v2async0 \
  --out "$REPO/logs/results/inkling-quality-20261210/kld.jsonl"
