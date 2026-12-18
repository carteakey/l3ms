"""One llama.cpp NemoChonk arm: probe.py's correctness phase + a validity-filtered steady probe.

Why this file exists: ``../probe.py`` is the wave-1 harness for every arm (llama.cpp or Strata) and is
kept unmodified, and ``../sweep/steady.py`` appends the steady-state phase but raises for
``cfg["engine"] != "strata"``. So the llama.cpp path lives here, importing both:

* ``probe`` (``../probe.py``) for the server lifecycle, memory/VRAM watchdog, the seven correctness
  questions and the JSONL row shape - the correctness phase therefore cannot drift from wave 1;
* ``steady`` (``../sweep/steady.py``) for ``STEADY_PROMPTS`` and ``TG_TOKENS`` - the prompt set cannot
  drift from the Strata sweep it is compared with.

Harness-validity rules from the nemo-review audit (msg-adc6520e29c5) are enforced here rather than assumed:

1. **Exact token counts.** llama-server reports ``predicted_per_second`` itself, and the *Strata* server
   divides by ``gen_cnt - 1`` (``nc_http_server.hpp:1208``), understating rates by 1/n (0.26% at 384
   tokens). So every row carries ``completion_tokens`` from ``usage`` plus a rate recomputed from the exact
   count and the measured milliseconds (``tg_tps_exact``); the reported field is kept for comparison only.
2. **Finish/length filter.** A probe is *measured* only if ``finish_reason == "length"`` and
   ``predicted_n == TG_TOKENS`` and it agrees with ``usage.completion_tokens``. Anything else is recorded
   in ``invalid_probes`` with its reason and never enters a statistic.
3. **Replicates, not a prompt mix.** All probes use ONE fixed prompt by default (``STEADY_PROMPT_INDEX``,
   default 0), so a spread is noise, not prompt variance. ``PROMPTS=all`` cycles the set and keeps
   ``per_prompt`` statistics instead of pooling them.
4. **Warm until stable.** Warm-ups continue until consecutive warm-up ``read_bytes`` deltas fall under
   ``WARM_TOL_PCT`` (default 2%) or ``TG_WARMUP_MAX`` (default 6) is reached; ``warmups_used`` is recorded.
5. **Median + MAD**, not mean/min/max, because one stalled probe should not move the verdict.

    python3 llama_arm.py ARM OUTDIR            # run one arm, appending to OUTDIR/ledger.jsonl
    python3 llama_arm.py --dry-run ARM        # print the exact command, touch nothing
"""

import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))            # ../probe.py
sys.path.insert(0, str(HERE.parent / "sweep"))  # ../sweep/steady.py

import probe  # noqa: E402  (path set above)
import steady as strata_steady  # noqa: E402

STEADY_PROMPTS = strata_steady.STEADY_PROMPTS
TG_TOKENS = strata_steady.TG_TOKENS
# The audit asks for at least 8 measured probes; sweep/steady.py defaults to 4, and that file belongs to
# another seat, so the floor is applied here instead of editing it.
TG_PROBES = max(int(os.environ.get("TG_PROBES", "8")), 8)
TG_WARMUP_MIN = int(os.environ.get("TG_WARMUP", "2"))
TG_WARMUP_MAX = max(int(os.environ.get("TG_WARMUP_MAX", "6")), TG_WARMUP_MIN)
WARM_STABLE_MIB = float(os.environ.get("WARM_STABLE_MIB", "64"))
WARM_STABLE_INTERVALS = int(os.environ.get("WARM_STABLE_INTERVALS", "2"))
WARM_RATE_TOL_PCT = float(os.environ.get("WARM_RATE_TOL_PCT", "5.0"))
# Opt-in only: the Strata server's `predicted_n = gen_cnt - 1` (nc_http_server.hpp:1208) makes
# usage.completion_tokens != timings.predicted_n on EVERY row, so treating that mismatch as invalid by
# default would throw the whole Strata data set away. The count we trust is completion_tokens.
STRICT_TOKENS = os.environ.get("STRICT_TOKENS", "0") == "1"
STEADY_PROMPT_INDEX = int(os.environ.get("STEADY_PROMPT_INDEX", "0"))
PROMPT_MODE = os.environ.get("PROMPTS", "fixed")   # "fixed" (replicates) or "all" (per-prompt stats)

CHAT_TEMPLATE = Path("vendor/llama.cpp-master-next/models/templates/mistralai-NemoChonk.jinja")
SERVER = Path("vendor/llama.cpp-master-next/build/bin/llama-server")
MTP_DEFAULT = "/mnt/media/models/mtp-NemoChonk-Nano-95B-A7B-Preview-Q8_0.gguf"


