#!/usr/bin/env bash
# test-heavy-slot.sh - self-check for require_heavy_slot (bench-env.sh, issue #42).
# Runs without touching any live service: no llama-swap, no model, no GPU queries against the
# real driver (the GPU gate is exercised through a mocked nvidia-smi on PATH).
#
#   bash bench-models/test-heavy-slot.sh
set -u
REPO="$(cd -- "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck source=bench-models/bench-env.sh
source "$REPO/bench-models/bench-env.sh"

cd "$REPO" # so pid-based ownership checks below see a controlled cwd

PASS=0; FAIL=0
ok() { echo "PASS: $1"; PASS=$((PASS + 1)); }
no() { echo "FAIL: $1"; FAIL=$((FAIL + 1)); }

TDIR="$(mktemp -d "${TMPDIR:-/tmp}/l3ms-heavy-slot-test.XXXXXX")"
HOLDER_PID=""
cleanup() {
  [ -n "$HOLDER_PID" ] && kill "$HOLDER_PID" 2>/dev/null
  rm -rf "$TDIR"
}
trap cleanup EXIT

reset_slot() { # release the lock this test shell may hold, so the next case starts fresh
  exec 9>&- 2>/dev/null || true
  unset L3MS_HEAVY_SLOT_HELD
}

# --- 1. flock contention: another process holds the lock -> refusal after HEAVY_SLOT_WAIT ---
LOCK1="$TDIR/heavy-1.lock"
flock "$LOCK1" -c 'sleep 8' & HOLDER_PID=$!
sleep 0.3 # let the holder take the lock
if L3MS_HEAVY_LOCK="$LOCK1" HEAVY_SLOT_WAIT=2 HEAVY_POLL=1 MIN_AVAIL_MIB=1 L3MS_SKIP_GPU_CHECK=1 \
    require_heavy_slot 2>"$TDIR/lock.err"; then
  no "lock contention: expected refusal while $LOCK1 held"
else
  grep -q "another heavy job holds" "$TDIR/lock.err" && ok "lock contention refuses with a clean reason" \
    || no "lock contention refusal message missing"
fi
kill "$HOLDER_PID" 2>/dev/null; wait "$HOLDER_PID" 2>/dev/null; HOLDER_PID=""
reset_slot

# --- 2. low RAM: MIN_AVAIL_MIB above total RAM -> refusal after HEAVY_RAM_WAIT ---
LOCK2="$TDIR/heavy-2.lock"
TOTAL_MIB="$(awk '/^MemTotal:/ {print int($2 / 1024)}' /proc/meminfo)"
if L3MS_HEAVY_LOCK="$LOCK2" MIN_AVAIL_MIB="$((TOTAL_MIB + 1))" HEAVY_RAM_WAIT=0 HEAVY_POLL=1 \
    L3MS_SKIP_GPU_CHECK=1 require_heavy_slot 2>"$TDIR/ram.err"; then
  no "low RAM: expected refusal with MIN_AVAIL_MIB above MemTotal"
else
  grep -q "MemAvailable" "$TDIR/ram.err" && ok "low-RAM refusal names MemAvailable" \
    || no "low-RAM refusal message missing"
fi
reset_slot

# --- 3. GPU owner check via a mocked nvidia-smi on PATH ---
MOCK="$TDIR/bin"; mkdir -p "$MOCK"
cat > "$MOCK/nvidia-smi" <<'EOF'
#!/usr/bin/env bash
# Mock driver: prints whatever L3MS_MOCK_GPU_LINES holds, one "pid, name, used" row per line.
[ -n "${L3MS_MOCK_GPU_LINES:-}" ] && printf '%s\n' "$L3MS_MOCK_GPU_LINES"
exit 0
EOF
chmod +x "$MOCK/nvidia-smi"

LOCK3="$TDIR/heavy-3.lock"
gpu_case() { # <desc> <mocked nvidia-smi output> <expect: pass|refuse> [ENV=VAL ...]
  local desc="$1" lines="$2" expect="$3"; shift 3
  local envs=("PATH=$MOCK:/usr/bin:/bin" "HOME=${HOME:-/root}" "L3MS_HEAVY_LOCK=$LOCK3"
              "MIN_AVAIL_MIB=1" "HEAVY_SLOT_WAIT=2" "HEAVY_POLL=1" "L3MS_MOCK_GPU_LINES=$lines")
  local rc=0
  env "${envs[@]}" "$@" bash -c "source '$REPO/bench-models/bench-env.sh'; require_heavy_slot" \
    2>"$TDIR/gpu.err" || rc=$?
  if [ "$rc" -eq 0 ]; then
    [ "$expect" = pass ] && ok "$desc" || no "$desc (expected refusal, got pass)"
  else
    [ "$expect" = refuse ] && ok "$desc" || { no "$desc (expected pass, got refusal)"; sed 's/^/    /' "$TDIR/gpu.err"; }
  fi
  reset_slot
}

