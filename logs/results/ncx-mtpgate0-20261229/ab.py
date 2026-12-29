#!/usr/bin/env python3
"""Private-router bracketed A/B for NCX_SPEC_MTPGATE=0 on NemoChonk IQ3_S Vision.

Run via:
  maintenance/gpu-slot.sh run --router-down --who ada-mtpgate --why "NemoChonk NCX_SPEC_MTPGATE=0 sampled A/B" -- \
    python3 logs/results/ncx-mtpgate0-20261229/ab.py <scratch_dir> [stock-before mtpgate0 stock-after] [--validate]
"""

from __future__ import annotations

import hashlib
import json
import re
import statistics
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import yaml

ROOT = Path.cwd()
URL = "http://127.0.0.1:18080/v1/chat/completions"

ARM_ENVS: dict[str, dict[str, str]] = {
    "stock-before": {},
    "mtpgate0": {"NCX_SPEC_MTPGATE": "0"},
    "stock-after": {},
}

WARM_PROMPTS = [
    f"{i}: List the integers from 1 to 500 with their squares in a table."
    for i in range(6)
]

PROMPTS = [
    "Write a Python LRU cache with TTL and include thorough tests.",
    "Describe the history of steam engines and the industrial revolution in 800 words.",
    "Write a detailed JSON array of 50 fictional bookstore inventory records with ISBN, price and genre.",
    "Explain how to implement a thread-safe bounded queue in Rust, with a complete example and tests.",
]


def mem_avail_mib() -> int:
    return int(subprocess.check_output(["free", "-m"]).splitlines()[1].split()[6])


def ask(
    tag: str,
    label: str,
    content: str,
    limit: int = 384,
    temperature: float = 0.0,
    top_p: float = 1.0,
    top_k: int | None = None,
    min_p: float | None = None,
    want: tuple[str, ...] = (),
) -> dict[str, object]:
    body: dict[str, object] = {
        "model": tag,
        "messages": [{"role": "user", "content": content}],
        "temperature": temperature,
        "seed": 42,
        "top_p": top_p,
        "max_tokens": limit,
        "stream": True,
        "stream_options": {"include_usage": True},
        "reasoning_effort": "off",
        "chat_template_kwargs": {"enable_thinking": False},
    }
    if top_k is not None:
        body["top_k"] = top_k
    if min_p is not None:
        body["min_p"] = min_p

    req = urllib.request.Request(
        URL, json.dumps(body).encode(), {"Content-Type": "application/json"}
    )
    start = time.monotonic()
    finish = None
    first = None
    last = None
    reply = ""
    usage: dict[str, object] = {}
    with urllib.request.urlopen(req, timeout=480) as resp:
        for raw in resp:
            if not raw.startswith(b"data:") or b"[DONE]" in raw:
                continue
            data = json.loads(raw[5:])
            if data.get("error"):
                raise RuntimeError(data["error"])
            usage = data.get("usage") or usage
            if data.get("choices"):
                finish = data["choices"][0].get("finish_reason") or finish
            delta = (data.get("choices") or [{}])[0].get("delta", {})
            if delta.get("content") or delta.get("reasoning_content"):
                now = time.monotonic()
                first = first or now
                last = now
                reply += delta.get("content") or ""
    ct = int(usage.get("completion_tokens") or 0)
    assert first is not None and last is not None and ct > 0, (label, usage)
    row = {
        "tag": tag,
        "label": label,
        "temperature": temperature,
        "finish": finish,
        "ttft": round(first - start, 3),
        "wall": round(time.monotonic() - start, 3),
        "pt": int(usage["prompt_tokens"]),
        "ct": ct,
        "tps": round((ct - 1) / (last - first), 2) if ct >= 32 and (last - first) > 0.01 else None,
        "ok": bool(reply.strip()) and all(x.lower() in reply.lower() for x in want),
        "digest": hashlib.sha256(reply.encode()).hexdigest(),
    }
    print(json.dumps(row), flush=True)
    return row


