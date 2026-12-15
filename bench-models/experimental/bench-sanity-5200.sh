#!/usr/bin/env bash
# bench-sanity-5200.sh - 2026-12-09: served-config sanity at DDR5-5200 (documented tier speeds are
# 5600 numbers) plus a second, reversed-order Inkling lean-vs-upstream-main pair.
# require_router_down (bench-env.sh) stops llama-swap for the run and restores it on exit,
# whatever happens, and only when it was active.
set -uo pipefail
REPO="$(cd -- "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
LEAN="$REPO/vendor/polystrata-lean"; Q4="$REPO/vendor/strata-q4"; MAIN="$REPO/vendor/polystrata-main/build-cuda"
AB="$REPO/bench-models/bench-strata-tuning-ab.sh"
source "$REPO/bench-models/bench-env.sh"
require_router_down || exit 1
PP="${PP_SIZES:-2048,8192}"
ENGINE="$LEAN/build/strata" SRC_CFG="$LEAN/strata-ud-iq2_xs-ple_q8.json" PROFILE=qwen38-flash-next-plat \
  PP_SIZES="$PP" ARMS="base" bash "$AB"
ENGINE="$Q4/strata" SRV_PY="$Q4/serve/server.py" SRC_CFG="$Q4/strata-qwen4-35b-a3b.json" PROFILE=qwen4-35b-a3b \
  PP_SIZES="$PP" ARMS="base" bash "$AB"
ENGINE="$LEAN/build/strata-poly" ENGINE_B="$MAIN/strata-poly" SRC_CFG="$LEAN/polystrata-inkling2-iq3s-256k.json" \
  PROFILE=inkling-2-mini PP_SIZES="$PP" ARMS="b:base base b:base base" bash "$AB"
