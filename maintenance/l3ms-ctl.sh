#!/usr/bin/env bash
# Operational helper for llama-swap.service on KPC.
# Reads LLAMA_SWAP_API_KEY in-process from the user systemd unit (or .env) so
# secrets are never echoed or passed inline on agent command lines.
set -euo pipefail

ROUTER_URL="${L3MS_ROUTER_URL:-http://127.0.0.1:8080}"
UI_PORT="${L3MS_UI_PORT:-8089}"
TAILSCALE_HOST="${L3MS_TAILSCALE_HOST:-yeti-cachy.llama-alnair.ts.net}"
ROOT="$(cd -- "$(dirname -- "$0")/.." && pwd)"
ROUTER_UNIT="${L3MS_ROUTER_UNIT:-llama-swap.service}"
MAINTENANCE_LOG="${L3MS_MAINTENANCE_LOG:-$ROOT/.local/maintenance/l3ms-ctl.log}"

load_api_key() {
  local key=""
  key="$(systemctl --user show "$ROUTER_UNIT" -p Environment --value 2>/dev/null \
    | tr ' ' '\n' | sed -n 's/^LLAMA_SWAP_API_KEY=//p' | head -n 1 || true)"
  if [[ -z "$key" && -f "$ROOT/.env" ]]; then
    key="$(sed -n 's/^LLAMA_SWAP_API_KEY=//p' "$ROOT/.env" | head -n 1 || true)"
  fi
  if [[ -z "$key" ]]; then
    echo "ERROR: could not read LLAMA_SWAP_API_KEY from $ROUTER_UNIT or $ROOT/.env" >&2
    exit 1
  fi
  printf '%s' "$key"
}

usage() {
  cat <<'EOF'
Usage: maintenance/l3ms-ctl.sh <command> [args]

Commands:
  health             Check router /health
  models             List model IDs from /v1/models
  wake <model>       Wake/load a model via /upstream/<model>/ and report elapsed time
  smoke <model>      Run a 64-token chat completion smoke test against <model>
  ui-check           Verify 0.0.0.0:8089 bind and Tailscale DNS HTTP status
  restart            Restart llama-swap.service cleanly (preferred over SIGHUP on fixed port 8089)
  maintenance status Show unit, mask, KillMode, listeners, GPU apps, and audit log
  maintenance on     Stop and mask the router for maintenance
  maintenance off    Unmask and start the router, then wait for /health

Maintenance options:
  --dry-run          Print lifecycle actions without changing services or writing the log
  --yes              Skip interactive confirmation for on/off
  --reason <text>    Record a short reason in the local maintenance audit log

Run `maintenance/l3ms-ctl.sh maintenance --help` for the maintenance workflow.
EOF
}

maintenance_usage() {
  cat <<'EOF'
Usage: maintenance/l3ms-ctl.sh maintenance <status|on|off> [options]

  status             Read-only unit, listener, GPU, and audit-log report
  on                 Stop and mask the router; active requests are interrupted
  off                Unmask and start the router; wait for router /health

Options for on/off:
  --dry-run          Print actions without changing services or writing the audit log
  --yes              Skip interactive confirmation
  --reason <text>    Record a short reason in .local/maintenance/l3ms-ctl.log

`on` refuses KillMode other than control-group and verifies that no non-desktop
GPU process remains before reporting success. `off` refuses listeners on :8080,
:8089, or :8188 and non-desktop GPU compute processes before starting. Start or
health failure triggers a stop+re-mask rollback. Neither command pauses client
services, drains active requests, replays failed jobs, or replaces smoke tests.
EOF
}

run_maintenance_step() {
  local dry_run="$1"
  shift
  if [[ "$dry_run" == "1" ]]; then
    printf '[dry-run]'
    printf ' %q' "$@"
    printf '\n'
    return 0
  fi
  "$@"
}

confirm_maintenance() {
  local assume_yes="$1"
  local action="$2"
  local reply=""
  if [[ "$assume_yes" == "1" ]]; then
    return 0
  fi
  if [[ ! -t 0 ]]; then
    echo "ERROR: $action requires confirmation; use --yes or --dry-run." >&2
    return 2
  fi
  read -r -p "Type 'yes' to $action: " reply
  if [[ "$reply" != "yes" ]]; then
    echo "Cancelled." >&2
    return 1
  fi
}

