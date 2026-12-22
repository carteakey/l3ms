#!/usr/bin/env bash
# CUDA op tests, gates off and on.
NB=$(cd "$(dirname "$0")/../combined/build/bin" && pwd); export LD_LIBRARY_PATH=$NB
OUT=/home/kchauhan/repos/l3ms/logs/results/megachonk-v21-20261221/ops; mkdir -p "$OUT"
t() { local n=$1 op=$2; shift 2
  env "$@" timeout 900 "$NB/test-backend-ops" test -b CUDA0 -o "$op" > "$OUT/$n.log" 2>&1; local rc=$?
  echo "$n rc=$rc :: $(grep -aE 'tests passed|Backend CUDA0:' "$OUT/$n.log" | tr '\n' ' ') fails=$(grep -ac 'FAIL' "$OUT/$n.log")"; }
t relu_off CLAMPED_RELU2
t relu_on CLAMPED_RELU2 LLAMA_CHONK_FUSED_CLAMPED_RELU2=1
t fa_off FLASH_ATTN_EXT
t fa_ncols1 FLASH_ATTN_EXT LLAMA_CHONK_SPARSE_NCOLS1=1
t fa_minkv FLASH_ATTN_EXT LLAMA_CHONK_SPARSE_MIN_KV=4096
t fa_both FLASH_ATTN_EXT LLAMA_CHONK_SPARSE_NCOLS1=1 LLAMA_CHONK_SPARSE_MIN_KV=4096
t mm_off MUL_MAT_ID
t mm_wide MUL_MAT_ID LLAMA_CHONK_WIDE_MXFP4=1
