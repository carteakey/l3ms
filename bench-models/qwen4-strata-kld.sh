#!/usr/bin/env bash
# qwen4-strata-kld.sh ARM [CHUNKS] - does Strata preserve Qwen4-35B-A3B? Top-1 agreement with llama.cpp.
#
# Reference: llama-perplexity --kl-divergence-base on the matching GGUF with f16 K/V (llama.cpp b13148),
# which scores positions 512..1022 of each 1,024-token chunk. Strata cannot dump prompt logits from its
# native pack (batched prefill is mandatory there and the dump only covers the token path), so it reads
# the first 513 tokens of each chunk through the served prefill and is then forced along the remaining
# 511 with --spec-follow: drafting and verifying as in serving, emitting the reference's tokens instead
# of its own argmax. --window-hashes records each verify window's argmaxes: the engine's top-1 at every
# scored position, through the path that generates text. Full logits are not available on this pack
# (--dump-logits stays empty on the native path, and the Qwen4 engine refuses logprobs=), so the metric
# is top-1, not KLD.
#
# Arms resolve their engine binary, config, args, and env directly from llama-swap.yaml via
# maintenance/profile_resolver.py (conversation cache flags dropped):
#   served      -> currently served primary profile (PROFILE_ID, default: qwen4-35b-a3b)
#   q4-fallback -> explicit fallback Q4 profile (qwen4-35b-a3b-q4, Strata 0.1.74 + UD-Q4_K_XL + MTP)
#   det, kvfp16, nonorm, noadapt, sm89off, nocpushare, pleq4, exact -> ablations over PROFILE_ID
# Set RESOLVE_ONLY=1 to print the resolved profile contract and exit without running inference.
#
# Router must be stopped, and give the box room: each arm pins host memory (require_heavy_slot gate below).
# Rows: $D/kld.jsonl, scored by bench-models/qwen4-strata-kld.py. PROFILE=<llama-swap id> marks the arm that
# IS a served profile (the TUI's Model view shows its newest row); FLOOR=<reference vs itself> adds the floor.
set -euo pipefail
REPO="$(cd -- "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
source "$REPO/bench-models/bench-env.sh"

ARM="${1:?usage: qwen4-strata-kld.sh ARM [CHUNKS]}"
CHUNKS="${2:-8}"

case "$ARM" in
  q4-fallback|q4)
    TARGET_PROFILE="qwen4-35b-a3b-q4"
    ;;
  *)
    TARGET_PROFILE="${PROFILE_ID:-qwen4-35b-a3b}"
    ;;
esac

# Resolve engine binary, config, args, env, and signature directly from llama-swap.yaml.
eval "$(python3 "$REPO/maintenance/profile_resolver.py" --root "$REPO" --profile "$TARGET_PROFILE" --format shell)"
if [ "$RESOLVED_ENGINE_KIND" != "strata" ] || [ -z "$RESOLVED_CONFIG_PATH" ] || [ -z "$RESOLVED_EXE_PATH" ]; then
  echo "error: profile '$TARGET_PROFILE' did not resolve to a Strata config (kind=${RESOLVED_ENGINE_KIND:-none}, config=${RESOLVED_CONFIG_PATH:-missing})" >&2
  exit 1
fi

W="${W:-/mnt/dev/kld-tmp}"
D="${D:-$REPO/logs/results/qwen4-kld-${RESOLVED_PROFILE_ID}-$(date +%Y%m%d)}"
PY="$REPO/.venv-comfy/bin/python"
REF="$W/ref-llama-f16.kld"
N_CTX=1024
FIRST=$((N_CTX/2))

SERVED=()
i=0
while [ $i -lt ${#RESOLVED_ARGS[@]} ]; do
  case "${RESOLVED_ARGS[$i]}" in
    --conversation-cache-mib|--conversation-cache-slots|--conversation-cache-min-free-mib|--conversation-cache-min-tokens)
      i=$((i + 2))
      continue
      ;;
  esac
  SERVED+=("${RESOLVED_ARGS[$i]}")
  i=$((i + 1))
done
ENV=("${RESOLVED_ENV[@]}")

drop() {
  local f="$1" n="$2" o=() idx=0
  while [ $idx -lt ${#SERVED[@]} ]; do
    if [ "${SERVED[$idx]}" = "$f" ]; then
      idx=$((idx + n + 1))
    else
      o+=("${SERVED[$idx]}")
      idx=$((idx + 1))
    fi
  done
  SERVED=("${o[@]}")
}
set_arg() { drop "$1" 1; SERVED+=("$1" "$2"); }
noenv() {
  local o=() e
  for e in "${ENV[@]}"; do
    [[ "$e" == "$1="* ]] || o+=("$e")
  done
  ENV=("${o[@]}")
}

PLE_Q4=/mnt/dev/models/unsloth/Qwen4-35B-A3B-GGUF/UD-Q4_K_XL/Qwen4-35B-A3B-UD-Q4_K_XL-00002-of-00002.gguf
LABEL="strata-$ARM"
case "$ARM" in
  served)         ;;                                          # exact active profile resolved from llama-swap.yaml
  q4-fallback|q4) LABEL="strata-q4-fallback" ;;               # explicit fallback Q4 profile (qwen4-35b-a3b-q4)
  det)            SERVED+=(--deterministic) ;;                # missed experts on the GPU, not the CPU pool
  kvfp16)         set_arg --kv fp16 ;;                        # exact K/V instead of int8 K + rotated Q4_0 V
  nonorm)         noenv STRATA_GR_NORM_FAST ;;                # without STRATA_GR_NORM_FAST
  noadapt)        ENV+=(STRATA_ADAPT_FETCH=0) ;;              # the one default switch documented as not bit-exact
  sm89off)        ENV+=(STRATA_SM89_PERF=0) ;;                # all 17 default Ada speed switches off
  nocpushare)     ENV+=(STRATA_PREFILL_CPU_SHARE=0) ;;        # prompt experts all on the GPU (documented KL ~0.004-0.011)
  # Route tail skip (off in this fork since 3733343d; upstream default 7): the 2026-12-16 bracket gives
  # +31% decode on the Qwen3.8 plat tier, so the top-1 cost is what matters here.
  tail0)          ENV+=(STRATA_ROUTE_TAIL_SKIP=0) ;;
  tail6)          ENV+=(STRATA_ROUTE_TAIL_SKIP=6) ;;
  tail7)          ENV+=(STRATA_ROUTE_TAIL_SKIP=7) ;;
  pleq4)          set_arg --ple-gguf "$PLE_Q4" ;;             # the PLE table llama.cpp reads (Q4_K_XL shard 2, not Q8_0)
  exact)          noenv STRATA_GR_NORM_FAST
                  ENV+=(STRATA_SM89_PERF=0 STRATA_ADAPT_FETCH=0 STRATA_PREFILL_CPU_SHARE=0)
                  set_arg --kv fp16
                  SERVED+=(--deterministic)
                  set_arg --ple-gguf "$PLE_Q4" ;;
  *) echo "unknown arm $ARM" >&2; exit 1 ;;
