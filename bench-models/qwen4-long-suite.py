#!/usr/bin/env python3
"""qwen4-long-suite.py - qwen4-quick-suite.py, then a long-prompt check on the greedy pass.

Same CLI, so bench-qwen4-speed-ab.sh takes it through SUITE=. The check plants five access numbers in about 18K, 42K and
110K tokens of this repo's docs, asks for them plus a 300-word summary, and writes <label>.long.rows with the full text.
"""
import glob, importlib.util, json, os, sys, time, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
NAMES = ["harbor", "walnut", "copper", "meadow", "falcon"]


def arg(flag): return sys.argv[sys.argv.index(flag) + 1]


def ask(url, model, prompt):
    body = {"model": model, "messages": [{"role": "user", "content": prompt}], "max_tokens": 700, "temperature": 0, "stream": True,
            "stream_options": {"include_usage": True}, "reasoning_effort": "off", "chat_template_kwargs": {"enable_thinking": False}}
    req = urllib.request.Request(url + "/v1/chat/completions", json.dumps(body).encode(), {"Content-Type": "application/json"})
    t0 = time.time(); first = last = None; text = ""; usage = {}; finish = None
    with urllib.request.urlopen(req, timeout=600) as r:
        for line in r:
            line = line.decode().strip()
            if not line.startswith("data:") or line.endswith("[DONE]"): continue
            d = json.loads(line[5:]); usage = d.get("usage") or usage
            ch = (d.get("choices") or [{}])[0]; finish = ch.get("finish_reason") or finish
            piece = (ch.get("delta") or {}).get("content")
            if piece: last = time.time(); first = first or last; text += piece
    if first is None: raise RuntimeError("empty reply")
    n_in, n_out = usage["prompt_tokens"], usage["completion_tokens"]
    return text, {"prompt": n_in, "out": n_out, "finish": finish, "pp": round(n_in / (first - t0)),
                  "tg": round((n_out - 1) / max(last - first, 1e-6), 1)}


def long_check(url, nonce, out):
    model = json.load(urllib.request.urlopen(url + "/v1/models"))["data"][0]["id"]
    docs = "\n\n".join(open(f, errors="ignore").read() for f in sorted(glob.glob(os.path.join(HERE, "..", "docs", "*.md"))))
    rows = []
    for kt in (16, 40, 100):
        body = docs[:kt * 3300]; codes = [str(4127 + kt * 31 + i * 1013) for i in range(5)]; prompt = f"[{nonce} long {kt}]\n"
        for i in range(5):
            a, b = len(body) * i // 5, len(body) * (i + 1) // 5; m = (a + b) // 2
            prompt += body[a:m] + f"\n\nNote: the access number for {NAMES[i]} is {codes[i]}.\n\n" + body[m:b]
        prompt += ("\n\nFirst, list the access numbers for harbor, walnut, copper, meadow and falcon, one per line. "
                   "Then write a clear 300-word summary of the main technical themes above in plain paragraphs.")
        text, row = ask(url, model, prompt)
        words = text.split(); grams = [tuple(words[i:i + 4]) for i in range(len(words) - 3)]
        row.update(found=sum(c in text for c in codes), repeated=round(1 - len(set(grams)) / max(len(grams), 1), 3))
        print("LONG", row, flush=True); rows.append({**row, "text": text})
    json.dump(rows, open(out, "w"), indent=1)


if __name__ == "__main__":
    spec = importlib.util.spec_from_file_location("quick", os.path.join(HERE, "qwen4-quick-suite.py"))
    quick = importlib.util.module_from_spec(spec); spec.loader.exec_module(quick)
    quick.main()
    if float(arg("--temperature")) == 0:
        long_check(arg("--url"), arg("--cold-nonce"), arg("--out").replace(".greedy.json", ".long.rows"))