def run_suite(tag: str) -> list[dict[str, object]]:
    notes = (ROOT / "logs/results/nemochonk-iq3s-strata-20261224/prompt.txt").read_text()
    rows: list[dict[str, object]] = []
    for i, p in enumerate(WARM_PROMPTS):
        rows.append(ask(tag, f"warm{i}", p, limit=128, temperature=0.0))
    # Served daily sampling defaults: temperature=1.0, top_p=1.0, min_p=0.005, seed=42
    for i, p in enumerate(PROMPTS):
        rows.append(ask(tag, f"sample{i}", p, limit=384, temperature=1.0, top_p=1.0, min_p=0.005))
    # Sweep.py sampling defaults: temperature=1.0, top_p=0.95, top_k=20, seed=42
    for i, p in enumerate(PROMPTS[:2]):
        rows.append(ask(tag, f"sweep_sample{i}", p, limit=384, temperature=1.0, top_p=0.95, top_k=20))
    # Greedy verification
    for i, p in enumerate(PROMPTS[:2]):
        rows.append(ask(tag, f"greedy{i}", p, limit=384, temperature=0.0))
    # 18K notes recall
    rows.append(
        ask(
            tag,
            "notes",
            "The key is Copperfin. Read these notes.\n"
            + notes[:60000]
            + "\nWhat key appeared at the start? Give just the key.",
            limit=96,
            temperature=0.0,
            want=("Copperfin",),
        )
    )
    return rows


def parse_engine_stats(engine_log: Path) -> dict[str, object]:
    text = engine_log.read_text(encoding="utf-8", errors="replace")
    link_m = re.search(r"host link ([0-9.]+) GB/s", text)
    slots_m = re.search(r"POOL\s+(\d+)\s+exact-size hot slots", text)
    mtp_lines = re.findall(
        r"MTP_STATS used=(\d+) accepted=(\d+) drafted=(\d+) cycles=(\d+) emitted=(\d+)",
        text,
    )
    parsed_mtp = [
        {
            "used": int(u),
            "accepted": int(a),
            "drafted": int(d),
            "cycles": int(c),
            "emitted": int(e),
        }
        for u, a, d, c, e in mtp_lines
    ]
    return {
        "host_link_gbs": float(link_m.group(1)) if link_m else None,
        "hot_slots": int(slots_m.group(1)) if slots_m else None,
        "mtp_stats": parsed_mtp,
    }


