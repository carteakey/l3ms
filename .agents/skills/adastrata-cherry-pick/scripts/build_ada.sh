#!/usr/bin/env bash
# Build lean Ada Lovelace (sm_89) targets in carteakey/adastrata without
# touching live serving binaries in vendor/polystrata-lean.
#
# Env overrides:
#   ADA_DIR=/path/to/checkout   (default: $L3MS_ROOT/vendor/adastrata-integration)
#   TARGET=all|strata|strata-poly|strata-nemochonk   (default: all)
#   JOBS=4                      (default: 4 to avoid nvcc OOM while serving)
#   NCX_BUILD_TESTS=ON|OFF      (default: OFF)
set -euo pipefail

find_l3ms_root() {
  local dir
  dir="$(cd -- "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"
  if [[ -d "$dir/vendor/adastrata-integration" ]]; then
    echo "$dir"
    return
  fi
  if [[ -d "/home/kchauhan/repos/l3ms/vendor/adastrata-integration" ]]; then
    echo "/home/kchauhan/repos/l3ms"
    return
  fi
  echo "$dir"
}

L3MS_ROOT="${L3MS_ROOT:-$(find_l3ms_root)}"
ADA_DIR="${ADA_DIR:-$L3MS_ROOT/vendor/adastrata-integration}"
TARGET="${TARGET:-all}"
JOBS="${JOBS:-4}"
NCX_BUILD_TESTS="${NCX_BUILD_TESTS:-OFF}"

if [[ ! -x "$ADA_DIR/tools/build-ada.sh" ]]; then
  echo "build-ada.sh not found in $ADA_DIR/tools" >&2
  exit 1
fi

export PATH="/opt/cuda/bin:$PATH"
ADA_DIR="$(realpath -e "$ADA_DIR")"
python3 "$(dirname "${BASH_SOURCE[0]}")/ada_guard.py" build "$L3MS_ROOT" "$ADA_DIR" "$TARGET"
cd "$ADA_DIR"

cmake_common=(-G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_CUDA_ARCHITECTURES=89 -DCMAKE_CUDA_COMPILER=/opt/cuda/bin/nvcc)

case "$TARGET" in
  all)
    echo "=== Building all three adastrata targets (sm_89, JOBS=$JOBS, NCX_BUILD_TESTS=$NCX_BUILD_TESTS) ==="
    JOBS="$JOBS" NCX_BUILD_TESTS="$NCX_BUILD_TESTS" "$ADA_DIR/tools/build-ada.sh"
    BINS=("$ADA_DIR/build/strata" "$ADA_DIR/build/strata-poly" "$ADA_DIR/build-ncx/strata-nemochonk")
    ;;
  strata|strata-poly)
    echo "=== Building $TARGET (sm_89, JOBS=$JOBS) ==="
    cmake -S engine -B build "${cmake_common[@]}" -DSTRATA_ENABLE_CUDA=ON -DSTRATA_BUILD_POLY=ON -DSTRATA_BUILD_TESTS=OFF
    cmake --build build --target "$TARGET" --parallel "$JOBS"
    BINS=("$ADA_DIR/build/$TARGET")
    ;;
  strata-nemochonk|ncx)
    echo "=== Building strata-nemochonk (sm_89, JOBS=$JOBS, NCX_BUILD_TESTS=$NCX_BUILD_TESTS) ==="
    cmake -S engine/src/nemochonk -B build-ncx "${cmake_common[@]}" -DNCX_BUILD_TESTS="$NCX_BUILD_TESTS"
    cmake --build build-ncx --parallel "$JOBS"
    cmake -E create_symlink ncx build-ncx/strata-nemochonk
    BINS=("$ADA_DIR/build-ncx/strata-nemochonk")
    ;;
  *)
    echo "Unknown TARGET=$TARGET (expected all, strata, strata-poly, strata-nemochonk)" >&2
    exit 2
    ;;
esac

echo
echo "=== Build Artifacts & sm_89 Verification ==="
for bin in "${BINS[@]}"; do
  if [[ ! -x "$bin" ]]; then
    echo "Missing executable: $bin" >&2
    exit 1
  fi
  ls -lhL "$bin"
  if command -v cuobjdump >/dev/null 2>&1; then
    arches="$(cuobjdump --list-elf "$bin" 2>/dev/null | grep -oE 'sm_[0-9]+' | sort -u | tr '\n' ' ')"
    echo "  CUDA arches: ${arches:-none detected}"
  fi
done
