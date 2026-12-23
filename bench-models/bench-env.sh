#!/usr/bin/env bash
# bench-env.sh — Standard system environment capture & preflight checks for benchmarks.
#
# Can be run directly or sourced by runners (run-llama-bench.sh, run-ik-llama-bench.sh,
# run-llama-fit-bench.sh, and standalone campaign scripts).
#
# Direct usage:
#   ./bench-models/bench-env.sh               # Run preflight warnings and print YAML frontmatter
#   ./bench-models/bench-env.sh --frontmatter # Print YAML frontmatter only
#   ./bench-models/bench-env.sh --json        # Print sysinfo JSON object only
#   ./bench-models/bench-env.sh --warn        # Print preflight warnings only
#
# Sourced usage:
#   source "$(dirname "${BASH_SOURCE[0]}")/bench-env.sh"
#   bench_preflight_warn                      # Warns on non-optimal CPU/GPU/memory states
#   bench_emit_frontmatter                    # Emits YAML frontmatter (with embedded JSON)
#   bench_capture_sysinfo_json                # Emits JSON object of system state
#   require_heavy_slot                        # One heavy GPU job at a time (lock + RAM + GPU owner)
#   require_router_down                       # Stop llama-swap for a full-VRAM run, restore on EXIT

bench_collect_python() {
  local action="${1:-all}"
  python3 - "$action" <<'PYEOF'
import os, sys, json, subprocess, re, glob

def collect_sysinfo():
    info = {}

    # Kernel & Host Session
    info["kernel"] = os.uname().release
    session = "unknown"
    try:
        if subprocess.run(["systemctl", "is-active", "--quiet", "graphical.target"]).returncode == 0:
            session = "graphical"
        elif subprocess.run(["systemctl", "is-active", "--quiet", "multi-user.target"]).returncode == 0:
            session = "multi-user (headless)"
    except Exception:
        pass
    info["session"] = session

    # Router state
    router_active = False
    try:
        router_active = (subprocess.run(["systemctl", "--user", "is-active", "--quiet", "llama-swap.service"]).returncode == 0)
    except Exception:
        pass
    info["llama_swap_active"] = router_active

    # CPU info
    cpu_model = "unknown"
    try:
        with open("/proc/cpuinfo", "r") as f:
            for line in f:
                if line.startswith("model name"):
                    cpu_model = line.split(":", 1)[1].strip()
                    break
    except Exception:
        pass
    info["cpu_model"] = cpu_model

    def read_sysfs(path):
        try:
            with open(path, "r") as f:
                return f.read().strip()
        except Exception:
            return None

    info["cpu_governor"] = read_sysfs("/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor") or "unknown"
    info["cpu_epp"] = read_sysfs("/sys/devices/system/cpu/cpu0/cpufreq/energy_performance_preference") or "unknown"
    # intel_pstate/HWP layer.  On Intel's active-mode driver the governor name is a label
    # (powersave == the HWP governor intel_cpufreq), so scaling_governor + EPP alone do not say
    # whether the cores hold max or ramp to it.  min_perf_pct is the floor HWP may not go under,
    # and 17 is the kernel default: a bench load ramps instead of starting at the ceiling.
    # Measured on yeti-cachy 2026-10-29: governor powersave, EPP performance, min_perf_pct 17.
    info["hwp_status"] = read_sysfs("/sys/devices/system/cpu/intel_pstate/status") or "unknown"
    info["hwp_min_perf_pct"] = read_sysfs("/sys/devices/system/cpu/intel_pstate/min_perf_pct")
    info["hwp_max_perf_pct"] = read_sysfs("/sys/devices/system/cpu/intel_pstate/max_perf_pct")
    info["hwp_no_turbo"] = read_sysfs("/sys/devices/system/cpu/intel_pstate/no_turbo")
    info["hwp_dynamic_boost"] = read_sysfs("/sys/devices/system/cpu/intel_pstate/hwp_dynamic_boost")
    gov_all = set()
    try:
        for p in glob.glob("/sys/devices/system/cpu/cpufreq/policy*"):
            g = read_sysfs(os.path.join(p, "scaling_governor"))
            if g:
                gov_all.add(g)
    except Exception:
        pass
    for key in ("hwp_min_perf_pct", "hwp_max_perf_pct", "hwp_no_turbo", "hwp_dynamic_boost"):
        try:
            info[key] = int(info[key])
        except (TypeError, ValueError):
            pass

    info["cpu_governors"] = ",".join(sorted(gov_all)) if gov_all else "unknown"

    # Power Profile (power-profiles-daemon via D-Bus / busctl)
    ppd = "unknown"
    try:
        out = subprocess.getoutput("busctl get-property net.hadess.PowerProfiles /net/hadess/PowerProfiles net.hadess.PowerProfiles ActiveProfile 2>/dev/null")
        m = re.search(r'"([^"]+)"', out)
        if m:
            ppd = m.group(1)
    except Exception:
        pass
    info["power_profile"] = ppd

    # CPU Temperature
    cpu_temp = None
    try:
        tz = read_sysfs("/sys/class/thermal/thermal_zone1/temp")
        if tz:
            cpu_temp = round(int(tz) / 1000.0, 1)
        else:
            sensors_out = subprocess.getoutput("sensors 2>/dev/null | awk '/Package id 0:/{print $4}'")
            if sensors_out:
                cpu_temp = float(sensors_out.replace("+", "").replace("°C", "").strip())
    except Exception:
        pass
    info["cpu_temp_c"] = cpu_temp

    # RAM speed and topology (via inxi -c 0 -m)
    ram_speed = None
    ram_topology = None
    try:
        inxi_out = subprocess.getoutput("inxi -c 0 -m 2>/dev/null")
        m_speed = re.search(r'actual:\s*(\d+)\s*MT/s', inxi_out)
        if m_speed:
            ram_speed = int(m_speed.group(1))

        m_mods = re.search(r'modules:\s*(\d+)', inxi_out)
        m_type = re.search(r'type:\s*(\S+)', inxi_out)
        m_sz = re.search(r'size:\s*(\d+\s*GiB)', inxi_out)
        if m_mods and m_type and m_sz:
            ram_topology = f"{m_mods.group(1)}x{m_sz.group(1)} {m_type.group(1)}"
    except Exception:
        pass
    info["ram_speed_mts"] = ram_speed
    info["ram_topology"] = ram_topology

    # Memory details from /proc/meminfo
    try:
        mem = {}
        with open("/proc/meminfo", "r") as f:
            for line in f:
                parts = line.split(":")
                if len(parts) == 2:
                    k = parts[0].strip()
                    val = parts[1].strip().split()[0]
                    if val.isdigit():
                        mem[k] = int(val)
        info["mem_total_gib"] = round(mem.get("MemTotal", 0) / 1048576, 2)
        info["mem_free_gib"] = round(mem.get("MemFree", 0) / 1048576, 2)
        info["mem_available_gib"] = round(mem.get("MemAvailable", 0) / 1048576, 2)
        info["mem_active_anon_gib"] = round(mem.get("Active(anon)", 0) / 1048576, 2)
        swap_used_kb = mem.get("SwapTotal", 0) - mem.get("SwapFree", 0)
        info["zram_used_mib"] = round(swap_used_kb / 1024, 2)
    except Exception:
        pass

    info["thp"] = read_sysfs("/sys/kernel/mm/transparent_hugepage/enabled") or "unknown"

    # GPU details via nvidia-smi
    try:
        nv_out = subprocess.getoutput("nvidia-smi --query-gpu=name,driver_version,memory.total,memory.free,memory.used,temperature.gpu,pcie.link.gen.current,pcie.link.gen.max --format=csv,noheader,nounits 2>/dev/null")
        if nv_out and "NVIDIA" in nv_out:
            fields = [x.strip() for x in nv_out.split(",")]
            if len(fields) >= 8:
                info["gpu_model"] = fields[0]
                info["gpu_driver"] = fields[1]
                info["vram_total_mib"] = int(fields[2])
                info["vram_free_baseline_mib"] = int(fields[3])
                info["vram_used_baseline_mib"] = int(fields[4])
                info["gpu_temp_c"] = float(fields[5])
                info["pcie_link"] = f"Gen{fields[6]} (max Gen{fields[7]})"
    except Exception:
        pass

    return info

def to_frontmatter(info):
    lines = [
        "---",
        "# System Environment Frontmatter (l3ms bench standard)",
        f"# bench_sys_json: {json.dumps(info, separators=(',', ':'))}",
        "sys_env:",
        f"  kernel: {json.dumps(info.get('kernel'))}",
        f"  session: {json.dumps(info.get('session'))}",
        f"  llama_swap_active: {json.dumps(info.get('llama_swap_active'))}",
        "cpu:",
        f"  model: {json.dumps(info.get('cpu_model'))}",
        f"  governor: {json.dumps(info.get('cpu_governor'))}",
        f"  governors_all: {json.dumps(info.get('cpu_governors'))}",
        f"  epp: {json.dumps(info.get('cpu_epp'))}",
        f"  hwp_status: {json.dumps(info.get('hwp_status'))}",
        f"  hwp_min_perf_pct: {json.dumps(info.get('hwp_min_perf_pct'))}",
        f"  hwp_max_perf_pct: {json.dumps(info.get('hwp_max_perf_pct'))}",
        f"  hwp_no_turbo: {json.dumps(info.get('hwp_no_turbo'))}",
        f"  hwp_dynamic_boost: {json.dumps(info.get('hwp_dynamic_boost'))}",
        f"  power_profile: {json.dumps(info.get('power_profile'))}",
        f"  temp_c: {info.get('cpu_temp_c')}",
        "memory:",
        f"  ram_speed_mts: {info.get('ram_speed_mts')}",
        f"  ram_topology: {json.dumps(info.get('ram_topology'))}",
        f"  mem_total_gib: {info.get('mem_total_gib')}",
        f"  mem_free_gib: {info.get('mem_free_gib')}",
        f"  mem_available_gib: {info.get('mem_available_gib')}",
        f"  mem_active_anon_gib: {info.get('mem_active_anon_gib')}",
        f"  zram_used_mib: {info.get('zram_used_mib')}",
        f"  thp: {json.dumps(info.get('thp'))}",
        "gpu:",
        f"  model: {json.dumps(info.get('gpu_model'))}",
        f"  driver: {json.dumps(info.get('gpu_driver'))}",
        f"  vram_total_mib: {info.get('vram_total_mib')}",
        f"  vram_free_baseline_mib: {info.get('vram_free_baseline_mib')}",
        f"  vram_used_baseline_mib: {info.get('vram_used_baseline_mib')}",
        f"  temp_c: {info.get('gpu_temp_c')}",
        f"  pcie_link: {json.dumps(info.get('pcie_link'))}",
        "  # pcie_link is sampled once, at harness start. An idle card reports Gen1 through ASPM",
        "  # downclocking (measured 2026-10-28: Gen1 sampled after the handoff, Gen4 16x with the model",
        "  # loaded), so re-check with `nvidia-smi -q | grep -A6 \"GPU Link Info\"` while a model is on the",
        "  # card before reading a low link gen as the reason an expert-streaming arm lost.",
        "---",
    ]
    return "\n".join(lines)

def run_preflight_checks(info):
    warnings = []
    if info.get("cpu_governor") != "performance":
        warnings.append(f"CPU governor is '{info.get('cpu_governor')}' (expected 'performance'). Decode t/s may be degraded by ~15-25%.")
        warnings.append("On intel_pstate active mode the governor is whatever the kernel left there; nothing on this box writes it. Set it with 'sudo ./maintenance/cpu-power-state.sh apply-cpupower --yes' (or the tuned route in docs/bench-runbook.md), then re-run the paired control before quoting any older row.")
    if info.get("cpu_epp") not in ("performance", "unknown"):
        warnings.append(f"CPU EPP is '{info.get('cpu_epp')}' (expected 'performance'). Speculative verification round latency may increase.")
    if info.get("hwp_status") == "active" and info.get("hwp_min_perf_pct") not in (None, 100) and info.get("cpu_governor") != "performance":
        warnings.append(f"intel_pstate min_perf_pct is {info.get('hwp_min_perf_pct')} while the governor is not performance: the cores ramp to max under load instead of holding it, so short probes read low.")
    if info.get("power_profile") not in ("performance", "unknown"):
        warnings.append(f"Power profile daemon profile is '{info.get('power_profile')}' (expected 'performance').")
    if info.get("llama_swap_active"):
        warnings.append("llama-swap.service is active. Stop with 'systemctl --user stop llama-swap.service' for full-VRAM isolation.")
    if (info.get("vram_used_baseline_mib") or 0) > 600:
        warnings.append(f"High baseline VRAM usage ({info.get('vram_used_baseline_mib')} MiB used). GPU memory may be constrained during bench.")
    if (info.get("mem_available_gib") or 0) < 30.0:
        warnings.append(f"Low available RAM ({info.get('mem_available_gib')} GiB). Large MoE models may experience SSD expert refaulting/spill.")
    if (info.get("cpu_temp_c") or 0) > 80.0:
        warnings.append(f"High CPU temperature ({info.get('cpu_temp_c')}°C). Potential thermal throttling.")
    if (info.get("gpu_temp_c") or 0) > 80.0:
        warnings.append(f"High GPU temperature ({info.get('gpu_temp_c')}°C). Potential thermal throttling.")
    return warnings

action = sys.argv[1] if len(sys.argv) > 1 else "all"
info = collect_sysinfo()

if action == "json":
    print(json.dumps(info))
elif action == "frontmatter":
    print(to_frontmatter(info))
elif action == "warn":
    for w in run_preflight_checks(info):
        print(f"[WARN] {w}", file=sys.stderr)
elif action == "all":
    for w in run_preflight_checks(info):
        print(f"[WARN] {w}", file=sys.stderr)
    print(to_frontmatter(info))
PYEOF
}

