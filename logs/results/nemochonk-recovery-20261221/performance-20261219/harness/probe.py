"""Run one isolated NemoChonk arm. Invoke via run.sh from the repo root."""

import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request


# First item warms the engine. Check the final answer separately from reasoning.
QUESTIONS = [
    ("What is the capital of France? One word.", "Paris"),
    ("Compute 17 + 28. Reply with the number only.", "45"),
    ("Name the capital of Italy. One word.", "Rome"),
    ("Translate 'good morning' into Spanish. Just the translation.", "Buenos días"),
    ("Which planet is called the red planet? One word.", "Mars"),
    ("Return the next integer in 3, 6, 12, 24. Number only.", "48"),
    ("In Python, what does len('abc') return? Number only.", "3"),
]


def available_mib():
    for line in Path("/proc/meminfo").read_text().splitlines():
        if line.startswith("MemAvailable:"):
            return int(line.split()[1]) // 1024
    raise RuntimeError("missing MemAvailable")


def read_bytes(pid):
    return int(Path(f"/proc/{pid}/io").read_text().split("\nread_bytes: ")[1].split()[0])


def watch(proc, stop, stats):
    while not stop.is_set() and proc.poll() is None:
        free = available_mib()
        stats["min_available_mib"] = min(stats["min_available_mib"], free)
        if free < 8192:
            print("Memory guard stopping engine", flush=True)
            proc.terminate()
            return
        used = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=memory.used,utilization.gpu",
             "--format=csv,noheader,nounits"], text=True)
        mib, util = map(int, used.split(","))
        stats["peak_card_mib"] = max(stats["peak_card_mib"], mib)
        stats["peak_util_pct"] = max(stats["peak_util_pct"], util)
        stop.wait(0.5)


def run(name, out):
    model = Path(os.environ.get("NEMO_MODEL", "/mnt/media/models/"
                 "NemoChonk-Nano-95B-A7B-Preview-MXFP4_MOE-00001-of-00002.gguf"))
    if not model.is_file() or not Path(str(model).replace("-00001-", "-00002-")).is_file():
        raise FileNotFoundError("Both shards required")
    cfg = json.loads((Path(__file__).parent / "configs" / f"{name}.json").read_text())
    if cfg["engine"] == "strata":
        spill = Path(os.environ["NC_SPILL_DIR"])
        if available_mib() < 24576 or shutil.disk_usage(spill).free < 40 * 2**30:
            raise RuntimeError("Strata needs 24 GiB available and 40 GiB free on local scratch")
        cmd = [cfg.get("bin", "vendor/strata-nemochonk-cand/build/strata-nemochonk"), "--model", str(model),
               "--ctx", "2048", "--chunk", "128", "--vram-reserve-gb", "0.75",
               "--cpu-threads", "6", "--reasoning", "low"]
    else:
        root = Path("vendor/llama.cpp-master-next")
        cmd = [str(root / "build/bin/llama-server"), "-m", str(model), "-c", "2048",
               "-np", "1", "-b", "128", "-ub", "128", "-t", "6", "-tb", "10",
               "-ngl", "99", "--fit", "off", "--load-mode", "mmap", "--jinja",
               "--chat-template-file", str(root / "models/templates/mistralai-NemoChonk.jinja"),
               "--reasoning-effort", "low", "--no-warmup"]
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    cmd += cfg["args"] + ["--host", "127.0.0.1", "--port", str(port)]
    start = time.monotonic()
    stats = dict(min_available_mib=available_mib(), peak_card_mib=0, peak_util_pct=0)
    stop = threading.Event()
    print(name, cmd, flush=True)
    with (out / f"{name}.log").open("x") as log:
        env = dict(os.environ, **cfg.get("env", {}))
        proc = subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT, env=env)
        guard = threading.Thread(target=watch, args=(proc, stop, stats), daemon=True)
        guard.start()
        try:
            while True:
                if proc.poll() is not None or not guard.is_alive():
                    raise RuntimeError(f"Startup failed, see {log.name}")
                if time.monotonic() - start > 300:
                    raise TimeoutError("engine startup")
                try:
                    with urllib.request.urlopen(url + "/health", timeout=2) as response:
                        if response.status == 200:
                            break
                except (urllib.error.URLError, TimeoutError):
                    time.sleep(0.5)
            stats["startup_s"] = round(time.monotonic() - start, 2)
            stats["load_read_bytes"] = read_bytes(proc.pid)
            for i, (prompt, expected) in enumerate(QUESTIONS):
                if not guard.is_alive():
                    raise RuntimeError("watchdog exited")
                data = dict(model="nemochonk", messages=[dict(role="user", content=prompt)],
                            temperature=0, max_tokens=96, stream=False)
                before = read_bytes(proc.pid)
                t = time.monotonic()
                with urllib.request.urlopen(url + "/v1/chat/completions",
                                            json.dumps(data).encode(), timeout=240) as response:
                    result = json.load(response)
                choice = result["choices"][0]
                answer = (choice["message"].get("content") or "").strip()
                row = dict(arm=name, index=i, answer=answer, finish=choice["finish_reason"],
                           exact=answer.rstrip(".!").casefold() == expected.casefold(),
                           wall_s=round(time.monotonic() - t, 3),
                           read_bytes=read_bytes(proc.pid) - before, timings=result["timings"])
                print(json.dumps(row, ensure_ascii=False), flush=True)
                with (out / "ledger.jsonl").open("a") as f:
                    print(json.dumps(row, ensure_ascii=False), file=f)
        finally:
            stop.set()
            guard.join()
            if proc.poll() is None:
                proc.terminate()
            proc.wait()
            print(name, stats, flush=True)
            (out / f"{name}.json").write_text(json.dumps(stats, indent=2) + "\n")


if __name__ == "__main__":
    run(sys.argv[1], Path(sys.argv[2]))
