#!/usr/bin/env bash
# Validate an RTX 4070 profile and run a GPU-slotted adastrata A/B benchmark
# using maintenance/gpu-slot.sh --router-down and tools/ada_profile.py.
#
# Env overrides:
#   PROFILE=qwen38|inkling|nemochonk   (default: qwen38)
#   MODE=compare|tune                  (default: compare)
#   ADA_DIR=/path/to/adastrata         (default: $L3MS_ROOT/vendor/adastrata-integration)
#   TUNE_ARMS="base ... base"          (when MODE=tune on qwen38)
#   DRY_RUN=1                          (validate profiles and print command without claiming GPU)
set -euo pipefail

SCRIPT_ROOT="$(cd -- "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"

find_vendor_root() {
  if [[ -d "$SCRIPT_ROOT/vendor/adastrata-integration" ]]; then
    echo "$SCRIPT_ROOT"
    return
  fi
  if [[ -d "/home/kchauhan/repos/l3ms/vendor/adastrata-integration" ]]; then
    echo "/home/kchauhan/repos/l3ms"
    return
  fi
  echo "$SCRIPT_ROOT"
}

L3MS_ROOT="${L3MS_ROOT:-$(find_vendor_root)}"
ADA_DIR="${ADA_DIR:-$L3MS_ROOT/vendor/adastrata-integration}"
PROFILE="${PROFILE:-qwen38}"
MODE="${MODE:-compare}"
DRY_RUN="${DRY_RUN:-0}"

case "$PROFILE" in
  qwen38)
    CONTROL_JSON="${CONTROL_JSON:-$L3MS_ROOT/vendor/polystrata-lean/strata-ud-iq2_xs-ple_q8.json}"
    ;;
  inkling)
    CONTROL_JSON="${CONTROL_JSON:-$L3MS_ROOT/vendor/polystrata-lean/polystrata-inkling2-iq3s-256k.json}"
    ;;
  nemochonk)
    CONTROL_JSON="${CONTROL_JSON:-$L3MS_ROOT/vendor/strata-ncx-0244/strata-nemochonk-iq3s-vision.json}"
    ;;
  *)
    echo "Unknown PROFILE=$PROFILE (expected qwen38, inkling, nemochonk)" >&2
    exit 2
    ;;
esac

ADA_DIR="$(realpath -e "$ADA_DIR")"
CONTROL_JSON="$(realpath -e "$CONTROL_JSON")"
export ADA_DIR CONTROL_JSON
cd "$L3MS_ROOT"

echo "=== 1. Hardware Profile Validation ($PROFILE) ==="
python3 "$ADA_DIR/tools/ada_profile.py" "$PROFILE" "$CONTROL_JSON"

if [[ "$MODE" == "compare" ]]; then
  python3 "$SCRIPT_ROOT/.agents/skills/adastrata-cherry-pick/scripts/ada_guard.py" "$PROFILE"
fi

echo "=== 2. Preflight (CPU Governor & GPU Slot) ==="
"$L3MS_ROOT/maintenance/cpu-power-state.sh" check
"$L3MS_ROOT/maintenance/gpu-slot.sh" status

if [[ "$MODE" == "tune" ]]; then
  if [[ "$PROFILE" != "qwen38" ]]; then
    echo "MODE=tune uses bench-strata-tuning-ab.sh and only supports PROFILE=qwen38" >&2
    exit 2
  fi
  CMD=(env "SRC_CFG=$CONTROL_JSON" "ENGINE=$ADA_DIR/build/strata" "ARMS=${TUNE_ARMS:-base kv_grow base}" bash "$L3MS_ROOT/bench-models/bench-strata-tuning-ab.sh")
elif [[ "$MODE" == "compare" ]]; then
  COMPARE_SCRIPT="$SCRIPT_ROOT/.agents/skills/adastrata-cherry-pick/scripts/compare_ada.py"
  OUT_DIR="${OUT_DIR:-$(mktemp -d /tmp/ada-bench-XXXXXX)}"
  echo "Comparison output: $OUT_DIR/arms"
  CMD=(python3 "$COMPARE_SCRIPT" "$OUT_DIR/arms" "${PROFILE}-before" "${PROFILE}-candidate" "${PROFILE}-after")
else
  echo "Unknown MODE=$MODE" >&2
  exit 2
fi

if [[ "$DRY_RUN" == "1" ]]; then
  echo "DRY_RUN=1 — would execute under maintenance/gpu-slot.sh --router-down:"
  printf '  %q' "${CMD[@]}"
  echo
  if [[ "$MODE" == "compare" ]]; then "${CMD[@]}" --validate; fi
  exit 0
fi

exec "$L3MS_ROOT/maintenance/gpu-slot.sh" run --router-down \
  --who "ada-bench-${PROFILE}" \
  --why "adastrata ${PROFILE} ${MODE} A/B" -- \
  "${CMD[@]}"
