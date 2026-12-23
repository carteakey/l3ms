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

import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.request

import probe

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
    "Enumerate every integer from 1 to 500 in a single comma-separated line, digits only. Do not stop before 500.",
]


def post(url, payload, timeout=600):
    request = urllib.request.Request(url + "/v1/chat/completions",
                                     json.dumps(payload).encode(),
                                     {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.load(response)
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {exc.code} from {url}: {body}") from exc


def ask(url, prompt, max_tokens):
    result = post(url, dict(model="nemochonk",
                            messages=[dict(role="user", content=prompt)],
                            temperature=0, max_tokens=max_tokens, stream=False))
    choice = result["choices"][0]
    timings = dict(result["timings"])
    usage = result.get("usage", {})
    timings["completion_tokens"] = usage.get("completion_tokens")
    timings["prompt_tokens"] = usage.get("prompt_tokens")
    return (choice["message"].get("content") or "").strip(), choice, timings


def parse_nc_http(log_path):
    """[nc-http] #N JSON pp=.. tg=.. hit=.. finish=.. (nc_http_server.hpp:1267-1271)."""
    rows = []
    if not Path(log_path).is_file():
        return rows
    for line in Path(log_path).read_text(errors="replace").splitlines():
        if not line.startswith("[nc-http] #"):
            continue
        row = {}
        for token in line.split():
            if "=" in token:
                key, _, value = token.partition("=")
                row[key] = value
        rows.append(row)
    return rows


def run(name, out):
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
    stats = dict(min_available_mib=probe.available_mib(), peak_card_mib=0, peak_util_pct=0,
                 available_before_mib=probe.available_mib(),
                 binary=os.environ.get("NC_SWEEP_BIN", ""))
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
            stats["available_after_load_mib"] = probe.available_mib()
            stats["load_read_bytes"] = probe.read_bytes(proc.pid)

            # Phase 1: probe.py's warm-up request plus the six scored prompts, unchanged.
            with (out / "ledger.jsonl").open("x") as ledger:
                for i, (prompt, expected) in enumerate(probe.QUESTIONS):
                    if not guard.is_alive():
                        raise RuntimeError("watchdog exited")
                    before = probe.read_bytes(proc.pid)
                    t = time.monotonic()
                    content, choice, timings = ask(url, prompt, 96)
                    if i == 0:
                        stats["available_after_first_decode_mib"] = probe.available_mib()
                    reasoning = choice["message"].get("reasoning_content") or ""
                    row = dict(arm=name, index=i, answer=content,
                               answer_sha256=hashlib.sha256(content.encode()).hexdigest(),
                               reasoning_sha256=hashlib.sha256(reasoning.encode()).hexdigest(),
                               reasoning_chars=len(reasoning),
                               finish=choice["finish_reason"],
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
                    reasoning = choice["message"].get("reasoning_content") or ""
                    combined = content + "\0" + reasoning
                    row = dict(arm=name, phase="warmup" if i < TG_WARMUP else "probe",
                               index=i, prompt=prompt[:48], answer=content,
                               answer_sha256=hashlib.sha256(content.encode()).hexdigest(),
                               reasoning_sha256=hashlib.sha256(reasoning.encode()).hexdigest(),
                               reasoning_chars=len(reasoning),
                               output_sha256=hashlib.sha256(combined.encode()).hexdigest(),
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

    http = parse_nc_http(log_path)
    hits = []
    for row in (http[-len(steady):] if steady else []):
        try:
            value = float(row.get("hit", "").rstrip("%"))
        except ValueError:
            continue
        if value == value:  # drop nan
            hits.append(value)
    # max_tokens counts completion tokens. The first token is sampled from prefill, so the rated
    # decode window contains TG_TOKENS - 1 tokens. Require both exact counts; never silently average
    # a short or long probe into the steady mean.
    expected_rated_n = TG_TOKENS - 1
    def _invalid(row):
        if not row["timings"].get("predicted_per_second"):
            return "no_rate"
        if row.get("finish") != "length":
            return f"finish={row.get('finish')}"
        if row.get("predicted_n") != expected_rated_n:
            return f"rated_n={row.get('predicted_n')} expected={expected_rated_n}"
        if row["timings"].get("completion_tokens") != TG_TOKENS:
            return f"completion_n={row['timings'].get('completion_tokens')} expected={TG_TOKENS}"
        return ""

    excluded = {str(row["index"]): why for row in steady if (why := _invalid(row))}
    tgs = [row["timings"]["predicted_per_second"] for row in steady
           if str(row["index"]) not in excluded and row["timings"].get("predicted_per_second")]
    short = [row["index"] for row in steady
             if row.get("predicted_n") != expected_rated_n]
    stats["steady"] = dict(
        tg_warmup=TG_WARMUP, tg_probes=TG_PROBES, tg_tokens=TG_TOKENS,
        tg=[round(v, 3) for v in tgs],
        tg_steady_mean=round(sum(tgs) / len(tgs), 3) if tgs else None,
        tg_excluded=excluded,
        tg_steady_spread=round(max(tgs) - min(tgs), 3) if tgs else None,
        tg_steady_spread_pct=round(100.0 * (max(tgs) - min(tgs)) / (sum(tgs) / len(tgs)), 2)
        if len(tgs) > 1 and sum(tgs) else None,
        hit_pct=round(sum(hits) / len(hits), 2) if hits else None,
        hit_tail=hits[-1] if hits else None,
        short_probes=short)
    print(name, json.dumps(stats, sort_keys=True), flush=True)
    (out / f"{name}.json").write_text(json.dumps(stats, indent=2) + "\n")
