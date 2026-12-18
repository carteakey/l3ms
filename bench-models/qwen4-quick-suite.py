#!/usr/bin/env python3
"""qwen4-quick-suite.py - stand-in for vendor/qwen4_fast/tools/bench_a2a_strata.py (absent on KPC 2026-12-15).

Same CLI and result JSON shape (summary.overall.decode_tps_micro, summary.categories.<cat>.decode_tps_micro),
so bench-qwen4-speed-ab.sh can use it via SUITE=. 16 prompts: 4 prose, 4 code, 2 json, 2 edit, 2 long_8k, 2 long_16k.
NOT the published 16-prompt suite: compare rows only inside one run, never against qwen4-speed-20261211.
Streaming OpenAI chat, thinking off, decode_tps = completion_tokens / (last_chunk - first_chunk).
"""
import argparse, glob, json, os, sys, time, urllib.request

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

PROSE = [
    "Explain why Raft separates leader election from log replication. Write about 400 words.",
    "Write a short essay on why mixture-of-experts models decode faster than dense models of equal quality.",
    "Describe how a B-tree stays balanced on insert, for a reader who knows binary search trees. About 400 words.",
    "Write a friendly explanation of PCIe lanes and why bandwidth matters for GPU offloading. About 400 words.",
]
CODE = [
    "Write a Python function that parses ISO-8601 durations like P1DT2H30M into seconds, with tests.",
    "Write a Rust function that merges overlapping intervals in a Vec<(i64,i64)> and unit tests for it.",
    "Write a bash script that rotates log files in a directory keeping the newest 7, with comments.",
    "Write a TypeScript debounce utility with leading and trailing options, plus usage examples.",
]
JSON = [
    "Return ONLY JSON: a list of 12 fictional GPUs with fields name, vram_gb, bus_width_bits, tdp_w, release_year, notes (one sentence).",
    "Return ONLY JSON: an OpenAPI 3.0 spec for a tiny todo API with GET/POST/DELETE on /todos, with schemas.",
]


def read(path, n=None):
    t = open(os.path.join(REPO, path), errors="ignore").read()
    return t if n is None else t[:n]


def filler(chars):
    out, files = [], sorted(glob.glob(os.path.join(REPO, "docs", "*.md")))
    for f in files:
        out.append(open(f, errors="ignore").read())
        if sum(map(len, out)) > chars:
            break
    return "\n\n".join(out)[:chars]


def build(nonce):
    P = []
    for i, p in enumerate(PROSE): P.append((f"prose_{i}", "prose", p, 512))
    for i, p in enumerate(CODE): P.append((f"code_{i}", "code", p, 512))
    for i, p in enumerate(JSON): P.append((f"json_{i}", "json", p, 768))
    src = read("maintenance/check-serving-configs.py", 6000)
    for i, ask in enumerate(["Rename every function to snake_case with a `cfg_` prefix and output the full file.",
                             "Add type hints to every function and output the full file."]):
        P.append((f"edit_{i}", "edit", f"```python\n{src}\n```\n{ask}", 768))
    for i, chars in enumerate([30000, 33000]):
        P.append((f"long8k_{i}", "long_8k", filler(chars) + "\n\nSummarise the above in 8 bullet points.", 384))
    for i, chars in enumerate([62000, 66000]):
        P.append((f"long16k_{i}", "long_16k", filler(chars) + "\n\nList the 10 most important technical decisions above, one line each.", 384))
    return [(a, b, f"[run {nonce} #{a}]\n" + c, d) for a, b, c, d in P]


def run_one(url, model, prompt, max_tokens, temp, top_p, top_k, seed):
    body = {"model": model, "messages": [{"role": "user", "content": prompt}], "max_tokens": max_tokens,
            "temperature": temp, "top_p": top_p, "top_k": top_k, "seed": seed, "stream": True,
            "stream_options": {"include_usage": True}, "reasoning_effort": "off",
            "chat_template_kwargs": {"enable_thinking": False}}
    req = urllib.request.Request(url + "/v1/chat/completions", json.dumps(body).encode(),
                                 {"Content-Type": "application/json"})
    t0 = time.time(); first = last = None; chunks = 0; usage = {}
    with urllib.request.urlopen(req, timeout=900) as r:
        for line in r:
            line = line.decode().strip()
            if not line.startswith("data:") or line.endswith("[DONE]"): continue
            d = json.loads(line[5:])
            if d.get("usage"): usage = d["usage"]
            ch = (d.get("choices") or [{}])[0].get("delta", {})
            if ch.get("content") or ch.get("reasoning_content"):
                now = time.time()
                first = first or now; last = now; chunks += 1
    ct = usage.get("completion_tokens", chunks); pt = usage.get("prompt_tokens", 0)
    gen = max((last or t0) - (first or t0), 1e-6)
    return {"prompt_tokens": pt, "completion_tokens": ct, "ttft_s": round((first or t0) - t0, 3),
            "gen_s": round(gen, 3), "decode_tps": round(max(ct - 1, 0) / gen, 2),
            "prefill_tps": round(pt / max((first or t0) - t0, 1e-6), 1)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", required=True); ap.add_argument("--label", default="x")
    ap.add_argument("--out", required=True); ap.add_argument("--temperature", type=float, default=0.0)
    ap.add_argument("--top-p", type=float, default=0.95); ap.add_argument("--top-k", type=int, default=20)
    ap.add_argument("--cold-nonce", default="n")
    a = ap.parse_args()
    model = json.load(urllib.request.urlopen(a.url + "/v1/models"))["data"][0]["id"]
    # one throwaway request so graph capture / warmup is not billed to the first prompt
    run_one(a.url, model, f"[{a.cold_nonce} warmup] Say hello in five words.", 32, 0.0, 0.95, 20, 42)
    res = []
    for pid, cat, prompt, mt in build(a.cold_nonce):
        r = run_one(a.url, model, prompt, mt, a.temperature, a.top_p, a.top_k, 42)
        r.update(id=pid, category=cat, max_tokens=mt); res.append(r)
        print(f"{pid:12} {cat:9} pt={r['prompt_tokens']:6} ct={r['completion_tokens']:4} decode={r['decode_tps']:7.1f} t/s prefill={r['prefill_tps']:7.1f}", flush=True)
    def micro(rs):
        t = sum(max(x["completion_tokens"] - 1, 0) for x in rs); g = sum(x["gen_s"] for x in rs)
        return round(t / g, 2) if g else None
    cats = {}
    for c in sorted({x["category"] for x in res}):
        rs = [x for x in res if x["category"] == c]
        cats[c] = {"decode_tps_micro": micro(rs), "n": len(rs)}
    out = {"schema": "l3ms.qwen4_quick.v1", "label": a.label, "model_id": model,
           "params": {"temperature": a.temperature, "top_p": a.top_p, "top_k": a.top_k, "seed": 42},
           "summary": {"overall": {"decode_tps_micro": micro(res)}, "categories": cats}, "results": res}
    json.dump(out, open(a.out, "w"), indent=1)
    print(f"overall decode_tps_micro={out['summary']['overall']['decode_tps_micro']}")


if __name__ == "__main__":
    main()
