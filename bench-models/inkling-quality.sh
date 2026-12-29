#!/usr/bin/env bash
# inkling-quality.sh ARM [CHUNKS] - teacher-forced logits for Inkling 2 Mini (served GSQ-RCO IQ3_S) from
# poly_logits_dump: 512-token prompt, then 256 tokens fed one at a time, a full-vocab row each
# (DIR/decode_logits.f32). Compare builds with inkling-quality.py (full-vocab KLD + top-1).
#   lean | lean2         served polystrata-lean (lean2 = rerun, the noise floor)
#   main | main2         upstream main with its promoted CUDA defaults
#   mainall0             main with every promoted default rolled back (=0)
#   mainasync0           main with STRATA_POLY_ASYNC_RETURN=0 (the planned served setting)
# Chunks: /mnt/dev/kld-tmp/inkling/c{0..3}.{prompt,decode}. require_router_down stops llama-swap for
# the run and restores it on exit (bench-env.sh, issue #52); every chunk re-takes the heavy slot.
set -uo pipefail
ARM="${1:?arm}"; CHUNKS="${2:-0 1 2 3}"
REPO="$(cd -- "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
source "$REPO/bench-models/bench-env.sh"
TARGET_PROFILE="${PROFILE_ID:-inkling-2-mini}"
eval "$(python3 "$REPO/maintenance/profile_resolver.py" --root "$REPO" --profile "$TARGET_PROFILE" --format shell)"
ENGINE_BUILD="$(bench_engine_build "$RESOLVED_EXE_PATH")"
if [ "${RESOLVE_ONLY:-0}" = "1" ]; then
  printf 'arm=%s\n' "$ARM"
  printf 'profile=%s\n' "$RESOLVED_PROFILE_ID"
  printf 'signature=%s\n' "$RESOLVED_SIGNATURE"
  printf 'engine_build=%s\n' "$ENGINE_BUILD"
  printf 'config=%s\n' "$RESOLVED_CONFIG_CANON"
  printf 'exe=%s\n' "$RESOLVED_EXE_PATH"
  exit 0
fi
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
  # STRATA_ROUTE_TAIL_SKIP ladder on the served lean build (route tail skip = upstream --turbo's mechanism):
  # lean0 = served, off (the reference); ts7 = skip a missed expert ranked >=7 every token of the call
  # (upstream --turbo); ts6 = rank >=6, all visits (upstream --turbo-max, the bigger quality bill).
  lean0)      BIN="$LEAN"; export STRATA_ROUTE_TAIL_SKIP=0 ;;
  ts7)        BIN="$LEAN"; export STRATA_ROUTE_TAIL_SKIP=7 ;;
  ts6)        BIN="$LEAN"; export STRATA_ROUTE_TAIL_SKIP=6 ;;
  # Which promoted arithmetic path moves the distribution? Each on top of the planned ASYNC_RETURN=0.
  async0iq8off) BIN="$MAIN"; EXTRA=(--format raw --no-loop-bf16); export STRATA_POLY_ASYNC_RETURN=0 STRATA_POLY_CPU_IQ8=0 ;;
  async0xoroff) BIN="$MAIN"; EXTRA=(--format raw --no-loop-bf16); export STRATA_POLY_ASYNC_RETURN=0 STRATA_POLY_FDEC_XOR=0 ;;
  async0moeoff) BIN="$MAIN"; EXTRA=(--format raw --no-loop-bf16); export STRATA_POLY_ASYNC_RETURN=0 STRATA_POLY_MOE_FUSED=0 ;;
  # Current served polystrata-lean vs adastrata develop (both support --format raw --loop-bf16)
  served1|served2)   BIN="$LEAN"; EXTRA=(--format raw --loop-bf16 --lock-experts --threads 12); export STRATA_FORCE_BLOCK_DRAFT=1 STRATA_POLY_ASYNC_RETURN=0 ;;
  develop1|develop2) BIN="${ADA_BIN:-$REPO/vendor/adastrata-integration/build/poly_logits_dump}"; EXTRA=(--format raw --loop-bf16 --lock-experts --threads 12); export STRATA_FORCE_BLOCK_DRAFT=1 STRATA_POLY_ASYNC_RETURN=0 ;;
  *) echo "unknown arm $ARM"; exit 2 ;;
esac
[ -x "$BIN" ] || { echo "missing $BIN"; exit 1; }
require_router_down || exit 1
FP_FILE="$K/$ARM/fingerprint.json"
bench_profile_fingerprint "$RESOLVED_PROFILE_ID" "$FP_FILE" "$REPO"
for c in $CHUNKS; do
  # One shared heavy-job slot per chunk: lock + MemAvailable + GPU owner (bench-env.sh, issue #42).
  # The first chunk takes the lock (held until this script exits); later chunks re-check RAM only.
  require_heavy_slot || { echo "abort: heavy-slot gate refused"; exit 1; }
  avail="$(bench_mem_available_mib)"
  out="$K/$ARM/c$c"; mkdir -p "$out"
  echo "== $ARM c$c (avail $avail MiB)"
  LD_LIBRARY_PATH=/opt/cuda/lib64 taskset -c 0-11 "$BIN" "$MODEL" --tokens-file "$K/c$c.prompt" --decode "@$K/c$c.decode" \
    --out "$out" --vocab 200058 --kv fp8 --max-context 2048 --prompt-batch 2048 "${EXTRA[@]}" \
    > "$out/run.log" 2>&1 || { echo "   FAILED"; tail -5 "$out/run.log"; exit 1; }
  ls -la "$out/decode_logits.f32" | awk '{print "   " $5 " bytes"}'
done
if [ "${SCORE:-0}" = "1" ]; then
  SCORE_PY="${PY:-$REPO/.venv-comfy/bin/python}"
  [ -x "$SCORE_PY" ] || SCORE_PY=python3
  "$SCORE_PY" "$REPO/bench-models/inkling-quality.py" --ref "${REF_ARM:-lean}" "$ARM" \
    --profile "$RESOLVED_PROFILE_ID" --profile-arm "$ARM" \
    --profile-signature "$RESOLVED_SIGNATURE" \
    ${ENGINE_BUILD:+--engine-build "$ENGINE_BUILD"} \
    --fingerprint-file "$FP_FILE" \
    ${SCORE_OUT:+--out "$SCORE_OUT"}
fi
