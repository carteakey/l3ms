#!/usr/bin/env python3
"""Benchmark V3sr/chonk.cpp (patched llama.cpp) on RTX 4070 12 GB for NemoChonk 95B-A7B.
Runs inside an exclusive GPU window (caller stops llama-swap and holds lock).
Tests:
  1. chonk_nomtp_ub512  : no MTP, -ub 512,  --moe-cache-mib 5888, cpu-share 0.00 (6 exact + 4x384 steady + 3x pp2048)
  2. chonk_nomtp_ub2048 : no MTP, -ub 2048, --moe-cache-mib 5632, cpu-share 0.00 (3x pp512 + 3x pp2048 + 3x pp4096 + steady)
  3. chonk_mtp2_q2k     : 1.80 GiB Q3Kout-Q2Kexp MTP-2, -ub 512, --moe-cache-mib 4096, cpu-share 0.00 (6 exact + 4x384 steady + 3x pp2048)
  4. chonk_mtp2_nopref  : same as #3 with LLAMA_NEMOCHONK_MOE_PREFETCH=0 (A/B prefetch delta on 12 GB)
"""
import json, os, socket, statistics, subprocess, sys, threading, time, urllib.request, urllib.error
from pathlib import Path

ROOT = Path("/home/kchauhan/repos/l3ms")
BIN = ROOT / "vendor/llama.cpp-chonk/build/bin/llama-server"
TEMPLATE = ROOT / "vendor/llama.cpp-chonk/models/templates/mistralai-NemoChonk.jinja"
MODEL = Path(os.environ.get("NEMO_MODEL", "/mnt/media/models/NemoChonk-Nano-95B-A7B-Preview-MXFP4_MOE-00001-of-00002.gguf"))
DRAFT = Path(os.environ.get("CHONK_DRAFT", "/home/kchauhan/models/V3sr/mtp-NemoChonk-Nano-Q3Kout-Q2Kexp.gguf"))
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


def make_pp_prompt(target_chars):
    text = CORPUS.read_text()
    while len(text) < target_chars:
        text += "\n" + text
    return text[:target_chars] + "\nSummarize the above in 5 words."


def run_arm(name, extra_args, extra_env, out_dir, do_long_pp=False):
    out_dir.mkdir(parents=True, exist_ok=True)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    cmd = [
        str(BIN), "-m", str(MODEL),
        "--host", "127.0.0.1", "--port", str(port),
        "-ngl", "99", "--fit", "off", "-fa", "on",
        "-ctk", "q8_0", "-ctv", "q8_0",
        "-np", "1", "--no-warmup",
        "--cpu-moe", "-ot", r"token_embd\.weight=CPU",
        "-t", "10", "-tb", "16",
        "--jinja", "--chat-template-file", str(TEMPLATE),
        "--reasoning-effort", "low",
    ] + extra_args
    env = dict(os.environ, **extra_env)
    log_path = out_dir / f"{name}.log"
    print(f"\n=== ARM {name} (avail={avail_mib()} MiB) ===", flush=True)
    print("CMD:", " ".join(cmd), flush=True)
    print("ENV:", extra_env, flush=True)
    t0 = time.monotonic()
    peak_vram = [0]
    min_ram = [avail_mib()]
    stop = threading.Event()

    def watch():
        while not stop.is_set():
            try:
                peak_vram[0] = max(peak_vram[0], gpu_mem_mib())
                min_ram[0] = min(min_ram[0], avail_mib())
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
                    raise RuntimeError(f"server exited rc={proc.returncode}, see {log_path}")
                if time.monotonic() - t0 > 300:
                    raise TimeoutError("startup > 300s")
                try:
                    with urllib.request.urlopen(url + "/health", timeout=2) as r:
                        if r.status == 200:
                            break
                except Exception:
                    time.sleep(0.5)
            startup_s = round(time.monotonic() - t0, 2)
            print(f"  ready in {startup_s}s, vram={gpu_mem_mib()} MiB, avail={avail_mib()} MiB", flush=True)

            # 1. Exactness gate (1 warmup + 6 scored)
            exact_hits = 0
            short_tg = []
            for idx, (q, want) in enumerate(QUESTIONS):
                res = post_json(url + "/v1/chat/completions", {
                    "model": "nemochonk",
                    "messages": [{"role": "user", "content": q}],
                    "temperature": 0.0, "seed": 42, "max_tokens": 96, "cache_prompt": False,
                })
                msg = res["choices"][0]["message"]
                txt = (msg.get("content") or "").strip()
                t = res.get("timings", {})
                ok = want in txt.lower()
                if idx > 0:
                    exact_hits += int(ok)
                    short_tg.append(t.get("predicted_per_second", 0.0))
                print(f"  q{idx}: exact={ok} pp={t.get('prompt_n',0)} ({t.get('prompt_per_second',0):.1f} t/s) "
                      f"tg={t.get('predicted_n',0)} ({t.get('predicted_per_second',0):.2f} t/s) ans={txt[:40]!r}", flush=True)

            # 2. Steady decode (2 warmup + 4 x 384 tok)
            steady_tg = []
            for idx, p in enumerate(STEADY_PROMPTS):
                res = post_json(url + "/v1/chat/completions", {
                    "model": "nemochonk",
                    "messages": [{"role": "user", "content": p}],
                    "temperature": 0.0, "seed": 42, "max_tokens": 384, "cache_prompt": False,
                })
                t = res.get("timings", {})
                fin = res["choices"][0].get("finish_reason")
                tg = t.get("predicted_per_second", 0.0)
                if idx >= 2:
                    steady_tg.append(tg)
                print(f"  steady#{idx}: pp={t.get('prompt_n',0)} ({t.get('prompt_per_second',0):.1f} t/s) "
                      f"tg={t.get('predicted_n',0)} ({tg:.2f} t/s) fin={fin}", flush=True)

            # 3. Real long-prompt prefill (3 passes each, warm pass 2 & 3!)
            pp_results = {}
            pp_sizes = [(512, 1950), (2048, 7900), (4096, 15800)] if do_long_pp else [(2048, 7900)]
            for label, nchars in pp_sizes:
                prompt = make_pp_prompt(nchars)
                passes = []
                for p_i in range(3):
                    res = post_json(url + "/v1/chat/completions", {
                        "model": "nemochonk",
                        "messages": [{"role": "user", "content": prompt}],
                        "temperature": 0.0, "seed": 42, "max_tokens": 16, "cache_prompt": False,
                    })
                    t = res.get("timings", {})
                    passes.append({"prompt_n": t.get("prompt_n", 0), "pp_tps": round(t.get("prompt_per_second", 0.0), 2),
                                   "tg_tps": round(t.get("predicted_per_second", 0.0), 2)})
                pp_results[f"pp{label}"] = passes
                print(f"  pp{label} (3 passes): {passes}", flush=True)

            summary = {
                "arm": name, "startup_s": startup_s,
                "peak_vram_mib": peak_vram[0], "min_ram_mib": min_ram[0],
                "exact": f"{exact_hits}/6",
                "short_tg_med": round(statistics.median(short_tg), 2) if short_tg else 0,
                "steady_tg": [round(x, 2) for x in steady_tg],
                "steady_mean": round(statistics.mean(steady_tg), 2) if steady_tg else 0,
                "pp": pp_results,
            }
            (out_dir / f"{name}.json").write_text(json.dumps(summary, indent=2) + "\n")
            print(f"  SUMMARY {name}: steady_mean={summary['steady_mean']} t/s, exact={summary['exact']}, "
                  f"peak_vram={summary['peak_vram_mib']} MiB, min_ram={summary['min_ram_mib']} MiB, pp={pp_results}", flush=True)
            return summary
        finally:
            stop.set()
            proc.terminate()
            try:
                proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()


