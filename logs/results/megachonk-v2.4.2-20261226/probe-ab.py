import json, random, sys, time, urllib.request
U = "http://127.0.0.1:18089/v1/chat/completions"; O = sys.argv[1]
def ask(messages, tag, **k):
    b = dict(model="nemochonk-95b-a7b-iq3s", messages=messages, max_tokens=k.pop("max_tokens", 2000), **k); t = time.time()
    r = json.load(urllib.request.urlopen(urllib.request.Request(U, json.dumps(b).encode(), {"Content-Type": "application/json"}), timeout=400))
    json.dump(r, open(f"{O}/{tag}.json", "w"), indent=1); c = r["choices"][0]; r["wall"] = time.time() - t
    tm = r.get("timings") or {}
    print(f"  {tag}: {r['wall']:.1f}s finish={c['finish_reason']} prompt={r['usage']['prompt_tokens']} cached={(r['usage'].get('prompt_tokens_details') or {}).get('cached_tokens')} out={r['usage']['completion_tokens']} "
          f"read={tm.get('prompt_per_second', 0):.0f} write={tm.get('predicted_per_second', 0):.1f} t/s", flush=True)
    return c["message"], r
u = lambda t: dict(role="user", content=t)
tools = [dict(type="function", function=dict(name=n, description=d, parameters=dict(type="object", properties=p, required=list(p)))) for n, d, p in (
    ("get_weather", "Current weather of a city", dict(city=dict(type="string"))), ("read_file", "Read a text file", dict(path=dict(type="string"), max_lines=dict(type="integer"))),
    ("search_notes", "Search the notes", dict(query=dict(type="string"))))]
def step(name, f):
    try: print(f"[{name}] {f()}", flush=True)
    except Exception as e: print(f"[{name}] ERROR {e!r}", flush=True)
def one():
    m, _ = ask([u("What's the weather in Paris right now?")], "tool1", tools=tools); c = m.get("tool_calls") or []
    ok = len(c) == 1 and c[0]["function"]["name"] == "get_weather" and json.loads(c[0]["function"]["arguments"]) == {"city": "Paris"}
    m2, _ = ask([u("What's the weather in Paris right now?"), dict(role="assistant", content=m.get("content") or "", tool_calls=c), dict(role="tool", tool_call_id=c[0]["id"], name="get_weather", content="18C, light rain")], "tool2", tools=tools)
    return ("PASS" if ok and "18" in (m2.get("content") or "") else "FAIL") + " " + json.dumps([x["function"] for x in c]) + " -> " + (m2.get("content") or "")[:90]
def two():
    m, _ = ask([u("Read the first 20 lines of /etc/hosts and /etc/fstab. Call the tool for both at once.")], "tool3", tools=tools); a = [json.loads(x["function"]["arguments"]) for x in m.get("tool_calls") or []]
    return ("PASS" if sorted(x.get("path", "") for x in a) == ["/etc/fstab", "/etc/hosts"] and all(x.get("max_lines") == 20 for x in a) else "FAIL") + " " + json.dumps(a)
def none():
    m, _ = ask([u("What is 17 * 23? Just the number.")], "notool", tools=tools); return ("PASS" if not m.get("tool_calls") and "391" in (m.get("content") or "") else "FAIL") + " " + (m.get("content") or "")[:60]
def speed():
    return "%d chars" % len(ask([u("Write a Python module with an LRU cache class, a TTL variant, and unit tests for both.")], "code-t1", max_tokens=900)[0].get("content") or "")
text = open("logs/results/nemochonk-iq3s-strata-20261224/prompt.txt").read()
def recall():
    rnd = random.Random(7); t = (text * 3)[:415000]; n = 8; codes = [f"{rnd.choice(['amber','cobalt','jade','onyx'])}-{rnd.randint(1000, 9999)}" for _ in range(n)]; parts = []; s = len(t) // n
    for i, c in enumerate(codes): parts.append(t[i * s:i * s + s // 2] + f"\n\nNOTE: the colour tag for shelf {i + 1} is {c}.\n\n" + t[i * s + s // 2:(i + 1) * s])
    m, _ = ask([u("".join(parts) + "\n\nList the colour tag of every shelf, 1 to 8.")], "recall", max_tokens=3000); a = m.get("content") or ""; k = sum(c in a for c in codes)
    return f"{'PASS' if k == n else 'FAIL'} {k}/{n}"
def agents():
    A = [u("Agent A. " + text[:60000] + "\nSummarise in one line.")]; B = [u("Agent B. " + text[90000:150000] + "\nSummarise in one line.")]; w = []
    for i in range(2):
        for n, h in (("A", A), ("B", B)):
            m, r = ask(h, f"agent{n}{i}", max_tokens=250); w.append(f"{n}{i} {r['wall']:.1f}s"); h += [dict(role="assistant", content=m.get("content") or "ok"), u("Say it in five words.")]
    return " ".join(w)
import os
for n, f in (("tool call and result", one), ("two calls at once", two), ("no tool needed", none), ("writing at temperature 1", speed), ("two agents taking turns", agents), ("recall", recall)):
    if n != "recall" or os.environ.get("RECALL"): step(n, f)
