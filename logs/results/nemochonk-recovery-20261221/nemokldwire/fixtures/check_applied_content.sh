#!/usr/bin/env bash
set -euo pipefail
OUT=$(cd -- "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
APPLY="$OUT/fixtures/apply"
rm -rf "$APPLY"
mkdir -p "$APPLY"
cp -a "$OUT/baseline/l3ms" "$APPLY/l3ms"
cp -a "$OUT/baseline/src-v3" "$APPLY/src-v3"
cp -a "$OUT/baseline/src-pre" "$APPLY/src-pre"
(cd "$APPLY/l3ms" && git apply "$OUT/kld-gate-wiring.patch")
(cd "$APPLY/src-v3" && git apply "$OUT/eprof-readonly.patch")
(cd "$APPLY/src-pre" && git apply "$OUT/eprof-readonly-live-incremental.patch")
for rel in \
  bench-models/qwen4-strata-kld.py \
  bench-models/nemochonk-kld.sh \
  logs/results/nemochonk-20261218/sweep/steady.py \
  logs/results/nemochonk-20261218/sweep/summarize_sweep.py \
  logs/results/nemochonk-20261218/sweep/champ-v4/table.md \
  logs/results/nemochonk-20261218/sweep/champ-v4/README.md; do
  cmp "$APPLY/l3ms/$rel" "$OUT/work/l3ms/$rel"
done
for rel in engine/src/nemochonk/nc_engine.cu engine/src/nemochonk/nc_http_server.hpp; do
  cmp "$APPLY/src-v3/$rel" "$OUT/work/src-v3/$rel"
done
cmp "$APPLY/src-pre/engine/src/nemochonk/nc_engine.cu" "$OUT/work/src-pre/engine/src/nemochonk/nc_engine.cu"
echo 'PASS applied patches reproduce every tested work file byte-for-byte (9 files)'