def main():
    out = Path(sys.argv[1])
    base_env = {
        "LLAMA_NEMOCHONK_GDP3": "compact",
        "LLAMA_NEMOCHONK_MOE_PREFETCH": "1",
        "LLAMA_MOE_CACHE_STATS": "1",
    }
    arms = [
        ("chonk_nomtp_ub512",
         ["-c", "4096", "-b", "512", "-ub", "512", "--load-mode", "auto",
          "--moe-cache-mib", "5888", "--moe-cache-cpu-share", "0.00"],
         base_env, False),
        ("chonk_nomtp_ub4096",
         ["-c", "6144", "-b", "4096", "-ub", "4096", "--load-mode", "auto",
          "--moe-cache-mib", "4608", "--moe-cache-cpu-share", "0.00"],
         base_env, True),
        ("chonk_mtp2_q2k",
         ["-c", "4096", "-b", "512", "-ub", "512", "--load-mode", "auto",
          "--moe-cache-mib", "4096", "--moe-cache-cpu-share", "0.00",
          "--spec-type", "draft-mtp", "--spec-draft-model", str(DRAFT),
          "--spec-draft-n-max", "2", "--spec-draft-sampling", "greedy",
          "--spec-draft-ngl", "99", "--spec-draft-n-ubatch", "64"],
         base_env, False),
        ("chonk_mtp2_nopref",
         ["-c", "4096", "-b", "512", "-ub", "512", "--load-mode", "auto",
          "--moe-cache-mib", "4096", "--moe-cache-cpu-share", "0.00",
          "--spec-type", "draft-mtp", "--spec-draft-model", str(DRAFT),
          "--spec-draft-n-max", "2", "--spec-draft-sampling", "greedy",
          "--spec-draft-ngl", "99", "--spec-draft-n-ubatch", "64"],
         {**base_env, "LLAMA_NEMOCHONK_MOE_PREFETCH": "0"}, False),
    ]
    only = set(sys.argv[2].split(",")) if len(sys.argv) > 2 else None
    results = []
    for name, args, env, long_pp in arms:
        if only and name not in only:
            continue
        try:
            results.append(run_arm(name, args, env, out / name, do_long_pp=long_pp))
        except Exception as e:
            print(f"  ARM {name} FAILED: {e}", flush=True)
            results.append({"arm": name, "error": str(e)})
    (out / "summary.json").write_text(json.dumps(results, indent=2) + "\n")


if __name__ == "__main__":
    main()
