#!/usr/bin/env bash
# qwen4-strata-kld.sh ARM [CHUNKS] - does Strata preserve Qwen4-35B-A3B? Top-1 agreement with llama.cpp.
#
# Reference: llama-perplexity --kl-divergence-base on UD-Q4_K_XL with f16 K/V (llama.cpp b13148), which
# scores positions 512..1022 of each 1,024-token chunk. Strata cannot dump prompt logits from its native
# pack (batched prefill is mandatory there and the dump only covers the token path), so it reads the first
# 513 tokens of each chunk through the served prefill and is then forced along the remaining 511 with
# --spec-follow: drafting and verifying as in serving, emitting the reference's tokens instead of its own
# argmax. --window-hashes records each verify window's argmaxes: the engine's top-1 at every scored
# position, through the path that generates text. Full logits are not available on this pack (--dump-logits
# stays empty on the native path, and the Qwen4 engine refuses logprobs=), so the metric is top-1, not KLD.
#
# Arms overlay the served vendor/strata-q4/strata-qwen4-35b-a3b.json args (conversation cache dropped).
# Router must be stopped, and give the box room: each arm pins host memory (require_heavy_slot gate below).
# Rows: $D/kld.jsonl, scored by bench-models/qwen4-strata-kld.py. PROFILE=<llama-swap id> marks the arm that IS a
# served profile (the TUI's Model view shows its newest row); FLOOR=<reference vs itself> adds the noise floor.
set -euo pipefail
REPO="$(cd -- "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
source "$REPO/bench-models/bench-env.sh"
ARM="$1"; CHUNKS="${2:-8}"
W="${W:-/mnt/dev/kld-tmp}"; D="${D:-$REPO/logs/results/qwen4-kld-20261209}"
PY="$REPO/.venv-comfy/bin/python"; CFG="$REPO/vendor/strata-q4/strata-qwen4-35b-a3b.json"
REF="$W/ref-llama-f16.kld"; N_CTX=1024; FIRST=$((N_CTX/2))
mapfile -t SERVED < <(python3 -c "
import json; a=json.load(open('$CFG'))['args']; out=[]; i=0
skip={'--conversation-cache-mib','--conversation-cache-slots','--conversation-cache-min-free-mib','--conversation-cache-min-tokens'}
while i<len(a):
    if a[i] in skip: i+=2; continue
    out.append(a[i]); i+=1
print('\n'.join(out))")
ENV=(STRATA_GR_NORM_FAST=1)
drop() { local f="$1" n="$2" o=() i=0
  while [ $i -lt ${#SERVED[@]} ]; do
    if [ "${SERVED[$i]}" = "$f" ]; then i=$((i+n+1)); else o+=("${SERVED[$i]}"); i=$((i+1)); fi
  done; SERVED=("${o[@]}"); }
set_arg() { drop "$1" 1; SERVED+=("$1" "$2"); }
noenv() { local o=() e; for e in "${ENV[@]}"; do [[ "$e" == "$1="* ]] || o+=("$e"); done; ENV=("${o[@]}"); }
PLE_Q4=/mnt/dev/models/unsloth/Qwen4-35B-A3B-GGUF/UD-Q4_K_XL/Qwen4-35B-A3B-UD-Q4_K_XL-00002-of-00002.gguf
case "$ARM" in
  served)    ;;                                              # exactly what qwen4-35b-a3b serves
  det)       SERVED+=(--deterministic) ;;                    # missed experts on the GPU, not the CPU pool
  kvfp16)    set_arg --kv fp16 ;;                            # exact K/V instead of int8 K + rotated Q4_0 V
  nonorm)    noenv STRATA_GR_NORM_FAST ;;                    # without STRATA_GR_NORM_FAST
  noadapt)   ENV+=(STRATA_ADAPT_FETCH=0) ;;                  # the one default switch documented as not bit-exact
  sm89off)   ENV+=(STRATA_SM89_PERF=0) ;;                    # all 17 default Ada speed switches off
  nocpushare) ENV+=(STRATA_PREFILL_CPU_SHARE=0) ;;           # prompt experts all on the GPU (documented KL ~0.004-0.011)
  pleq4)     set_arg --ple-gguf "$PLE_Q4" ;;                 # the PLE table llama.cpp reads (Q4_K_XL shard 2, not Q8_0)
  exact)     noenv STRATA_GR_NORM_FAST; ENV+=(STRATA_SM89_PERF=0 STRATA_ADAPT_FETCH=0 STRATA_PREFILL_CPU_SHARE=0)
             set_arg --kv fp16; SERVED+=(--deterministic); set_arg --ple-gguf "$PLE_Q4" ;;
  *) echo "unknown arm $ARM"; exit 1 ;;
esac
set_arg --max-context 2048
[ -n "${EXPERT_CACHE:-}" ] && set_arg --expert-cache "$EXPERT_CACHE"
# One shared heavy-job slot: exclusive lock (held until this script exits), MemAvailable >=
# MIN_AVAIL_MIB, and no foreign GPU compute process (bench-env.sh, issue #42).
require_heavy_slot || exit 1
DUMPS=()
for c in $(seq 0 $((CHUNKS-1))); do
  out="$W/strata-$ARM-c$c.hashes"
  tr ',' '\n' < "$W/chunk$c.tok" | head -n $((FIRST+1)) | paste -sd, > "$W/chunk$c.prompt"
  tr ',' '\n' < "$W/chunk$c.tok" | tail -n +$((FIRST+2)) | paste -sd, > "$W/chunk$c.follow"
  ( cd "$REPO/vendor/strata-q4" && env LD_LIBRARY_PATH="$REPO/vendor/strata-q4:/opt/cuda/lib64" "${ENV[@]}" \
      taskset -c 0-11 ./build/strata "${SERVED[@]}" --tokens-file "$W/chunk$c.prompt" \
      --spec-follow "$W/chunk$c.follow" --max-new $((N_CTX-FIRST-1)) --window-hashes "$out" ) > "$D/strata-$ARM-c$c.log" 2>&1 \
    || { echo "chunk $c failed, see $D/strata-$ARM-c$c.log"; tail -5 "$D/strata-$ARM-c$c.log"; exit 1; }
  DUMPS+=("$out")
done
"$PY" "$REPO/bench-models/qwen4-strata-kld.py" compare "$REF" "${DUMPS[@]}" --hashes \
  --label "strata-$ARM" --env "${ENV[*]}" --out "$D/kld.jsonl" \
  ${PROFILE:+--profile "$PROFILE"} ${FLOOR:+--floor "$FLOOR"}
[ "${KEEP:-0}" = 1 ] || rm -f "${DUMPS[@]}"
