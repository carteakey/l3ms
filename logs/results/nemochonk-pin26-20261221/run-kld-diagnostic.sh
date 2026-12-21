#!/usr/bin/env bash
set -euo pipefail
ROOT=/home/kchauhan/repos/l3ms
OUT="$ROOT/logs/results/nemochonk-pin26-20261221"
cd "$ROOT"
completed=0
cleanup() {
  local rc=$?
  if [[ "$completed" -ne 1 ]]; then
    echo "KLD diagnostic incomplete (rc=$rc); restoring llama-swap.service" | tee -a "$OUT/kld-status.txt"
    systemctl --user start llama-swap.service || true
  fi
}
trap cleanup EXIT
trap 'exit 130' INT TERM
source "$ROOT/bench-models/bench-env.sh"
export MIN_AVAIL_MIB=48000 HEAVY_SLOT_WAIT=0 HEAVY_RAM_WAIT=0 NEMO_TIMEOUT=1800
require_heavy_slot
: > "$OUT/kld-status.txt"
sha256sum "$OUT/kld-arm.py" > "$OUT/kld-arm.sha256"

echo "=== starting fresh reference floor at $(date -u +%Y-%m-%dT%H:%M:%SZ) ===" | tee -a "$OUT/kld-status.txt"
bash "$ROOT/bench-models/bench-env.sh" --frontmatter > "$OUT/kld/floor-rerun.frontmatter.yaml"
NEMO_MODE=floor NEMO_ARM=floor-rerun python3 -Bu "$OUT/kld-arm.py"

run_pin_arm() {
  local mode=$1 name=$2 layers=$3
  echo "=== starting $name with pin_layers=$layers at $(date -u +%Y-%m-%dT%H:%M:%SZ) ===" | tee -a "$OUT/kld-status.txt"
  bash "$ROOT/bench-models/bench-env.sh" --frontmatter > "$OUT/kld/$name.frontmatter.yaml"
  maintenance/cpu-power-state.sh check > "$OUT/kld/$name.power-state.txt" 2>&1
  NEMO_MODE="$mode" NEMO_ARM="$name" \
    NEMO_PPL_BIN="$ROOT/vendor/llama.cpp-chonk/build/bin/llama-perplexity" \
    NEMO_LOAD_MODE=auto NEMO_PIN_LAYERS="$layers" NEMO_PIN_RESERVE_MIB=6144 NEMO_CACHE_DIRECT_IO=0 \
    python3 -Bu "$OUT/kld-arm.py"
}
run_pin_arm control control24 24
run_pin_arm candidate candidate26 26
completed=1
echo "KLD diagnostic complete; router intentionally remains down for evaluation" | tee -a "$OUT/kld-status.txt"