esac
set_arg --max-context 2048
[ -n "${EXPERT_CACHE:-}" ] && set_arg --expert-cache "$EXPERT_CACHE"

RUN_CWD="${RESOLVED_CWD:-$(dirname "$RESOLVED_EXE_PATH")}"
RUN_LD_LIBRARY_PATH="${RESOLVED_LIB_DIRS:-$(dirname "$RESOLVED_EXE_PATH"):/opt/cuda/lib64}"
ENGINE_BUILD="$(bench_engine_build "$RESOLVED_EXE_PATH")"

if [ "${RESOLVE_ONLY:-0}" = "1" ]; then
  printf 'arm=%s\n' "$ARM"
  printf 'label=%s\n' "$LABEL"
  printf 'profile=%s\n' "$RESOLVED_PROFILE_ID"
  printf 'signature=%s\n' "$RESOLVED_SIGNATURE"
  printf 'engine_build=%s\n' "$ENGINE_BUILD"
  printf 'config=%s\n' "$RESOLVED_CONFIG_CANON"
  printf 'config_path=%s\n' "$RESOLVED_CONFIG_PATH"
  printf 'exe=%s\n' "$RESOLVED_EXE_PATH"
  printf 'cwd=%s\n' "$RUN_CWD"
  printf 'quant=%s\n' "$RESOLVED_QUANT"
  printf 'drafter=%s\n' "$RESOLVED_DRAFTER_KIND"
  printf 'env=%s\n' "${ENV[*]}"
  exit 0
fi

mkdir -p "$D"
# One shared heavy-job slot: exclusive lock (held until this script exits), MemAvailable >=
# MIN_AVAIL_MIB, and no foreign GPU compute process (bench-env.sh, issue #42).
require_heavy_slot || exit 1
DUMPS=()
for c in $(seq 0 $((CHUNKS-1))); do
  out="$W/strata-$ARM-c$c.hashes"
  tr ',' '\n' < "$W/chunk$c.tok" | head -n $((FIRST+1)) | paste -sd, > "$W/chunk$c.prompt"
  tr ',' '\n' < "$W/chunk$c.tok" | tail -n +$((FIRST+2)) | paste -sd, > "$W/chunk$c.follow"
  ( cd "$RUN_CWD" && env LD_LIBRARY_PATH="$RUN_LD_LIBRARY_PATH" "${ENV[@]}" \
      taskset -c 0-11 "$RESOLVED_EXE_PATH" "${SERVED[@]}" --tokens-file "$W/chunk$c.prompt" \
      --spec-follow "$W/chunk$c.follow" --max-new $((N_CTX-FIRST-1)) --window-hashes "$out" ) > "$D/strata-$ARM-c$c.log" 2>&1 \
    || { echo "chunk $c failed, see $D/strata-$ARM-c$c.log"; tail -5 "$D/strata-$ARM-c$c.log"; exit 1; }
  DUMPS+=("$out")
done
EXTRA_COMPARE=()
case "$ARM" in
  served|q4-fallback|q4)
    FP_FILE="$D/fingerprint-$ARM.json"
    bench_profile_fingerprint "$RESOLVED_PROFILE_ID" "$FP_FILE" "$REPO"
    EXTRA_COMPARE+=(--profile-signature "$RESOLVED_SIGNATURE" --fingerprint-file "$FP_FILE")
    ;;
  *)
    if [ -n "${PROFILE:-}" ]; then
      FP_FILE="$D/fingerprint-$ARM.json"
      bench_profile_fingerprint "$RESOLVED_PROFILE_ID" "$FP_FILE" "$REPO"
      EXTRA_COMPARE+=(--profile-signature "$RESOLVED_SIGNATURE" --fingerprint-file "$FP_FILE")
    fi
    ;;
esac
[ -n "$ENGINE_BUILD" ] && EXTRA_COMPARE+=(--engine-build "$ENGINE_BUILD")
"$PY" "$REPO/bench-models/qwen4-strata-kld.py" compare "$REF" "${DUMPS[@]}" --hashes \
  --label "$LABEL" --env "${ENV[*]}" --out "$D/kld.jsonl" \
  ${PROFILE:+--profile "$PROFILE"} ${FLOOR:+--floor "$FLOOR"} \
  "${EXTRA_COMPARE[@]}"
[ "${KEEP:-0}" = 1 ] || rm -f "${DUMPS[@]}"
