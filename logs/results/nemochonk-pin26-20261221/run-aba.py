import json, os, socket, statistics, subprocess, sys, threading, time, urllib.request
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
WORK = ROOT / "logs/results/nemochonk-pin26-20261221"
SUPER_BIN = Path(os.environ.get("NEMO_BIN", str(ROOT / "vendor/llama.cpp-chonk/build/bin/llama-server")))
N_CTX = int(os.environ.get("NEMO_CTX", "131072"))
OUT_NAME = os.environ.get("NEMO_OUT", "aba")
TEMPLATE = ROOT / "vendor/llama.cpp-chonk/models/templates/mistralai-NemoChonk.jinja"
MODEL = Path("/mnt/media/models/NemoChonk-Nano-95B-A7B-Preview-MXFP4_MOE-00001-of-00002.gguf")
CORPUS = ROOT / "logs/results/qwen4-kld-20261209/corpus.txt"

QUESTIONS = [
    ("What is the capital of France? Reply with only the city name.", "paris"),
    ("Compute 17 + 28. Reply with only the integer.", "45"),
    ("What is the capital of Italy? Reply with only the city name.", "rome"),
    ("Translate 'Good morning' to Spanish. Reply with only the phrase.", "buenos"),
    ("Which planet is known as the Red Planet? Reply with only the planet name.", "mars"),
    ("Compute 6 * 8. Reply with only the integer.", "48"),
    ("How many sides does a triangle have? Reply with only the integer.", "3"),
]

STEADY_PROMPTS = [
    "Write a numbered list from 1 to 40. Each item is a short factual sentence about a different city.",
    "Write exactly 60 numbered lines. Line N must read: Line N: the quick brown fox jumps over the lazy dog.",
    "Write a detailed 500-word essay on the history of mechanical clocks and escapements.",
    "Enumerate every integer from 1 to 120 in a single comma-separated list, followed by a short explanation of prime numbers.",
    "Write a numbered list from 1 to 40. Each item is a short factual sentence about a different city.",
    "Write exactly 60 numbered lines. Line N must read: Line N: the quick brown fox jumps over the lazy dog.",
]

def avail_mib():
    for line in Path("/proc/meminfo").read_text().splitlines():
        if line.startswith("MemAvailable:"):
            return int(line.split()[1]) // 1024
    return 0

def ardia_count():
    r = subprocess.run(["pgrep", "-c", "-x", "ardia"], capture_output=True, text=True)
    return int(r.stdout.strip()) if r.returncode == 0 else 0

def gpu_mem_mib():
    out = subprocess.check_output(
        ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"], text=True
    ).strip()
    return int(out.splitlines()[0])

def io_read_bytes(pid):
    for line in Path(f"/proc/{pid}/io").read_text().splitlines():
        if line.startswith("read_bytes:"):
            return int(line.split()[1])
    return 0

def post_json(url, payload, timeout=300):
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)

def make_pp_prompt(target_chars):
    text = CORPUS.read_text()
    while len(text) < target_chars:
        text += "\n" + text
    return text[:target_chars] + "\nSummarize the above in 5 words."

