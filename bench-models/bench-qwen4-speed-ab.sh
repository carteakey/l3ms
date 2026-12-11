#!/usr/bin/env bash
# bench-qwen4-speed-ab.sh - Qwen4-35B-A3B decode speed A/B across quants, drafters and engines.
#
# Every arm runs the same 16-prompt suite qwen4_fast published its RTX 4070 numbers with
# (vendor/qwen4_fast/tools/bench_a2a_strata.py: 4 prose, 4 code, 2 JSON, 2 code edit, 2x 8K and
# 2x 16-18K long context, greedy, thinking off), so rows compare directly with
# vendor/qwen4_fast/benchmarks/a2a_12gb_rtx4070_iq3xxs/ (Strata 0.1.77 IQ3_XXS DFlash2: 248.8 t/s,
# qwen4_fast 271.1 t/s on a 4070 12 GB).
#
# Full-VRAM experiment: stop the router first (this script refuses otherwise).
#   systemctl --user stop llama-swap.service ; ARMS="..." bench-models/bench-qwen4-speed-ab.sh
#   systemctl --user start llama-swap.service
#
# ARMS is a space-separated list of label=SPEC:
#   label=strata:<run-config.json>[:<server.py>]   a Strata run config, served by server.py
#                                                  (default: the server.py beside the config)
#   label=cmd:<file>                               a file holding one shell command that starts
#                                                  an OpenAI server on $PORT (other engines)
# EXTRA_ARGS_<label> / EXTRA_ENV_<label> (label with - turned into _) add engine args / env to a
# strata arm without editing its config. SAMPLE=1 also runs the suite at 1.0/0.95/20.
set -uo pipefail
REPO="$(cd -- "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PY="${PY:-$REPO/vendor/strata/.venv/bin/python}"
SUITE="$REPO/vendor/qwen4_fast/tools/bench_a2a_strata.py"
PORT="${PORT:-8031}"
MASK="${MASK:-0-11}"
OUT="${OUT:-$REPO/logs/results/qwen4-speed-$(date +%Y%m%d-%H%M)}"
LOAD_WAIT_STEPS="${LOAD_WAIT_STEPS:-450}"   # x2 s
mkdir -p "$OUT"
"$REPO/bench-models/bench-env.sh" --frontmatter > "$OUT/frontmatter.yaml" 2>&1 || true

if systemctl --user is-active -q llama-swap.service && [ -z "${FORCE:-}" ]; then
  echo "llama-swap is running: stop it first (systemctl --user stop llama-swap.service)"; exit 1
fi
[ -f "$SUITE" ] || { echo "missing $SUITE"; exit 1; }

wait_mem() {
  local avail waited=0
  while avail=$(awk '/MemAvailable/ {print int($2/1024)}' /proc/meminfo); [ "$avail" -lt "${MIN_AVAIL_MIB:-12000}" ]; do
    [ "$waited" -ge 120 ] && { echo "   MemAvailable ${avail} MiB < ${MIN_AVAIL_MIB:-12000}, skipping"; return 1; }
    sleep 10; waited=$((waited + 10))
  done
}

stop_group() { # pid
  kill -TERM -- "-$1" 2>/dev/null; for _ in $(seq 1 30); do kill -0 "$1" 2>/dev/null || break; sleep 1; done
  kill -KILL -- "-$1" 2>/dev/null; sleep 5
}

run_arm() { # label spec
  local label="$1" spec="$2" kind="${2%%:*}" rest="${2#*:}" log="$OUT/$1.server.log" pid key
  key="${label//-/_}"
  wait_mem || return 1
  echo "== $label ($spec)  $(date +%T)"
  case "$kind" in
    strata)
      local cfg="${rest%%:*}" srv="${rest#*:}" tmpcfg="$OUT/$label.config.json"
      [ "$srv" = "$rest" ] && srv="$(dirname "$cfg")/serve/server.py"
      srv="$(readlink -f "$srv")"
      local srv_root="$(cd -- "$(dirname "$srv")/.." && pwd)"
      local arm_py="$PY"; [ -x "$srv_root/python/bin/python3.12" ] && arm_py="$srv_root/python/bin/python3.12"
      local xa="EXTRA_ARGS_$key" xe="EXTRA_ENV_$key"
      python3 - "$cfg" "$tmpcfg" "$OUT/$label.engine.log" "${!xa:-}" "${!xe:-}" <<'PY'
