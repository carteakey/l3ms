#!/usr/bin/env bash
set -euo pipefail
ROOT=$(cd -- "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
FIX="$ROOT/fixtures/harness"
RUNS="$ROOT/fixtures/runs/harness"
REPO="$FIX/repo"
SCRIPT="$REPO/bench-models/nemochonk-kld.sh"
PY=<L3MS_ROOT>/.venv-comfy/bin/python
rm -rf "$RUNS"
mkdir -p "$RUNS"
cp "$ROOT/work/l3ms/bench-models/nemochonk-kld.sh" "$ROOT/work/l3ms/bench-models/qwen4-strata-kld.py" "$REPO/bench-models/"
chmod +x "$FIX/bin/llama-perplexity" "$FIX/bin/strata-nemochonk"
sha256sum "$FIX/profile.eprof" > "$RUNS/profile.sha256"

export FAKE_LOG="$RUNS/candidate-launches.jsonl"
export NEMO_MODEL="$FIX/model.gguf"
export CORPUS="$FIX/corpus.txt"
export REF_BIN="$FIX/bin/llama-perplexity"
export CAND_BIN="$FIX/bin/strata-nemochonk"
export CAND_SRC="$FIX/cand-src"
export PY
export W="$RUNS/work"
export N_CTX=8
export CAND_ARGS="--ctx 8 --expert-profile $FIX/profile.eprof --promote 3"
export CAND_ENV="NC_RAW_MMAP_EXPERTS=1"

run_gate() {
  local name="$1" rc=0
  shift
  mkdir -p "$RUNS/$name"
  set +e
  env D="$RUNS/$name/result" "$@" bash "$SCRIPT" 2 >"$RUNS/$name/run.log" 2>&1
  rc=$?
  set -e
  printf '%s\n' "$rc" >"$RUNS/$name/rc"
  return "$rc"
}

run_gate control LABEL=control
python3 -c 'import json,sys; from pathlib import Path; p=Path(sys.argv[1]); old={"label":"older-row","positions_top1":[0],"tokens_sha256_16":"older-digest"}; p.write_text(json.dumps(old)+"\n"+p.read_text())' "$RUNS/control/result/kld.jsonl"
echo 'PASS control synthetic gate completed; older JSONL row prepended'

run_gate arm LABEL=arm PAIRED_WITH="$RUNS/control/result" FAKE_WRONG=1
echo 'PASS paired synthetic gate completed against multi-row control JSONL'

mkdir -p "$RUNS/mismatch-control"
cp "$RUNS/control/result/kld.jsonl" "$RUNS/mismatch-control/kld.jsonl"
python3 -c 'import json,sys; from pathlib import Path; p=Path(sys.argv[1]); rows=[json.loads(x) for x in p.read_text().splitlines() if x.strip()]; rows[-1]["tokens_sha256_16"]="mismatched-digest"; p.write_text("".join(json.dumps(r)+"\n" for r in rows))' "$RUNS/mismatch-control/kld.jsonl"
if run_gate mismatch LABEL=arm PAIRED_WITH="$RUNS/mismatch-control" FAKE_WRONG=1; then
  echo 'FAIL mismatched digest unexpectedly paired' >&2
  exit 1
fi
echo 'PASS mismatched digest run refused as expected'

if run_gate profile-write LABEL=write FAKE_EPROF_WRITE=1; then
  echo 'FAIL deliberate profile write unexpectedly passed' >&2
  exit 1
fi
echo 'PASS deliberate profile write refused as expected'

python3 "$ROOT/fixtures/verify_harness.py" "$RUNS" "$FIX/profile.eprof" "$RUNS/profile.sha256"
echo 'PASS all synthetic harness receipts verified'
