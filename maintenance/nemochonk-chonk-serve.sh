#!/usr/bin/env bash
# Launch NemoChonk 95B-A7B on MegaChonk (carteakey/megachonk @ megachonk-ada:
# V3sr/chonk.cpp v1.2.2 + upstream llama.cpp CUDA/NemoChonk cherry-picks
# #35314/#34768/#33995/#34667/#35176/#35206/#35356/#35301 + RAM-safe partial
# CUDA_Host MoE layer pinning + split-graph compute-buffer borrowing & streaming prefill).
#
# NEMOCHONK_FORCE_PIN_LAYERS=1..28 overrides the MemAvailable check, forces
# --load-mode auto, and caps CUDA_Host pinning to that many routed MoE layers.
# The main 128K profile uses 24; vision and other callers retain the automatic policy.
#
# Full-pin mode (--load-mode none) is selected when MemAvailable >= NEMOCHONK_PIN_MIN_MIB
# (default 52000 MiB): pins all 28/28 routed MoE layers + token_embd (zero post-load SSD
# faults), 19 perm (1,444 slots) + 9 borrowed (631 slots) = 2,075 MoE cache slots, and
# streaming prefill -> 27.8 s boot, 51.6 t/s steady (54.4 t/s peak), 1,210 t/s pp4096.
#
# When MemAvailable < NEMOCHONK_PIN_MIN_MIB, falls back to --load-mode auto with
# LLAMA_MOE_PIN_RESERVE_MIB (default 6144 MiB) and LLAMA_MOE_CACHE_DIRECT_IO=0:
# automatically pins as many MoE layers into CUDA_Host (in_graph=1) as fit while
# keeping >= 6 GiB host RAM free, with remaining layers served over OS page cache
# (39-43 t/s decode, 827 t/s pp4096 at 16/28 pinned instead of the 8 t/s O_DIRECT cliff).
#
# Evidence: logs/results/nemochonk-kld-20261221-megachonk/ (6K recipe)
#   4,088-pos KLD 0.002763 / 98.043% top-1 vs llama.cpp f16 (identical in full & partial pin).
#   logs/results/nemochonk-kld-20261221-megachonk-128k/ (128K candidate)
#   4,094-pos KLD 0.002889 / 98.290% top-1; clean vendor binary reproduced exactly.
set -euo pipefail

ROOT="${L3MS_ROOT:-$(cd "$(dirname "$0")/.." && pwd)}"
BIN="$ROOT/vendor/llama.cpp-chonk/build/bin/llama-server"
MIN_MIB="${NEMOCHONK_PIN_MIN_MIB:-52000}"
RESERVE_MIB="${LLAMA_MOE_PIN_RESERVE_MIB:-6144}"
FORCE_PIN_LAYERS="${NEMOCHONK_FORCE_PIN_LAYERS:-}"
if [[ -n "$FORCE_PIN_LAYERS" ]] && [[ ! "$FORCE_PIN_LAYERS" =~ ^([1-9]|1[0-9]|2[0-8])$ ]]; then
  echo "[megachonk] NEMOCHONK_FORCE_PIN_LAYERS must be an integer from 1 to 28 (got '${FORCE_PIN_LAYERS}')" >&2
  exit 2
fi

# Budget +3300 MiB when --mmproj is active (3.14 GiB BF16 vision encoder on CPU)
# so 64 GB hosts keep >= 6 GiB free RAM instead of spilling experts or halting.
if [[ " $* " == *" --mmproj "* ]] || [[ " $* " == *" -mm "* ]]; then
  MIN_MIB=$(( MIN_MIB + 3300 ))
  RESERVE_MIB=$(( RESERVE_MIB + 3300 ))
fi

avail=$(awk '/^MemAvailable:/ {print int($2/1024)}' /proc/meminfo)
if [[ -n "$FORCE_PIN_LAYERS" ]]; then
  mode=auto
  echo "[megachonk] forced partial CUDA_Host pin: layers=${FORCE_PIN_LAYERS}/28 reserve=${RESERVE_MIB} MiB (MemAvailable check overridden)" >&2
elif (( avail >= MIN_MIB )); then
  mode=none
else
  mode=auto
  echo "[megachonk] MemAvailable ${avail} MiB < ${MIN_MIB} MiB: using --load-mode auto (partial CUDA_Host pin, reserve=${RESERVE_MIB} MiB)" >&2
fi
echo "[megachonk] load-mode=${mode} avail=${avail} MiB reserve=${RESERVE_MIB} MiB pin-layers=${FORCE_PIN_LAYERS:-auto}" >&2

export LLAMA_NEMOCHONK_GDP3=compact
export LLAMA_NEMOCHONK_MOE_PREFETCH=1
export LLAMA_CHONK_MOE_PREFETCH=1
export LLAMA_CHONK_GRAPH_CACHE=1
export LLAMA_MOE_CACHE_FILL_CTAS=4
export LLAMA_MOE_CACHE_MAX_IN_GRAPH=8
export LLAMA_MOE_CACHE_BORROW=1
export LLAMA_MOE_PREFILL_STREAM=1
export LLAMA_MOE_PREFILL_STREAM_SELECTIVE=1
export LLAMA_MOE_PREFILL_STREAM_LOOKAHEAD=1
export LLAMA_MOE_CACHE_WARMUP=1
export LLAMA_MOE_CACHE_DIRECT_IO=0
export LLAMA_MOE_PIN_RESERVE_MIB="$RESERVE_MIB"
if [[ -n "$FORCE_PIN_LAYERS" ]]; then
  export LLAMA_MOE_PIN_LAYERS="$FORCE_PIN_LAYERS"
fi
export LLAMA_MOE_CACHE_STATS=1
exec "$BIN" --load-mode "$mode" "$@"
