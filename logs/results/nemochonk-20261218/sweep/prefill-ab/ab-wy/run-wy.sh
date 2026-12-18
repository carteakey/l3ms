#!/usr/bin/env bash
# STRATA_NC_GDP_WY_MIN_T A/B: does the chunked WY prefill kernel beat the register warp scan on Ada?
# Bracketed: control (WY at T>=32), candidate (99999 = never WY), control, candidate, then the 512
# plumbing arm (should reproduce control). Warm passes only (--repeats 3, read pass 2/3).
set -uo pipefail
cd "$(dirname "$0")/../../../../../.." || exit 1
R=$PWD
BIN=$R/vendor/strata-nemochonk-ab/src-pre/build-pre/strata-nemochonk
OUT=$R/logs/results/nemochonk-20261218/sweep/prefill-ab/ab-wy
MODEL=/mnt/media/models
EPROF=$R/logs/results/nemochonk-20261218/nemochonk-calibrated.eprof

base_env=(NC_RAW_MMAP_EXPERTS=1 NC_GPU_RAW_CONVERT=1 NC_VRAM_TRIM=1 NC_DEVICE_ROUTE=1
          NC_EVICT_DENSE_CACHE=1 STRATA_PCIE_COLD_PREFILL=0 NC_CPU_THREADS_PREFILL=16)

arm() { # tag chunk wy_min pp
  local tag=$1 chunk=$2 wy=$3 pp=$4
  local log=$OUT/wy-$tag-c$chunk-$(date +%H%M%S).log
  local envs=("${base_env[@]}")
  [ "$wy" != "unset" ] && envs+=(STRATA_NC_GDP_WY_MIN_T=$wy)
  echo "=== $tag chunk=$chunk wy=$wy :: $log"
  flock -n 8 || { echo "ERROR: another bench holds the GPU lock" >&2; exit 1; }
  env "${envs[@]}" "$BIN" --model "$MODEL" --ctx 8192 --cpu-threads 10 --cuda-graph 1 \
      --vram-reserve-gb 0.375 --expert-profile "$EPROF" --promote 3 \
      --chunk "$chunk" --bench --pp "$pp" --tg 64 --repeats 3 >"$log" 2>&1
  grep -E "STRATA_NC_GDP_WY_MIN_T|Loaded in|^\| Base" "$log" | tail -5
}

exec 8>/tmp/inference-hillclimb.lock
# Round A: chunk 512 (T per step = 512) pp512,2048
arm ctl-a   512 unset   512,2048
arm cand-a  512 99999   512,2048
arm ctl-b   512 unset   512,2048
arm cand-b  512 99999   512,2048
arm plumb   512 512     512,2048
arm ctl-c   512 unset   512,2048
# Round B: chunk 1024 (T per step = 1024) pp2048
arm ctl-d   1024 unset  2048
arm cand-d  1024 99999  2048
arm ctl-e   1024 unset  2048
echo "ALL ARMS DONE"
