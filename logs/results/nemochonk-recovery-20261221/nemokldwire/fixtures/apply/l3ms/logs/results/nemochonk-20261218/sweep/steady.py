"""One sweep arm: the seven correctness/gate prompts, then a steady-state decode probe.

Why this exists: probe.py's six scored prompts generate 20-45 tokens each, so the measured median
is dominated by KV/hit-rate warm-up and cannot resolve a <10% engine delta (the nemocuda.patch arm
read 25.45 t/s against a 21.7-24.4 base noise band). This module keeps probe.py's correctness phase
byte-identical and appends TG_WARMUP + TG_PROBES long greedy generations, reporting
tg_steady_mean / spread and the server's own hit rate, following bench-models/bench-strata-tuning-ab.sh
(TG_WARMUP=2, TG_PROBES=4, steady = the probes only, warm-ups discarded).

The server has no `ignore_eos` (see the request parser at nc_http_server.hpp:848-867), so the steady
prompts are fixed texts that reliably produce >= TG_TOKENS tokens; a probe that ends early is kept in
the ledger with its finish_reason and its predicted_n, and is flagged rather than hidden.

Server lifecycle, guards and stats come from probe.py: run() is adapted from it, and its helpers
(available_mib, read_bytes, watch, QUESTIONS) are imported, not copied, so the correctness phase
cannot drift. probe.py itself is unmodified.
"""

import json
import math
import os
from pathlib import Path
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.request

TG_WARMUP = int(os.environ.get("TG_WARMUP", "2"))
TG_PROBES = int(os.environ.get("TG_PROBES", "4"))
TG_TOKENS = int(os.environ.get("TG_TOKENS", "384"))

# Fixed per sweep, identical for every arm: only the engine flags may differ between arms.
STEADY_PROMPTS = [
    "Write a numbered list from 1 to 40. Each item is one sentence describing a different "
    "scientific discovery, in the form 'N. summary'.",
    "Write exactly 60 numbered lines. Line N must read 'Line N: the square of N is M', with the "
    "number spelled out in digits.",
    "Write a detailed 500-word essay on the history of cartography from Ptolemy to satellite "
    "mapping. Keep writing until the full 400 words are done.",
    "Enumerate every integer from 1 to 120 in a single comma-separated line, digits only.",
]


