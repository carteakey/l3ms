#!/usr/bin/env python3
"""
maintenance/finetune/eval_inkling_baseline.py

Tier 1 + Tier 4 deterministic evaluation harness for Inkling 2 Mini served
locally through llama-swap (:8080, PolyStrata on RTX 4070).

Reads LLAMA_SWAP_API_KEY in-process from `llama-swap.service` (or .env) so
credentials are never echoed or passed on command lines.

Scores held-out temporal replay tasks (`eval_holdout.jsonl`) on:
  - Clean EOS / stop termination rate (catches runaway LoRA loops)
  - Reasoning integrity (`reasoning_content` presence vs reasoning_effort)
  - Tool-call decision match (tool vs direct text)
  - Valid tool schema rate (declared tool name + valid JSON object args)
  - First-tool canonical match rate against ground-truth frontier turn
  - Latency & completion tokens/sec

Writes full paired responses to `--out-jsonl` for blind A/B judging between
base `inkling-2-mini` and fine-tuned checkpoints.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional

REPO_ROOT = Path(__file__).resolve().parents[2]


def load_api_key() -> str:
    env_key = os.environ.get("LLAMA_SWAP_API_KEY", "").strip()
    if env_key:
        return env_key
    try:
        out = subprocess.check_output(
            ["systemctl", "--user", "show", "llama-swap.service", "-p", "Environment", "--value"],
            text=True,
            stderr=subprocess.DEVNULL,
        )
        for tok in out.split():
            if tok.startswith("LLAMA_SWAP_API_KEY="):
                val = tok.split("=", 1)[1].strip().strip('"').strip("'")
                if val:
                    return val
    except Exception:
        pass
    dot_env = REPO_ROOT / ".env"
    if dot_env.is_file():
        for line in dot_env.read_text(encoding="utf-8").splitlines():
            if line.strip().startswith("LLAMA_SWAP_API_KEY="):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    sys.exit("ERROR: could not load LLAMA_SWAP_API_KEY from env, llama-swap.service, or .env")


def call_chat_completion(
    router_url: str,
    api_key: str,
    model: str,
    messages: List[Dict[str, Any]],
    tools: Optional[List[Dict[str, Any]]],
    max_tokens: int,
    temperature: float,
    timeout_s: int,
) -> Dict[str, Any]:
    payload: Dict[str, Any] = {
        "model": model,
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": temperature,
    }
    if tools:
        payload["tools"] = tools
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        f"{router_url.rstrip('/')}/v1/chat/completions",
        data=data,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout_s) as resp:
        return json.loads(resp.read().decode("utf-8"))


def score_prediction(
    sample: Dict[str, Any],
    response: Dict[str, Any],
    elapsed_s: float,
) -> Dict[str, Any]:
    choice = (response.get("choices") or [{}])[0]
    finish_reason = choice.get("finish_reason")
    msg = choice.get("message") or {}
    usage = response.get("usage") or {}

    pred_content = msg.get("content") or ""
    pred_reasoning = msg.get("reasoning_content") or ""
    pred_tcalls = msg.get("tool_calls") or []

    declared_names = {
        (t.get("function") or {}).get("name")
        for t in (sample.get("tools") or [])
        if isinstance(t, dict)
    }

    expected = sample.get("expected_assistant") or {}
    exp_tcalls = expected.get("tool_calls") or []
    exp_wants_tool = bool(exp_tcalls)
    pred_called_tool = bool(pred_tcalls)

    tool_schema_valid: Optional[bool] = None
    first_tool_match: Optional[bool] = None
    pred_tool_names: List[str] = []

    if pred_called_tool:
        all_valid = True
        for tc in pred_tcalls:
            fn = tc.get("function") if isinstance(tc, dict) else None
            if not isinstance(fn, dict) or not fn.get("name"):
                all_valid = False
                continue
            name = fn["name"]
            pred_tool_names.append(name)
            if declared_names and name not in declared_names:
                all_valid = False
            args = fn.get("arguments")
            if isinstance(args, str):
                try:
                    parsed = json.loads(args)
                    if not isinstance(parsed, dict):
                        all_valid = False
                except Exception:
                    all_valid = False
            elif not isinstance(args, dict):
                all_valid = False
        tool_schema_valid = all_valid

    if exp_wants_tool:
        exp_first = (exp_tcalls[0].get("function") or {}).get("name")
        first_tool_match = bool(pred_tool_names and pred_tool_names[0] == exp_first)

    comp_tokens = usage.get("completion_tokens") or 0
    tps = round(comp_tokens / elapsed_s, 2) if elapsed_s > 0 and comp_tokens > 0 else None

    return {
        "eval_id": sample.get("eval_id"),
        "source_agent": sample.get("source_agent"),
        "teacher_model": sample.get("teacher_model"),
        "finish_reason": finish_reason,
        "eos_clean": finish_reason in ("stop", "tool_calls"),
        "has_reasoning": bool(pred_reasoning.strip()),
        "expected_tool": exp_wants_tool,
        "predicted_tool": pred_called_tool,
        "tool_decision_match": exp_wants_tool == pred_called_tool,
        "tool_schema_valid": tool_schema_valid,
        "first_tool_match": first_tool_match,
        "expected_first_tool": (exp_tcalls[0].get("function") or {}).get("name") if exp_tcalls else None,
        "predicted_tools": pred_tool_names,
        "completion_tokens": comp_tokens,
        "elapsed_s": round(elapsed_s, 2),
        "decode_tps": tps,
        "pred_content": pred_content[:2000],
        "pred_reasoning": pred_reasoning[:2000],
        "pred_tool_calls": pred_tcalls,
        "expected_assistant": expected,
    }


def main() -> None:
    p = argparse.ArgumentParser(description="Evaluate Inkling 2 Mini on held-out personal replay tasks")
    p.add_argument("--eval-jsonl", required=True, help="Path to eval_holdout.jsonl")
    p.add_argument("--model", default="inkling-2-mini", help="llama-swap model ID to evaluate")
    p.add_argument("--router-url", default="http://127.0.0.1:8080", help="llama-swap router base URL")
    p.add_argument("--limit", type=int, default=25, help="Max eval examples to run (0 = all)")
    p.add_argument("--max-tokens", type=int, default=512, help="Max completion tokens per probe")
    p.add_argument("--temperature", type=float, default=0.0, help="Sampling temperature")
    p.add_argument("--timeout", type=int, default=180, help="HTTP timeout per request (s)")
    p.add_argument("--out-jsonl", required=True, help="Output JSONL path for scored results")
    args = p.parse_args()

    api_key = load_api_key()
    eval_path = Path(args.eval_jsonl).expanduser().resolve()
    samples: List[Dict[str, Any]] = []
    with eval_path.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            samples.append(json.loads(line))
            if args.limit > 0 and len(samples) >= args.limit:
                break

    if not samples:
        sys.exit(f"No samples loaded from {eval_path}")

    out_path = Path(args.out_jsonl).expanduser().resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    results: List[Dict[str, Any]] = []
    with out_path.open("w", encoding="utf-8") as out_fh:
        for idx, sample in enumerate(samples, 1):
            t0 = time.monotonic()
            try:
                resp = call_chat_completion(
                    args.router_url,
                    api_key,
                    args.model,
                    sample["prompt_messages"],
                    sample.get("tools"),
                    args.max_tokens,
                    args.temperature,
                    args.timeout,
                )
                elapsed = time.monotonic() - t0
                scored = score_prediction(sample, resp, elapsed)
            except Exception as exc:
                scored = {
                    "eval_id": sample.get("eval_id"),
                    "error": str(exc),
                    "eos_clean": False,
                    "tool_decision_match": False,
                }
            results.append(scored)
            out_fh.write(json.dumps(scored) + "\n")
            out_fh.flush()
            print(
                f"[{idx:>3}/{len(samples)}] {scored.get('eval_id')} | "
                f"eos={scored.get('eos_clean')} | dec_match={scored.get('tool_decision_match')} | "
                f"tool_match={scored.get('first_tool_match')} | tps={scored.get('decode_tps')}",
                flush=True,
            )

    n = len(results)
    eos_rate = sum(1 for r in results if r.get("eos_clean")) / n
    dec_rate = sum(1 for r in results if r.get("tool_decision_match")) / n
    valid_pool = [r for r in results if r.get("tool_schema_valid") is not None]
    valid_rate = sum(1 for r in valid_pool if r["tool_schema_valid"]) / len(valid_pool) if valid_pool else None
    first_pool = [r for r in results if r.get("first_tool_match") is not None]
    first_rate = sum(1 for r in first_pool if r["first_tool_match"]) / len(first_pool) if first_pool else None
    tps_vals = [r["decode_tps"] for r in results if isinstance(r.get("decode_tps"), (int, float))]

    summary = {
        "model": args.model,
        "samples": n,
        "eos_clean_rate": round(eos_rate, 4),
        "tool_decision_match_rate": round(dec_rate, 4),
        "tool_schema_valid_rate": round(valid_rate, 4) if valid_rate is not None else None,
        "first_tool_match_rate": round(first_rate, 4) if first_rate is not None else None,
        "mean_decode_tps": round(sum(tps_vals) / len(tps_vals), 2) if tps_vals else None,
        "out_jsonl": str(out_path),
    }
    print("\n=== EVAL SUMMARY ===")
    print(json.dumps(summary, indent=2))
    out_path.with_suffix(".summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
