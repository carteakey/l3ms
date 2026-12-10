#!/usr/bin/env bash
# inkling-quality.sh ARM [CHUNKS] - teacher-forced logits for Inkling 2 Mini (served GSQ-RCO IQ3_S) from
# poly_logits_dump: 512-token prompt, then 256 tokens fed one at a time, a full-vocab row each
# (DIR/decode_logits.f32). Compare builds with inkling-quality.py (full-vocab KLD + top-1).
#   lean | lean2         served polystrata-lean (lean2 = rerun, the noise floor)
#   main | main2         upstream main with its promoted CUDA defaults
#   mainall0             main with every promoted default rolled back (=0)
#   mainasync0           main with STRATA_POLY_ASYNC_RETURN=0 (the planned served setting)
# Chunks: /mnt/dev/kld-tmp/inkling/c{0..3}.{prompt,decode}. The router must be stopped. 2026-12-10.
set -uo pipefail
ARM="${1:?arm}"; CHUNKS="${2:-0 1 2 3}"
REPO="$(cd -- "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
K=/mnt/dev/kld-tmp/inkling
MODEL=/mnt/dev/models/ISTA-DASLab/Inkling-2-Mini-GSQ-RCO-GGUF/Inkling-2-Mini-GSQ-RCO-IQ3_S.gguf
LEAN="$REPO/vendor/polystrata-lean/build/poly_logits_dump"; MAIN="$REPO/vendor/polystrata-main/build-cuda/poly_logits_dump"
# Served env (polystrata-inkling2-iq3s-256k.json) minus server-only switches. Loop controllers stay F32 in
# every arm: lean's dumper has no --loop-bf16 (serving uses BF16 in both builds alike).
export STRATA_PREFILL_NVFP4=w4a8 STRATA_PREFILL_IQ1S=int8 STRATA_INK_FAST_CTRL=1 STRATA_INK_PRESTAGE=0
ALL0="STRATA_POLY_ASYNC_RETURN=0 STRATA_POLY_BELL_MULTI=0 STRATA_POLY_CPU_IQ8=0 STRATA_POLY_FDEC_XOR=0 STRATA_POLY_MOE_FUSED=0 STRATA_POLY_DF2_EARLY_COMMIT=0 STRATA_POLY_DF2_FUSED_TOPK=0 STRATA_POLY_TRIM_STACK=0 STRATA_POLY_GR_FAST=0 STRATA_POLY_GR_FUSED=0 STRATA_POLY_DENSE_TC=0 STRATA_POLY_GDN_PROMPT=0"
EXTRA=()
case "$ARM" in
  lean|lean2) BIN="$LEAN" ;;
  main|main2) BIN="$MAIN"; EXTRA=(--format raw --no-loop-bf16) ;;
  mainall0)   BIN="$MAIN"; EXTRA=(--format raw --no-loop-bf16); export $ALL0 ;;
  mainasync0) BIN="$MAIN"; EXTRA=(--format raw --no-loop-bf16); export STRATA_POLY_ASYNC_RETURN=0 ;;
  v2async0)   BIN="$REPO/vendor/polystrata-lean-v2/build/poly_logits_dump"; EXTRA=(--format raw --no-loop-bf16); export STRATA_POLY_ASYNC_RETURN=0 ;;
  # Which promoted arithmetic path moves the distribution? Each on top of the planned ASYNC_RETURN=0.
  async0iq8off) BIN="$MAIN"; EXTRA=(--format raw --no-loop-bf16); export STRATA_POLY_ASYNC_RETURN=0 STRATA_POLY_CPU_IQ8=0 ;;
  async0xoroff) BIN="$MAIN"; EXTRA=(--format raw --no-loop-bf16); export STRATA_POLY_ASYNC_RETURN=0 STRATA_POLY_FDEC_XOR=0 ;;
  async0moeoff) BIN="$MAIN"; EXTRA=(--format raw --no-loop-bf16); export STRATA_POLY_ASYNC_RETURN=0 STRATA_POLY_MOE_FUSED=0 ;;
  *) echo "unknown arm $ARM"; exit 2 ;;
esac
[ -x "$BIN" ] || { echo "missing $BIN"; exit 1; }
if systemctl --user is-active --quiet llama-swap.service; then echo "stop llama-swap.service first"; exit 1; fi
for c in $CHUNKS; do
  avail=$(awk '/MemAvailable/ {print int($2/1024)}' /proc/meminfo)
  [ "$avail" -ge "${MIN_AVAIL_MIB:-12000}" ] || { echo "abort: MemAvailable $avail MiB"; exit 1; }
  out="$K/$ARM/c$c"; mkdir -p "$out"
  echo "== $ARM c$c (avail $avail MiB)"
  LD_LIBRARY_PATH=/opt/cuda/lib64 taskset -c 0-11 "$BIN" "$MODEL" --tokens-file "$K/c$c.prompt" --decode "@$K/c$c.decode" \
    --out "$out" --vocab 200058 --kv fp8 --max-context 2048 --prompt-batch 2048 "${EXTRA[@]}" \
    > "$out/run.log" 2>&1 || { echo "   FAILED"; tail -5 "$out/run.log"; exit 1; }
  ls -la "$out/decode_logits.f32" | awk '{print "   " $5 " bytes"}'
done
