#!/usr/bin/env bash
# Paired arms for the NemoChonk quality gate, all with ONE frozen expert profile so profile drift
# cannot confound the comparison (each arm copies the master and writes back to its own copy).
#   A  control config (all OMNI-V4 switches), frozen profile
#   B  same config again           -> same-config discordance band (McNemar null)
#   C  A minus NC_GPU_RAW_CONVERT  -> does the 7 us GPU raw->OCP converter change decisions?
set -uo pipefail
cd "$(dirname "$0")/../../../../../.." || exit 1
R=$PWD
MASTER=$R/logs/results/nemochonk-20261218/nemochonk-calibrated-20261218-postwy.eprof
W=/mnt/dev/kld-tmp/nemochonk
CTL=$R/logs/results/nemochonk-kld-20261218-omni4pre
export L3MS_GPU_ALLOW=hex CHUNKS=2
export CAND_SRC=$R/vendor/strata-nemochonk-ab/src-pre
export CAND_BIN=$R/vendor/strata-nemochonk-ab/src-pre/build-pre/strata-nemochonk
BASE_ENV="NC_RAW_MMAP_EXPERTS=1 NC_GPU_RAW_CONVERT=1 NC_VRAM_TRIM=1 NC_DEVICE_ROUTE=1 NC_EVICT_DENSE_CACHE=1"

arm() { # label env
  local label=$1 envblk=$2
  cp "$MASTER" "$W/eprof-arm.eprof"
  CAND_ARGS="--ctx 2048 --vram-reserve-gb 0.375 --cpu-threads 10 --cuda-graph 1 --expert-profile $W/eprof-arm.eprof --promote 3"
  echo "===== arm $label"
  CAND_ENV="$envblk" CAND_ARGS="$CAND_ARGS" LABEL=$label REUSE_FLOOR=$CTL \
    bash "$R/bench-models/nemochonk-kld.sh" 2 >"$W/gate-$label.log" 2>&1
  echo "exit=$? row:"; tail -1 "$R/logs/results/nemochonk-kld-20261218-$label/kld.jsonl" 2>/dev/null | cut -c1-200
}

arm omni4pre-A "$BASE_ENV"
arm omni4pre-B "$BASE_ENV"
arm omni4pre-rawconv0 "$BASE_ENV NC_GPU_RAW_CONVERT=0"
echo "GATE ARMS DONE"
