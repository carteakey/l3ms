import hashlib, json, math, os, socket, statistics, subprocess, sys, threading, time, urllib.request
from pathlib import Path

if not os.getenv("NC_BENCH_NOSWAP"):
    os.execvp("systemd-run", [
        "systemd-run", "--user", "--scope", "--quiet",
        "-p", "MemorySwapMax=0",
        "env", "NC_BENCH_NOSWAP=1", sys.executable, "-Bu", sys.argv[0],
    ])

cg = Path("/sys/fs/cgroup") / Path("/proc/self/cgroup").read_text().split("0::")[-1].strip().lstrip("/")
assert (cg / "memory.swap.max").read_text().strip() == "0"
print(cg, "swap.max=0", flush=True)

ROOT = Path("/home/kchauhan/repos/l3ms")
OUT = ROOT / "logs/results/nemochonk-borrow-div-20261221"
BIN = ROOT / "vendor/llama.cpp-chonk/build/bin/llama-server"
TEMPLATE = ROOT / "vendor/llama.cpp-chonk/models/templates/mistralai-NemoChonk.jinja"
MODEL = Path("/mnt/media/models/NemoChonk-Nano-95B-A7B-Preview-MXFP4_MOE-00001-of-00002.gguf")

ESSAY_PROMPT = "Write a detailed 500-word essay on the history of mechanical clocks and escapements."
STEADY_PROMPTS = [
    "Write a numbered list from 1 to 40. Each item is a short factual sentence about a different city.",
    "Write exactly 60 numbered lines. Line N must read: Line N: the quick brown fox jumps over the lazy dog.",
    "Enumerate every integer from 1 to 120 in a single comma-separated list, followed by a short explanation of prime numbers.",
    "Write a numbered list from 1 to 40. Each item is a short factual sentence about a different city.",
]

def avail_mib():
    for line in Path("/proc/meminfo").read_text().splitlines():
        if line.startswith("MemAvailable:"):
            return int(line.split()[1]) // 1024
    return 0

def gpu_mem_mib():
    out = subprocess.check_output(
        ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"], text=True
    ).strip()
    return int(out.splitlines()[0])

def post_json(url, payload, timeout=300):
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)