def run_arm(name, bin_path, extra_args, extra_env):
    assert ardia_count() == 0, "Ardia is running!"
    av0 = avail_mib()
    assert av0 >= 50000, f"Baseline MemAvailable too low for {name}: {av0} MiB (need >= 50000)"
    out_dir = WORK / OUT_NAME / name
    out_dir.mkdir(parents=True, exist_ok=True)
    assert not (out_dir / "summary.json").exists(), f"refusing to overwrite existing arm: {out_dir}"
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    cmd = [
        str(bin_path), "-m", str(MODEL),
        "--host", "127.0.0.1", "--port", str(port),
        "-ngl", "99", "--fit", "off", "-fa", "on",
        "-ctk", "q8_0", "-ctv", "q8_0",
        "-np", "1", "--no-warmup", "--cache-ram", "0",
        "--cpu-moe", "-ot", r"token_embd\.weight=CPU",
        "-t", "10", "-tb", "16",
        "--jinja", "--chat-template-file", str(TEMPLATE),
        "--reasoning-effort", "low",
        "-c", str(N_CTX), "-lv", "4",
    ] + extra_args
    env = dict(os.environ, LD_LIBRARY_PATH=str(bin_path.parent), **extra_env)
    for k in (
        "LLAMA_MOE_PIN_RESERVE_MIB", "LLAMA_MOE_PIN_LAYERS", "LLAMA_MOE_PIN_ORDER",
        "LLAMA_MOE_CACHE_DIRECT_IO", "LLAMA_MOE_PREFILL_STREAM",
        "LLAMA_MOE_PREFILL_STREAM_SELECTIVE", "LLAMA_MOE_PREFILL_STREAM_LOOKAHEAD",
        "LLAMA_MOE_CACHE_BORROW",
    ):
        if k not in extra_env:
            env.pop(k, None)

    (out_dir / "cmd.json").write_text(json.dumps(cmd, indent=2) + "\n")
    receipt_env = {k: v for k, v in env.items() if k == "LD_LIBRARY_PATH" or k.startswith(("LLAMA_", "NEMOCHONK_"))}
    (out_dir / "env.json").write_text(json.dumps(receipt_env, indent=2, sort_keys=True) + "\n")
    (out_dir / "binary.sha256").write_text(subprocess.check_output(["sha256sum", str(bin_path)], text=True))

    log_path = out_dir / f"{name}.log"
    print(f"\n=== ARM {name} (avail={av0} MiB, ardia=0) ===", flush=True)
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
                    raise RuntimeError(f"{name} exited rc={proc.returncode}, see {log_path}")
                if time.monotonic() - t0 > 300:
                    raise TimeoutError("startup > 300s")
                try:
                    with urllib.request.urlopen(url + "/health", timeout=2) as r:
                        if r.status == 200:
                            break
                except Exception:
                    time.sleep(0.5)
            startup_s = round(time.monotonic() - t0, 2)
            io_after_load = io_read_bytes(proc.pid)
            print(f"  ready in {startup_s}s, vram={gpu_mem_mib()} MiB, avail={avail_mib()} MiB", flush=True)

            probe_path = out_dir / "probes.jsonl"
            probe_path.write_text("")
            last_io = [io_after_load]
            def record_probe(label, res, answer=None, exact=None):
                t = res.get("timings", {})
                now_io = io_read_bytes(proc.pid)
                row = {
                    "label": label,
                    "cache_n": t.get("cache_n"), "prompt_n": t.get("prompt_n"),
                    "predicted_n": t.get("predicted_n"),
                    "prompt_per_second": t.get("prompt_per_second"),
                    "predicted_per_second": t.get("predicted_per_second"),
                    "read_bytes": now_io - last_io[0],
                }
                if answer is not None:
                    row["answer"] = answer[:500]
                if exact is not None:
                    row["exact"] = exact
                last_io[0] = now_io
                with probe_path.open("a") as pf:
                    pf.write(json.dumps(row) + "\n")

            exact_hits = 0
            for idx, (q, want) in enumerate(QUESTIONS):
                res = post_json(url + "/v1/chat/completions", {
                    "model": "nemochonk",
                    "messages": [{"role": "user", "content": q}],
                    "temperature": 0.0, "seed": 42, "max_tokens": 96, "cache_prompt": False,
                })
                txt = (res["choices"][0]["message"].get("content") or "").strip()
                t = res.get("timings", {})
                ok = want in txt.lower()
                if idx > 0:
                    exact_hits += int(ok)
                record_probe(f"q{idx}", res, txt, ok)
                print(f"  q{idx}: exact={ok} tg={t.get('predicted_n',0)} ({t.get('predicted_per_second',0):.2f} t/s) ans={txt[:30]!r}", flush=True)

            steady_tg = []
            steady_tokens = []
            for idx, p in enumerate(STEADY_PROMPTS):
                res = post_json(url + "/v1/chat/completions", {
                    "model": "nemochonk",
                    "messages": [{"role": "user", "content": p}],
                    "temperature": 0.0, "seed": 42, "max_tokens": 384, "cache_prompt": False,
                })
                t = res.get("timings", {})
                tg = t.get("predicted_per_second", 0.0)
                steady_tokens.append(t.get("predicted_n"))
                if idx >= 2:
                    steady_tg.append(tg)
                record_probe(f"steady{idx}", res)
                print(f"  steady#{idx}: tg={t.get('predicted_n',0)} ({tg:.2f} t/s)", flush=True)

            pp_results = {}
            pp_tokens = {}
            for label, nchars in [(512, 1950), (2048, 7900), (4096, 15800)]:
                prompt = make_pp_prompt(nchars)
                passes = []
                token_counts = []
                for pass_idx in range(3):
                    res = post_json(url + "/v1/chat/completions", {
                        "model": "nemochonk",
                        "messages": [{"role": "user", "content": prompt}],
                        "temperature": 0.0, "seed": 42, "max_tokens": 16, "cache_prompt": False,
                    })
                    t = res.get("timings", {})
                    passes.append(round(t.get("prompt_per_second", 0.0), 2))
                    token_counts.append(t.get("prompt_n"))
                    record_probe(f"pp{label}-pass{pass_idx}", res)
                pp_results[f"pp{label}"] = passes
                pp_tokens[f"pp{label}"] = token_counts
                print(f"  pp{label}: {passes} tokens={token_counts}", flush=True)

            io_end = io_read_bytes(proc.pid)
            post_reads = io_end - io_after_load
        finally:
            stop.set()
            proc.terminate()
            try:
                proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()

    log_txt = log_path.read_text(errors="replace")
    swap_p = (cg / "memory.swap.peak").read_text().strip() if (cg / "memory.swap.peak").exists() else "n/a"
    interesting = [l for l in log_txt.splitlines() if any(k in l for k in (
        "[chonk-partial-pin]", "init_dev:", "pinned_host=", "llama_moe_cache:",
        "borrow_create:", "borrow_warned", "banks moved", "insufficient headroom",
        "skipping MoE cache", "warmup:", "prefill",
    ))]
    summary = {
        "arm": name, "startup_s": startup_s,
        "binary": str(bin_path),
        "pin_layers": int(extra_env.get("LLAMA_MOE_PIN_LAYERS", "0")),
        "pin_reserve_mib": int(extra_env.get("LLAMA_MOE_PIN_RESERVE_MIB", "0")),
        "avail_start_mib": av0, "min_ram_mib": min_ram[0],
        "ram_floor_6144_pass": min_ram[0] >= 6144,
        "peak_vram_mib": peak_vram[0], "swap_peak": swap_p,
        "post_load_read_bytes": post_reads, "exact": f"{exact_hits}/6",
        "steady_tg": [round(x, 2) for x in steady_tg],
        "steady_tokens": steady_tokens,
        "steady_mean": round(statistics.mean(steady_tg), 2),
        "pp512_med": statistics.median(pp_results["pp512"]),
        "pp2048_med": statistics.median(pp_results["pp2048"]),
        "pp4096_med": statistics.median(pp_results["pp4096"]),
        "pp": pp_results, "pp_tokens": pp_tokens,
    }
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(f"  SUMMARY {name}: steady_mean={summary['steady_mean']} t/s pp512={summary['pp512_med']} pp2048={summary['pp2048_med']} pp4096={summary['pp4096_med']} exact={summary['exact']} vram={summary['peak_vram_mib']}MiB min_ram={summary['min_ram_mib']}MiB post_reads={post_reads}B swap_peak={swap_p}", flush=True)
    for l in interesting[-16:]:
        print("   ", l[:200], flush=True)

