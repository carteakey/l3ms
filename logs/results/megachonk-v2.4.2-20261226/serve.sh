#!/usr/bin/env bash
# Launch NemoChonk 95B-A7B on MegaChonk (carteakey/megachonk, branch megachonk-v2.1.0-ada): V3sr/chonk.cpp v2.1.0
# on llama.cpp 80ca635e, plus our partial CUDA_Host pinning, mixed-group streaming prefill, chat parser,
# checkpoint before the last user message, idle CPU fix, DFlash 2 port and CUDA cherry-picks.
# Back to the v2.0.0 build (5355c51): NEMOCHONK_ENGINE=vendor/llama.cpp-chonk, or change ENGINE below.
#
# Automatic B1-fixed partial CUDA_Host pinning (--load-mode auto) is selected
# whenever MemAvailable < NEMOCHONK_PIN_MIN_MIB (default 55000 MiB, i.e. all 64 GB
# hosts). It pins as many routed MoE layers into CUDA_Host (in_graph=1) as fit
# under the unified RAM budget while keeping >= LLAMA_MOE_PIN_RESERVE_MIB free
# (default 6144 MiB; +3300 MiB = 9444 MiB when --mmproj is active). It refuses to
# start unless all 28 layers fit; only NEMOCHONK_FORCE_PIN_LAYERS allows fewer, with the
# rest served over OS page cache (LLAMA_MOE_CACHE_DIRECT_IO=0).
#
# NEMOCHONK_FORCE_PIN_LAYERS=1..28 overrides automatic sizing to cap CUDA_Host
# pinning to an exact layer count.
#
# Evidence: logs/results/megachonk-v20-20261221/
#   4,088-pos KLD 0.002763 +/- 0.000109 / 98.043 +/- 0.217% top-1 vs llama.cpp f16
#   (identical to 6 decimals in full-pin and B1-fixed 24/28 partial-pin).
#   128K -ub 2048 (--moe-cache-fit -fitt 512, BORROW=0): 29.3 s startup,
#   671.8 t/s pp4096, 791.5 t/s pp16k, 42.33 t/s steady decode (44.25 t/s peak).
#   128K Vision (--mmproj-on-demand, -fitt 768): 2.18 s per 512px PNG, 39.55 t/s decode.
set -euo pipefail

ROOT="${L3MS_ROOT:-$(cd "$(dirname "$0")/.." && pwd)}"
ENGINE="$ROOT/${NEMOCHONK_ENGINE:-vendor/llama.cpp-chonk-v21}"
BIN="$ENGINE/build/bin/llama-server"
export LD_LIBRARY_PATH="$ENGINE/build/bin:${LD_LIBRARY_PATH:-}"
MIN_MIB="${NEMOCHONK_PIN_MIN_MIB:-55000}"
RESERVE_MIB="${LLAMA_MOE_PIN_RESERVE_MIB:-6144}"
BASE_RESERVE_MIB="$RESERVE_MIB"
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

