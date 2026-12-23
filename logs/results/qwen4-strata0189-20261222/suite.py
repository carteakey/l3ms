"""qwen4-quick-suite.py, then (greedy pass only) a long-prompt check: 5 planted codes plus a written summary."""
import glob, importlib.util, json, sys, time, urllib.request
R = "/home/kchauhan/repos/l3ms"
s = importlib.util.spec_from_file_location("q", R + "/bench-models/qwen4-quick-suite.py"); q = importlib.util.module_from_spec(s); s.loader.exec_module(q)
q.main()
arg = lambda f: sys.argv[sys.argv.index(f) + 1]
if float(arg("--temperature")) == 0:
    url = arg("--url"); model = json.load(urllib.request.urlopen(url + "/v1/models"))["data"][0]["id"]
    text = "\n\n".join(open(f, errors="ignore").read() for f in sorted(glob.glob(R + "/docs/*.md")))
    names = ["harbor", "walnut", "copper", "meadow", "falcon"]; rows = []
    for kt in (16, 40, 100):
        n = kt * 3300; body = text[:n]; codes = [str(4127 + kt * 31 + i * 1013) for i in range(5)]; out = ""
        for i in range(5):
            a, b = len(body) * i // 5, len(body) * (i + 1) // 5; m = (a + b) // 2
            out += body[a:m] + f"\n\nNote: the access number for {names[i]} is {codes[i]}.\n\n" + body[m:b]
        ask = ("\n\nFirst, list the access numbers for harbor, walnut, copper, meadow and falcon, one per line. "
               "Then write a clear 300-word summary of the main technical themes above in plain paragraphs.")
        req = {"model": model, "messages": [{"role": "user", "content": f"[{arg('--cold-nonce')} long {kt}]\n" + out + ask}], "max_tokens": 700,
               "temperature": 0, "stream": True, "stream_options": {"include_usage": True}, "reasoning_effort": "off", "chat_template_kwargs": {"enable_thinking": False}}
        t0 = time.time(); first = last = None; txt = ""; u = {}; fin = None
        with urllib.request.urlopen(urllib.request.Request(url + "/v1/chat/completions", json.dumps(req).encode(), {"Content-Type": "application/json"}), timeout=600) as r:
            for l in r:
                l = l.decode().strip()
                if not l.startswith("data:") or l.endswith("[DONE]"): continue
                d = json.loads(l[5:]); u = d.get("usage") or u; ch = (d.get("choices") or [{}])[0]; fin = ch.get("finish_reason") or fin
                t = (ch.get("delta") or {}).get("content")
                if t: last = time.time(); first = first or last; txt += t
        w = txt.split(); g = [tuple(w[i:i+4]) for i in range(len(w) - 3)]
        row = {"kt": kt, "prompt": u.get("prompt_tokens"), "out": u.get("completion_tokens"), "found": sum(c in txt for c in codes), "finish": fin,
               "pp": round((u.get("prompt_tokens") or 0) / ((first or time.time()) - t0)), "tg": round(((u.get("completion_tokens") or 1) - 1) / max((last or 1) - (first or 0), 1e-6), 1),
               "rep4": round(1 - len(set(g)) / max(len(g), 1), 3), "text": txt}
        rows.append(row); print("LONG", {k: v for k, v in row.items() if k != "text"}, flush=True)
    json.dump(rows, open(arg("--out").replace(".greedy.json", ".long.rows"), "w"), indent=1)