def post(url, payload, timeout=600):
    request = urllib.request.Request(url + "/v1/chat/completions",
                                     json.dumps(payload).encode(),
                                     {"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.load(response)


def ask(url, prompt, max_tokens):
    result = post(url, dict(model="nemochonk",
                            messages=[dict(role="user", content=prompt)],
                            temperature=0, max_tokens=max_tokens, stream=False))
    choice = result["choices"][0]
    return (choice["message"].get("content") or "").strip(), choice, result["timings"]


def _predicted_n(row):
    value = row.get("predicted_n")
    if value is None:
        value = (row.get("timings") or {}).get("predicted_n")
    return value or 0


def invalid_steady_reason(row, tg_tokens):
    """Return why a probe is not a steady-state sample, or an empty string when it is valid."""
    if not (row.get("timings") or {}).get("predicted_per_second"):
        return "no_rate"
    if row.get("finish") != "length":
        return f"finish={row.get('finish')}"
    if _predicted_n(row) < tg_tokens:
        return "short"
    return ""


def summarize_steady(steady, tg_warmup, tg_probes, tg_tokens):
    """Compute throughput and hit rate over one shared validity mask.

    `steady` contains probe-phase rows only. Invalid rows stay visible in `tg_excluded` and
    `short_probes`, but contribute to neither the throughput statistics nor the hit statistics.
    Hit rate comes from each accepted row's own /v1 `timings.vram_hit_pct`, so it cannot drift
    onto a different request through HTTP-log tail alignment.
    """
    excluded = {}
    valid = []
    for row in steady:
        why = invalid_steady_reason(row, tg_tokens)
        if why:
            excluded[str(row["index"])] = why
        else:
            valid.append(row)
    tgs = [float(row["timings"]["predicted_per_second"]) for row in valid]
    hits = []
    for row in valid:
        try:
            value = float((row.get("timings") or {}).get("vram_hit_pct"))
        except (TypeError, ValueError):
            continue
        if math.isfinite(value):
            hits.append(value)
    short = [row["index"] for row in steady if _predicted_n(row) < tg_tokens]
    mean = sum(tgs) / len(tgs) if tgs else None
    return dict(
        tg_warmup=tg_warmup, tg_probes=tg_probes, tg_tokens=tg_tokens,
        tg=[round(v, 3) for v in tgs],
        tg_steady_mean=round(mean, 3) if mean is not None else None,
        tg_excluded=excluded,
        tg_steady_spread=round(max(tgs) - min(tgs), 3) if tgs else None,
        tg_steady_spread_pct=round(100.0 * (max(tgs) - min(tgs)) / mean, 2)
        if len(tgs) > 1 and mean else None,
        hit_pct=round(sum(hits) / len(hits), 2) if hits else None,
        hit_tail=hits[-1] if hits else None,
        hit_n=len(hits),
        short_probes=short)


def run(name, out):
    import probe
    model = Path(os.environ.get("NEMO_MODEL", "/mnt/media/models/"
                 "NemoChonk-Nano-95B-A7B-Preview-MXFP4_MOE-00001-of-00002.gguf"))
    if not model.is_file() or not Path(str(model).replace("-00001-", "-00002-")).is_file():
        raise FileNotFoundError("Both shards required")
    cfg = json.loads((Path(probe.__file__).parent / "configs" / f"{name}.json").read_text())
    if cfg["engine"] != "strata":
        raise SystemExit("steady probe is only wired for the strata engine")
    if probe.available_mib() < 24576:
        raise RuntimeError("Strata needs 24 GiB available")
    cmd = [os.environ.get("NC_SWEEP_BIN", "vendor/strata-nemochonk-cand/build/strata-nemochonk"), "--model", str(model),
           "--ctx", "2048", "--chunk", "128", "--vram-reserve-gb", "0.75",
           "--cpu-threads", "6", "--reasoning", "low"]

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    cmd += cfg["args"] + ["--host", "127.0.0.1", "--port", str(port)]
    log_path = out / f"{name}.log"

    start = time.monotonic()
    stats = dict(min_available_mib=probe.available_mib(), peak_card_mib=0, peak_util_pct=0)
    stop = threading.Event()
    print(name, cmd, flush=True)
    with log_path.open("x") as log:
        proc = subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT)
        guard = threading.Thread(target=probe.watch, args=(proc, stop, stats), daemon=True)
        guard.start()
        try:
            while True:
                if proc.poll() is not None or not guard.is_alive():
                    raise RuntimeError(f"Startup failed, see {log_path.name}")
                if time.monotonic() - start > 300:
                    raise TimeoutError("engine startup")
                try:
                    with urllib.request.urlopen(url + "/health", timeout=2) as response:
                        if response.status == 200:
                            break
                except (urllib.error.URLError, TimeoutError):
                    time.sleep(0.5)
            stats["startup_s"] = round(time.monotonic() - start, 2)
            stats["load_read_bytes"] = probe.read_bytes(proc.pid)

            # Phase 1: probe.py's warm-up request plus the six scored prompts, unchanged.
            with (out / "ledger.jsonl").open("x") as ledger:
                for i, (prompt, expected) in enumerate(probe.QUESTIONS):
                    if not guard.is_alive():
                        raise RuntimeError("watchdog exited")
                    before = probe.read_bytes(proc.pid)
                    t = time.monotonic()
                    content, choice, timings = ask(url, prompt, 96)
                    row = dict(arm=name, index=i, answer=content, finish=choice["finish_reason"],
                               exact=content.rstrip(".!").casefold() == expected.casefold(),
                               wall_s=round(time.monotonic() - t, 3),
                               read_bytes=probe.read_bytes(proc.pid) - before, timings=timings)
                    print(json.dumps(row, ensure_ascii=False), flush=True)
                    ledger.write(json.dumps(row, ensure_ascii=False) + "\n")

            # Phase 2: TG_WARMUP long generations, discarded, then TG_PROBES measured probes.
            steady = []
            with (out / "steady.jsonl").open("x") as ledger:
                for i in range(TG_WARMUP + TG_PROBES):
                    if not guard.is_alive():
                        raise RuntimeError("watchdog exited")
                    prompt = STEADY_PROMPTS[i % len(STEADY_PROMPTS)]
                    before = probe.read_bytes(proc.pid)
                    t = time.monotonic()
                    content, choice, timings = ask(url, prompt, TG_TOKENS)
                    row = dict(arm=name, phase="warmup" if i < TG_WARMUP else "probe",
                               index=i, prompt=prompt[:48],
                               predicted_n=timings.get("predicted_n"),
                               finish=choice["finish_reason"],
                               wall_s=round(time.monotonic() - t, 3),
                               read_bytes=probe.read_bytes(proc.pid) - before,
                               timings=timings)
                    print(json.dumps({k: v for k, v in row.items() if k != "timings"},
                                     ensure_ascii=False), flush=True)
                    ledger.write(json.dumps(row, ensure_ascii=False) + "\n")
                    if row["phase"] == "probe":
                        steady.append(row)
        finally:
            stop.set()
            guard.join()
            if proc.poll() is None:
                proc.terminate()
            proc.wait()

    stats["steady"] = summarize_steady(steady, TG_WARMUP, TG_PROBES, TG_TOKENS)
    print(name, json.dumps(stats, sort_keys=True), flush=True)
    (out / f"{name}.json").write_text(json.dumps(stats, indent=2) + "\n")
