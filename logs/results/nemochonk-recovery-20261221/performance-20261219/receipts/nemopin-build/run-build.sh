#!/bin/bash
# nemopin isolated decode-candidate build (sm_89, CPU-only). Evidence: receipts/nemopin-build/.
set -u
E=<L3MS_ROOT>/.local/nemochonk-recovery/performance-20261219/receipts/nemopin-build
export TMPDIR="$E/tmp" TEMP="$E/tmp" TMP="$E/tmp"
WT=<L3MS_ROOT>-wt/nemochonk-decode-port
echo "TMPDIR=$TMPDIR"
echo "=== configure ==="
cmake -S "$WT/engine/src/nemochonk" -B "$WT/build-decode" -G Ninja \
  -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_CUDA_ARCHITECTURES=89 \
  -DCMAKE_CUDA_COMPILER=/opt/cuda/bin/nvcc
rc=$?
echo "CMAKE-EXIT=$rc"
if [ $rc -ne 0 ]; then exit $rc; fi
echo "=== build: ninja all -j6 ==="
ninja -C "$WT/build-decode" all -j6
rc=$?
echo "NINJA-EXIT=$rc"
exit $rc