borrow_stream_env = {
    "LLAMA_NEMOCHONK_GDP3": "compact",
    "LLAMA_NEMOCHONK_MOE_PREFETCH": "1",
    "LLAMA_CHONK_MOE_PREFETCH": "1",
    "LLAMA_CHONK_GRAPH_CACHE": "1",
    "LLAMA_MOE_CACHE_FILL_CTAS": "4",
    "LLAMA_MOE_CACHE_MAX_IN_GRAPH": "8",
    "LLAMA_MOE_CACHE_BORROW": "1",
    "LLAMA_MOE_PREFILL_STREAM": "1",
    "LLAMA_MOE_PREFILL_STREAM_SELECTIVE": "1",
    "LLAMA_MOE_PREFILL_STREAM_LOOKAHEAD": "1",
    "LLAMA_MOE_CACHE_STATS": "1",
}

if os.environ.get("NEMO_ENV_JSON"):
    borrow_stream_env.update(json.loads(os.environ["NEMO_ENV_JSON"]))
for key in filter(None, os.environ.get("NEMO_ENV_REMOVE", "").split(",")):
    borrow_stream_env.pop(key, None)

arm_name = os.environ.get("NEMO_ARM", "candidate-128k")
ubatch = os.environ.get("NEMO_UBATCH", "512")
batch = os.environ.get("NEMO_BATCH", "4096")
moe_mib = os.environ.get("NEMO_MOE_MIB", "4608")
load_mode = os.environ.get("NEMO_LOAD_MODE", "auto")
if os.environ.get("NEMO_MOE_FIT", "0") == "1":
    cache_args = ["--moe-cache-fit", "-fitt", os.environ.get("NEMO_FITT", "2304"), "--moe-cache-cpu-share", "0.00"]
else:
    cache_args = ["--moe-cache-mib", moe_mib, "--moe-cache-cpu-share", "0.00"]
run_arm(arm_name, SUPER_BIN,
    ["-b", batch, "-ub", ubatch, "--load-mode", load_mode] + cache_args,
    borrow_stream_env)
