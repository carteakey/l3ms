#!/usr/bin/env bash
# Phase 1 Colab burst lane job runner:
# Boots a Colab VM (with 503 capacity retry), uploads a single .tar.gz job
# bundle, runs the remote command under a hard timeout, downloads output
# artifacts, and ALWAYS stops the VM on EXIT/INT/TERM so idle CU is never burned.
#
# Usage:
#   maintenance/colab/run-job.sh <profile> <gpu> <bundle.tar.gz> <remote_cmd> [local_out_dir]
# Example:
#   maintenance/colab/run-job.sh pro A100 .local/finetune/v1/job_bundle.tar.gz \
#     "python3 colab_train_inkling_qlora.py --dataset-jsonl sft_train.jsonl --export-gguf q4_k_m" \
#     .local/finetune/v1/colab-out
set -euo pipefail

if [[ $# -lt 4 ]]; then
  echo "Usage: $0 <pro|ultra> <T4|L4|A100|G4|H100> <bundle.tar.gz> <remote_cmd> [local_out_dir]" >&2
  exit 2
fi

profile="$1"
gpu="$2"
bundle="$3"
remote_cmd="$4"
local_out="${5:-.local/colab-jobs/$(date +%Y%m%d-%H%M%S)}"

[[ -f "$bundle" ]] || { echo "ERROR: bundle not found: $bundle" >&2; exit 2; }

acct="$(cd -- "$(dirname -- "$0")" && pwd)/colab-acct.sh"
sess="l3ms-job-$$"
tries="${COLAB_TRIES:-6}"
wait_s="${COLAB_RETRY_WAIT:-90}"
job_timeout="${COLAB_JOB_TIMEOUT:-14400}" # 4h default hard cap

cleanup() {
  echo "=== Stopping Colab session $sess ($profile) ==="
  "$acct" "$profile" stop -s "$sess" >/dev/null 2>&1 || true
}
trap cleanup EXIT INT TERM

t0=$(date +%s)
for i in $(seq 1 "$tries"); do
  if "$acct" "$profile" new -s "$sess" --gpu "$gpu" 2>&1 | tail -3; then
    "$acct" "$profile" status -s "$sess" >/dev/null 2>&1 && break
  fi
  [[ $i -lt $tries ]] || { echo "ERROR: no $gpu capacity after $tries tries" >&2; exit 3; }
  echo "no $gpu capacity (try $i/$tries), retrying in ${wait_s}s"
  sleep "$wait_s"
done
echo "VM ready ($gpu) in $(( $(date +%s) - t0 ))s (session=$sess)"

echo "=== Uploading bundle $(basename "$bundle") ==="
"$acct" "$profile" cp "$bundle" "$sess:/content/job_bundle.tar.gz"

echo "=== Running remote job (hard timeout=${job_timeout}s) ==="
timeout --kill-after=30 "$job_timeout" "$acct" "$profile" exec -s "$sess" <<EOF
import os, subprocess, sys
os.makedirs("/content/work", exist_ok=True)
os.makedirs("/content/out", exist_ok=True)
subprocess.run(["tar", "-xzf", "/content/job_bundle.tar.gz", "-C", "/content/work"], check=True)
rc = subprocess.run(["bash", "-lc", ${remote_cmd@Q}], cwd="/content/work").returncode
sys.exit(rc)
EOF

mkdir -p "$local_out"
echo "=== Downloading /content/out -> $local_out ==="
"$acct" "$profile" cp "$sess:/content/out" "$local_out/" || echo "WARN: nothing in /content/out to download"
"$acct" "$profile" usage || true
echo "Done in $(( $(date +%s) - t0 ))s."
