#!/usr/bin/env bash
# bench-qwen38-gold-ab.sh - A/B llama.cpp builds on the served qwen38-flash-next (gold) command line.
#
#   OLD=path/to/llama-server NEW=path/to/llama-server ORDER="old new old new" bash bench-models/bench-qwen38-gold-ab.sh
#
# The command line is the served one from llama-swap.yaml (UD-IQ2_XS + Q8_0 PLE, --fit, -c 98304, q8_0 K/V,
# ngram-mod speculation), on 127.0.0.1:$PORT. Each arm is gated on the shared heavy-job slot
# (require_heavy_slot: lock + MemAvailable >= MIN_AVAIL_MIB, default 12000 + GPU owner check,
# bench-env.sh, issue #42): back-to-back runs that pin or map tens of GB hung KPC twice on 2026-12-09.
# Router must be stopped.
# Rows: logs/results/qwen38-gold-ab.jsonl (label qwen38-gold-<arm>-b<build>).
set -uo pipefail
REPO="$(cd -- "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
source "$REPO/bench-models/bench-env.sh"
V="$REPO/vendor"
OLD="${OLD:-$V/llama.cpp-master/build/bin/llama-server}"
NEW="${NEW:-$V/llama.cpp-master-next/build/bin/llama-server}"
PORT="${PORT:-8025}"; MIN_AVAIL_MIB="${MIN_AVAIL_MIB:-12000}"
OUT="$REPO/logs/results/qwen38-gold-ab.jsonl"
TMP="$REPO/logs/results/qwen38-gold-ab-$(date +%Y%m%d-%H%M%S)"; mkdir -p "$TMP"
M=/mnt/dev/models/unsloth/UD-IQ2_XS-llama/Qwen3.8-Flash-Next-UD-IQ2_XS-00001-of-00003.gguf
PLE=/mnt/dev/models/PLE-Q8/Qwen3.8-Flash-Next-GSQ-RCO-Q8_0-PLE-00002-of-00002.gguf
ARGS=(-m "$M" --ple "$PLE" --alias Qwen3.8-Flash-Next --fit on --fit-target 512 -c 98304 --parallel 1
      -b 4096 -ub 2048 -fa on --jinja -ctk q8_0 -ctv q8_0 -t 10 --threads-batch 12 --prio 2 --lazy-mode on
      --spec-type ngram-mod --spec-ngram-mod-n-match 60 --spec-ngram-mod-n-min 12 --spec-ngram-mod-n-max 24
      --temp 1.0 --top-p 0.95 --top-k 20 --min-p 0.0 --no-warmup --host 127.0.0.1 --port "$PORT")

if systemctl --user is-active --quiet llama-swap.service; then echo "stop llama-swap.service first"; exit 1; fi
bench_emit_frontmatter > "$TMP/frontmatter.yaml"
for arm in ${ORDER:-old new old new}; do
  case "$arm" in old) BIN="$OLD" ;; new) BIN="$NEW" ;; *) echo "unknown arm $arm"; continue ;; esac
  # First arm takes the shared slot (lock held until this script exits); later arms re-check RAM only.
  if ! require_heavy_slot; then echo "abort: heavy-slot gate refused"; break; fi
  avail="$(bench_mem_available_mib)"
  build=$("$BIN" --version 2>&1 | sed -n 's/.*build \([0-9]*\).*/\1/p' | head -1)
  echo "== $arm b$build (avail $avail MiB)"
  GGML_CUDA_GRAPH_OPT=1 taskset -c 0-11 "$BIN" "${ARGS[@]}" > "$TMP/$arm-b$build.log" 2>&1 &
  pid=$!; ok=""
  for _ in $(seq 1 300); do
    curl -sf -m 2 "http://127.0.0.1:$PORT/health" >/dev/null 2>&1 && { ok=1; break; }
    kill -0 "$pid" 2>/dev/null || break; sleep 2
  done
  if [ -z "$ok" ]; then echo "   FAILED to load"; tail -5 "$TMP/$arm-b$build.log"; kill "$pid" 2>/dev/null; wait "$pid" 2>/dev/null; continue; fi
  echo "   up, VRAM $(nvidia-smi --query-gpu=memory.used --format=csv,noheader), RSS $(ps -o rss= -p $pid | awk '{printf "%.1f GiB", $1/1048576}')"
  python3 "$REPO/bench-models/bench-qwen38-refresh-probe.py" --url "http://127.0.0.1:$PORT" --label "qwen38-gold-$arm-b$build" \
    --out "$OUT" --warmups 2 --tg-probes 4 --tg-tokens 256 --pp-sizes 2048,8192 \
    --engine-build "$(bench_engine_build "$BIN")" \
    ${PROFILE:+$([ "$arm" = "${PROFILE_ARM:-new}" ] && printf -- '--profile %s' "$PROFILE")} \
    | grep -E '"(tg_steady_mean|tg_steady_spread|needle_4k|vram_mb)"'
  kill "$pid" 2>/dev/null; wait "$pid" 2>/dev/null; sleep 4
done
echo "rows in $OUT, logs in $TMP"
