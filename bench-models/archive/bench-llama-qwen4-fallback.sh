#!/usr/bin/env bash
# bench-llama-qwen4-fallback.sh - A/B the qwen4-35b-a3b-llama fallback tier (llama.cpp, vendor/llama.cpp-qwen4).
#
# The served fallback ran without MTP and without pinning the 20 GB PLE table to CPU/mmap
# (AGENTS.md PLE SSD rule). Unsloth's Qwen4 guide measures MTP acceptance ~0.89 / 0.68 / ~0.5 at
# draft depth 1 / 2 / 3 and finds depth 2 fastest on llama.cpp; every Qwen4 GGUF carries the MTP
# head, so no -md file is needed (--spec-type draft-mtp).
#
# -ngl 99 is gone: this build aborts --fit when n_gpu_layers is set by the user ("failed to fit params
# ... n_gpu_layers already set by user to 99, abort") and then OOMs allocating 22.7 GB on the card.
# Arms (ARMS="base mtp2 ..."), each an overlay on the served command line:
#   base      the served fallback as of 2026-12-04, minus -ngl 99
#   ple       + --lazy-mode on (on-demand reads of the per-layer embeddings)
#   mtp2      ple + --spec-type draft-mtp --spec-draft-n-max 2
#   mtp3      ple + --spec-type draft-mtp --spec-draft-n-max 3
# No -ot per_layer_token_embd=CPU: like -ngl, any user tensor override aborts --fit ("tensor_buft_overrides
# already set by user, abort"). --fit already maps the 20 GB PLE table from disk (it cannot fit in VRAM),
# which is the AGENTS.md PLE SSD rule. No --load-mode none either: it would copy the PLE into RAM.
# Router must be stopped (full-VRAM experiment). Rows: logs/results/qwen4-fallback-ab.jsonl
set -uo pipefail
REPO="$(cd -- "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
source "$REPO/bench-models/bench-env.sh"
BIN="${BIN:-$REPO/vendor/llama.cpp-qwen4/build/bin/llama-server}"
M=/mnt/dev/models/unsloth/Qwen4-35B-A3B-GGUF
PORT="${PORT:-8025}"
OUT="$REPO/logs/results/qwen4-fallback-ab.jsonl"
TMP="$REPO/logs/results/qwen4-fallback-$(date +%Y%m%d-%H%M%S)"
mkdir -p "$TMP"

BASE=(-m "$M/UD-Q4_K_XL/Qwen4-35B-A3B-UD-Q4_K_XL-00001-of-00002.gguf" --jinja --flash-attn on
      -c 65536 --parallel 1 --fit on --fit-ctx 65536 --fit-target 512 -ctk q8_0 -ctv q8_0
      --temp 1.0 --top-p 0.95 --top-k 20 --min-p 0.0 --batch-size 2048 --ubatch-size 512
      --threads 10 --threads-batch 12 --prio 2 --no-warmup --host 127.0.0.1 --port "$PORT")
PLE=(--lazy-mode on)

arm_args() {
  case "$1" in
    base) EXTRA=() ;;
    ple)  EXTRA=("${PLE[@]}") ;;
    mtp2) EXTRA=("${PLE[@]}" --spec-type draft-mtp --spec-draft-n-max 2) ;;
    mtp3) EXTRA=("${PLE[@]}" --spec-type draft-mtp --spec-draft-n-max 3) ;;
    # A 5070 Ti user's config (r/LocalLLaMA, 2026-12-04: ~50 -> ~73 t/s on 16 GB): experts on the CPU with
    # a GPU LRU expert cache instead of --fit's static split. --fit has to be off for -ngl/-ot to apply.
    cache6g) EXTRA=(--fit off -ngl 99 --cpu-moe --moe-cache-mib 6144 --moe-cache-cpu-share 0.0
                    -ot 'per_layer_token_embd\.weight=CPU' --spec-type draft-mtp --spec-draft-n-max 2) ;;
    cache7g) EXTRA=(--fit off -ngl 99 --cpu-moe --moe-cache-mib 7168 --moe-cache-cpu-share 0.0
                    -ot 'per_layer_token_embd\.weight=CPU' --spec-type draft-mtp --spec-draft-n-max 2) ;;
    *) return 1 ;;
  esac
}

# Router lifecycle and the shared heavy-job slot both come from bench-env.sh (issue #52):
# require_router_down stops llama-swap only when it is up and restores it on exit, FORCE=1 leaves it
# up instead, and every arm re-checks the slot (the first call also takes the lock and the GPU-owner
# check, later calls re-check MemAvailable) before it loads.
if [ "${FORCE:-0}" != "1" ]; then require_router_down || exit 1; fi
bench_emit_frontmatter > "$TMP/frontmatter.yaml"
for arm in ${ARMS:-base ple mtp2 mtp3 base}; do
  arm_args "$arm" || { echo "unknown arm $arm"; continue; }
  require_heavy_slot || { echo "   heavy-slot gate refused, arm skipped"; continue; }
  echo "== $arm: ${EXTRA[*]:-none}"
  taskset -c 0-11 "$BIN" "${BASE[@]}" "${EXTRA[@]}" > "$TMP/$arm.log" 2>&1 &
  pid=$!
  ok=""
  for _ in $(seq 1 300); do
    curl -sf -m 2 "http://127.0.0.1:$PORT/health" >/dev/null 2>&1 && { ok=1; break; }
    kill -0 "$pid" 2>/dev/null || break
    sleep 2
  done
  if [ -z "$ok" ]; then echo "   FAILED to load"; tail -5 "$TMP/$arm.log"; kill "$pid" 2>/dev/null; wait "$pid" 2>/dev/null; continue; fi
  echo "   up, VRAM $(nvidia-smi --query-gpu=memory.used --format=csv,noheader), RSS $(ps -o rss= -p $pid | awk '{printf "%.1f GiB", $1/1048576}')"
  python3 "$REPO/bench-models/bench-qwen38-refresh-probe.py" --url "http://127.0.0.1:$PORT" --label "qwen4-llama-$arm" \
    --out "$OUT" --warmups 3 --tg-probes 4 --tg-tokens 256 --pp-sizes 2048,8192 --sampled-probes 3 \
    --engine-build "$(bench_engine_build "$BIN")" \
    ${PROFILE:+$([ "$arm" = "${PROFILE_ARM:-base}" ] && printf -- '--profile %s' "$PROFILE")} \
    | grep -E '"(tg_steady_mean|tg_steady_spread|sampled_tg_mean|needle_4k|vram_mb)"'
  kill "$pid" 2>/dev/null; wait "$pid" 2>/dev/null; sleep 4
done
echo "rows in $OUT, logs in $TMP"
