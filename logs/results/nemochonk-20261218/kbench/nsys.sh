#!/usr/bin/env bash
# nsys.sh -- profile steady-state decode of the Strata NemoChonk server and print the
# top-20 kernels by total GPU time plus the time spent in sync calls and copies.
#
#   bash logs/results/nemochonk-20261218/kbench/nsys.sh [outdir]
#
# Run from the L3MS repo root, during an exclusive GPU handoff (same conditions run.sh
# documents: router stopped, card free, NC_SPILL_DIR on a local SSD with 40 GiB free,
# >= 24 GiB RAM available). The script does not touch the router or systemd; it starts one
# server on loopback and stops it again.
#
# MEASUREMENT PROTOCOL (steady state, per the wave-2 supervisor finding: the per-request
# expert hit rate climbs 43% -> 66% -> 75% over the first requests and only then plateaus,
# so short probes cannot resolve sub-10% effects):
#
#   * 2 warm-up generations (not traced), then
#   * 4 probe generations of >= 384 tokens each, greedy, ignore_eos when the server accepts
#     it (fallback: a long-output prompt), and
#   * tg_steady_mean / spread from the engine's own `[nc-http] ... tg=<n> (<x> tok/s) hit=<h>%`
#     line (nc_http_server.hpp:1267-1271), one line per request.
#
# The run is declared comparable only when the probe spread is <= 3%.
# Correctness of the six scored prompts is deliberately NOT duplicated here: that gate stays
# in probe.py / the sweep harness.
#
# Two profiling modes, chosen automatically:
#
#   1. `nsys` present  -> `nsys profile --trace=cuda,nvtx,osrt` around the server, then
#      `nsys stats`. nsys cannot be armed remotely, so its trace also covers warm-up.
#   2. `nsys` missing  -> LD_PRELOAD shim `cuda_event_trace.cu` (nvtx-free, CUDA events, no
#      engine source change). It records only after NC_TRACE_ARM_FILE appears, i.e. exactly
#      the 4 probe generations.
#
# Checked on this host 2026-12-18: `which nsys` is empty, nothing under /opt/cuda/bin, no
# nsight-systems package, so mode 2 is what runs today. Install Nsight Systems for mode 1.

set -euo pipefail

here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../../../.." && pwd)
cd "$root"

stamp=$(date +%Y%m%d-%H%M%S)
out=${1:-$here/trace-$stamp}
mkdir -p "$out"

model=${NEMO_MODEL:-/mnt/media/models/NemoChonk-Nano-95B-A7B-Preview-MXFP4_MOE-00001-of-00002.gguf}
model2=${model/-00001-/-00002-}
server=${NEMO_SERVER:-vendor/strata-nemochonk-cand/build/strata-nemochonk}
export NC_SPILL_DIR=${NC_SPILL_DIR:-$HOME}

warmups=${NEMO_WARMUPS:-2}
probes=${NEMO_PROBES:-4}
probe_tokens=${NEMO_PROBE_TOKENS:-384}
spread_limit=${NEMO_SPREAD_LIMIT:-3.0}   # percent
armfile=$out/armed

die() { echo "nsys.sh: $*" >&2; exit 1; }

[[ -x "$server" ]] || die "missing server binary $server (build it as README.md describes)"
[[ -f "$model" && -f "$model2" ]] || die "both shards must exist: $model and $model2"
avail_mib=$(awk '/MemAvailable/ {print int($2/1024)}' /proc/meminfo)
(( avail_mib >= 24576 )) || die "need >= 24 GiB available RAM, have ${avail_mib} MiB"
disk_free=$(df -Pk "$NC_SPILL_DIR" | awk 'NR==2 {print int($4/1024/1024)}')
(( disk_free >= 40 )) || die "need >= 40 GiB free on $NC_SPILL_DIR, have ${disk_free} GiB"
maintenance/cpu-power-state.sh check

port=$(python3 -c 'import socket;s=socket.socket();s.bind(("127.0.0.1",0));print(s.getsockname()[1]);s.close()')
url="http://127.0.0.1:$port"

server_cmd=("$server" --model "$model" --ctx 2048 --chunk 128 --vram-reserve-gb 0.75 \
            --cpu-threads 6 --reasoning low --promote 3 --host 127.0.0.1 --port "$port")

printf '%s\n' "${server_cmd[@]}" > "$out/server.txt"
{ echo "date=$stamp"; echo "url=$url"
  echo "gpu=$(nvidia-smi --query-gpu=name,driver_version --format=csv,noheader)"
  echo "warmups=$warmups probes=$probes probe_tokens=$probe_tokens spread_limit=${spread_limit}%"
} > "$out/env.txt"