log_maintenance_event() {
  local action="$1"
  local detail="$2"
  local safe_detail=""
  safe_detail="$(printf '%s' "$detail" | tr '\r\n' '  ')"
  mkdir -p "$(dirname "$MAINTENANCE_LOG")"
  printf '%s action=%s %s\n' \
    "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$action" "$safe_detail" >> "$MAINTENANCE_LOG"
}

record_maintenance_event() {
  if ! log_maintenance_event "$1" "$2"; then
    echo "WARN: could not write $MAINTENANCE_LOG" >&2
  fi
}

router_active() {
  systemctl --user is-active "$ROUTER_UNIT" 2>/dev/null || true
}

router_enabled() {
  systemctl --user is-enabled "$ROUTER_UNIT" 2>/dev/null || true
}

router_killmode() {
  systemctl --user show "$ROUTER_UNIT" -p KillMode --value 2>/dev/null || true
}

router_root() {
  systemctl --user show "$ROUTER_UNIT" -p Environment --value 2>/dev/null \
    | tr ' ' '\n' | sed -n 's/^L3MS_ROOT=//p' | head -n 1 || true
}

router_listeners() {
  local pattern="$1"
  local out=""
  local rc=0
  if ! command -v ss >/dev/null 2>&1; then
    echo "ss unavailable; cannot verify maintenance ports" >&2
    return 1
  fi
  out="$(ss -ltnp 2>/dev/null)" || rc=$?
  if [[ "$rc" -ne 0 ]]; then
    echo "ss query failed; cannot verify maintenance ports" >&2
    return 1
  fi
  printf '%s\n' "$out" | grep -E "$pattern" || true
}

gpu_process_name() {
  local line="$1"
  local rest=""
  local name=""
  rest="${line#*,}"
  name="${rest%%,*}"
  name="${name#"${name%%[![:space:]]*}"}"
  name="${name%%[[:space:]]*}"
  name="${name##*/}"
  printf '%s\n' "$name"
}

sanitize_gpu_line() {
  local line="$1"
  local pid=""
  local memory=""
  local name=""
  pid="${line%%,*}"
  memory="${line##*,}"
  name="$(gpu_process_name "$line")"
  printf '%s, %s,%s\n' "$pid" "$name" "$memory"
}

print_gpu_apps() {
  if ! command -v nvidia-smi >/dev/null 2>&1; then
    echo "nvidia-smi unavailable"
    return 0
  fi
  local out=""
  local rc=0
  local line=""
  out="$(nvidia-smi --query-compute-apps=pid,process_name,used_memory --format=csv,noheader 2>/dev/null)" || rc=$?
  if [[ "$rc" -ne 0 ]]; then
    echo "nvidia-smi query failed"
    return 0
  fi
  while IFS= read -r line; do
    [[ -z "$line" ]] && continue
    sanitize_gpu_line "$line"
  done <<< "$out"
}

maintenance_gpu_ignored() {
  local name="$1"
  local item=""
  local -a extra=()
  case "$name" in
    kwin_wayland|kwin_x11|Xorg|Xwayland|gnome-shell|plasmashell|ardia)
      return 0
      ;;
  esac
  read -r -a extra <<< "${L3MS_MAINTENANCE_GPU_IGNORE:-}"
  for item in "${extra[@]}"; do
    if [[ "$name" == "$item" ]]; then
      return 0
    fi
  done
  return 1
}

maintenance_gpu_conflicts() {
  if [[ "${L3MS_MAINTENANCE_SKIP_GPU_CHECK:-0}" == "1" ]]; then
    return 0
  fi
  if ! command -v nvidia-smi >/dev/null 2>&1; then
    echo "nvidia-smi unavailable; cannot verify that the GPU is free" >&2
    return 1
  fi
  local out=""
  local rc=0
  local line=""
  local name=""
  out="$(nvidia-smi --query-compute-apps=pid,process_name,used_memory --format=csv,noheader 2>/dev/null)" || rc=$?
  if [[ "$rc" -ne 0 ]]; then
    echo "nvidia-smi query failed; cannot verify that the GPU is free" >&2
    return 1
  fi
  case "$out" in
    ""|*No*running*processes*) return 0 ;;
  esac
  while IFS= read -r line; do
    [[ -z "$line" ]] && continue
    name="$(gpu_process_name "$line")"
    if maintenance_gpu_ignored "$name"; then
      continue
    fi
    sanitize_gpu_line "$line"
  done <<< "$out"
}

