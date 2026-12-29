#!/usr/bin/env bash
set -euo pipefail
: "${L3MS_HEAVY_SLOT_HELD:?run inside gpu-slot.sh with --router-down}"
d=${1:?supply a new output directory}
mkdir "$d"
script_dir=$(dirname "$(realpath "$0")")
bench-models/bench-env.sh --frontmatter > "$d/gate-env.txt"
base=$(mktemp -d /mnt/dev/kld-tmp/gemma-XXXXXXXX)/ref.kld
echo "KLD reference $base"
for arm in ref floor q8; do
  free -m | awk 'NR==2 {exit ($7<12288)}'
  kv=f16
  flags=()
  if [[ $arm != ref ]]; then flags+=(--kl-divergence); fi
  if [[ $arm == q8 ]]; then kv=q8_0; fi
  LD_LIBRARY_PATH=/opt/cuda/lib64 taskset -c 0-11 vendor/llama.cpp/build/bin/llama-perplexity \
    -m "$HOME/models/unsloth/gemma-4-26B-A4B-it-qat-GGUF/gemma-4-26B-A4B-it-qat-UD-Q4_K_XL.gguf" \
    -f logs/results/qwen4-kld-20261209/corpus.txt -c 1024 --chunks 8 --fit on --fit-target 1536 \
    -ctk "$kv" -ctv "$kv" -fa on -t 10 -tb 12 -b 1024 -ub 512 "${flags[@]}" \
    --kl-divergence-base "$base" > "$d/$arm.log" 2>&1
done
python3 "$script_dir/switch.py" --gemma > "$d/gemma.jsonl" 2> "$d/gemma.log"
