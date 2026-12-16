#!/usr/bin/env bash
# qwen38-kld-ref.sh - build the llama.cpp f16-K/V reference for Qwen3.8-Flash-Next (UD-IQ2_XS + Q8_0 PLE)
# and derive the teacher-forced chunk token files, so qwen4-strata-kld.sh can gate Strata arms against it.
#
# Method is the one recorded in logs/results/qwen4-kld-20261209/README.md: llama-perplexity
# --kl-divergence-base on the same GGUF, 8 chunks of 1,024 tokens from corpus.txt, positions 512..1022
# scored. `qwen4-strata-kld.py tokens` then writes chunk{c}.tok from the reference's own tokenizer, so the
# corpus needs no separate Qwen3.8 tokenization pass.
#
#   bash bench-models/qwen38-kld-ref.sh          # build (idempotent: skips a finished reference)
set -uo pipefail
REPO="$(cd -- "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
source "$REPO/bench-models/bench-env.sh"

W="${W:-/mnt/dev/kld-tmp/qwen38}"
MODEL="${MODEL:-/mnt/dev/models/unsloth/UD-IQ2_XS-llama/Qwen3.8-Flash-Next-UD-IQ2_XS-00001-of-00003.gguf}"
PLE="${PLE:-/mnt/dev/models/PLE-Q8/Qwen3.8-Flash-Next-GSQ-RCO-Q8_0-PLE-00002-of-00002.gguf}"
CORPUS_SRC="${CORPUS_SRC:-$REPO/logs/results/qwen4-kld-20261209/corpus.txt}"
PERP="$REPO/vendor/llama.cpp-master/build/bin/llama-perplexity"
PY="$REPO/.venv-comfy/bin/python"
LOG="$REPO/logs/results/qwen38-kld-ref.log"

mkdir -p "$W"
[ -f "$W/corpus.txt" ] || cp "$CORPUS_SRC" "$W/corpus.txt"
[ -x "$PERP" ] || { echo "missing $PERP"; exit 1; }

if [ -s "$W/ref-llama-f16.kld" ]; then
  echo "reference already present: $W/ref-llama-f16.kld ($(stat -c %s "$W/ref-llama-f16.kld") bytes)"
else
  require_router_down || exit 1
  require_heavy_slot || { echo "abort: heavy-slot gate refused"; exit 1; }
  echo "== llama.cpp f16-K/V reference: $(basename "$MODEL")"
  LD_LIBRARY_PATH=/opt/cuda/lib64 taskset -c 0-11 "$PERP" -m "$MODEL" --ple "$PLE" \
    -f "$W/corpus.txt" -c 1024 --chunks 8 -ngl 99 --cpu-moe \
    -ot 'per_layer_token_embd\.weight=CPU' -fa on --threads 10 \
    --kl-divergence-base "$W/ref-llama-f16.kld" > "$LOG" 2>&1 || {
      echo "reference run failed, see $LOG"; tail -5 "$LOG"; exit 1; }
  grep -E "Final estimate|kl_divergence" "$LOG" | tail -2
fi

echo "== chunk token ids from the reference tokenizer"
"$PY" "$REPO/bench-models/qwen4-strata-kld.py" tokens "$W/ref-llama-f16.kld" "$W" || exit 1
ls -la "$W"/chunk*.tok | head -9
echo "ready: W=$W"