maintenance_status() {
  local active=""
  local enabled=""
  local killmode=""
  local root=""
  local listeners=""
  local listeners_error=0
  active="$(router_active)"
  enabled="$(router_enabled)"
  killmode="$(router_killmode)"
  root="$(router_root)"
  if ! listeners="$(router_listeners ':(8080|8089|8188)\b')"; then
    listeners_error=1
  fi

  printf 'unit: %s\n' "$ROUTER_UNIT"
  printf 'active: %s\n' "${active:-unknown}"
  printf 'enabled: %s\n' "${enabled:-unknown}"
  printf 'KillMode: %s\n' "${killmode:-unknown}"
  printf 'L3MS_ROOT: %s\n' "${root:-unknown}"
  printf 'listeners (:8080/:8089/:8188):\n'
  if [[ "$listeners_error" -ne 0 ]]; then
    echo "unknown (ss preflight failed)"
  elif [[ -n "$listeners" ]]; then
    printf '%s\n' "$listeners"
  else
    echo "none"
  fi
  echo "GPU compute apps:"
  print_gpu_apps
  if [[ -f "$MAINTENANCE_LOG" ]]; then
    printf 'recent maintenance log (%s):\n' "$MAINTENANCE_LOG"
    tail -n 5 "$MAINTENANCE_LOG"
  fi
}

verify_maintenance_on_state() {
  local active=""
  local enabled=""
  local listeners=""
  local gpu_conflicts=""
  active="$(router_active)"
  enabled="$(router_enabled)"
  if ! listeners="$(router_listeners ':(8080|8089)\b')"; then
    echo "ERROR: listener verification failed for $ROUTER_UNIT." >&2
    return 1
  fi
  if [[ "$active" != "inactive" || "$enabled" != "masked" || -n "$listeners" ]]; then
    echo "ERROR: shutdown verification failed for $ROUTER_UNIT (active=$active enabled=$enabled)." >&2
    [[ -z "$listeners" ]] || printf '%s\n' "$listeners" >&2
    return 1
  fi
  if ! gpu_conflicts="$(maintenance_gpu_conflicts)"; then
    echo "ERROR: GPU verification failed for $ROUTER_UNIT; do not start GPU work yet." >&2
    return 2
  fi
  if [[ -n "$gpu_conflicts" ]]; then
    echo "ERROR: non-desktop GPU compute processes remain while $ROUTER_UNIT is stopped and masked:" >&2
    printf '%s\n' "$gpu_conflicts" >&2
    echo "Resolve them before starting other GPU work; the maintenance mask remains in place." >&2
    return 2
  fi
  return 0
}

record_on_verification_failure() {
  local dry_run="$1"
  local verify_rc="$2"
  local reason="$3"
  local stage="verify"
  if [[ "$dry_run" == "1" ]]; then
    return 0
  fi
  if [[ "$verify_rc" -eq 2 ]]; then
    stage="gpu"
  fi
  record_maintenance_event "on" "outcome=fail stage=$stage reason=${reason:--}"
}