import json, shlex, sys
src, dst, elog, xargs, xenv = sys.argv[1:6]
c = json.load(open(src)); c["log"] = elog; c["port"] = 0
c.pop("allowed_hosts", None)
if xargs: c["args"] = c["args"] + shlex.split(xargs)
if xenv:
    env = c.setdefault("env", {})
    for kv in shlex.split(xenv): k, v = kv.split("=", 1); env[k] = v
json.dump(c, open(dst, "w"), indent=1)
PY
      ( cd "$srv_root" && exec setsid env ${!xe:-} taskset -c "$MASK" "$arm_py" "$srv" --engine strata --config "$tmpcfg" --port "$PORT" ) > "$log" 2>&1 &
      pid=$! ;;
    cmd)
      ( exec setsid env PORT="$PORT" bash "$rest" ) > "$log" 2>&1 &
      pid=$! ;;
    *) echo "   unknown arm kind: $kind"; return 1 ;;
  esac
  local ok=""
  for _ in $(seq 1 "$LOAD_WAIT_STEPS"); do
    curl -sf -m 2 "http://127.0.0.1:$PORT/v1/models" >/dev/null 2>&1 && { ok=1; break; }
    kill -0 "$pid" 2>/dev/null || break
    sleep 2
  done
  if [ -z "$ok" ]; then echo "   FAILED to load"; tail -8 "$log"; stop_group "$pid"; return 1; fi
  echo "   up $(date +%T), VRAM $(nvidia-smi --query-gpu=memory.used --format=csv,noheader)"
  python3 -I "$SUITE" --url "http://127.0.0.1:$PORT" --label "$label" --out "$OUT/$label.greedy.json" \
      --temperature 0 --cold-nonce "$label-$(date +%s)" > "$OUT/$label.greedy.txt" 2>&1
  tail -4 "$OUT/$label.greedy.txt"
  if [ -n "${SAMPLE:-}" ]; then
    python3 -I "$SUITE" --url "http://127.0.0.1:$PORT" --label "$label" --out "$OUT/$label.sample.json" \
        --temperature 1.0 --top-p 0.95 --top-k 20 --cold-nonce "$label-s-$(date +%s)" > "$OUT/$label.sample.txt" 2>&1
    tail -2 "$OUT/$label.sample.txt"
  fi
  if [ "$kind" = "strata" ] && [ -f "$OUT/$label.engine.log" ]; then
    grep -E 'PCIe probe:|expert cache|VRAM|dflash2|DFlash2|draft' "$OUT/$label.engine.log" | head -8 || true
  fi
  stop_group "$pid"
}

for a in ${ARMS:?set ARMS}; do run_arm "${a%%=*}" "${a#*=}"; done

python3 - "$OUT" <<'PY'
import glob, json, os, sys
rows = []
for f in sorted(glob.glob(os.path.join(sys.argv[1], "*.json"))):
    if f.endswith(".config.json"): continue
    try: d = json.load(open(f))
    except Exception: continue
    s = d.get("summary") or {}
    if not s: continue
    def g(cat): return (s.get("categories", {}).get(cat) or {}).get("decode_tps_micro")
    rows.append((os.path.basename(f)[:-5], (s.get("overall") or {}).get("decode_tps_micro"),
                 *(g(c) for c in ("prose", "code", "json", "edit", "long_8k", "long_16k"))))
print(f"{'arm':34} overall  prose   code   json   edit  long8k long16k")
for r in rows: print(f"{r[0]:34} " + " ".join(f"{x:6.1f}" if isinstance(x, (int, float)) else "     -" for x in r[1:]))
PY