gpu_case "foreign GPU process refuses (pid gone, unverifiable)" "999999, mpv, 512 MiB" refuse
gpu_case "allowlisted engine name passes" "999998, strata, 8192 MiB" pass
gpu_case "desktop compositor ignored" "999997, kwin_wayland, 90 MiB" pass
gpu_case "L3MS_GPU_ALLOW extends the allowlist" "999996, mpv, 512 MiB" pass L3MS_GPU_ALLOW=mpv
gpu_case "empty driver output passes" "" pass
# Real live pid outside the repo (cwd /tmp): a real foreign compute process.
( cd /tmp && sleep 60 ) & SPID=$!; sleep 0.2
gpu_case "live foreign pid refuses" "$SPID, mpv, 100 MiB" refuse
kill "$SPID" 2>/dev/null; wait "$SPID" 2>/dev/null
# This shell's own pid, cwd is the repo: repo-owned process passes.
gpu_case "repo-owned pid passes (own shell pid)" "$$, bash, 1 MiB" pass

# --- 4. acquire path, lock held until exit, idempotent re-call ---
LOCK4="$TDIR/heavy-4.lock"
if L3MS_HEAVY_LOCK="$LOCK4" MIN_AVAIL_MIB=1 L3MS_SKIP_GPU_CHECK=1 require_heavy_slot; then
  ok "acquire path passes (sets L3MS_HEAVY_SLOT_HELD)"
  if env L3MS_HEAVY_LOCK="$LOCK4" MIN_AVAIL_MIB=1 HEAVY_SLOT_WAIT=1 HEAVY_POLL=1 L3MS_SKIP_GPU_CHECK=1 \
      bash -c "source '$REPO/bench-models/bench-env.sh'; require_heavy_slot" 2>/dev/null; then
    no "second process acquired the lock while this shell holds it"
  else
    ok "second process refused while the lock is held"
  fi
  if require_heavy_slot; then ok "re-call in holding shell is a RAM-only check"; else no "idempotent re-call refused"; fi
else
  no "acquire path refused on an idle box"
fi

# --- 5. router lifecycle (require_router_down, issue #52) through a mocked systemctl ---
# The mock keeps the unit state in a file and appends every call to a log, so a case can assert
# both what happened to the unit and that nothing else touched it.
RMOCK="$TDIR/rbin"; mkdir -p "$RMOCK"
cat > "$RMOCK/systemctl" <<'EOF'
#!/usr/bin/env bash
# Mock systemctl --user: is-active reads, stop/start write $L3MS_MOCK_ROUTER_STATE.
# L3MS_MOCK_STOP_FAILS=<n>    fail the first n stop calls, then succeed
# L3MS_MOCK_STAY_ACTIVE=1     is-active keeps answering "active" even after a stop (a stuck unit)
state="${L3MS_MOCK_ROUTER_STATE:?}"
log="${L3MS_MOCK_ROUTER_LOG:-/dev/null}"
printf '%s\n' "$*" >> "$log"
for a in "$@"; do
  case "$a" in
    is-active)
      [ "${L3MS_MOCK_STAY_ACTIVE:-0}" = 1 ] && exit 0
      [ "$(cat "$state" 2>/dev/null)" = active ] && exit 0 || exit 3 ;;
    stop)
      attempts=$(( $(cat "$log.stops" 2>/dev/null || echo 0) + 1 ))
      printf '%s\n' "$attempts" > "$log.stops"
      [ "$attempts" -le "${L3MS_MOCK_STOP_FAILS:-0}" ] && exit 1
      [ "${L3MS_MOCK_STOP_RC:-0}" -ne 0 ] && exit "${L3MS_MOCK_STOP_RC}"
      printf 'inactive\n' > "$state"; exit 0 ;;
    start) printf 'active\n' > "$state"; exit 0 ;;
  esac
done
exit 0
EOF
chmod +x "$RMOCK/systemctl"