bench_preflight_warn() {
  bench_collect_python warn
}

bench_emit_frontmatter() {
  bench_collect_python frontmatter
}

bench_capture_sysinfo_json() {
  bench_collect_python json
}

if [[ "${BASH_SOURCE[0]}" == "${0}" ]]; then
  case "${1:-}" in
    --json)
      bench_capture_sysinfo_json
      ;;
    --frontmatter)
      bench_emit_frontmatter
      ;;
    --warn)
      bench_preflight_warn
      ;;
    --help|-h)
      echo "Usage: $0 [--frontmatter | --json | --warn]"
      ;;
    *)
      bench_collect_python all
      ;;
  esac
fi

# Heavy-job slot (issue #42): one shared gate so only one heavy bench/KLD job runs at a time.
# KPC hung twice on 2026-12-09 from overlapping heavy jobs (back-to-back pinned Strata runs plus a
# mapped llama-perplexity; Strata holding VRAM while mpv took Xid 13 MMU faults). The three gates,
# in order:
#   1. exclusive flock on $L3MS_HEAVY_LOCK (default /tmp/l3ms-heavy-job.lock). The calling shell
#      holds the lock until it exits, so a second heavy job refuses instead of colliding.
#   2. MemAvailable >= MIN_AVAIL_MIB (default 12000), waiting up to HEAVY_RAM_WAIT seconds.
#   3. no non-L3MS compute process on the GPU (nvidia-smi --query-compute-apps). Desktop
#      compositors are ignored, L3MS engine names and processes whose exe/cwd live under this
#      repo are allowed, anything else refuses.
# Idempotent: repeat calls in the same shell keep the lock and only re-check RAM.
# Overrides: L3MS_HEAVY_LOCK, HEAVY_SLOT_WAIT (lock wait, default 600s), HEAVY_RAM_WAIT
#   (default 120s), HEAVY_POLL (both waits, default 10s), L3MS_GPU_ALLOW (extra allowed GPU
#   process names), L3MS_GPU_IGNORE (extra ignored names), L3MS_SKIP_GPU_CHECK=1 (bypass gate 3,
#   e.g. GPU-less hosts). Refusal returns 1 with the reason on stderr.
bench_mem_available_mib() {
  awk '/^MemAvailable:/ {print int($2 / 1024)}' /proc/meminfo
}

