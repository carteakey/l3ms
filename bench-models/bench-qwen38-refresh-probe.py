#!/usr/bin/env python3
"""Engine-agnostic probe for the qwen4exp refresh A/B (llama-server and Strata).

Talks to any OpenAI-compatible server that returns llama-style `timings`.
Per arm: warmup decodes (discarded), N steady decode probes on code prompts,
unique-prefix prefill probes (cache_prompt=false) at two sizes, and a needle
check. Appends one JSON line to --out. System frontmatter comes from
bench-env.sh, captured by the orchestrator (bench-qwen38-refresh-ab.sh).
"""
import argparse, json, subprocess, sys, time, urllib.request
from pathlib import Path

CODE_PROMPTS = [
    "Write a Rust function that parses a CSV line with quoted fields and escaped quotes into Vec<String>, with unit tests.",
    "Implement an LRU cache in Python with O(1) get/put using OrderedDict-free doubly linked list, with type hints and docstrings.",
    "Write a C++17 thread-safe bounded MPMC queue using std::mutex and condition_variable, with a small usage example.",
    "Write a bash script that rotates logs in a directory, compresses files older than 7 days, and deletes archives older than 30 days.",
]
# Sampled probes: the served sampling (temperature 1.0, not greedy) on prose. Greedy code is the
# friendliest case for a long MTP window, so a --spec choice made on it alone can be wrong for chat.
PROSE_PROMPTS = [
    "Explain to a homelab beginner why a 12 GB GPU can still run a 35B mixture-of-experts model, and what the catches are.",
    "Write a short, opinionated blog paragraph about whether local LLMs are worth the electricity compared to cloud APIs.",
    "Describe three tradeoffs between ZFS and btrfs for a small home NAS, in plain prose without bullet points.",
]
SAMPLING = {"temperature": 1.0, "top_p": 0.95, "top_k": 20, "min_p": 0.0}
FILLER = ("The quick brown fox jumps over the lazy dog while engineers profile memory "
          "bandwidth on hybrid MoE inference with speculative decoding. ")