# One request, long generation, greedy. ignore_eos is retried without on a 400 so the same
# script works whether or not the server exposes the flag.
client() {
    python3 - "$url" "$out" "$warmups" "$probes" "$probe_tokens" "$armfile" <<'PY'
import csv, json, sys, time, urllib.error, urllib.request

url, outdir, warm, probes, per, armfile = (
    sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), int(sys.argv[5]), sys.argv[6])
prompt = ("Explain in detail how a mixture-of-experts transformer routes tokens through its "
          "experts, covering the router, capacity, load balancing and the KV cache. Keep going "
          "in full paragraphs until you are cut off.")
total = warm + probes
rows = []
ignore_eos_ok = True
for i in range(total):
    phase = "warmup" if i < warm else "probe"
    body = {"model": "nemochonk", "temperature": 0, "max_tokens": per, "stream": False,
            "messages": [{"role": "user", "content": prompt}]}
    if ignore_eos_ok:
        body["ignore_eos"] = True
    data = json.dumps(body).encode()
    t0 = time.monotonic()
    try:
        req = urllib.request.Request(url + "/v1/chat/completions", data=data,
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=1800) as r:
            payload = json.loads(r.read())
    except urllib.error.HTTPError as exc:
        if ignore_eos_ok and exc.code == 400:
            ignore_eos_ok = False
            body.pop("ignore_eos", None)
            req = urllib.request.Request(url + "/v1/chat/completions",
                                         data=json.dumps(body).encode(),
                                         headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=1800) as r:
                payload = json.loads(r.read())
        else:
            raise
    dt = time.monotonic() - t0
    usage = payload.get("usage", {})
    completion = usage.get("completion_tokens", 0)
    rows.append([i, phase, round(dt, 3), completion, usage.get("prompt_tokens", 0),
                 round(completion / dt, 2) if dt > 0 and completion else 0])
    print("client: %-6s %d/%d  %5.1fs  %4d tokens  %5.2f tok/s"
          % (phase, i + 1, total, dt, completion, rows[-1][5]), flush=True)
    if i + 1 == warm and armfile:
        open(armfile, "w").close()   # arm the trace shim for the probes only
with open(outdir + "/client.csv", "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["request", "phase", "seconds", "completion_tokens", "prompt_tokens", "tok_per_s"])
    w.writerows(rows)
print("client: ignore_eos=%s, %d probe generations of %d tokens" % (ignore_eos_ok, probes, per))
PY
}

# Steady-state summary from the engine's own per-request log line.
summarize() {
    python3 - "$out/server.log" "$out" "$probes" "$spread_limit" <<'PY'
import re, statistics, sys
log, outdir, probes, limit = sys.argv[1], sys.argv[2], int(sys.argv[3]), float(sys.argv[4])
pat = re.compile(r"\[nc-http\] #(\d+).*?tg=(\d+) \(([\d.]+) tok/s\) hit=([\d.]+)%")
rows = [(int(m.group(1)), int(m.group(2)), float(m.group(3)), float(m.group(4)))
        for m in (pat.search(l) for l in open(log, errors="replace")) if m]
if not rows:
    print("no [nc-http] tg lines yet; see %s/server.log" % outdir)
    sys.exit(0)
head = rows[:-probes] if len(rows) > probes else []
tail = rows[-probes:]
lines = ["## steady-state decode (last %d generations)" % len(tail), "",
         "| # | tg tokens | tok/s | expert hit |", "| ---: | ---: | ---: | ---: |"]
for rid, tg, tps, hit in tail:
    lines.append("| %d | %d | %.2f | %.1f%% |" % (rid, tg, tps, hit))
if head:
    lines += ["", "warm-up generations (not counted): " +
              ", ".join("%.2f tok/s" % r[2] for r in head)]
tps = [r[2] for r in tail]
mean = statistics.fmean(tps)
spread = (max(tps) - min(tps)) / mean * 100.0 if mean else 0.0
hits = [r[3] for r in tail]
lines += ["", "tg_steady_mean = **%.2f tok/s** over %d probes; spread %.2f%% (limit %.1f%%); "
              "hit %.1f-%.1f%%" % (mean, len(tps), spread, limit, min(hits), max(hits)),
          "", ("COMPARABLE: spread within %.1f%%, this arm can be compared to another arm."
               % limit) if spread <= limit else
              ("NOT COMPARABLE: spread %.2f%% > %.1f%%; rerun before comparing arms."
               % (spread, limit))]
report = "\n".join(lines)
open(outdir + "/steady-state.md", "w").write(report + "\n")
print(report)
PY
}

stop_server() {
    local pid=$1
    kill -TERM "$pid" 2>/dev/null || true
    for _ in $(seq 1 120); do kill -0 "$pid" 2>/dev/null || break; sleep 0.5; done
    kill -KILL "$pid" 2>/dev/null || true
    wait "$pid" 2>/dev/null || true
}

