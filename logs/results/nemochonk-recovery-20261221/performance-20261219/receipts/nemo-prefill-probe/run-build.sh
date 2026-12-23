#!/bin/bash
# nemo-prefill-probe reproduce script (CPU configure/build only; no GPU executable is run).
# Wave 10 bounded direct-converter bandwidth + parity probe, fix2 base
# (HEAD 545158e5bb1efe057a134a6117883744731b8b47, tracked-diff SHA-256
#  da1adda3e3cf688cf7efd92b1f82da1e20bbc762ca2cc7068f8ddaef180d2552).
set -x
WT=<L3MS_ROOT>-wt/nemochonk-prefill-probe
EV=<L3MS_ROOT>/.local/nemochonk-recovery/performance-20261219/receipts/nemo-prefill-probe
mkdir -p "$EV/tmp"
export TMPDIR="$EV/tmp" TEMP="$EV/tmp" TMP="$EV/tmp"
cmake -S "$WT/engine/src/nemochonk" \
      -B "$WT/build-prefill-probe" -G Ninja \
      -DCMAKE_BUILD_TYPE=Release -DCMAKE_CUDA_ARCHITECTURES=89 \
      -DCMAKE_CUDA_COMPILER=/opt/cuda/bin/nvcc
ninja -C "$WT/build-prefill-probe" all -j6
sha256sum "$WT/build-prefill-probe/nc_prefill_probe" \
          "$WT/build-prefill-probe/nc_unit_test" \
          "$WT/build-prefill-probe/strata-nemochonk"
