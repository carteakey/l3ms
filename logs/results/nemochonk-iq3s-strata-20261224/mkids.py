# Token ids for ncx: ids-spec.json (short chat prompts, plain vs DMTP-5) and ids-bench.json (CHANGELOG text, same start as the MegaChonk rows)
import json, sys
from tokenizers import Tokenizer
tk = Tokenizer.from_file(sys.argv[1]); out = sys.argv[2]
def chat(q): return tk.encode("<s>[INST]" + q + "[/INST]", add_special_tokens=False).ids
q = {}
for k in ("code", "math", "prose"):
    try: q[k] = json.load(open(f"{out}/req-{k}.json"))["prompt"].removeprefix("[INST]").removesuffix("[/INST]")
    except FileNotFoundError:
        q[k] = dict(code="Write a Python module with an LRU cache class, a TTL variant, and unit tests for both.",
                    math="Prove that the square root of 2 is irrational, then find all integer solutions of 7x + 5y = 1, step by step.",
                    prose="Write a short story about a lighthouse keeper who finds a letter addressed to someone not yet born.")[k]
text = open(f"{out}/prompt.txt").read()
long = tk.encode("<s>" + text, add_special_tokens=False).ids
spec = [dict(id=k, ids=chat(v)) for k, v in q.items()]
spec.append(dict(id="long4k", ids=long[:4121]))
json.dump(spec, open(f"{out}/ids-spec.json", "w")); json.dump([dict(id="changelog", ids=long)], open(f"{out}/ids-bench.json", "w"))
print({s["id"]: (len(s["ids"]), s["ids"][:4]) for s in spec}, len(long))