# router_case <desc> <expect: pass|refuse> <initial state> <body> [NAME=VAL ...]
# Runs <body> in a child shell so its EXIT trap fires; leaves $RSTATE and $RLOG for assertions.
router_case() {
  local desc="$1" expect="$2" init="$3" body="$4"; shift 4
  printf '%s\n' "$init" > "$RSTATE"
  : > "$RLOG"; rm -f "$RLOG.stops"
  local rc=0
  env PATH="$RMOCK:/usr/bin:/bin" "$@" \
      L3MS_MOCK_ROUTER_STATE="$RSTATE" L3MS_MOCK_ROUTER_LOG="$RLOG" \
      L3MS_ROUTER_STOP_WAIT=2 L3MS_ROUTER_SETTLE=0 \
      bash -c "source '$REPO/bench-models/bench-env.sh'; $body" >"$TDIR/router.out" 2>"$TDIR/router.err" || rc=$?
  if [ "$rc" -eq 0 ]; then
    [ "$expect" = pass ] && ok "$desc" || { no "$desc (expected refusal, got pass)"; sed 's/^/    /' "$TDIR/router.err"; }
  else
    [ "$expect" = refuse ] && ok "$desc" || { no "$desc (expected pass, got rc=$rc)"; sed 's/^/    /' "$TDIR/router.err"; }
  fi
}
router_state() { cat "$RSTATE" 2>/dev/null; }
router_calls() { grep -c -- "$1" "$RLOG" 2>/dev/null || true; } # count calls to one systemctl verb

RSTATE="$TDIR/router.state"; RLOG="$TDIR/router.log"

router_case "router: stop while active, restored on EXIT" pass active \
  'require_router_down || exit 9; [ "$(cat "$L3MS_MOCK_ROUTER_STATE")" = inactive ] || exit 8'
[ "$(router_state)" = active ] && ok "router: EXIT restored the unit it stopped" \
  || no "router: unit left $(router_state) after a run that stopped an active router"
[ "$(router_calls stop)" = 1 ] && ok "router: exactly one stop call" || no "router: $(router_calls stop) stop calls, want 1"
[ "$(router_calls start)" = 1 ] && ok "router: exactly one start call" || no "router: $(router_calls start) start calls, want 1"

router_case "router: already stopped stays stopped (no start on EXIT)" pass inactive \
  'require_router_down || exit 9'
[ "$(router_state)" = inactive ] && ok "router: prior inactive state preserved" \
  || no "router: started a router that was already down (state $(router_state))"
[ "$(router_calls start)" = 0 ] && ok "router: no start call for an inactive unit" \
  || no "router: $(router_calls start) start calls for an inactive unit"

router_case "router: re-call is a no-op (one stop for two calls)" pass active \
  'require_router_down || exit 9; require_router_down || exit 9'
[ "$(router_calls stop)" = 1 ] && ok "router: second call did not stop again" \
  || no "router: $(router_calls stop) stop calls for two require_router_down calls"

router_case "router: failed stop refuses and restores nothing" refuse active \
  'require_router_down' L3MS_MOCK_STOP_RC=1
[ "$(router_calls start)" = 0 ] && ok "router: no start after a failed stop" \
  || no "router: start called after a failed stop"
[ "$(router_state)" = active ] && ok "router: a failed stop leaves the unit alone" \
  || no "router: state $(router_state) after a failed stop"

router_case "router: a failed stop is retried, not silently skipped" pass active \
  'require_router_down && exit 8; require_router_down || exit 9' L3MS_MOCK_STOP_FAILS=1
[ "$(router_calls stop)" = 2 ] && ok "router: retry after a failed stop attempted the stop again" \
  || no "router: $(router_calls stop) stop calls after one failed stop plus a retry, want 2"
[ "$(router_state)" = active ] && ok "router: retry restored the unit through the chained trap" \
  || no "router: unit left $(router_state) after a retried stop"

router_case "router: a stop that never takes effect refuses" refuse active \
  'require_router_down' L3MS_MOCK_STAY_ACTIVE=1 L3MS_ROUTER_STOP_WAIT=1
[ "$(router_calls start)" = 0 ] && ok "router: stop-wait timeout does not start the unit on EXIT" \
  || no "router: $(router_calls start) start calls after a stop that never took effect"

router_case "router: explicit restore then EXIT start only once" pass active \
  'require_router_down || exit 9; bench_router_restore || exit 9; [ "$(cat "$L3MS_MOCK_ROUTER_STATE")" = active ] || exit 8'
[ "$(router_calls start)" = 1 ] && ok "router: explicit restore is not repeated on EXIT" \
  || no "router: $(router_calls start) start calls after an explicit restore"

router_case "router: an existing EXIT handler still runs" pass active \
  "trap 'printf prev > \"$TDIR/router.prev\"' EXIT; require_router_down || exit 9"
[ "$(cat "$TDIR/router.prev" 2>/dev/null)" = prev ] && ok "router: chained the previous EXIT handler" \
  || no "router: the previous EXIT handler was dropped"
[ "$(router_state)" = active ] && ok "router: restored with a chained handler installed" \
  || no "router: unit left $(router_state) with a chained handler"