maintenance_on() {
  local dry_run="$1"
  local assume_yes="$2"
  local reason="$3"
  local active=""
  local enabled=""
  local killmode=""
  local confirm_rc=0
  local verify_rc=0
  active="$(router_active)"
  enabled="$(router_enabled)"
  killmode="$(router_killmode)"

  if [[ "$killmode" != "control-group" ]]; then
    cat >&2 <<EOF
ERROR: $ROUTER_UNIT has KillMode=${killmode:-unknown}; refusing to stop it.
Set KillMode=control-group in a systemd user drop-in and run daemon-reload first.
See docs/llama-swap-runbook.md#maintenance-mode-and-client-pause-behavior.
EOF
    return 1
  fi

  if [[ "$active" == "inactive" && "$enabled" == "masked" ]]; then
    verify_maintenance_on_state || verify_rc=$?
    if [[ "$verify_rc" -ne 0 ]]; then
      record_on_verification_failure "$dry_run" "$verify_rc" "$reason"
      return 1
    fi
    echo "Maintenance is already on and verified for $ROUTER_UNIT."
    return 0
  fi

  printf 'Plan: stop and mask %s (currently %s, %s).\n' "$ROUTER_UNIT" "$active" "$enabled"
  echo "WARNING: active requests are interrupted. Clients are not paused and will keep polling."
  if [[ "$dry_run" == "1" ]]; then
    run_maintenance_step 1 systemctl --user stop "$ROUTER_UNIT"
    run_maintenance_step 1 systemctl --user mask "$ROUTER_UNIT"
    echo "[dry-run] verify inactive+masked, no :8080/:8089 listener, and no non-desktop GPU process"
    return 0
  fi

  confirm_maintenance "$assume_yes" "stop and mask $ROUTER_UNIT" || confirm_rc=$?
  if [[ "$confirm_rc" -ne 0 ]]; then
    return "$confirm_rc"
  fi
  if ! run_maintenance_step 0 systemctl --user stop "$ROUTER_UNIT"; then
    record_maintenance_event "on" "outcome=fail stage=stop previous_active=$active reason=${reason:--}"
    echo "ERROR: failed to stop $ROUTER_UNIT; inspect maintenance status before retrying." >&2
    return 1
  fi
  if ! run_maintenance_step 0 systemctl --user mask "$ROUTER_UNIT"; then
    record_maintenance_event "on" "outcome=fail stage=mask previous_active=$active reason=${reason:--}"
    echo "ERROR: router stopped but masking failed; it may be unmasked and auto-start at the next login." >&2
    echo "Inspect maintenance status before continuing." >&2
    return 1
  fi

  verify_maintenance_on_state || verify_rc=$?
  if [[ "$verify_rc" -ne 0 ]]; then
    record_on_verification_failure 0 "$verify_rc" "$reason"
    return 1
  fi
  record_maintenance_event "on" "outcome=ok previous_active=$active previous_enabled=$enabled reason=${reason:--}"
  echo "Maintenance on complete. Router is stopped and masked; clients are not paused."
  echo "GPU compute apps after stop:"
  print_gpu_apps
}

rollback_maintenance_off() {
  local rc=0
  if ! run_maintenance_step 0 systemctl --user stop "$ROUTER_UNIT"; then
    echo "ERROR: rollback stop failed for $ROUTER_UNIT." >&2
    rc=1
  fi
  if ! run_maintenance_step 0 systemctl --user mask "$ROUTER_UNIT"; then
    echo "CRITICAL: rollback mask failed; $ROUTER_UNIT may be unmasked and auto-start at the next login." >&2
    rc=1
  fi
  return "$rc"
}

