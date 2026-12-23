#!/usr/bin/env bash
# gpu-slot.sh - take the GPU for one job, and log who has it and why.
#
#   maintenance/gpu-slot.sh status            who has it now, and the last log lines
#   maintenance/gpu-slot.sh log [N]           last N log lines (default 20)
#   maintenance/gpu-slot.sh run --who NAME --why "REASON" [--router-down] [--wait SECONDS] -- COMMAND...
#
# `run` waits for the slot (default 1800 s), runs COMMAND, then frees the slot, also after a crash.
# --router-down stops llama-swap for the job and starts it again afterwards, only if it was running.
# Put several steps in one script and run that, so the slot is held for all of them. COMMAND must not
# leave servers behind: a leftover child keeps the slot. Bench harnesses inside COMMAND reuse the slot.
set -uo pipefail
source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)/bench-models/bench-env.sh"

usage() { sed -n '2,12s/^# \{0,1\}//p' "${BASH_SOURCE[0]}"; }
lock="${L3MS_HEAVY_LOCK:-/tmp/l3ms-heavy-job.lock}"

case "${1:-}" in
  status)
    # A separate process tests the lock, so this one never holds it.
    if [ ! -e "$lock" ] || flock -n "$lock" true; then echo "slot: free"
    else echo "slot: BUSY  $(bench_slot_holder)"; fi
    echo "llama-swap: $(bench_router_active && echo running || echo stopped)"
    if command -v nvidia-smi >/dev/null 2>&1; then
      echo "GPU processes:"; nvidia-smi --query-compute-apps=pid,process_name,used_memory --format=csv,noheader | sed 's/^/  /'
    fi
    echo "log: $(bench_slot_dir)/gpu-slot.log"; tail -n 6 "$(bench_slot_dir)/gpu-slot.log" 2>/dev/null | sed 's/^/  /' ;;
  log) tail -n "${2:-20}" "$(bench_slot_dir)/gpu-slot.log" 2>/dev/null || echo "no log yet" ;;
  run)
    shift; who=""; why=""; down=0; wait_s=1800
    while [ $# -gt 0 ]; do
      case "$1" in
        --who) who="${2:-}"; shift 2 || exit 2 ;;
        --why) why="${2:-}"; shift 2 || exit 2 ;;
        --wait) wait_s="${2:-}"; shift 2 || exit 2 ;;
        --router-down) down=1; shift ;;
        --) shift; break ;;
        *) echo "gpu-slot: unknown option $1" >&2; exit 2 ;;
      esac
    done
    if [ -z "$who" ] || [ -z "$why" ] || [ $# -eq 0 ]; then usage >&2; exit 2; fi
    [[ "$wait_s" =~ ^[0-9]+$ ]] || { echo "gpu-slot: --wait needs whole seconds" >&2; exit 2; }
    [ "${L3MS_HEAVY_SLOT_HELD:-0}" = 1 ] && { echo "gpu-slot: already inside a slot, run the command directly" >&2; exit 2; }
    export L3MS_SLOT_WHO="$who" L3MS_SLOT_WHY="$why"
    HEAVY_SLOT_WAIT="$wait_s" require_heavy_slot || exit 1
    export L3MS_HEAVY_SLOT_HELD
    rc=1; child=""; trap 'bench_slot_log RELEASE "exit $rc"' EXIT
    # Pass a stop request on to the job, then wait for it, so the slot is not freed under it.
    # Servers may detach into their own session, so list the whole tree before stopping it.
    tree() { local c; for c in $(pgrep -P "$1"); do tree "$c"; done; echo "$1"; }
    stop_child() {
      rc="$1"
      if [ -n "$child" ]; then
        # shellcheck disable=SC2046
        kill -TERM $(tree "$child") 2>/dev/null; wait "$child" 2>/dev/null
      fi
      exit "$rc"
    }
    trap 'stop_child 130' INT; trap 'stop_child 143' TERM
    if [ "$down" = 1 ]; then 
      require_router_down || exit 1
      [ "${L3MS_ROUTER_STOPPED:-0}" = 1 ] && bench_slot_log ROUTER "llama-swap stopped, starts again after this job"
    fi
    "$@" <&0 & child=$!
    wait "$child"; rc=$?; child="" ;;
  -h|--help|help) usage ;;
  *) usage >&2; exit 2 ;;
esac
[ "${rc:-0}" -eq 0 ] || exit "$rc"