# Says what is short and what uses the RAM. Under llama-swap the client gets the text too, through
# refuse-start-server.py; run by hand or from a benchmark, this only prints it and exits 1.
refuse_start() {
  local msg top port="" prev="" arg
  gib() { awk -v m="$1" 'BEGIN {printf "%.1f", m/1024}'; }
  # Private memory per program name (RssAnon), largest three.
  # Read through cat: awk stops if a program exits while its file is being read.
  top=$({ cat /proc/[0-9]*/status 2>/dev/null || true; } | awk '/^Name:/ {n=$2} /^RssAnon:/ {a[n]+=$2; c[n]++}
      END {for (n in a) printf "%d\t%s %.1f GiB (%d)\n", a[n], n, a[n]/1048576, c[n]}' \
    | sort -rn | awk -F'\t' 'NR<=3 {printf "%s%s", (NR>1 ? ", " : ""), $2}') || true
  msg="NemoChonk did not start: not enough free RAM. It needs $(gib "$need") GiB free and $(gib "$avail") GiB is free, so free $(gib $(( need - avail + 52 ))) GiB more."
  if (( RESERVE_MIB > BASE_RESERVE_MIB && avail >= need - (RESERVE_MIB - BASE_RESERVE_MIB) )); then
    msg+=" The text-only model nemochonk-95b-a7b would fit now."
  fi
  msg+=" Biggest users: ${top:-unknown}. To see what can be closed: maintenance/inference-mode.py status --need ${need} (in ${ROOT}). Then send the message again, or switch model."
  echo "[megachonk] NOT STARTED: $msg" >&2
  for arg in "$@"; do
    [[ "$prev" == --port ]] && port="$arg"
    prev="$arg"
  done
  if [[ -n "$port" && "$(ps -o comm= -p "$PPID")" == llama-swap ]]; then
    exec python3 "$ROOT/maintenance/refuse-start-server.py" --port "$port" --message "$msg"
  fi
  exit 1
}

# All 28 expert layers in RAM, or do not start: layers left on disk are reread for every reply.
# 28 x 1632 MiB + the reserve + 500 MiB, because free RAM dips by up to 420 MiB before the engine reads it.
# Waits up to 10 s, since the model that was just unloaded may still be giving its RAM back.
# NEMOCHONK_FORCE_PIN_LAYERS skips this check.
need=$(( 28 * 1632 + RESERVE_MIB + 500 ))
mem_available() { awk '/^MemAvailable:/ {print int($2/1024)}' /proc/meminfo; }
avail=$(mem_available)
if [[ -z "$FORCE_PIN_LAYERS" ]]; then
  for _ in {1..10}; do
    (( avail >= need )) && break
    sleep 1
    avail=$(mem_available)
  done
  if (( avail < need )); then
    refuse_start "$@"
  fi
fi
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
# Off: with 1 the engine keeps old CUDA graphs for 10 minutes instead of 10 seconds. GPU memory
# then climbs during long replies until the server aborts (out of memory near 5,000 tokens, 2026-12-23).
export LLAMA_CHONK_GRAPH_CACHE="${LLAMA_CHONK_GRAPH_CACHE:-0}"
export LLAMA_MOE_CACHE_FILL_CTAS=4
export LLAMA_MOE_CACHE_MAX_IN_GRAPH=8
export LLAMA_MOE_CACHE_BORROW="${LLAMA_MOE_CACHE_BORROW:-0}"
export LLAMA_MOE_PREFILL_STREAM=1
export LLAMA_MOE_PREFILL_STREAM_SELECTIVE=1
export LLAMA_MOE_PREFILL_STREAM_LOOKAHEAD=1
# Single 513-slot staging bank. Without it streaming prefill needs ~1,350 slots in one
# group and always falls back on 12 GB. +23-29% pp4k-pp41k, same KLD:
# docs/nemochonk/V21-20261221.md. Set to 0 to turn off.
export LLAMA_MOE_PREFILL_STAGE_OVERLAP="${LLAMA_MOE_PREFILL_STAGE_OVERLAP:-1}"
# NemoChonk chat parser: fixes tool_choice=none and tools combined with a JSON schema.
export LLAMA_NEMOCHONK_PARSER="${LLAMA_NEMOCHONK_PARSER:-1}"
export LLAMA_MOE_CACHE_WARMUP=1
export LLAMA_MOE_CACHE_DIRECT_IO=0
export LLAMA_MOE_PIN_RESERVE_MIB="$RESERVE_MIB"
if [[ -n "$FORCE_PIN_LAYERS" ]]; then
  export LLAMA_MOE_PIN_LAYERS="$FORCE_PIN_LAYERS"
fi
export LLAMA_MOE_CACHE_STATS=1
# CPU/PCIe miss split, text only: the CPU computes half of the missing experts straight from
# RAM while PCIe copies the other half. +18% writing on short prompts, less on long ones. Uses
# approximate CPU math: KLD 0.003257 against 0.003019 without (limit 0.013), 122K recall 8/8.
# Not tested with images. NEMOCHONK_CPU_SPLIT=0 turns it off, another value sets the CPU share.
# docs/nemochonk-95b-a7b-internal.md section 5.6
cpu_split="${NEMOCHONK_CPU_SPLIT:-0.5}"
if [[ " $* " == *" --mmproj "* ]] || [[ " $* " == *" -mm "* ]]; then
  cpu_split="${NEMOCHONK_CPU_SPLIT_VISION:-0}"  # private copy: lets the picture version use the split
fi
if [[ "$cpu_split" != 0 ]]; then
  export LLAMA_CHONK_CPU_COLD_MISS=1
  # 4 threads: about as fast as 6 and faster than the default 10. They sleep while idle (engine commit 5355c51).
  export LLAMA_CHONK_CPU_COLD_THREADS="${LLAMA_CHONK_CPU_COLD_THREADS:-4}"
  # Not tied to fixed cores: with sleeping threads, fixed cores wrote slower (42.8 against 45.2 t/s).
  export LLAMA_CHONK_CPU_COLD_PIN=0
  export LLAMA_CHONK_CPU_COLD_ALLOW_APPROX=1
  export LLAMA_CHONK_CPU_COLD_MAX_PER_LAYER=10
  export LLAMA_CHONK_CPU_COLD_MAX_ROWS=1
  export LLAMA_CHONK_CPU_COLD_MAX_CRF=1000
  export CHONK_DUAL_PIPE_CPU_FRAC="$cpu_split"
fi
echo "[megachonk] cpu-split=${cpu_split}" >&2
# --no-chat-input-special keeps control text such as [INST] inside user messages and tool
# results as plain text. Pass --chat-input-special to turn it back on.
export CHONK_PIN_BUDGET_GIB="${CHONK_PIN_BUDGET_GIB:-64}" CHONK_MM_SMALL_K="${CHONK_MM_SMALL_K:-1}"
exec "$BIN" --load-mode "$mode" --no-chat-input-special "$@"