maintenance_off() {
  local dry_run="$1"
  local assume_yes="$2"
  local reason="$3"
  local active=""
  local enabled=""
  local listeners=""
  local gpu_conflicts=""
  local timeout="${L3MS_MAINTENANCE_HEALTH_TIMEOUT:-30}"
  local healthy=0
  local deadline=0
  local confirm_rc=0
  local reset_failed=0
  local rollback_rc=0
  local rollback_result=""
  local final_active=""
  active="$(router_active)"
  enabled="$(router_enabled)"

  if [[ "$active" == "active" && "$enabled" != "masked" ]]; then
    if curl -fsS -m 1 "$ROUTER_URL/health" >/dev/null 2>&1; then
      echo "$ROUTER_UNIT is already active, unmasked, and healthy."
      return 0
    fi
    echo "ERROR: $ROUTER_UNIT is active and unmasked, but $ROUTER_URL/health failed." >&2
    echo "Inspect journalctl --user -u $ROUTER_UNIT before running maintenance off again." >&2
    return 1
  fi
  if [[ "$active" == "active" && "$enabled" == "masked" ]]; then
    echo "ERROR: $ROUTER_UNIT is active but masked; stop it before running maintenance off." >&2
    return 1
  fi
  if ! listeners="$(router_listeners ':(8080|8089|8188)\b')"; then
    echo "ERROR: refusing to start $ROUTER_UNIT without a listener preflight." >&2
    return 1
  fi
  if [[ -n "$listeners" ]]; then
    echo "ERROR: refusing to start $ROUTER_UNIT while maintenance ports are occupied:" >&2
    printf '%s\n' "$listeners" >&2
    echo "Stop the orphaned process or other GPU service first (:8188 usually means ComfyUI)." >&2
    return 1
  fi
  if ! gpu_conflicts="$(maintenance_gpu_conflicts)"; then
    echo "ERROR: refusing to start $ROUTER_UNIT without a GPU preflight." >&2
    echo "Resolve the query error or set L3MS_MAINTENANCE_SKIP_GPU_CHECK=1 explicitly." >&2
    return 1
  fi
  if [[ -n "$gpu_conflicts" ]]; then
    echo "ERROR: refusing to start $ROUTER_UNIT over non-desktop GPU compute processes:" >&2
    printf '%s\n' "$gpu_conflicts" >&2
    echo "Stop them first, or set L3MS_MAINTENANCE_GPU_IGNORE after verifying they are safe." >&2
    return 1
  fi
  if [[ ! "$timeout" =~ ^[1-9][0-9]*$ ]]; then
    echo "ERROR: L3MS_MAINTENANCE_HEALTH_TIMEOUT must be a positive integer." >&2
    return 2
  fi

  printf 'Plan: unmask, reset-failed, and start %s (currently %s, %s).\n' "$ROUTER_UNIT" "$active" "$enabled"
  echo "GPU compute apps before start:"
  print_gpu_apps
  if [[ "$dry_run" == "1" ]]; then
    run_maintenance_step 1 systemctl --user unmask "$ROUTER_UNIT"
    run_maintenance_step 1 systemctl --user reset-failed "$ROUTER_UNIT"
    run_maintenance_step 1 systemctl --user start "$ROUTER_UNIT"
    printf '[dry-run] wait up to %ss for %s/health; roll back to stopped+masked on failure\n' "$timeout" "$ROUTER_URL"
    return 0
  fi

  confirm_maintenance "$assume_yes" "unmask and start $ROUTER_UNIT" || confirm_rc=$?
  if [[ "$confirm_rc" -ne 0 ]]; then
    return "$confirm_rc"
  fi
  if ! run_maintenance_step 0 systemctl --user unmask "$ROUTER_UNIT"; then
    record_maintenance_event "off" "outcome=fail stage=unmask reason=${reason:--}"
    echo "ERROR: failed to unmask $ROUTER_UNIT." >&2
    return 1
  fi
  if ! run_maintenance_step 0 systemctl --user reset-failed "$ROUTER_UNIT"; then
    reset_failed=1
    echo "WARN: reset-failed failed; attempting start anyway." >&2
  fi
  if ! run_maintenance_step 0 systemctl --user start "$ROUTER_UNIT"; then
    rollback_maintenance_off || rollback_rc=$?
    if [[ "$rollback_rc" -eq 0 ]]; then
      rollback_result="ok"
    else
      rollback_result="failed"
    fi
    final_active="$(router_active)"
    record_maintenance_event "off" "outcome=fail stage=start rollback=$rollback_result active=$final_active reason=${reason:--}"
    if [[ "$rollback_rc" -eq 0 ]]; then
      echo "ERROR: start failed; router was stopped and re-masked to preserve maintenance." >&2
    else
      echo "CRITICAL: start and rollback both failed; inspect unit state before leaving the window." >&2
    fi
    echo "Inspect journalctl --user -u $ROUTER_UNIT and maintenance status before retrying." >&2
    return 1
  fi

  deadline=$((SECONDS + timeout))
  while ((SECONDS < deadline)); do
    if curl -fsS -m 1 "$ROUTER_URL/health" >/dev/null 2>&1; then
      healthy=1
      break
    fi
    sleep 1
  done
  if [[ "$healthy" != "1" ]]; then
    rollback_maintenance_off || rollback_rc=$?
    if [[ "$rollback_rc" -eq 0 ]]; then
      rollback_result="ok"
    else
      rollback_result="failed"
    fi
    final_active="$(router_active)"
    record_maintenance_event "off" "outcome=fail stage=health rollback=$rollback_result active=$final_active reason=${reason:--}"
    if [[ "$rollback_rc" -eq 0 ]]; then
      echo "ERROR: router health wait expired after ${timeout}s; router was stopped and re-masked." >&2
    else
      echo "CRITICAL: health check and rollback both failed; inspect unit state before leaving the window." >&2
    fi
    echo "Inspect journalctl --user -u $ROUTER_UNIT and maintenance status before retrying." >&2
    return 1
  fi
  record_maintenance_event "off" "outcome=ok reason=${reason:--} health=ok reset_failed=$reset_failed"
  cat <<EOF
Maintenance off complete: router /health is OK.
Model preload may still be running. Before closing the window, run:
  bash $ROOT/maintenance/l3ms-ctl.sh models
  bash $ROOT/maintenance/l3ms-ctl.sh smoke <model>
  bash $ROOT/maintenance/l3ms-ctl.sh ui-check
Client queues and failed jobs are not replayed by this command.
EOF
}

