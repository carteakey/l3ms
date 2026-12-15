#!/usr/bin/env bash
# bench-qwen4-dflash2-direct.sh - DFlash 2 on Qwen4-35B-A3B, driving the strata-q4 engine directly.
#
# Why direct: strata-q4's serve/server.py refuses DFlash2 for Qwen4 by policy
# ("Drafting: MTP (DFlash2 is for Qwen3.8-Flash-Next only)", strata_control/drafting.py), so the
# tuning harness's df2 arms silently ran MTP. The engine binary (the qwen4exp engine, same family as
# Flash-Next) may still take --draft dflash2; `strata generate` with pretokenized prompts bypasses
# the server. Drafter: RadixArk/Qwen4-35B-A3B-Dflash2 packed with tools/dflash2_pack.py (same
# DFlash2DraftModel arch as Flash-Next's, smaller dims, causal attention).
#
# require_router_down stops llama-swap for the run and restores it on exit; every arm re-takes the
# shared heavy-job slot (bench-env.sh, issue #52). Logs: logs/results/qwen4-df2-direct-<ts>/
set -uo pipefail
REPO="$(cd -- "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
source "$REPO/bench-models/bench-env.sh"
Q="$REPO/vendor/strata-q4"
CFG="$Q/strata-qwen4-35b-a3b.json"
PY="$REPO/vendor/strata/.venv/bin/python"
DF2="${DF2:-/mnt/dev/models/RadixArk/Qwen4-35B-A3B-Dflash2}"
OUT="$REPO/logs/results/qwen4-df2-direct-$(date +%Y%m%d-%H%M%S)"
mkdir -p "$OUT"
if [ "${FORCE:-0}" != "1" ]; then require_router_down || exit 1; fi

# Engine args from the served config, minus the serve-only conversation cache flags.
mapfile -t BASE < <(python3 - "$CFG" <<'PY'
import json, sys
a = json.load(open(sys.argv[1]))["args"]
skip = {"--conversation-cache-mib": 1, "--conversation-cache-slots": 1, "--conversation-cache-min-free-mib": 1,
        "--conversation-cache-min-tokens": 1, "--kv-grow": 0}
out, i = [], 0
while i < len(a):
    if a[i] in skip:
        i += 1 + skip[a[i]]; continue
    out.append(a[i]); i += 1
print("\n".join(out))
PY
)
strip_spec() { local o=() i=0; while [ $i -lt ${#BASE[@]} ]; do if [ "${BASE[$i]}" = "--spec" ]; then i=$((i+2)); continue; fi; o+=("${BASE[$i]}"); i=$((i+1)); done; printf '%s\n' "${o[@]}"; }
mapfile -t NOSPEC < <(strip_spec)

# Pretokenize with Strata's own tokenizer (the pack's format is not an HF tokenizer.json), thinking off.
TOKDIR="$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["tokenizer"])' "$CFG")"
"$PY" "$REPO/bench-models/qwen4-pretokenize.py" "$Q" "$TOKDIR" "$OUT/code.tok" \
  "Write a Python LRU cache class with O(1) get and put using a dict and a doubly linked list, with type hints and three unit tests."
"$PY" "$REPO/bench-models/qwen4-pretokenize.py" "$Q" "$TOKDIR" "$OUT/prose.tok" \
  "Explain to a homelab beginner why a 12 GB GPU can still run a 35B mixture-of-experts model, and what the catches are."

export LD_LIBRARY_PATH="$Q:/opt/cuda/lib64:${LD_LIBRARY_PATH:-}"
run() { # label prompt sampling... -- extra args
  local label="$1" prompt="$2"; shift 2
  local samp=() ; while [ "$1" != "--" ]; do samp+=("$1"); shift; done; shift
  require_heavy_slot || { echo "   heavy-slot gate refused, $label $prompt skipped"; return 1; }
  echo "== $label ($prompt)"
  ( cd "$Q" && timeout 900 taskset -c 0-11 ./strata "$@" --tokens-file "$OUT/$prompt.tok" --max-new 512 "${samp[@]}" ) \
     > "$OUT/$label-$prompt.log" 2>&1
  echo "   rc=$?  $(grep -i -E 'tok/s|drafts|accept|dflash|error' "$OUT/$label-$prompt.log" | tail -4 | tr '\n' ' ' | cut -c1-400)"
}
SAMPLED=(--seed 7 --temperature 1.0 --top-p 0.95 --top-k 20)
for prompt in code prose; do
  s=(); [ "$prompt" = prose ] && s=("${SAMPLED[@]}")
  run mtp_s3   "$prompt" "${s[@]}" -- "${BASE[@]}"
  run df2_s8   "$prompt" "${s[@]}" -- "${NOSPEC[@]}" --spec 8 --draft dflash2 --draft-model "$DF2/qwen4-dflash2-q8_0.pack"
  run df2_s6   "$prompt" "${s[@]}" -- "${NOSPEC[@]}" --spec 6 --draft dflash2 --draft-model "$DF2/qwen4-dflash2-q8_0.pack"
  run df2q4_s8 "$prompt" "${s[@]}" -- "${NOSPEC[@]}" --spec 8 --draft dflash2 --draft-model "$DF2/qwen4-dflash2-q4_0.pack"
  run mtp_s3b  "$prompt" "${s[@]}" -- "${BASE[@]}"
done
echo "logs in $OUT"