wait_healthy() {
    local pid=$1
    for _ in $(seq 1 720); do
        curl -sf "$url/health" >/dev/null 2>&1 && return 0
        kill -0 "$pid" 2>/dev/null || { tail -40 "$out/server.log"; die "server died during startup"; }
        sleep 0.5
    done
    die "server never became healthy (see $out/server.log)"
}

if command -v nsys >/dev/null 2>&1; then
    echo "nsys.sh: mode 1, Nsight Systems $(nsys --version | head -1)"
    nsys profile --trace=cuda,nvtx,osrt --sample=none --cpuctxsw=none --force-overwrite true \
        --output "$out/nemo" "${server_cmd[@]}" > "$out/server.log" 2>&1 &
    pid=$!
    wait_healthy "$pid"
    client ""            # nsys cannot be armed mid-run, so its trace includes warm-up
    stop_server "$pid"
    summarize
    nsys stats --force-export=true \
        --report cuda_gpu_kern_sum,cuda_api_sum,cuda_gpu_mem_time_sum \
        "$out/nemo.nsys-rep" | tee "$out/stats.txt"
    echo "nsys.sh: wrote $out/nemo.nsys-rep, $out/steady-state.md and $out/stats.txt"
    exit 0
fi

echo "nsys.sh: nsys not installed, using the nvtx-free CUDA-event shim (cuda_event_trace.cu)"
shim=$out/cuda_event_trace.so
nvcc -O2 -std=c++17 -shared -cudart shared -Xcompiler -fPIC \
     "$here/cuda_event_trace.cu" -o "$shim" -ldl -lcuda || die "shim build failed"

rm -f "$armfile"
NC_TRACE_OUT=$out/kernels.csv NC_TRACE_ARM_FILE=$armfile LD_PRELOAD=$shim \
    "${server_cmd[@]}" > "$out/server.log" 2>&1 &
pid=$!
wait_healthy "$pid"
client "$armfile"
stop_server "$pid"      # SIGTERM makes the shim flush $out/kernels.csv
summarize

[[ -s "$out/kernels.csv" ]] || die "shim wrote no ledger (no launch recorded after arming?)"
python3 - "$out/kernels.csv" "$out" <<'PY'
import sys
src, outdir = sys.argv[1], sys.argv[2]
rows = []
with open(src) as f:
    f.readline()
    for line in f:
        parts = line.rstrip("\n").rsplit(",", 6)
        rows.append((parts[0], parts[1], int(parts[2]), float(parts[3]), float(parts[4]),
                     float(parts[5]), int(parts[6])))
kern = sorted([r for r in rows if r[0] == "kernel"], key=lambda r: -r[3])[:20]
tot_kernel = sum(r[3] for r in rows if r[0] == "kernel")
lines = ["# kernel census, steady-state probes only (CUDA-event shim, per-launch event pairs)",
         "", "| # | kernel | launches | total_us | mean_us | min_us | max_us |",
         "| ---: | --- | ---: | ---: | ---: | ---: | ---: |"]
for i, (k, name, c, t, mn, mx, _b) in enumerate(kern, 1):
    lines.append("| %d | `%s` | %d | %.1f | %.2f | %.2f | %.2f |" % (i, name, c, t, t / c, mn, mx))
lines += ["", "## sync and copy accounting", "", "| kind | calls | total_us | bytes |",
          "| --- | ---: | ---: | ---: |"]
for kind in ("sync", "memcpy_sync_d2h_BLOCKING", "memcpy_sync_h2d_BLOCKING", "memcpy_async_d2h",
             "memcpy_async_h2d", "memcpy_async_d2d", "memcpy_sync_d2d"):
    sel = [r for r in rows if r[0] == kind]
    if sel:
        lines.append("| %s | %d | %.1f | %d |" % (kind, sum(r[2] for r in sel), sum(r[3] for r in sel),
                                                  sum(r[6] for r in sel)))
sync_us = sum(r[3] for r in rows if r[0] == "sync")
lines += ["", "kernel time accounted: %.1f us; host wait inside sync calls: %.1f us"
              % (tot_kernel, sync_us), "",
          "Launches per token: divide the launch counts by the total generated tokens in the "
          "probe generations (client.csv), and check it against the 741-launch static budget in "
          "the wave-2 report.", "",
          "Bias: the shim adds two cudaEventRecord calls per launch, so absolute kernel times are "
          "slightly inflated and the shortest kernels are over-weighted. Use the ranking, the "
          "launch counts and the sync/copy census; install nsys for accurate per-kernel times."]
report = "\n".join(lines)
open(outdir + "/stats.md", "w").write(report + "\n")
print(report)
PY
echo "nsys.sh: wrote $out/kernels.csv, $out/steady-state.md and $out/stats.md"
