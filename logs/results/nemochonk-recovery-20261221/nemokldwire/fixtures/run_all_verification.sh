#!/usr/bin/env bash
set -euo pipefail
OUT=$(cd -- "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
PY=<L3MS_ROOT>/.venv-comfy/bin/python
L3MS=<L3MS_ROOT>
SRC=$L3MS/vendor/strata-nemochonk-ab

echo "CPU-only offline verification: $(date -u +%Y-%m-%dT%H:%M:%SZ)"
echo 'No model is loaded; no GPU, router, lock, or serving service is used.'

echo; echo '== Syntax =='
bash -n "$OUT/work/l3ms/bench-models/nemochonk-kld.sh"
"$PY" -m py_compile \
  "$OUT/work/l3ms/bench-models/qwen4-strata-kld.py" \
  "$OUT/work/l3ms/logs/results/nemochonk-20261218/sweep/steady.py" \
  "$OUT/work/l3ms/logs/results/nemochonk-20261218/sweep/summarize_sweep.py"
echo 'PASS bash -n and py_compile'

echo; echo '== JSONL pairing =='
"$PY" "$OUT/fixtures/test_kld_pairing.py"

echo; echo '== Deterministic champ-v4 recomputation =='
python3 "$OUT/fixtures/recompute_champ_v4.py"
python3 "$OUT/fixtures/test_steady_metrics.py"

echo; echo '== Real harness with synthetic reference/candidate executables =='
bash "$OUT/fixtures/run_harness_tests.sh"

echo; echo '== Engine patch scope =='
python3 "$OUT/fixtures/test_eprof_patch.py"

echo; echo '== git apply --check: frozen baselines =='
(cd "$OUT/baseline/l3ms" && git apply --check "$OUT/kld-gate-wiring.patch")
echo 'PASS kld-gate-wiring.patch against frozen l3ms snapshot'
(cd "$OUT/baseline/src-v3" && git apply --check "$OUT/eprof-readonly.patch")
echo 'PASS eprof-readonly.patch against frozen src-v3 snapshot'
(cd "$OUT/baseline/src-pre" && git apply --check "$OUT/eprof-readonly-live-incremental.patch")
echo 'PASS eprof-readonly-live-incremental.patch against frozen src-pre snapshot'

echo; echo '== git apply --check: live trees (read-only) =='
(cd "$L3MS" && git apply --check "$OUT/kld-gate-wiring.patch")
echo 'PASS kld-gate-wiring.patch against live l3ms'
(cd "$SRC/src-v3" && git apply --check "$OUT/eprof-readonly.patch")
echo 'PASS eprof-readonly.patch against live src-v3'
(cd "$SRC/src-pre" && git apply --check "$OUT/eprof-readonly-live-incremental.patch")
echo 'PASS eprof-readonly-live-incremental.patch against live src-pre'

echo; echo '== Applied content identity =='
bash "$OUT/fixtures/check_applied_content.sh"

echo; echo '== Artifact hashes =='
sha256sum "$OUT/baseline/SHA256SUMS" "$OUT/kld-gate-wiring.patch" \
  "$OUT/eprof-readonly.patch" "$OUT/eprof-readonly-live-incremental.patch"
echo; echo 'ALL OFFLINE CHECKS PASSED'