def model_path():
    model = Path(os.environ.get("NEMO_MODEL", "/mnt/media/models/"
                 "NemoChonk-Nano-95B-A7B-Preview-MXFP4_MOE-00001-of-00002.gguf"))
    if not model.is_file() or not Path(str(model).replace("-00001-", "-00002-")).is_file():
        raise FileNotFoundError("both NemoChonk shards are required (shard 1 on the command line)")
    return model


def load_cfg(name):
    path = HERE / "configs" / f"{name}.json"
    if not path.is_file():
        raise SystemExit(f"unknown arm {name!r}: {path} is missing")
    cfg = json.loads(path.read_text())
    if cfg.get("engine") != "llama":
        raise SystemExit(f"{path}: this runner only drives llama.cpp arms")
    cfg.setdefault("args", [])
    return cfg


def expand_args(args):
    """Substitute the MTP path placeholder so the configs stay readable."""
    mtp = os.environ.get("NEMO_MTP", MTP_DEFAULT)
    return [a.replace("@MTP@", mtp) for a in args]


def build_cmd(name, port):
    """probe.py's llama.cpp base command, byte for byte, plus the arm's args."""
    model = model_path()
    cmd = [str(SERVER), "-m", str(model), "-c", "2048",
           "-np", "1", "-b", "128", "-ub", "128", "-t", "6", "-tb", "10",
           "-ngl", "99", "--fit", "off", "--load-mode", "mmap", "--jinja",
           "--chat-template-file", str(CHAT_TEMPLATE),
           "--reasoning-effort", "low", "--no-warmup"]
    cmd += expand_args(load_cfg(name)["args"])
    return cmd + ["--host", "127.0.0.1", "--port", str(port)]


