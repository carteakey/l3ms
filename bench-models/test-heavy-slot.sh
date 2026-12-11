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

echo "test-heavy-slot: $PASS passed, $FAIL failed"
[ "$FAIL" -eq 0 ]