bench_wait_ram() { # <min_mib> <wait_s> <poll_s> -> 0 once MemAvailable clears the floor
  local min="$1" wait="$2" poll="$3" avail waited=0 told=0
  while avail="$(bench_mem_available_mib)" && [ "$avail" -lt "$min" ]; do
    [ "$waited" -ge "$wait" ] && {
      echo "require_heavy_slot: refusing, MemAvailable ${avail:-?} MiB < ${min} (waited ${wait}s)" >&2
      return 1
    }
    [ "$told" = 1 ] || echo "require_heavy_slot: waiting up to ${wait}s for: free RAM, ${avail:-?} of ${min} MiB" >&2
    told=1; sleep "$poll"; waited=$((waited + poll))
  done
  [ -n "$avail" ] # meminfo unreadable counts as a refusal
}

bench_gpu_slot_free() {
  [ -n "${L3MS_SKIP_GPU_CHECK:-}" ] && return 0
  if ! command -v nvidia-smi >/dev/null 2>&1; then
    echo "require_heavy_slot: refusing, nvidia-smi not found (L3MS_SKIP_GPU_CHECK=1 bypasses)" >&2
    return 1
  fi
  local out rc=0
  out="$(nvidia-smi --query-compute-apps=pid,process_name,used_memory --format=csv,noheader 2>/dev/null)" || rc=$?
  if [ "$rc" -ne 0 ]; then echo "require_heavy_slot: refusing, nvidia-smi query failed" >&2; return 1; fi
  # Empty output (or the driver's "No running processes found") means nobody holds the GPU.
  case "$out" in ""|*No*running*processes*) return 0 ;; esac
  local ignore_re="^(kwin_wayland|kwin_x11|Xorg|Xwayland|gnome-shell|plasmashell)${L3MS_GPU_IGNORE:+|$(echo "$L3MS_GPU_IGNORE" | tr ' ' '|')}"
  local allow_re="^(strata|strata-poly|strata-lean|strata-server|llama-server|llama-swap|llama-perplexity|llama-bench)${L3MS_GPU_ALLOW:+|$(echo "$L3MS_GPU_ALLOW" | tr ' ' '|')}"
  local repo="${L3MS_BENCH_REPO:-}" line pid name foreign=()
  [ -z "$repo" ] && repo="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
  while IFS= read -r line; do
    [ -z "$line" ] && continue
    pid="$(echo "$line" | cut -d, -f1 | tr -d ' ')"
    # basename, not `cut -d/ -f1`: nvidia-smi reports an absolute path (/usr/bin/kwin_wayland), and
    # cutting on the first slash yields the empty string, so no name ever matched the desktop ignore
    # list or L3MS_GPU_ALLOW and every bench on a desktop with a GPU compositor refused to run.
    name="$(echo "$line" | cut -d, -f2 | tr -d ' ' | sed 's|.*/||')"
    [[ "$name" =~ $ignore_re ]] && continue   # desktop/display compositor
    [[ "$name" =~ $allow_re ]] && continue    # L3MS engine, allowlisted
    [ -d "/proc/$pid" ] || { foreign+=("$line  (pid gone, owner unverifiable)"); continue; }
    local cwd resolved
    cwd="$(readlink -f "/proc/$pid/cwd" 2>/dev/null || true)"
    resolved="$(readlink -f "/proc/$pid/exe" 2>/dev/null || true)"
    case "$cwd" in "$repo"|"$repo"/*) continue ;; esac     # process lives in this repo
    case "$resolved" in "$repo"|"$repo"/*) continue ;; esac # engine binary vendored in this repo
    foreign+=("$line  (owner unverified: name=$name cwd=${cwd:-?})")
  done <<< "$out"
  if [ "${#foreign[@]}" -gt 0 ]; then
    echo "require_heavy_slot: refusing, non-L3MS compute processes hold the GPU:" >&2
    printf '  %s\n' "${foreign[@]}" >&2
    echo "  (L3MS_GPU_ALLOW=<name...> allowlists; L3MS_SKIP_GPU_CHECK=1 bypasses)" >&2
    return 1
  fi
  return 0
}

# Who has the slot and why. The flock is the truth; these two files only explain it, so a crashed
# job can leave a stale holder file but never a stale lock. Shared by every checkout on the host.
#   gpu-slot.log     append-only: WAIT / TAKE / RELEASE / REFUSED lines
#   gpu-slot.holder  the newest TAKE line
# Overrides: L3MS_GPU_LOG_DIR, L3MS_SLOT_WHO, L3MS_SLOT_WHY. With a custom L3MS_HEAVY_LOCK the files
# go to <lock>.d, so tests never write to the real log.
bench_slot_dir() {
  if [ -n "${L3MS_GPU_LOG_DIR:-}" ]; then printf '%s\n' "$L3MS_GPU_LOG_DIR"
  elif [ -n "${L3MS_HEAVY_LOCK:-}" ]; then printf '%s\n' "$L3MS_HEAVY_LOCK.d"
  else printf '%s\n' "${XDG_STATE_HOME:-$HOME/.local/state}/l3ms"; fi
}

bench_slot_log() { # <EVENT> [detail]: never fails the job it describes
  local dir line; dir="$(bench_slot_dir)"
  line="$(printf '%s %-7s pid=%s who=%s why=%s%s' "$(date '+%F %T')" "$1" "$$" \
    "${L3MS_SLOT_WHO:-$(basename -- "$0")}" "${L3MS_SLOT_WHY:-not given}" "${2:+ ($2)}" | tr '\n' ' ')"
  { mkdir -p "$dir" && printf '%s\n' "$line" >> "$dir/gpu-slot.log"; } 2>/dev/null || return 0
  if [ "$1" = TAKE ]; then printf '%s\n' "$line" > "$dir/gpu-slot.holder" 2>/dev/null || true; fi
}

bench_slot_holder() { cat "$(bench_slot_dir)/gpu-slot.holder" 2>/dev/null || echo "holder not recorded"; }

require_heavy_slot() {
  local lock="${L3MS_HEAVY_LOCK:-/tmp/l3ms-heavy-job.lock}"
  local min_avail="${MIN_AVAIL_MIB:-12000}" poll="${HEAVY_POLL:-10}"
  local lock_wait="${HEAVY_SLOT_WAIT:-600}" ram_wait="${HEAVY_RAM_WAIT:-120}"
  local waited=0
  if [ "${L3MS_HEAVY_SLOT_HELD:-0}" = 1 ]; then
    bench_wait_ram "$min_avail" "$ram_wait" "$poll" || return 1
    return 0
  fi
  if ! exec 9>"$lock"; then
    echo "require_heavy_slot: refusing, cannot open lock file $lock" >&2
    return 1
  fi
  while ! flock -n 9; do
    if [ "$waited" -eq 0 ]; then
      echo "require_heavy_slot: waiting up to ${lock_wait}s for: $(bench_slot_holder)" >&2
      bench_slot_log WAIT
    fi
    if [ "$waited" -ge "$lock_wait" ]; then
      echo "require_heavy_slot: refusing, another heavy job holds $lock (waited ${lock_wait}s)" >&2
      bench_slot_log REFUSED "slot busy"
      exec 9>&-
      return 1
    fi
    sleep "$poll"; waited=$((waited + poll))
  done
  if ! bench_wait_ram "$min_avail" "$ram_wait" "$poll"; then bench_slot_log REFUSED "low RAM"; exec 9>&-; return 1; fi
  if ! bench_gpu_slot_free; then bench_slot_log REFUSED "GPU in use"; exec 9>&-; return 1; fi
  L3MS_HEAVY_SLOT_HELD=1
  bench_slot_log TAKE
  echo "require_heavy_slot: slot taken" >&2 # the TUI reads this line and the waiting/refusing ones
}

# Router lifecycle (issue #52): a full-VRAM harness needs llama-swap down while it runs, and every
# harness used to write its own `trap 'systemctl --user start llama-swap.service' EXIT`, which
# restarted a router that was already stopped before the run. require_router_down stops the unit
# only when it is active, records that, and installs a single EXIT trap that restores exactly that
# state. bench_router_restore() is idempotent, so a harness that wants the router back before it
# checks serving health can call it directly and the EXIT trap is then a no-op.
# Overrides: L3MS_ROUTER_UNIT (default llama-swap.service), L3MS_ROUTER_STOP_WAIT (seconds to wait
# for the unit to go inactive, default 60), L3MS_ROUTER_SETTLE (grace after the stop for the driver
# to release VRAM, default 5). Refusal returns 1 with the reason on stderr.
bench_router_unit() { printf '%s\n' "${L3MS_ROUTER_UNIT:-llama-swap.service}"; }

bench_router_active() { # 0 when the router unit is active
  command -v systemctl >/dev/null 2>&1 || return 1
  systemctl --user is-active --quiet "$(bench_router_unit)" >/dev/null 2>&1
}

bench_router_restore() { # idempotent: start the router only if require_router_down stopped it
  [ "${L3MS_ROUTER_STOPPED:-0}" = 1 ] || return 0
  L3MS_ROUTER_STOPPED=0
  local unit; unit="$(bench_router_unit)"
  if ! systemctl --user start "$unit" >/dev/null 2>&1; then
    echo "bench_router_restore: systemctl --user start $unit FAILED, the router is down" >&2
    return 1
  fi
  echo "bench_router_restore: $unit restarted (it was active before the heavy job)" >&2
}

bench_router_trap_restore() { # keep the restore on EXIT, chained after any handler already set
  local prev cmd=""
  [ "${L3MS_ROUTER_TRAP_INSTALLED:-0}" = 1 ] && return 0 # chain once; a retry must not nest
  prev="$(trap -p EXIT 2>/dev/null)"
  if [ -n "$prev" ]; then
    cmd="${prev#trap -- }"; cmd="${cmd% EXIT}"
    case "$cmd" in \'*\') cmd="${cmd#\'}"; cmd="${cmd%\'}" ;; esac
    cmd="${cmd//\'\\\'\'/\'}"
  fi
  trap "__router_rc=\$?; ${cmd:+$cmd; }bench_router_restore; exit \$__router_rc" EXIT
  L3MS_ROUTER_TRAP_INSTALLED=1
}

require_router_down() {
  local unit; unit="$(bench_router_unit)"
  local stop_wait="${L3MS_ROUTER_STOP_WAIT:-60}" settle="${L3MS_ROUTER_SETTLE:-5}" waited=0
  if [ "${L3MS_ROUTER_HANDLED:-0}" = 1 ]; then return 0; fi # settled once per shell
  if ! command -v systemctl >/dev/null 2>&1; then
    echo "require_router_down: refusing, systemctl not found (cannot tell whether $unit is up)" >&2
    return 1
  fi
  if ! bench_router_active; then
    L3MS_ROUTER_HANDLED=1 # already down: nothing to stop, nothing to restore
    return 0
  fi
  bench_router_trap_restore
  L3MS_ROUTER_STOPPED=1
  if ! systemctl --user stop "$unit" >/dev/null 2>&1; then
    L3MS_ROUTER_STOPPED=0 # the unit is still up, so there is nothing to restore
    echo "require_router_down: refusing, systemctl --user stop $unit failed" >&2
    return 1
  fi
  while bench_router_active; do
    if [ "$waited" -ge "$stop_wait" ]; then
      L3MS_ROUTER_STOPPED=0 # it never went down: exit must not start it either
      echo "require_router_down: refusing, $unit still active after ${stop_wait}s" >&2
      return 1
    fi
    sleep 1; waited=$((waited + 1))
  done
  L3MS_ROUTER_HANDLED=1 # settled: a retry in this shell is a no-op
  # The unit being inactive does not mean the driver released the card; keep the grace the
  # hand-rolled `stop; sleep 5` did before the first arm loads.
  sleep "$settle"
}

# bench_engine_build <binary>: the engine build a row came from, for the TUI's BUILD column
# (bench-qwen38-refresh-probe.py --engine-build). git describe of the checkout holding the
# binary, else a bundle's BUILD.json version, else empty.
bench_engine_build() {
  local dir; dir="$(cd -- "$(dirname -- "$1")" 2>/dev/null && pwd)" || return 0
  # A bundle's BUILD.json wins; git only when the checkout is its own repo under vendor/
  # (vendor/strata-q4 has no .git, and git would describe the l3ms repo around it).
  if [ -f "$dir/BUILD.json" ]; then
    python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("version",""))' "$dir/BUILD.json"
  else
    local top; top="$(git -C "$dir" rev-parse --show-toplevel 2>/dev/null || true)"
    case "$top" in
      */vendor/*)
        git -C "$dir" describe --tags --always 2>/dev/null
        return 0
        ;;
    esac
    case "$dir" in
      */vendor/*)
        local checkout="${dir%%/vendor/*}/vendor/${dir#*/vendor/}"
        checkout="${checkout%%/vendor/*}/vendor/$(printf '%s' "${dir#*/vendor/}" | cut -d/ -f1)"
        if [ -f "$checkout/BUILD.json" ]; then
          python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("version",""))' "$checkout/BUILD.json"
        fi
        ;;
    esac
  fi
}

# bench_profile_fingerprint <profile_id> <out_file> [repo_root]:
# Resolve and write a canonical experiment fingerprint JSON via maintenance/profile_resolver.py.
bench_profile_fingerprint() {
  local profile_id="$1" out_file="$2" repo="${3:-}"
  [ -z "$repo" ] && repo="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
  mkdir -p "$(dirname -- "$out_file")"
  python3 "$repo/maintenance/profile_resolver.py" --root "$repo" --profile "$profile_id" --format fingerprint > "$out_file"
}
