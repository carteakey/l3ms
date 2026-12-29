#!/usr/bin/env bash
# Sync PolyStrata + Strata tracking refs in carteakey/adastrata, rank Ada sm_89
# upstream commits, and check fork patch coverage.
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

if [[ ! -d "$ADA_DIR/tools" ]]; then
  echo "adastrata integration checkout not found at $ADA_DIR" >&2
  echo "Set ADA_DIR=/path/to/adastrata-checkout to override." >&2
  exit 1
fi

SYNC_ARGS=()
if [[ "${NO_FETCH:-0}" == "1" ]]; then
  SYNC_ARGS+=(--no-fetch)
fi

echo "=== 1. Upstream Tracking Sync ==="
"$ADA_DIR/tools/sync-upstream.sh" "${SYNC_ARGS[@]}"

echo "=== 2. Fork Patch Coverage & Upstream Overlap ==="
"$ADA_DIR/tools/check-patches.sh"

echo
echo "=== 3. Ranked Upstream Audit ==="
"$ADA_DIR/tools/audit-upstream.sh" --limit "${AUDIT_LIMIT:-20}" "$@"