maintenance_command() {
  local action="${1:-status}"
  local dry_run=0
  local assume_yes=0
  local reason=""
  if [[ $# -gt 0 ]]; then
    shift
  fi
  while [[ $# -gt 0 ]]; do
    case "$1" in
      --dry-run)
        dry_run=1
        ;;
      --yes)
        assume_yes=1
        ;;
      --reason)
        if [[ $# -lt 2 ]]; then
          echo "ERROR: --reason requires text." >&2
          return 2
        fi
        reason="$2"
        shift
        ;;
      --reason=*)
        reason="${1#*=}"
        ;;
      -h|--help)
        maintenance_usage
        return 0
        ;;
      *)
        echo "ERROR: unknown maintenance option: $1" >&2
        return 2
        ;;
    esac
    shift
  done

  case "$action" in
    status)
      maintenance_status
      ;;
    on)
      maintenance_on "$dry_run" "$assume_yes" "$reason"
      ;;
    off)
      maintenance_off "$dry_run" "$assume_yes" "$reason"
      ;;
    -h|--help)
      maintenance_usage
      ;;
    *)
      echo "ERROR: unknown maintenance action: $action" >&2
      maintenance_usage >&2
      return 2
      ;;
  esac
}

cmd="${1:-}"
case "$cmd" in
  health)
    curl -fsS "$ROUTER_URL/health"
    echo
    ;;
  models)
    key="$(load_api_key)"
    curl -fsS -H "Authorization: Bearer $key" "$ROUTER_URL/v1/models" \
      | python3 -c 'import json,sys; print("\n".join(d["id"] for d in json.load(sys.stdin).get("data", [])))'
    ;;
  wake)
    model="${2:?Usage: l3ms-ctl.sh wake <model>}"
    key="$(load_api_key)"
    body="$(mktemp)"
    trap 'rm -f "$body"' EXIT
    code="$(curl -sS --max-time 240 -o "$body" \
      -w "%{http_code} (%{time_total}s)" \
      -H "Authorization: Bearer $key" \
      "$ROUTER_URL/upstream/${model}/")"
    echo "wake ${model}: HTTP $code"
    # On an error, show the reason the server gave.
    if [[ "$code" == [45]* ]]; then
      head -c 2000 "$body"
      echo
    fi
    ;;
  smoke)
    model="${2:?Usage: l3ms-ctl.sh smoke <model>}"
    key="$(load_api_key)"
    payload="$(python3 -c 'import json,sys; print(json.dumps({"model": sys.argv[1], "messages": [{"role": "user", "content": "Reply with OK"}], "max_tokens": 64}))' "$model")"
    curl -fsS --max-time 180 \
      -H "Authorization: Bearer $key" \
      -H "Content-Type: application/json" \
      -d "$payload" \
      "$ROUTER_URL/v1/chat/completions" \
      | python3 -c 'import json,sys; d=json.load(sys.stdin); m=d["choices"][0]["message"]; print(json.dumps({"model": d.get("model"), "content": m.get("content"), "has_reasoning": bool(m.get("reasoning_content"))}))'
    ;;
  ui-check)
    ss -tlnp 2>/dev/null | grep ":${UI_PORT}" || echo "NOT LISTENING on :${UI_PORT}"
    curl -s -o /dev/null -w "Tailscale DNS (${TAILSCALE_HOST}:${UI_PORT}): HTTP %{http_code}\n" \
      "http://${TAILSCALE_HOST}:${UI_PORT}/" || true
    ;;
  restart)
    systemctl --user restart "$ROUTER_UNIT"
    systemctl --user is-active "$ROUTER_UNIT"
    ;;
  maintenance)
    shift
    maintenance_command "$@"
    ;;
  *)
    usage >&2
    exit 2
    ;;
esac