def post(url, key, payload, timeout=1200):
    req = urllib.request.Request(
        url + "/v1/chat/completions",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", **({"Authorization": f"Bearer {key}"} if key else {})},
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def vram_mb():
    try:
        return int(subprocess.check_output(
            ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"]).split()[0])
    except Exception:
        return None


def decode_probe(url, key, prompt, n, sampling=None):
    t = time.time()
    r = post(url, key, {"messages": [{"role": "user", "content": f"[{time.time_ns()}] {prompt}"}],
                        "max_tokens": n, "cache_prompt": False, **(sampling or {"temperature": 0})})
    tm = r.get("timings", {})
    u = r.get("usage", {})
    dn, da = tm.get("draft_n", 0), tm.get("draft_n_accepted", 0)
    return {"tg": tm.get("predicted_per_second"), "n": tm.get("predicted_n", u.get("completion_tokens")),
            "draft_acc": (da / dn) if dn else None, "wall": time.time() - t}


def prefill_probe(url, key, approx_tokens):
    reps = max(1, approx_tokens // 28)
    r = post(url, key, {"messages": [{"role": "user", "content": f"[{time.time_ns()}] Summarize in one sentence: " + FILLER * reps}],
                        "max_tokens": 4, "temperature": 0, "cache_prompt": False})
    tm = r.get("timings", {})
    return {"pp": tm.get("prompt_per_second"), "n": tm.get("prompt_n", r.get("usage", {}).get("prompt_tokens"))}


def needle_probe(url, key, approx_tokens):
    code = f"OBSIDIAN-{time.time_ns() % 100000}"
    reps = max(2, approx_tokens // 28)
    body = (FILLER * (reps // 2)) + f" The secret token is {code}. " + (FILLER * (reps // 2))
    r = post(url, key, {"messages": [{"role": "user", "content": body + "\nWhat is the secret token? Answer with the token only."}],
                        "max_tokens": 256, "temperature": 0, "cache_prompt": False})
    m = r["choices"][0]["message"]
    return code in ((m.get("content") or "") + (m.get("reasoning_content") or ""))


def deep_probe(url, key, approx_tokens, n):
    """Decode speed at a deep context, not prefill speed at one.

    A --kv-grow style elastic K/V spends expert slots while a long context is live, so the number that
    matters is decode throughput after a 98K-token prompt is sitting in the cache, not pp on the way in.
    The prompt is unique per call (timestamp prefix) so the KV is genuinely re-prefilled.
    """
    reps = max(1, approx_tokens // 28)
    r = post(url, key, {"messages": [{"role": "user",
                                      "content": f"[{time.time_ns()}] Summarize in one sentence, then continue: "
                                                 + FILLER * reps}],
                        "max_tokens": n, "temperature": 0, "cache_prompt": False})
    tm = r.get("timings", {})
    dn, da = tm.get("draft_n", 0), tm.get("draft_n_accepted", 0)
    return {"tg": tm.get("predicted_per_second"), "pp": tm.get("prompt_per_second"),
            "n": tm.get("prompt_n"), "out": tm.get("predicted_n"),
            "draft_acc": (da / dn) if dn else None}


def _load_fingerprint(fingerprint_json, fingerprint_file):
    if fingerprint_file:
        return json.loads(Path(fingerprint_file).read_text(encoding="utf-8"))
    if fingerprint_json:
        if fingerprint_json.startswith("@"):
            return json.loads(Path(fingerprint_json[1:]).read_text(encoding="utf-8"))
        return json.loads(fingerprint_json)
    return None


def build_probe_row(a, tg, sampled, pp, deep, needle):
    tgs = [p["tg"] for p in tg if p["tg"]]
    # Steady state is the last probes, not the average of all of them. On 2026-10-28 a Strata arm
    # still climbing at its third measurement probe (70.0, 76.1, 85.1 t/s, draft acceptance climbing
    # with it: 0.680, 0.715, 0.828) out-read an identical arm 30 minutes later (67.2, 68.7, 72.4),
    # so tg_mean on a short probe run measures how far along the warm-up each arm happened to be.
    steady = tgs[-3:] if len(tgs) >= 3 else tgs
    fp = _load_fingerprint(a.fingerprint_json, a.fingerprint_file)
    sig = a.profile_signature or (fp.get("profile_signature") if isinstance(fp, dict) else "") or ""
    eb = a.engine_build or (fp.get("engine_build") if isinstance(fp, dict) else "") or ""
    res = {"label": a.label, "profile": a.profile, "engine_build": eb, "ts": time.strftime("%F %T"), "config": json.loads(a.meta) if a.meta else {}, "tg_probes": tg,
           "tg_mean": sum(tgs) / len(tgs) if tgs else None,
           "tg_steady_mean": sum(steady) / len(steady) if steady else None,
           "tg_steady_spread": (max(steady) - min(steady)) if steady else None,
           "tg_min": min(tgs) if tgs else None, "tg_max": max(tgs) if tgs else None,
           "pp": pp, "deep": deep,
           "sampled_probes": sampled,
           "sampled_tg_mean": (sum(p["tg"] for p in sampled if p["tg"]) / len([p for p in sampled if p["tg"]]))
                              if any(p["tg"] for p in sampled) else None, "needle_4k": needle, "vram_mb": vram_mb()}
    if sig:
        res["profile_signature"] = sig
    if fp is not None:
        res["fingerprint"] = fp
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", required=True)
    ap.add_argument("--label", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--key", default="")
    ap.add_argument("--warmups", type=int, default=6)
    ap.add_argument("--tg-probes", type=int, default=4)
    ap.add_argument("--tg-tokens", type=int, default=256)
    ap.add_argument("--pp-sizes", default="2048,8192")
    ap.add_argument("--deep-sizes", default="", help="deep-context decode probes, e.g. 98304 (off by default)")
    ap.add_argument("--sampled-probes", type=int, default=0,
                    help="extra decode probes on prose at the served sampling (temperature 1.0); off by default")
    ap.add_argument("--meta", default="", help="JSON object merged into the row as config (engine, args, env, commit)")
    ap.add_argument("--profile", default="", help="llama-swap id this arm IS (served config only): the TUI's bench history shows it")
    ap.add_argument("--engine-build", default="", help="engine build (git describe / BUILD.json version), the TUI's BUILD column")
    ap.add_argument("--profile-signature", default="", help="resolved profile sha256 signature")
    ap.add_argument("--fingerprint-json", default="", help="JSON object or @path to experiment fingerprint JSON")
    ap.add_argument("--fingerprint-file", default="", help="path to experiment fingerprint JSON")
    a = ap.parse_args()

    for i in range(a.warmups):
        decode_probe(a.url, a.key, CODE_PROMPTS[i % len(CODE_PROMPTS)], a.tg_tokens)
    tg = [decode_probe(a.url, a.key, CODE_PROMPTS[i % len(CODE_PROMPTS)], a.tg_tokens) for i in range(a.tg_probes)]
    sampled = [decode_probe(a.url, a.key, PROSE_PROMPTS[i % len(PROSE_PROMPTS)], 512, SAMPLING)
               for i in range(a.sampled_probes)]
    pp = {}
    for s in [int(x) for x in a.pp_sizes.split(",") if x]:
        pp[s] = [prefill_probe(a.url, a.key, s) for _ in range(2)]
    deep = {}
    for s in [int(x) for x in a.deep_sizes.split(",") if x]:
        deep[s] = [deep_probe(a.url, a.key, s, 256) for _ in range(2)]
    needle = needle_probe(a.url, a.key, 4096)
    res = build_probe_row(a, tg, sampled, pp, deep, needle)
    with open(a.out, "a") as f:
        f.write(json.dumps(res) + "\n")
    print(json.dumps({k: v for k, v in res.items() if k != "tg_probes"}, indent=1))


if __name__ == "__main__":
    sys.exit(main())