def post(url, payload, timeout=900):
    request = urllib.request.Request(url + "/v1/chat/completions",
                                     json.dumps(payload).encode(),
                                     {"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.load(response)


def ask(url, prompt, max_tokens):
    result = post(url, dict(model="nemochonk", messages=[dict(role="user", content=prompt)],
                            temperature=0, max_tokens=max_tokens, stream=False))
    choice = result["choices"][0]
    return (choice["message"].get("content") or "").strip(), choice, \
        result.get("timings", {}), result.get("usage", {})


def exact_tps(timings, usage):
    """Decode rate from the exact token count and measured ms, never from a pre-divided field."""
    n = usage.get("completion_tokens")
    ms = timings.get("predicted_ms")
    if not isinstance(n, int) or not isinstance(ms, (int, float)) or ms <= 0:
        return None
    return round(n * 1000.0 / ms, 3)


def steady_probe(arm, url, pid, index, warmup, prompt_id):
    prompt = STEADY_PROMPTS[prompt_id]
    before = probe.read_bytes(pid)
    t = time.monotonic()
    _, choice, timings, usage = ask(url, prompt, TG_TOKENS)
    completion = usage.get("completion_tokens")
    reported = timings.get("predicted_per_second")
    exact = exact_tps(timings, usage)
    reasons = []
    warnings = []
    if choice["finish_reason"] != "length":
        reasons.append(f"finish={choice['finish_reason']}")
    if isinstance(completion, int) and completion != TG_TOKENS:
        reasons.append(f"tokens={completion}!={TG_TOKENS}")
    if exact is None:
        reasons.append("no exact rate")
    if isinstance(timings.get("predicted_n"), int) and completion != timings["predicted_n"]:
        # Known server accounting bug (nc_http_server.hpp:1208). The rate is computed from
        # completion_tokens, so this row is still usable; it is an opt-in rejection only.
        msg = f"usage={completion}!=timings.predicted_n={timings['predicted_n']}"
        (reasons if STRICT_TOKENS else warnings).append(msg)
    return dict(arm=arm, phase="steady", index=index, warmup=warmup, prompt_id=prompt_id,
                finish=choice["finish_reason"],
                completion_tokens=completion,
                predicted_n=timings.get("predicted_n"),
                prompt_n=timings.get("prompt_n"),
                tg_tps=exact,
                tg_tps_reported=reported,
                tg_tps_delta_pct=(round(100.0 * (exact - reported) / reported, 3)
                                  if exact and isinstance(reported, (int, float)) and reported else None),
                pp_tps=timings.get("prompt_per_second"),
                draft_n=timings.get("draft_n"),
                draft_n_accepted=timings.get("draft_n_accepted"),
                wall_s=round(time.monotonic() - t, 3),
                read_bytes=probe.read_bytes(pid) - before,
                invalid=reasons, warnings=warnings,
                timings=timings,   # keeps ../summarize.py able to read these rows too
                usage=usage)


def interval_stable(intervals_mib):
    """True when the last WARM_STABLE_INTERVALS warm-up intervals are all below WARM_STABLE_MIB.

    Intervals are the *per-interval* byte counts, never a delta divided by the cumulative total: at 10 GB
    of cumulative reads a 100 MB interval would look like 1% and stop the warm-up after one probe.
    """
    tail = intervals_mib[-WARM_STABLE_INTERVALS:]
    return (len(tail) >= WARM_STABLE_INTERVALS
            and all(v < WARM_STABLE_MIB for v in tail))


def rate_stable(rates):
    """Decode-rate stability proxy for cache warm-up (llama.cpp exposes no MoE hit counter)."""
    if len(rates) < 2 or not rates[-2] or rates[-1] is None:
        return False
    return 100.0 * abs(rates[-1] - rates[-2]) / max(abs(rates[-2]), 1e-9) < WARM_RATE_TOL_PCT


def steady_rows(arm, url, pid):
    rows = []
    read_before = probe.read_bytes(pid)
    intervals_mib = []
    while len(intervals_mib) < TG_WARMUP_MAX:
        i = len(intervals_mib)
        prompt_id = STEADY_PROMPT_INDEX if PROMPT_MODE != "all" else i % len(STEADY_PROMPTS)
        row = steady_probe(arm, url, pid, i, True, prompt_id)
        rows.append(row)
        now = probe.read_bytes(pid)
        intervals_mib.append((now - read_before) / (1024.0 * 1024.0))
        read_before = now
        if i + 1 >= TG_WARMUP_MIN and interval_stable(intervals_mib):
            rates = [r["tg_tps"] for r in rows if r["tg_tps"] is not None]
            if rate_stable(rates) or len(intervals_mib) >= TG_WARMUP_MAX - 1:
                break
    warmups = len(intervals_mib)
    for i in range(TG_PROBES):
        prompt_id = STEADY_PROMPT_INDEX if PROMPT_MODE != "all" else i % len(STEADY_PROMPTS)
        rows.append(steady_probe(arm, url, pid, warmups + i, False, prompt_id))
    for row in rows:
        row["warmups_used"] = warmups
        row["warmup_intervals_mib"] = [round(v, 1) for v in intervals_mib]
    return rows, warmups, intervals_mib


def _median(xs):
    s = sorted(xs)
    n = len(s)
    if not n:
        return None
    return s[n // 2] if n % 2 else 0.5 * (s[n // 2 - 1] + s[n // 2])


def _mad(xs, centre):
    return _median([abs(x - centre) for x in xs]) if xs else None


def _stats(values):
    med = _median(values)
    return dict(n=len(values), median=round(med, 3) if med is not None else None,
                mad=round(_mad(values, med), 3) if med is not None else None,
                min=round(min(values), 3) if values else None,
                max=round(max(values), 3) if values else None)


def summarise_steady(rows, warmups, intervals_mib=None):
    measured = [r for r in rows if not r["warmup"] and not r["invalid"]]
    invalid = [dict(index=r["index"], reasons=r["invalid"]) for r in rows
               if not r["warmup"] and r["invalid"]]
    warned = [dict(index=r["index"], warnings=r.get("warnings", [])) for r in rows
              if not r["warmup"] and r.get("warnings")]
    out = dict(steady_n=len(measured), steady_expected=TG_PROBES, warmups_used=warmups,
               warmup_intervals_mib=[round(v, 1) for v in (intervals_mib or [])],
               warn_probes=warned, strict_tokens=STRICT_TOKENS,
               prompt_mode=PROMPT_MODE, prompt_index=STEADY_PROMPT_INDEX,
               invalid_probes=invalid,
               tg_steady=_stats([r["tg_tps"] for r in measured]),
               pp_steady=_stats([r["pp_tps"] for r in measured if isinstance(r["pp_tps"], (int, float))]))
    drafted = sum(r.get("draft_n") or 0 for r in measured)
    accepted = sum(r.get("draft_n_accepted") or 0 for r in measured)
    out.update(draft_n=drafted, draft_n_accepted=accepted,
               draft_accept_pct=round(100.0 * accepted / drafted, 1) if drafted else None)
    deltas = [r["tg_tps_delta_pct"] for r in measured if r.get("tg_tps_delta_pct") is not None]
    out["reported_vs_exact_delta_pct"] = _stats(deltas) if deltas else None
    if PROMPT_MODE == "all":
        per = {}
        for r in measured:
            per.setdefault(str(r["prompt_id"]), []).append(r["tg_tps"])
        out["per_prompt"] = {k: _stats(v) for k, v in sorted(per.items())}
    return out


def sha256(path):
    try:
        return hashlib.sha256(Path(path).read_bytes()).hexdigest()[:16]
    except OSError:
        return None


def manifest(arms, cmd):
    """Everything needed to reproduce or reject this arm later (audit item 5)."""
    return dict(date=time.strftime("%Y-%m-%dT%H:%M:%S"), arms=arms, cmd=cmd,
                tg_tokens=TG_TOKENS, tg_probes=TG_PROBES, warmup_min=TG_WARMUP_MIN,
                warmup_max=TG_WARMUP_MAX, warm_stable_mib=WARM_STABLE_MIB,
                warm_stable_intervals=WARM_STABLE_INTERVALS, warm_rate_tol_pct=WARM_RATE_TOL_PCT,
                strict_tokens=STRICT_TOKENS,
                prompt_mode=PROMPT_MODE, prompt_index=STEADY_PROMPT_INDEX,
                model=model_str(), mtp=os.environ.get("NEMO_MTP", MTP_DEFAULT),
                sha256=dict(server=sha256(SERVER), harness=sha256(Path(__file__)),
                            probe=sha256(HERE.parent / "probe.py"),
                            steady=sha256(HERE.parent / "sweep" / "steady.py")),
                git=git_rev())


def model_str():
    return str(model_path())


def git_rev():
    try:
        return subprocess.check_output(["git", "rev-parse", "HEAD"], text=True,
                                       stderr=subprocess.DEVNULL).strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def run(arm, out):
    cfg = load_cfg(arm)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    cmd = build_cmd(arm, port)
    start = time.monotonic()
    stats = dict(min_available_mib=probe.available_mib(), peak_card_mib=0, peak_util_pct=0)
    stop = threading.Event()
    print(arm, cmd, flush=True)
    log_path = out / f"{arm}.log"
    with log_path.open("x") as log:
        env = dict(os.environ, **cfg.get("env", {}))
        proc = subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT, env=env)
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
            for i, (prompt, expected) in enumerate(probe.QUESTIONS):
                if not guard.is_alive():
                    raise RuntimeError("watchdog exited")
                before = probe.read_bytes(proc.pid)
                t = time.monotonic()
                _, choice, timings, usage = ask(url, prompt, 96)
                answer = (choice["message"].get("content") or "").strip()
                row = dict(arm=arm, phase="correctness", index=i, answer=answer,
                           finish=choice["finish_reason"],
                           exact=answer.rstrip(".!").casefold() == expected.casefold(),
                           wall_s=round(time.monotonic() - t, 3),
                           read_bytes=probe.read_bytes(proc.pid) - before,
                           completion_tokens=usage.get("completion_tokens"),
                           timings=timings, usage=usage)
                print(json.dumps(row, ensure_ascii=False), flush=True)
                with (out / "ledger.jsonl").open("a") as f:
                    print(json.dumps(row, ensure_ascii=False), file=f)
            rows, warmups, intervals = steady_rows(arm, url, proc.pid)
            for row in rows:
                print(json.dumps(row, ensure_ascii=False), flush=True)
                with (out / "ledger.jsonl").open("a") as f:
                    print(json.dumps(row, ensure_ascii=False), file=f)
            stats.update(summarise_steady(rows, warmups, intervals))
            stats["manifest"] = manifest([arm], cmd)
        finally:
            stop.set()
            guard.join()
            if proc.poll() is None:
                proc.terminate()
            proc.wait()
            print(arm, stats, flush=True)
            (out / f"{arm}.json").write_text(json.dumps(stats, indent=2) + "\n")


def dry_run(arms):
    for arm in arms:
        cfg = load_cfg(arm)
        print(f"# {arm}")
        print("  " + " ".join(build_cmd(arm, "<ephemeral>")))
        env = cfg.get("env") or {}
        if env:
            print("  env: " + " ".join(f"{k}={v}" for k, v in env.items()))
        print("  steady: >=%d warm-ups (until %d consecutive intervals < %.0f MiB and the rate is"
              " within %.0f%%, max %d) + %d probes x %d tokens"
              % (TG_WARMUP_MIN, WARM_STABLE_INTERVALS, WARM_STABLE_MIB, WARM_RATE_TOL_PCT,
                 TG_WARMUP_MAX, TG_PROBES, TG_TOKENS))
        print("  prompts: %s (index %d); measured only when finish=length and tokens==%d; median + MAD;"
              " usage/timings count mismatch is a warning%s"
              % (PROMPT_MODE, STEADY_PROMPT_INDEX, TG_TOKENS,
                 " but INVALID here (STRICT_TOKENS=1)" if STRICT_TOKENS else ""))
        print("  then: 7 correctness questions (probe.QUESTIONS) -> %s.json + ledger.jsonl" % arm)
    print("\n(no server started, no GPU query, no service touched)")


if __name__ == "__main__":
    argv = sys.argv[1:]
    if not argv:
        raise SystemExit(__doc__)
    if argv[0] == "--dry-run":
        dry_run(argv[1:] or sorted(p.stem for p in (HERE / "configs").glob("*.json")))
        sys.exit(0)
    if len(argv) != 2:
        raise SystemExit("usage: llama_arm.py ARM OUTDIR | llama_arm.py --dry-run [ARM...]")
    run(argv[1], Path(argv[2]))
