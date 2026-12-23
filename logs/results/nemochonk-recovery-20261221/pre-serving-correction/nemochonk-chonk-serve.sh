#!/usr/bin/env bash
# Launch NemoChonk 95B-A7B on chonk.cpp (llama.cpp + V3sr/chonk.cpp patches 01-06).
#
# --load-mode none pins all 44.6 GiB of routed experts in CUDA host memory, which is
# what makes decode 49 t/s and pp4096 855 t/s on the RTX 4070. It also leaves only
# 1-2 GiB of RAM free. So check MemAvailable first: if it is below
# NEMOCHONK_PIN_MIN_MIB (default 50000), start with --load-mode auto instead
# (pins about 61% of the experts, decode ~29.5 t/s, pp4096 ~659 t/s) and say so.
#
# Evidence: logs/results/nemochonk-20261218/chonk-ab/run3, run4 (KLD 0.0033, 97.99% top-1).
# All other arguments pass through to llama-server.
set -euo pipefail

ROOT="${L3MS_ROOT:-$(cd "$(dirname "$0")/.." && pwd)}"
BIN="$ROOT/vendor/llama.cpp-chonk/build/bin/llama-server"
MIN_MIB="${NEMOCHONK_PIN_MIN_MIB:-50000}"

avail=$(awk '/^MemAvailable:/ {print int($2/1024)}' /proc/meminfo)
if (( avail >= MIN_MIB )); then
  mode=none
else
  mode=auto
  echo "[nemochonk-chonk] MemAvailable ${avail} MiB < ${MIN_MIB} MiB: using --load-mode auto (slower decode, safe RAM)" >&2
fi
echo "[nemochonk-chonk] load-mode=${mode} avail=${avail} MiB" >&2

export LLAMA_NEMOCHONK_GDP3=compact
export LLAMA_NEMOCHONK_MOE_PREFETCH=1
exec "$BIN" --load-mode "$mode" "$@"
