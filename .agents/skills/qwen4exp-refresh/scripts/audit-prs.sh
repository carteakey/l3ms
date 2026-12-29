#!/usr/bin/env bash
# audit-prs.sh
# ------------
# Queries active & merged pull requests for Qwen3.8-Flash-Next in llama.cpp
# and inspects Strata repository git delta.

set -euo pipefail

L3MS_ROOT="${L3MS_ROOT:-/home/kchauhan/repos/l3ms}"

echo "==================================================================="
echo " 1. llama.cpp Upstream PR Audit (ggml-org/llama.cpp)"
echo "==================================================================="

echo "-> Recently merged qwen4exp / MTP PRs:"
gh pr list --repo ggml-org/llama.cpp --state merged \
  --search "qwen4exp OR qwen4 OR Qwen3.8 OR nextn in:title" --limit 15 \
  --json number,mergedAt,title -q '.[] | "   #\(.number) (\(.mergedAt[:10])): \(.title)"'

echo ""
echo "-> Active open qwen4exp / MoE / speculative PRs:"
gh pr list --repo ggml-org/llama.cpp --state open \
  --search "qwen4exp OR qwen4 OR Qwen3.8 OR Flash-Next OR nextn in:title" --limit 15 \
  --json number,updatedAt,title -q '.[] | "   #\(.number) (\(.updatedAt[:10])): \(.title)"'

echo ""
echo "==================================================================="
echo " 2. adastrata Upstream Delta (PolyStrata + Strata)"
echo "==================================================================="
ADA_DIR="${L3MS_ROOT}/vendor/adastrata-integration"
if [ -x "${ADA_DIR}/tools/sync-upstream.sh" ]; then
    "${ADA_DIR}/tools/sync-upstream.sh" --no-fetch
    "${ADA_DIR}/tools/check-patches.sh"
else
    echo "adastrata integration tools not found at ${ADA_DIR}/tools"
fi
