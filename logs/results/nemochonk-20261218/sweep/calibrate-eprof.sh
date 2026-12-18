#!/usr/bin/env bash
# Calibrate a NemoChonk expert profile (NCEPROF1 `.eprof`) from a real multi-domain corpus, then
# report how much better the calibrated hot-67 set is than the uniform 0..66 the engine starts with.
#
# Requires /tmp/nemo-next.87wW99cn/wave4/nemoquant-eprof.patch (NC_EPROF_SAVE / NC_EPROF_SAVE_EVERY),
# because the engine otherwise only writes `.eprof` from the NcEngine destructor and every harness
# ends a server with SIGTERM, which skips it. Apply it first:
#   git -C vendor/strata-nemochonk-cand apply /tmp/nemo-next.87wW99cn/wave4/nemoquant-eprof.patch
#   cmake --build vendor/strata-nemochonk-cand/build -j3
#
#   bash logs/results/nemochonk-20261218/sweep/calibrate-eprof.sh --dry-run
#   bash logs/results/nemochonk-20261218/sweep/calibrate-eprof.sh          # GPU, ~2-3 min
#
# GPU use is the supervisor's; this script does not run until you invoke it without --dry-run.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../../../.." && pwd)
out=${NC_CALIB_OUT:-$root/logs/results/nemochonk-20261218/nemochonk-calibrated.eprof}
corpus=${NC_CALIB_CORPUS:-$root/logs/results/qwen4-kld-20261209/corpus.txt}
model=${NEMO_MODEL:-/mnt/media/models/NemoChonk-Nano-95B-A7B-Preview-MXFP4_MOE-00001-of-00002.gguf}
flags=${NC_CALIB_FLAGS:---ctx 2048 --chunk 128 --vram-reserve-gb 0.75 --cpu-threads 6 --reasoning low --promote 3}
target_tokens=${NC_CALIB_TOKENS:-6000}
dry=0
[[ "${1:-}" == "--dry-run" ]] && dry=1

# --- corpus: repo prose + code + math + chat, kept diverse on purpose --------------------------
prompts=()
while IFS= read -r line && (( ${#prompts[@]} < 12 )); do
    [[ ${#line} -lt 200 ]] && continue
    prompts+=("$line")
done < "$corpus"
prompts+=(
  "Explain the difference between a memory fence and a mutex, with one example each."
  "Derive the gradient of the softmax cross-entropy loss with respect to the logits."
  "Write a Rust function that merges two sorted slices without allocating."
  "Summarise in one paragraph how a Mixture-of-Experts router decides which experts run."
  "Describe how a GPU page fault differs from a CPU page fault."
  "Answer briefly: what does a 75% expert hit rate imply for bytes moved per token?"
)

# --- top-67 coverage checker ------------------------------------------------------------------
check() {
    python3 - "$1" <<'PY'
import struct, sys
path = sys.argv[1]
blob = open(path, "rb").read()
assert blob[:8] == b"NCEPROF1", "not an NCEPROF1 file"
nl, ne = struct.unpack_from("<II", blob, 8)
counts = struct.unpack_from(f"<{nl*ne}Q", blob, 16)
hot = 67
uniform = 0.0
calibrated = 0.0
print(f"{path}: {nl} layers x {ne} experts, {sum(counts)} hits")
print(f"{'layer':>5} {'uniform 0..66':>14} {'calibrated top-67':>18} {'gain':>7} {'overlap':>8}")
for layer in range(nl):
    base = layer * ne
    row = counts[base:base + ne]
    total = sum(row) or 1
    top = sorted(range(ne), key=lambda e: row[e], reverse=True)[:hot]
    u = sum(row[:hot]) / total
    c = sum(row[e] for e in top) / total
    ov = len(set(range(hot)) & set(top))
    uniform += u
    calibrated += c
    print(f"{layer:5d} {100*u:13.2f}% {100*c:17.2f}% {100*(c-u):6.2f}% {ov:6d}/67")
print(f"mean over {nl} layers: uniform {100*uniform/nl:.2f}%  calibrated {100*calibrated/nl:.2f}%  "
      f"gain {100*(calibrated-uniform)/nl:.2f} pp")
# The VRAM budget holds 67 of 512 slots per layer (13.1%); the profile decides which 67.
print("NOTE: coverage is a hit-rate ceiling, not a speedup; measure t/s separately.")
PY
}

if (( dry )); then
    echo "--- DRY RUN: printing the sequence, touching no GPU and no service ---"
    echo "corpus:  $corpus (${#prompts[@]} prompts, target ~${target_tokens} tokens)"
    echo "profile: $out"
    echo "cd $root"
    echo "NC_SPILL_DIR=\${NC_SPILL_DIR:-\$HOME} \\"
    echo "NC_EPROF_SAVE='$out' NC_EPROF_SAVE_EVERY=4 \\"
    echo "  vendor/strata-nemochonk-cand/build/strata-nemochonk --model $model $flags --port 8098 --host 127.0.0.1 &"
    echo "# then, for each of the ${#prompts[@]} prompts:"
    echo "  curl -sS http://127.0.0.1:8098/v1/chat/completions -H 'Content-Type: application/json' \\"
    echo "       -d '{\"messages\":[{\"role\":\"user\",\"content\":\"<prompt>\"}],\"temperature\":0,\"max_tokens\":256}'"
    echo "# then stop it so the profile flushes on SIGTERM:"
    echo "  kill -TERM %1        # -> '[nc] eprof: flushed 28 x 512 hit counts to $out'"
    echo "python3 <inline checker> '$out'   # top-67 coverage per layer vs uniform 0..66"
    exit 0
fi

test -x vendor/strata-nemochonk-cand/build/strata-nemochonk || { echo "engine not built" >&2; exit 2; }
test -f "$corpus" || { echo "corpus not found: $corpus" >&2; exit 2; }
maintenance/cpu-power-state.sh check
export NC_SPILL_DIR=${NC_SPILL_DIR:-$HOME}
rm -f "$out" "$out.tmp"

NC_EPROF_SAVE="$out" NC_EPROF_SAVE_EVERY=4 \
    vendor/strata-nemochonk-cand/build/strata-nemochonk --model "$model" $flags \
    --port 8098 --host 127.0.0.1 &
server=$!
trap 'kill -TERM $server 2>/dev/null || true' EXIT

for _ in {1..240}; do
    curl -fsS http://127.0.0.1:8098/health >/dev/null 2>&1 && break
    sleep 1
done

tokens=0
for prompt in "${prompts[@]}"; do
    body=$(python3 -c 'import json,sys; print(json.dumps({"messages":[{"role":"user","content":sys.argv[1]}],"temperature":0,"max_tokens":256}))' "$prompt")
    reply=$(curl -sS http://127.0.0.1:8098/v1/chat/completions -H 'Content-Type: application/json' -d "$body")
    n=$(python3 -c 'import json,sys; d=json.loads(sys.argv[1]); print(d.get("usage",{}).get("total_tokens",0))' "$reply")
    tokens=$((tokens + n))
    echo "  served ${n} tokens (running total ${tokens})"
    (( tokens >= target_tokens )) && break
done

kill -TERM "$server"
wait "$server" || true
trap - EXIT
test -f "$out" || { echo "no profile written: was the NC_EPROF_SAVE patch applied and rebuilt?" >&2; exit 1; }
check "$out"
echo "profile: $out  (${tokens} tokens over $((${#prompts[@]})) prompts)"
