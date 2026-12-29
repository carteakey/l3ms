#!/usr/bin/env python3
"""Suite for bench-qwen4-speed-ab.sh (SUITE=). MODE=soak: fresh 9K-30K prompts, counts failures (Strata #10724).
MODE=think: scripted 6-turn terminal sessions with earlier thinking kept or stripped; how often and how long it thinks."""
import glob, json, os, sys, time, urllib.request
HERE = os.path.dirname(os.path.abspath(__file__)); DOCS = os.path.join(HERE, "../../../docs/*.md")
arg = lambda f: sys.argv[sys.argv.index(f) + 1]
URL, OUT, NONCE, MODE = arg("--url"), arg("--out"), arg("--cold-nonce"), os.environ["MODE"]

def chat(messages, max_tokens, seed, **ctk):
    body = {"model": MODEL, "messages": messages, "max_tokens": max_tokens, "temperature": 1.0, "top_p": 0.95, "top_k": 20,
            "seed": seed, "chat_template_kwargs": ctk}
    req = urllib.request.Request(URL + "/v1/chat/completions", json.dumps(body).encode(), {"Content-Type": "application/json"})
    d = json.load(urllib.request.urlopen(req, timeout=600)); c = d["choices"][0]; m = c["message"]
    return m.get("content") or "", m.get("reasoning_content") or "", d["usage"], c.get("finish_reason")

def soak():
    docs = "\n\n".join(open(f, errors="ignore").read() for f in sorted(glob.glob(DOCS))); rows = []
    for i, chars in enumerate([30000, 36000, 45000, 62000, 33000, 80000, 40000, 100000, 52000, 31000, 70000, 90000]):
        row = {"i": i, "chars": chars}; t = time.time()
        try:
            at = i * 20000 % max(1, len(docs) - chars)
            text, _, u, _ = chat([{"role": "user", "content": f"[{NONCE} {i}]\n{docs[at:at + chars]}\n\nSummarise this in 5 short bullets."}],
                                 200, i, enable_thinking=False)
            row.update(ok=bool(text.strip()), prompt=u["prompt_tokens"])
        except Exception as e: row.update(ok=False, error=repr(e)[:200]); time.sleep(5)
        row["s"] = round(time.time() - t, 1); rows.append(row); print(row, flush=True)
    return {"failed": sum(not r["ok"] for r in rows), "n": len(rows), "rows": rows}

TASKS = ["fix a failing pytest suite in a small Flask app", "find why a cron backup script stopped running", "compile a C project with a missing header",
         "recover a SQLite database with a malformed page", "speed up a slow awk log report", "set up nginx to proxy two local services",
         "bisect a git repo for a performance regression", "write a parser for a custom binary log format", "make a Dockerfile build reproducible",
         "resolve a Python dependency conflict", "find a memory leak in a small Rust daemon", "migrate a CSV archive into Postgres"]
STEPS = ["Terminal output:\n$ ls\nREADME.md  Makefile  src  tests  config.yaml\nGive your next command.",
         "Terminal output:\nexit code 1: Permission denied: './run.sh'\nGive your next command.",
         "Terminal output:\n3 passed, 2 failed. First failure: expected 42, got 41 (src/core, line 88)\nGive your next command.",
         "Terminal output:\n    86  total = 0\n    87  for i in range(1, n):\n    88      total += step(i)\nGive your next command.",
         "Terminal output:\n5 passed. Warning: config.yaml sets retries twice (3, then 5)\nGive your next command, or say DONE with a short summary."]

def think():
    out = {}
    for keep in (True, False):
        rows = []
        for t, task in enumerate(TASKS):
            msgs = [{"role": "user", "content": f"[{NONCE} {keep} {t}]\nYou are working in a Linux terminal. Task: {task}. "
                     "Each turn, reply with one shell command and one sentence on why. I will paste its output. Start."}]
            for s in range(6):
                text, why, u, fin = chat(msgs, 6000, 100 * t + s, enable_thinking=True, preserve_thinking=keep, preserve_reasoning=keep)
                rows.append({"task": t, "turn": s, "thought": bool(why.strip()), "tokens": u["completion_tokens"], "prompt": u["prompt_tokens"], "finish": fin})
                msgs.append({"role": "assistant", "content": text, "reasoning_content": why})
                if s < 5: msgs.append({"role": "user", "content": STEPS[s]})
        later = [r for r in rows if r["turn"]]
        out["kept" if keep else "stripped"] = {"later_turns_with_thinking": round(sum(r["thought"] for r in later) / len(later), 3), "n": len(later),
            "tokens_per_turn": round(sum(r["tokens"] for r in rows) / len(rows)), "last_prompt_mean": round(sum(r["prompt"] for r in rows if r["turn"] == 5) / len(TASKS)), "rows": rows}
        print(keep, {k: v for k, v in out["kept" if keep else "stripped"].items() if k != "rows"}, flush=True)
    return out

MODEL = json.load(urllib.request.urlopen(URL + "/v1/models"))["data"][0]["id"]
json.dump(soak() if MODE == "soak" else think(), open(OUT, "w"), indent=1)
