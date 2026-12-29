#!/usr/bin/env python3
"""GPU verification A/B for --conversation-cache-ckpts (7bde81d64) on adastrata develop.

Compares NCX_CONV_CACHE_CKPTS=0 (stock unlimited checkpoints) vs NCX_CONV_CACHE_CKPTS=3
on vendor/adastrata-integration/build-ncx/strata-nemochonk under two alternating multi-turn
conversations (Conv A & Conv B), including a [THINK]-stripped prompt boundary restore.

Measures:
  - Parked checkpoints & exact parked MiB per conversation from engine stderr
  - Process VmRSS after parking both conversations
  - Prefix reuse tokens & restore latency (ms) when alternating back to Conv A and Conv B
  - Bit-exact greedy output tokens across stock vs ckpts=3 on every single turn
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import threading
from pathlib import Path


def read_vmrss_mib(pid: int) -> float | None:
    try:
        for line in Path(f"/proc/{pid}/status").read_text().splitlines():
            if line.startswith("VmRSS:"):
                return round(int(line.split()[1]) / 1024.0, 1)
    except OSError:
        pass
    return None


def run_arm(arm: str, ckpts_cap: int, cfg: dict, exe: str, out_dir: Path) -> dict:
    stderr_path = out_dir / f"stderr-{arm}.log"
    args = [
        exe,
        "--serve",
        *cfg["args"],
        "--conversation-cache-ckpts",
        str(ckpts_cap),
        "--ram-gib",
        "33.16",
        "--vram-gib",
        "11.64",
    ]
    env = {
        **os.environ,
        **cfg.get("env", {}),
        "LD_LIBRARY_PATH": "/opt/cuda/lib64"
        + (":" + os.environ["LD_LIBRARY_PATH"] if os.environ.get("LD_LIBRARY_PATH") else ""),
    }
    proc = subprocess.Popen(
        args,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env,
    )
    stderr_lines: list[str] = []

    def drain_stderr() -> None:
        assert proc.stderr is not None
        with stderr_path.open("w", encoding="utf-8") as f:
            for line in proc.stderr:
                stderr_lines.append(line)
                f.write(line)
                f.flush()

    t_err = threading.Thread(target=drain_stderr, daemon=True)
    t_err.start()

    def send(cmd: str) -> None:
        assert proc.stdin is not None
        print(cmd, file=proc.stdin, flush=True)

    def read_done() -> tuple[list[int], int | None, dict]:
        assert proc.stdout is not None
        tokens: list[int] = []
        resumed: int | None = None
        for line in proc.stdout:
            s = line.strip()
            if s.startswith("ERR"):
                raise RuntimeError(f"[{arm}] engine error: {s}")
            if s.startswith("RESUME "):
                resumed = int(s.split()[1])
            elif s.startswith("T "):
                tokens.append(int(s.split()[1]))
            elif s.startswith("DONE "):
                parts = s.split()
                meta = {
                    "gen": int(parts[1]),
                    "prompt_tokens": int(parts[2]),
                    "pp_ms": float(parts[3]),
                    "tg_ms": float(parts[4]),
                    "finish": parts[5],
                    "reused": int(parts[8]),
                    "resumed": resumed,
                    "tokens": tokens,
                }
                return tokens, resumed, meta
        raise RuntimeError(f"[{arm}] engine exited early (rc={proc.poll()})")

    def wait_ready() -> str:
        assert proc.stdout is not None
        for line in proc.stdout:
            s = line.strip()
            if s.startswith("READY"):
                return s
            if s.startswith("ERR"):
                raise RuntimeError(f"[{arm}] {s}")
        raise RuntimeError(f"[{arm}] exited before READY")

    turns_out: list[dict] = []
    rss_snapshots: dict[str, float | None] = {}
    try:
        ready = wait_ready()
        rss_snapshots["after_ready"] = read_vmrss_mib(proc.pid)

        # Build Conv A over 6 turns (~2K tokens per turn -> ~12K tokens, ~12 live checkpoints)
        conv_a: list[int] = [1] + [200 + (i % 500) for i in range(2000)]
        for t in range(6):
            if t > 0:
                conv_a = conv_a + [1500 + t * 100 + (i % 400) for i in range(1800)]
            send("GEN 16 temperature=0 " + ",".join(map(str, conv_a)))
            toks, _, meta = read_done()
            conv_a = conv_a + toks
            meta["turn"] = f"convA_t{t}"
            turns_out.append(meta)
            print(
                f"[{arm}] convA_t{t}: pt={meta['prompt_tokens']} reused={meta['reused']} pp_ms={meta['pp_ms']} toks[:4]={toks[:4]}",
                flush=True,
            )

        # Build Conv B over 6 turns -> Turn 0 immediately parks Conv A!
        # On turn 5, append trailing [THINK]=34 [/THINK]=35 at prompt boundary to test stripped follow-up!
        conv_b: list[int] = [1] + [3000 + (i % 500) for i in range(2000)]
        conv_b_pre_think: list[int] = []
        for t in range(6):
            if t > 0:
                conv_b = conv_b + [4500 + t * 100 + (i % 400) for i in range(1800)]
            if t == 5:
                conv_b_pre_think = list(conv_b)
                conv_b = conv_b + [34, 35]
            send("GEN 16 temperature=0 " + ",".join(map(str, conv_b)))
            toks, _, meta = read_done()
            conv_b = conv_b + toks
            meta["turn"] = f"convB_t{t}"
            turns_out.append(meta)
            print(
                f"[{arm}] convB_t{t}: pt={meta['prompt_tokens']} reused={meta['reused']} pp_ms={meta['pp_ms']} toks[:4]={toks[:4]}",
                flush=True,
            )

        rss_snapshots["after_convB_parkedA"] = read_vmrss_mib(proc.pid)

        # Switch back to Conv A (exact end continuation -> restores Conv A, parks Conv B!)
        conv_a_next = conv_a + [8001, 8002, 8003, 8004, 8005, 8006, 8007, 8008]
        send("GEN 16 temperature=0 " + ",".join(map(str, conv_a_next)))
        toks_a, _, meta_a = read_done()
        meta_a["turn"] = "convA_restore_end"
        turns_out.append(meta_a)
        print(
            f"[{arm}] convA_restore_end: pt={meta_a['prompt_tokens']} reused={meta_a['reused']} pp_ms={meta_a['pp_ms']} toks[:4]={toks_a[:4]}",
            flush=True,
        )
        rss_snapshots["after_restoreA_parkedB"] = read_vmrss_mib(proc.pid)

        # Switch back to Conv B with [THINK] stripped at turn 5 prompt boundary -> tests pre_tail checkpoint hit!
        conv_b_stripped = conv_b_pre_think + [9001, 9002, 9003, 9004, 9005, 9006, 9007, 9008]
        send("GEN 16 temperature=0 " + ",".join(map(str, conv_b_stripped)))
        toks_b, _, meta_b = read_done()
        meta_b["turn"] = "convB_restore_pre_think"
        turns_out.append(meta_b)
        print(
            f"[{arm}] convB_restore_pre_think: pt={meta_b['prompt_tokens']} reused={meta_b['reused']} pp_ms={meta_b['pp_ms']} toks[:4]={toks_b[:4]}",
            flush=True,
        )
        rss_snapshots["after_restoreB"] = read_vmrss_mib(proc.pid)
    finally:
        if proc.poll() is None:
            send("QUIT")
            try:
                proc.wait(timeout=60)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=10)
        t_err.join(timeout=5)

    stderr_text = "".join(stderr_lines)
    parked_events = [
        {
            "tokens": int(m[0]),
            "ckpts": int(m[1]),
            "mib": float(m[2]),
            "ms": float(m[3]),
            "slots": m[4],
            "used_mib": float(m[5]),
            "cap_mib": int(m[6]),
            "evictions": int(m[7]),
        }
        for m in re.findall(
            r"\[ncx\] conv-cache: parked (\d+) tokens \((\d+) ckpts, ([0-9.]+) MiB\) in ([0-9.]+) ms; slots=(\d+/\d+) used=([0-9.]+)/(\d+) MiB evictions=(\d+)",
            stderr_text,
        )
    ]
    restore_events = [
        {"tokens": int(m[0]), "h2d_mib": float(m[1]), "ms": float(m[2])}
        for m in re.findall(
            r"\[ncx\] conv-cache: restored (\d+) tokens \(([0-9.]+) MiB H2D\) in ([0-9.]+) ms",
            stderr_text,
        )
    ]
    link_m = re.search(r"host link ([0-9.]+) GB/s", stderr_text)
    return {
        "arm": arm,
        "ckpts_cap": ckpts_cap,
        "ready": ready,
        "host_link_gbs": float(link_m.group(1)) if link_m else None,
        "rss_mib": rss_snapshots,
        "parked_events": parked_events,
        "restore_events": restore_events,
        "turns": turns_out,
    }


def main() -> int:
    assert os.environ.get("L3MS_HEAVY_SLOT_HELD") == "1", "Must run under gpu-slot.sh --router-down"
    out_dir = Path(sys.argv[1]).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    cfg = json.loads(Path("vendor/strata-ncx-0244/strata-nemochonk-iq3s-vision.json").read_text())
    exe = str(Path("vendor/adastrata-integration/build-ncx/strata-nemochonk").resolve())

    results = []
    for arm, cap in [("stock-ckpts0", 0), ("cand-ckpts3", 3)]:
        res = run_arm(arm, cap, cfg, exe, out_dir)
        results.append(res)
        (out_dir / "results.jsonl").write_text(
            "".join(json.dumps(r) + "\n" for r in results), encoding="utf-8"
        )

    # Verify exact token parity across every single turn
    t0, t1 = results[0]["turns"], results[1]["turns"]
    assert len(t0) == len(t1)
    exact = sum(1 for a, b in zip(t0, t1) if a["tokens"] == b["tokens"])
    reused_match = sum(1 for a, b in zip(t0, t1) if a["reused"] == b["reused"])
    print(
        json.dumps(
            {
                "turns_total": len(t0),
                "tokens_exact": exact,
                "reused_exact": reused_match,
                "stock_parked": results[0]["parked_events"],
                "ckpts3_parked": results[1]["parked_events"],
                "stock_restores": results[0]["restore_events"],
                "ckpts3_restores": results[1]["restore_events"],
            },
            indent=2,
        ),
        flush=True,
    )
    assert exact == len(t0), f"Token mismatch: {exact}/{len(t0)}"
    assert reused_match == len(t0), f"Reused mismatch: {reused_match}/{len(t0)}"
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
