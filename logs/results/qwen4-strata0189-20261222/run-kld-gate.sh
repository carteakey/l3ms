#!/usr/bin/env bash
set -euo pipefail
REPO=/home/kchauhan/repos/l3ms
source "$REPO/bench-models/bench-env.sh"
D=/home/kchauhan/repos/l3ms/logs/results/qwen4-strata0189-20261222
W=/mnt/dev/kld-tmp
REF_IQ=/mnt/media/kld-tmp/ref-iq3xxs-llama-f16.kld
REF_Q4=/mnt/dev/kld-tmp/ref-llama-f16.kld
PY="$REPO/.venv-comfy/bin/python"
mkdir -p "$D/window-hashes"

require_router_down || exit 1
require_heavy_slot || exit 1

run_kld_arm() {
  local label="$1" cfg="$2" profile="$3"
  local CTRL ENG; CTRL=$(python3 -c "import json;print(json.load(open(\"$cfg\"))[\"cwd\"])"); ENG=$(python3 -c "import json;print(json.load(open(\"$cfg\"))[\"lib_dirs\"][0])")
  echo "=== KLD arm: $label ==="
  mapfile -t ARGS < <(python3 -c "
import json; a=json.load(open('$cfg'))['args']; out=[]; i=0
skip={'--conversation-cache-mib','--conversation-cache-slots','--conversation-cache-min-free-mib','--conversation-cache-min-tokens','--max-context'}
while i<len(a):
    if a[i] in skip: i+=2; continue
    out.append(a[i]); i+=1
out += ['--max-context', '2048']
print('\n'.join(out))")
  mapfile -t ENVS < <(python3 -c "
import json; e=json.load(open('$cfg')).get('env',{})
for k,v in sorted(e.items()): print(f'{k}={v}')")
  local dumps=()
  for c in $(seq 0 7); do
    local out="$D/window-hashes/${label}-c${c}.hashes"
    ( cd "$CTRL" && env LD_LIBRARY_PATH="$ENG:/opt/cuda/lib64" "${ENVS[@]}" \
        taskset -c 0-11 "$ENG/strata" "${ARGS[@]}" \
        --tokens-file "$W/chunk${c}.prompt" \
        --spec-follow "$W/chunk${c}.follow" \
        --max-new 511 --window-hashes "$out" ) > "$D/kld-${label}-c${c}.log" 2>&1 \
      || { echo "chunk $c FAILED"; tail -15 "$D/kld-${label}-c${c}.log"; exit 1; }
    dumps+=("$out")
  done
  local env_str="${ENVS[*]}"
  "$PY" "$REPO/bench-models/qwen4-strata-kld.py" compare "$REF_IQ" "${dumps[@]}" --hashes \
    --label "$label" --env "$env_str" --reference "llama.cpp f16, GSQ-RCO-IQ3_XXS" --floor 1.0 \
    --out "$D/kld.jsonl" ${profile:+--profile "$profile"}
  "$PY" "$REPO/bench-models/qwen4-strata-kld.py" compare "$REF_Q4" "${dumps[@]}" --hashes \
    --label "${label}-vs-q4" --env "$env_str" --reference "llama.cpp f16, UD-Q4_K_XL" --floor 0.99682 \
    --out "$D/kld.jsonl"
  "$PY" - "$REF_IQ" "${dumps[@]}" <<'PY'
import struct, sys, numpy as np
ref_path, dumps = sys.argv[1], sys.argv[2:]
f = open(ref_path, "rb"); f.read(8)
n_ctx, = struct.unpack("<i", f.read(4))
n_vocab, n_chunk = struct.unpack("<ii", f.read(8))
tokens = np.frombuffer(f.read(4 * n_ctx * n_chunk), dtype=np.int32).reshape(n_chunk, n_ctx)
first = n_ctx // 2; n_scored = n_ctx - 1 - first
hits = []
for ci, path in enumerate(dumps):
    wins = [w for w in (l.split() for l in open(path)) if len(w) >= 5]
    for wi, w in enumerate(wins):
        p0 = int(w[1])
        valid = int(wins[wi+1][1]) - p0 if wi + 1 < len(wins) else len(w) - 4
        for k, am in enumerate(int(x) for x in w[4:4+valid]):
            j = p0 + k - first
            if 0 <= j < n_scored:
                hits.append(am == int(tokens[ci, first + 1 + j]))
print(f"next_token_acc={np.mean(hits):.6f} ({sum(hits)}/{len(hits)})")
PY
}

rm -f "$D/kld.jsonl"
run_kld_arm cur-0181 "$D/cfg-cur1.json" ""
run_kld_arm new-0189 "$D/cfg-new.json" ""
run_kld_arm newstock-0189 "$D/cfg-newstock.json" ""