def main() -> int:
    args_in = [a for a in sys.argv[1:] if a != "--validate"]
    validate_only = "--validate" in sys.argv[1:]
    if not args_in:
        print("usage: ab.py <out_dir> [arms...] [--validate]", file=sys.stderr)
        return 2
    out_dir = Path(args_in[0]).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    arms = args_in[1:] or ["stock-before", "mtpgate0", "stock-after"]

    source = yaml.safe_load((ROOT / "llama-swap.yaml").read_text())
    name = "nemochonk-95b-a7b-iq3s-vision"
    base_cmd = source["models"][name]["cmd"]
    for key, value in source["macros"].items():
        base_cmd = base_cmd.replace("${" + key + "}", str(value))
    base_cmd = (
        base_cmd.replace("${env.L3MS_ROOT}", str(ROOT))
        .replace("0.0.0.0", "127.0.0.1")
        .replace("--port 8089", "--port 18089")
    )
    cfg_path = base_cmd.split("--config ")[1].split()[0]

    summaries: list[dict[str, object]] = []
    for tag in arms:
        assert tag in ARM_ENVS, f"unknown arm: {tag}"
        folder = out_dir / "arms" / tag
        folder.mkdir(parents=True, exist_ok=True)
        cfg = json.loads(Path(cfg_path).read_text())
        assert "strata-ncx-0244" in cfg["exe"], cfg["exe"]
        cfg.setdefault("env", {}).update(ARM_ENVS[tag])
        cfg["log"] = str(folder / "engine.log")
        cfg["port"] = 18089
        eng_json = folder / "engine.json"
        eng_json.write_text(json.dumps(cfg, indent=2) + "\n")
        cmd = base_cmd.replace(cfg_path, str(eng_json))
        spec = {"cmd": cmd, "env": ["L3MS_ROOT=" + str(ROOT)], "proxy": "http://127.0.0.1:18089"}
        priv_yaml = folder / "private.yaml"
        priv_yaml.write_text(
            yaml.safe_dump({"healthCheckTimeout": 300, "logToStdout": "both", "models": {tag: spec}})
        )
        swap_cmd = ["llama-swap", "-config", str(priv_yaml), "-listen", "127.0.0.1:18080"]
        subprocess.run(swap_cmd + ["-validate"], check=True, stdout=sys.stderr)
        print(
            f"[validate] arm={tag} exe={cfg['exe']} env={json.dumps(cfg['env'], sort_keys=True)}",
            file=sys.stderr,
            flush=True,
        )
        if validate_only:
            continue

        avail = mem_avail_mib()
        print(f"[start] arm={tag} mem_avail={avail} MiB", file=sys.stderr, flush=True)
        if avail < 43000:
            raise RuntimeError(f"RAM shortfall for {tag}: {avail} MiB < 43000 MiB")

        with (folder / "router.log").open("w") as rlog, (folder / "vram").open("w") as vram_f:
            smi = subprocess.Popen(
                [
                    "nvidia-smi",
                    "--query-gpu=memory.free",
                    "--format=csv,noheader,nounits",
                    "-lms",
                    "250",
                ],
                stdout=vram_f,
            )
            router = subprocess.Popen(swap_cmd, stdout=rlog, stderr=rlog)
            try:
                time.sleep(2)
                assert router.poll() is None, f"private router exited early for {tag}"
                rows = run_suite(tag)
            finally:
                router.terminate()
                router.wait(timeout=100)
                smi.terminate()
                smi.wait(timeout=10)

        stats = parse_engine_stats(folder / "engine.log")
        assert stats["host_link_gbs"] and float(stats["host_link_gbs"]) >= 20.0, stats
        vvals = [int(t) for t in (folder / "vram").read_text().split() if t.isdigit()]
        min_vram = min(vvals) if vvals else None
        sample_tps = [r["tps"] for r in rows if str(r["label"]).startswith("sample") and r["tps"]]
        sweep_tps = [r["tps"] for r in rows if str(r["label"]).startswith("sweep_sample") and r["tps"]]
        greedy_tps = [r["tps"] for r in rows if str(r["label"]).startswith("greedy") and r["tps"]]
        notes_row = next(r for r in rows if r["label"] == "notes")
        # Slice MTP_STATS corresponding to sample0..sample3 (requests 6..9, 0-indexed)
        mtp_list = stats["mtp_stats"]
        sample_mtp = mtp_list[6:10] if len(mtp_list) >= 10 else []
        sweep_mtp = mtp_list[10:12] if len(mtp_list) >= 12 else []
        greedy_mtp = mtp_list[12:14] if len(mtp_list) >= 14 else []

        def agg_mtp(items: list[dict[str, int]]) -> dict[str, object]:
            if not items:
                return {}
            u = sum(x["used"] for x in items)
            c = sum(x["cycles"] for x in items)
            a = sum(x["accepted"] for x in items)
            d = sum(x["drafted"] for x in items)
            e = sum(x["emitted"] for x in items)
            return {
                "used": u,
                "cycles": c,
                "used_pct": round(100.0 * u / c, 1) if c else 0.0,
                "accepted": a,
                "drafted": d,
                "acc_pct": round(100.0 * a / d, 1) if d else 0.0,
                "tok_per_cycle": round(e / c, 3) if c else 0.0,
            }

        summary = {
            "tag": tag,
            "env_override": ARM_ENVS[tag],
            "hot_slots": stats["hot_slots"],
            "host_link_gbs": stats["host_link_gbs"],
            "min_free_vram_mib": min_vram,
            "sample_mean_tps": round(statistics.mean(sample_tps), 2) if sample_tps else None,
            "sample_tps": sample_tps,
            "sweep_sample_mean_tps": round(statistics.mean(sweep_tps), 2) if sweep_tps else None,
            "sweep_sample_tps": sweep_tps,
            "greedy_mean_tps": round(statistics.mean(greedy_tps), 2) if greedy_tps else None,
            "greedy_tps": greedy_tps,
            "notes_ttft_s": notes_row["ttft"],
            "notes_ok": notes_row["ok"],
            "sample_mtp": agg_mtp(sample_mtp),
            "sweep_sample_mtp": agg_mtp(sweep_mtp),
            "greedy_mtp": agg_mtp(greedy_mtp),
        }
        summaries.append(summary)
        (out_dir / "summary.jsonl").write_text(
            "".join(json.dumps(s) + "\n" for s in summaries), encoding="utf-8"
        )
        print(f"[summary] {json.dumps(summary)}", file=sys.stderr, flush=True)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
