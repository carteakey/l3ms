import hashlib
import json
import os
import socket
import statistics
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

if not os.getenv("NC_BENCH_NOSWAP"):
    os.execvp("systemd-run", [
        "systemd-run", "--user", "--scope", "--quiet", "-p", "MemorySwapMax=0",
        "env", "NC_BENCH_NOSWAP=1", sys.executable, "-Bu", sys.argv[0],
    ])

CG = Path("/sys/fs/cgroup") / Path("/proc/self/cgroup").read_text().split("0::")[-1].strip().lstrip("/")
assert (CG / "memory.swap.max").read_text().strip() == "0"
ROOT = Path("/home/kchauhan/repos/l3ms")
WORK = ROOT / "logs/results/nemochonk-pin26-20261221"
OUT_NAME = os.environ.get("NEMO_OUT", "matched")
BIN = Path(os.environ.get("NEMO_BIN", str(ROOT / "vendor/llama.cpp-chonk/build/bin/llama-server")))
MODEL = Path("/mnt/media/models/NemoChonk-Nano-95B-A7B-Preview-MXFP4_MOE-00001-of-00002.gguf")
TEMPLATE = ROOT / "vendor/llama.cpp-chonk/models/templates/mistralai-NemoChonk.jinja"
NAME = os.environ.get("NEMO_ARM", "warm")
PROMPTS = [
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


def gpu_mib():
    out = subprocess.check_output(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"], text=True)
    return int(out.strip().splitlines()[0])


def io_read_bytes(pid):
    for line in Path(f"/proc/{pid}/io").read_text().splitlines():
        if line.startswith("read_bytes:"):
            return int(line.split()[1])
    return 0


def post_json(url, payload):
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=300) as response:
        return json.load(response)


def main():
    ardia = subprocess.run(["pgrep", "-c", "-x", "ardia"], capture_output=True, text=True).stdout.strip()
    assert ardia in ("0", ""), "Ardia is running"
    av0 = avail_mib()
    assert av0 >= 50000, f"MemAvailable {av0} MiB < 50000"
    out = WORK / OUT_NAME / NAME
    out.mkdir(parents=True, exist_ok=True)
    assert not (out / "summary.json").exists(), f"refusing to overwrite {out}"
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    cmd = [
        str(BIN), "-m", str(MODEL), "--host", "127.0.0.1", "--port", str(port),
        "-ngl", "99", "--fit", "off", "-fa", "on", "-ctk", "q8_0", "-ctv", "q8_0",
        "-np", "1", "--no-warmup", "--cache-ram", "0", "--cpu-moe",
        "-ot", r"token_embd\.weight=CPU", "-t", "10", "-tb", "16", "--jinja",
        "--chat-template-file", str(TEMPLATE), "--reasoning-effort", "low",
        "-c", "131072", "-lv", "4", "-b", "4096", "-ub", "512",
        "--load-mode", "auto", "--moe-cache-mib", "4608", "--moe-cache-cpu-share", "0.00",
    ]
    extra_env = {
        "LLAMA_NEMOCHONK_GDP3": "compact", "LLAMA_NEMOCHONK_MOE_PREFETCH": "1",
        "LLAMA_CHONK_MOE_PREFETCH": "1", "LLAMA_CHONK_GRAPH_CACHE": "1",
        "LLAMA_MOE_CACHE_FILL_CTAS": "4", "LLAMA_MOE_CACHE_MAX_IN_GRAPH": "8",
        "LLAMA_MOE_CACHE_BORROW": "1", "LLAMA_MOE_PREFILL_STREAM": "1",
        "LLAMA_MOE_PREFILL_STREAM_SELECTIVE": "1", "LLAMA_MOE_PREFILL_STREAM_LOOKAHEAD": "1",
        "LLAMA_MOE_CACHE_WARMUP": "1", "LLAMA_MOE_CACHE_DIRECT_IO": "0",
        "LLAMA_MOE_CACHE_STATS": "1", "LLAMA_MOE_PIN_RESERVE_MIB": "6144",
    }
    if os.environ.get("NEMO_ENV_JSON"):
        extra_env.update(json.loads(os.environ["NEMO_ENV_JSON"]))
    env = dict(os.environ, LD_LIBRARY_PATH=str(BIN.parent), **extra_env)
    (out / "cmd.json").write_text(json.dumps(cmd, indent=2) + "\n")
    receipt_env = {k: v for k, v in env.items() if k == "LD_LIBRARY_PATH" or k.startswith(("LLAMA_", "NEMOCHONK_"))}
    (out / "env.json").write_text(json.dumps(receipt_env, indent=2, sort_keys=True) + "\n")
    (out / "binary.sha256").write_text(subprocess.check_output(["sha256sum", str(BIN)], text=True))

    start = time.monotonic()
    peak = [0]
    minimum = [av0]
    stop = threading.Event()
    log_path = out / "server.log"
    probes_path = out / "probes.jsonl"
    probes_path.write_text("")
    with log_path.open("w") as log:
        proc = subprocess.Popen(cmd, cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT)
        def watch():
            while not stop.is_set():
                try:
                    peak[0] = max(peak[0], gpu_mib())
                    minimum[0] = min(minimum[0], avail_mib())
                    if minimum[0] < 3584:
                        proc.kill()
                except Exception:
                    pass
                time.sleep(0.5)
        threading.Thread(target=watch, daemon=True).start()
        try:
            while True:
                if proc.poll() is not None:
                    raise RuntimeError(f"server exited rc={proc.returncode}; see {log_path}")
                if time.monotonic() - start > 300:
                    raise TimeoutError("startup > 300s")
                try:
                    with urllib.request.urlopen(url + "/health", timeout=2) as response:
                        if response.status == 200:
                            break
                except Exception:
                    time.sleep(0.5)
            startup_s = round(time.monotonic() - start, 2)
            io_after_load = io_read_bytes(proc.pid)
            print(f"READY {NAME}: startup={startup_s}s vram={gpu_mib()}MiB avail={avail_mib()}MiB", flush=True)
            last_io = [io_after_load]
            for index in range(12):
                phase = "warmup" if index < 6 else "measured"
                before = io_read_bytes(proc.pid)
                response = post_json(url + "/v1/chat/completions", {
                    "model": "nemochonk", "messages": [{"role": "user", "content": PROMPTS[index % len(PROMPTS)]}],
                    "temperature": 0.0, "seed": 42, "max_tokens": 384, "cache_prompt": False,
                })
                after = io_read_bytes(proc.pid)
                timing = response.get("timings", {})
                message = response["choices"][0]["message"]
                text = (message.get("content") or "") + "\n" + (message.get("reasoning_content") or "")
                row = {
                    "index": index, "phase": phase,
                    "cache_n": timing.get("cache_n"), "prompt_n": timing.get("prompt_n"),
                    "predicted_n": timing.get("predicted_n"),
                    "prompt_per_second": timing.get("prompt_per_second"),
                    "predicted_per_second": timing.get("predicted_per_second"),
                    "read_bytes": after - before, "output_sha256": hashlib.sha256(text.encode()).hexdigest(),
                    "output_content": message.get("content") or "",
                    "output_reasoning": message.get("reasoning_content") or "",
                    "finish_reason": response["choices"][0].get("finish_reason"),
                }
                last_io[0] = after
                with probes_path.open("a") as probes:
                    probes.write(json.dumps(row) + "\n")
                print(f"{NAME} {index} {phase}: tg={row['predicted_n']} ({row['predicted_per_second']:.2f} t/s) reads={row['read_bytes']}B", flush=True)
            measured = [json.loads(line) for line in probes_path.read_text().splitlines() if line]
            measured = [row for row in measured if row["phase"] == "measured"]
            assert len(measured) == 6 and all(row["predicted_n"] == 384 for row in measured), "invalid measured probe count"
            rates = [row["predicted_per_second"] for row in measured]
            summary = {
                "arm": NAME, "startup_s": startup_s, "binary": str(BIN),
                "pin_layers": int(extra_env.get("LLAMA_MOE_PIN_LAYERS", "0")),
                "avail_start_mib": av0, "min_ram_mib": minimum[0],
                "ram_floor_6144_pass": minimum[0] >= 6144,
                "peak_vram_mib": peak[0],
                "swap_peak": (CG / "memory.swap.peak").read_text().strip() if (CG / "memory.swap.peak").exists() else "n/a",
                "post_load_read_bytes": io_read_bytes(proc.pid) - io_after_load,
                "measured_read_bytes": sum(row["read_bytes"] for row in measured),
                "measured_mean_tps": statistics.mean(rates), "measured_median_tps": statistics.median(rates),
                "measured_samples_tps": rates, "measured_output_sha256": [row["output_sha256"] for row in measured],
            }
            (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
            print("SUMMARY " + json.dumps(summary), flush=True)
        finally:
            stop.set()
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()


if __name__ == "__main__":
    main()