def run_arm(name, pin_layers, borrow):
    av0 = avail_mib()
    assert av0 >= 45000, f"Low RAM {av0}"
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    cmd = [
        str(BIN), "--load-mode", "auto",
        "-m", str(MODEL),
        "--host", "127.0.0.1", "--port", str(port),
        "-ngl", "99", "--fit", "off", "-fa", "on",
        "-ctk", "q8_0", "-ctv", "q8_0",
        "-c", "131072", "-np", "1", "-b", "4096", "-ub", "512",
        "--cache-ram", "0", "--no-warmup",
        "--cpu-moe", "-ot", r"token_embd\.weight=CPU",
        "--moe-cache-mib", "4608", "--moe-cache-cpu-share", "0.00",
        "--reasoning-effort", "low", "-lv", "4",
        "-t", "10", "-tb", "16", "--jinja",
        "--chat-template-file", str(TEMPLATE),
    ]
    env = dict(os.environ,
        LLAMA_NEMOCHONK_GDP3="compact",
        LLAMA_NEMOCHONK_MOE_PREFETCH="1",
        LLAMA_CHONK_MOE_PREFETCH="1",
        LLAMA_CHONK_GRAPH_CACHE="1",
        LLAMA_MOE_CACHE_FILL_CTAS="4",
        LLAMA_MOE_CACHE_MAX_IN_GRAPH="8",
        LLAMA_MOE_CACHE_BORROW=str(borrow),
        LLAMA_MOE_PREFILL_STREAM="1",
        LLAMA_MOE_PREFILL_STREAM_SELECTIVE="1",
        LLAMA_MOE_PREFILL_STREAM_LOOKAHEAD="1",
        LLAMA_MOE_CACHE_WARMUP="1",
        LLAMA_MOE_CACHE_DIRECT_IO="0",
        LLAMA_MOE_PIN_RESERVE_MIB="6144",
        LLAMA_MOE_PIN_LAYERS=str(pin_layers),
        LLAMA_MOE_CACHE_STATS="1",
    )
    log_path = OUT / f"{name}.server.log"
    print(f"\n=== ARM {name} (pin={pin_layers}/28, borrow={borrow}, avail={av0} MiB) ===", flush=True)
    t0 = time.monotonic()
    peak_vram = [0]
    min_ram = [av0]
    stop = threading.Event()
    def watch():
        while not stop.is_set():
            try:
                peak_vram[0] = max(peak_vram[0], gpu_mem_mib())
                min_ram[0] = min(min_ram[0], avail_mib())
                if min_ram[0] < 3584:
                    proc.kill()
            except Exception:
                pass
            time.sleep(0.5)

    with log_path.open("w") as lf:
        proc = subprocess.Popen(cmd, stdout=lf, stderr=subprocess.STDOUT, env=env)
        wt = threading.Thread(target=watch, daemon=True)
        wt.start()
        try:
            while True:
                if proc.poll() is not None:
                    raise RuntimeError(f"{name} exited rc={proc.returncode}")
                try:
                    with urllib.request.urlopen(url + "/health", timeout=2) as r:
                        if r.status == 200:
                            break
                except Exception:
                    time.sleep(0.5)
            startup_s = round(time.monotonic() - t0, 2)
            io_load = int(Path(f"/proc/{proc.pid}/io").read_text().split("read_bytes:")[1].split()[0])
            print(f"  ready in {startup_s}s, vram={gpu_mem_mib()} MiB, avail={avail_mib()} MiB", flush=True)

            # Warmup + steady probes
            steady = []
            for i, p in enumerate(STEADY_PROMPTS):
                res = post_json(url + "/v1/chat/completions", {
                    "model": "nemochonk", "messages": [{"role": "user", "content": p}],
                    "temperature": 0.0, "seed": 42, "max_tokens": 384, "cache_prompt": False,
                })
                t = res.get("timings", {})
                tg = round(t.get("predicted_per_second", 0.0), 2)
                if i >= 1:
                    steady.append(tg)
                print(f"  steady#{i}: tg={t.get('predicted_n',0)} ({tg} t/s)", flush=True)

            # Essay capture with top-5 logprobs
            essay_res = post_json(url + "/v1/chat/completions", {
                "model": "nemochonk", "messages": [{"role": "user", "content": ESSAY_PROMPT}],
                "temperature": 0.0, "seed": 42, "max_tokens": 384, "cache_prompt": False,
                "logprobs": True, "top_logprobs": 5,
            })
            ch = essay_res["choices"][0]
            msg = ch["message"]
            full_text = (msg.get("reasoning_content") or "") + "\n---\n" + (msg.get("content") or "")
            content_hash = hashlib.sha256((msg.get("content") or "").encode()).hexdigest()[:12]
            full_hash = hashlib.sha256(full_text.encode()).hexdigest()[:12]
            et = essay_res.get("timings", {})
            etg = round(et.get("predicted_per_second", 0.0), 2)
            print(f"  essay: tg={et.get('predicted_n',0)} ({etg} t/s) content_hash={content_hash} full_hash={full_hash}", flush=True)

            io_end = int(Path(f"/proc/{proc.pid}/io").read_text().split("read_bytes:")[1].split()[0])
            post_reads = io_end - io_load
        finally:
            stop.set()
            proc.terminate()
            try:
                proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()

    lp_content = (ch.get("logprobs") or {}).get("content") or []
    (OUT / f"{name}.essay.json").write_text(json.dumps({
        "content": msg.get("content"),
        "reasoning_content": msg.get("reasoning_content"),
        "content_hash": content_hash,
        "full_hash": full_hash,
        "tokens": lp_content,
    }, indent=2) + "\n")

    log_txt = log_path.read_text(errors="replace")
    swap_p = (cg / "memory.swap.peak").read_text().strip() if (cg / "memory.swap.peak").exists() else "n/a"
    notes = [l for l in log_txt.splitlines() if any(k in l for k in ("borrow_create:", "LLAMA_MOE_CACHE_BORROW=0", "impl:", "llama_moe_cache: ubatch <="))]
    summary = {
        "arm": name, "pin_layers": pin_layers, "borrow": borrow,
        "startup_s": startup_s, "peak_vram_mib": peak_vram[0], "min_ram_mib": min_ram[0],
        "swap_peak": swap_p, "post_reads_bytes": post_reads,
        "steady_tg": steady, "steady_mean": round(statistics.mean(steady), 2),
        "essay_tg": etg, "content_hash": content_hash, "full_hash": full_hash,
        "n_logprob_tokens": len(lp_content), "notes": notes[-8:],
    }
    print(f"  SUMMARY {name}: steady_mean={summary['steady_mean']} t/s essay_tg={etg} t/s vram={peak_vram[0]}MiB min_ram={min_ram[0]}MiB reads={round(post_reads/1024/1024,1)}MiB swap={swap_p}", flush=True)
    for n in notes[-6:]:
        print("   ", n[:180], flush=True)
    return summary, lp_content

results = {}
toks = {}
for name, pin, bor in [("pin24_b0", 24, 0), ("pin26_b0", 26, 0), ("pin24_b1", 24, 1)]:
    s, lp = run_arm(name, pin, bor)
    results[name] = s
    toks[name] = lp

def compare(a, b):
    ta, tb = toks[a], toks[b]
    n = min(len(ta), len(tb))
    for i in range(n):
        if ta[i].get("token") != tb[i].get("token"):
            def fmt_top(entry):
                out = []
                for x in (entry.get("top_logprobs") or [])[:5]:
                    lp = x.get("logprob", 0.0)
                    out.append({"tok": x.get("token"), "lp": round(lp, 5), "p": round(math.exp(lp), 4)})
                return out
            return {
                "pair": f"{a} vs {b}", "diverged": True, "first_idx": i,
                "context_prefix": "".join(x.get("token", "") for x in ta[max(0, i-8):i]),
                a: {"tok": ta[i].get("token"), "lp": round(ta[i].get("logprob", 0.0), 5), "top5": fmt_top(ta[i])},
                b: {"tok": tb[i].get("token"), "lp": round(tb[i].get("logprob", 0.0), 5), "top5": fmt_top(tb[i])},
            }
    return {"pair": f"{a} vs {b}", "diverged": len(ta) != len(tb), "len_a": len(ta), "len_b": len(tb)}

diffs = [compare("pin24_b0", "pin26_b0"), compare("pin24_b0", "pin24_b1")]
report = {"arms": results, "diffs": diffs}
(OUT / "summary.json").write_text(json.dumps(report, indent=2) + "\n")
print("\n=== DIVERGENCE ANALYSIS ===", flush=True)
print(json.dumps(diffs, indent=2), flush=True)