# --- 6. no supported harness re-implements the slot or the router lifecycle ---
# bench-env.sh owns both (issues #42 and #52). A harness may mention the unit in a comment, in an
# operator hint, or inside a heredoc message; what it may not do is run its own stop/start or spin
# on /proc/meminfo. Line-anchored, so commented-out lines do not count as violations.
own_gate() { # <label> <grep pattern> -> PASS/FAIL over the supported harnesses
  local label="$1" pattern="$2" hits
  hits="$(grep -rlE "$pattern" bench-models/*.sh 2>/dev/null | grep -vE 'bench-env\.sh|test-heavy-slot\.sh' || true)"
  if [ -z "$hits" ]; then
    ok "no supported harness $label"
  else
    no "supported harness(es) still $label: $(echo "$hits" | tr '\n' ' ')"
  fi
}
own_gate "runs its own router stop/start" "^[[:space:]]*(systemctl --user (stop|start) llama-swap\.service|trap 'systemctl --user)"
own_gate "spins on its own MemAvailable loop" "awk '/MemAvailable/"
own_gate "hand-rolls a router state restore" "router_was_active|restore_router"
# require_router_down chains onto the EXIT handler that exists when it runs, so a harness may not
# install or clear an EXIT trap after it: that silently drops the router restore.
trap_after="$(awk '
  FNR == 1 { settled = 0 }
  /^[[:space:]]*#/ { next }
  /require_router_down/ { settled = 1; next }
  settled && /^[[:space:]]*trap[[:space:]]/ && /EXIT/ { printf "%s:%d ", FILENAME, FNR }
' $(ls bench-models/*.sh | grep -vE 'bench-env\.sh|test-heavy-slot\.sh'))"
if [ -z "$trap_after" ]; then
  ok "no harness installs or clears an EXIT trap after require_router_down"
else
  no "EXIT trap after require_router_down (drops the router restore): $trap_after"
fi

# A wrapper stops the router and every arm it spawns must leave the unit alone: the child sees an
# inactive unit, so it neither stops nor starts anything, and the wrapper still restores at exit.
router_case "router: a child arm leaves the stopped unit alone" pass active \
  "require_router_down || exit 9; bash -c 'source \"$REPO\"/bench-models/bench-env.sh; require_router_down || exit 9' || exit 8"
[ "$(router_state)" = active ] && ok "router: wrapper restored after its child arms" \
  || no "router: unit left $(router_state) after a wrapper with child arms"
[ "$(router_calls stop)" = 1 ] && ok "router: child arm did not stop the unit again" \
  || no "router: $(router_calls stop) stop calls, want 1 for a wrapper plus one child"

# --- slot log and gpu-slot.sh: who has the GPU, why, and release after success, failure and TERM ---
SLOT="$REPO/maintenance/gpu-slot.sh"; SLOCK="$TDIR/slot.lock"
slot() { env -u L3MS_HEAVY_SLOT_HELD -u L3MS_GPU_LOG_DIR L3MS_HEAVY_LOCK="$SLOCK" L3MS_SKIP_GPU_CHECK=1 HEAVY_POLL=1 MIN_AVAIL_MIB=1 "$SLOT" "$@"; }
slot run --who alice --why "kld gate" -- bash -c 'exit 7' >/dev/null 2>&1; rc=$?
[ "$rc" = 7 ] && slot log | grep -q 'RELEASE .*who=alice why=kld gate (exit 7)' && ok "gpu-slot: job exit code and release are recorded" \
  || no "gpu-slot: rc=$rc or RELEASE line missing"
slot run --who bob --why "no reason needed" -- 2>/dev/null; [ $? = 2 ] && ok "gpu-slot: refuses without a command" || no "gpu-slot: ran without a command"
slot run --who carol --why "long job" -- bash -c "setsid sleep 20.25; true" >/dev/null 2>&1 & sleep 1
slot status | grep -q 'BUSY.*who=carol why=long job' && ok "gpu-slot: status names the holder" || no "gpu-slot: holder missing from status"
slot run --who dave --why "in a hurry" --wait 1 -- true >/dev/null 2>&1 && no "gpu-slot: ran while busy" || ok "gpu-slot: refuses while busy"
pkill -TERM -f "$SLOT run --who carol" ; sleep 1
! pgrep -f 'sleep 20.25' >/dev/null && slot status | grep -q '^slot: free' && slot log | grep -q 'RELEASE .*who=carol.*(exit 143)' && ok "gpu-slot: TERM stops the job and frees the slot" \
  || no "gpu-slot: slot still busy after TERM"
slot run --who erin --why nested -- bash -c "source '$REPO/bench-models/bench-env.sh'; HEAVY_SLOT_WAIT=0 require_heavy_slot" >/dev/null 2>&1 \
  && ok "gpu-slot: a harness inside the job reuses the slot" || no "gpu-slot: nested harness was refused"

echo "test-heavy-slot: $PASS passed, $FAIL failed"
[ "$FAIL" -eq 0 ]