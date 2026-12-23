#!/usr/bin/env python3
"""Config and scoring half of qwen4-engine-upgrade.sh: prepare | args | accuracy | summary."""
import json, os, shutil, struct, sys
from math import comb

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
ARMS = ("cur1", "new", "stock", "auto", "low", "cur2")
PARTS = os.path.join(REPO, "vendor/strata-q4-next/components")
# Quality runs score 1K chunks from token files, so the chat cache is off and the context is small.
DROP = {"--conversation-cache-mib", "--conversation-cache-slots", "--conversation-cache-min-free-mib",
        "--conversation-cache-min-tokens", "--max-context"}


def prepare(live, engine, control, out):
    """cur1/cur2 = the live config; new = same with the new versions; stock = new without the env switches;
    auto = stock without --pcie-frac, so the engine picks the CPU/GPU split itself
    (from a link probe that reads 3.4 or 25 GB/s depending on whether the GPU was idle); low = stock with the split fixed at 0.09."""
    base = json.load(open(live))
    lib = f"{PARTS}/shapes/q4_lite/engine/{engine}-linux-x86_64-cuda-cuda13"; ctl = f"{PARTS}/control/{control}"
    for need in (lib + "/strata", ctl + "/serve/server.py"):
        if not os.path.exists(need): sys.exit(f"missing {need}: unpack the release there first")
    os.makedirs(out + "/profiles", exist_ok=True)
    for arm in ARMS:
        c = json.loads(json.dumps(base))
        if not arm.startswith("cur"): c.update(exe=lib + "/strata", cwd=ctl); c["lib_dirs"][0] = lib
        if arm in ("stock", "auto", "low"): c["env"] = {}
        if arm in ("auto", "low") and "--pcie-frac" in c["args"]:      # the live config may not set it
            k = c["args"].index("--pcie-frac"); del c["args"][k:k + 2]
        if arm == "low": c["args"] += ["--pcie-frac", "0.09"]
        i = c["args"].index("--expert-profile") + 1          # own copy: the engine may update it
        c["args"][i] = shutil.copy(c["args"][i], f"{out}/profiles/{arm}.bin")
        json.dump(c, open(f"{out}/cfg-{arm}.json", "w"), indent=1)


def engine_args(cfg):
    a, keep, i = json.load(open(cfg))["args"], [], 0
    while i < len(a):
        if a[i] in DROP: i += 2
        else: keep.append(a[i]); i += 1
    print("\n".join(keep + ["--max-context", "2048"]))


def accuracy(ref, out_file, dumps):
    """Share of positions where the engine's top word is the real next word (window hashes from --spec-follow)."""
    import numpy as np
    with open(ref, "rb") as f:
        f.read(8); n_ctx, = struct.unpack("<i", f.read(4)); _, n_chunk = struct.unpack("<ii", f.read(8))
        tokens = np.frombuffer(f.read(4 * n_ctx * n_chunk), dtype=np.int32).reshape(n_chunk, n_ctx)
    first = n_ctx // 2; hits = []
    for c, path in enumerate(dumps):
        wins = [w for w in (line.split() for line in open(path)) if len(w) >= 5]
        for k, w in enumerate(wins):
            start = int(w[1]); n = int(wins[k + 1][1]) - start if k + 1 < len(wins) else len(w) - 4
            for j, top in enumerate(map(int, w[4:4 + n]), start - first):
                if 0 <= j < n_ctx - 1 - first: hits.append(top == int(tokens[c, first + 1 + j]))
    json.dump({"next_word": sum(hits) / len(hits), "n": len(hits)}, open(out_file, "w"))


def mcnemar(a, b):
    lost = sum(x and not y for x, y in zip(a, b)); won = sum(y and not x for x, y in zip(a, b)); m = lost + won
    return min(1.0, 2 * sum(comb(m, i) for i in range(min(lost, won) + 1)) / 2 ** m) if m else 1.0


def summary(out):
    load = lambda p: json.load(open(p)) if os.path.exists(p) else None
    print(f"{'t/s':26}" + "".join(f"{a:>10}" for a in ARMS))
    def line(name, f):
        cells = []
        for a in ARMS:
            try: cells.append(f"{f(a):>10}")
            except (TypeError, KeyError, IndexError): cells.append(f"{'-':>10}")
        print(f"{name:26}" + "".join(cells))
    for mode in ("greedy", "sample"):
        line(f"write, {mode}", lambda a: load(f"{out}/speed/{a}.{mode}.json")["summary"]["overall"]["decode_tps_micro"])
    for i, size in enumerate(("18K", "42K", "110K")):
        for key, name in (("pp", "read"), ("tg", "write after"), ("found", "facts found /5 at"), ("repeated", "repetition at")):
            line(f"{name} {size}", lambda a: load(f"{out}/speed/{a}.long.rows")[i][key])
    rows = {}
    if os.path.exists(out + "/kld.jsonl"):
        for d in map(json.loads, open(out + "/kld.jsonl")): rows[d["label"]] = d
    line("next-word accuracy %", lambda a: round(100 * load(f"{out}/{a}.accuracy.json")["next_word"], 2))
    line("same top word as ref %", lambda a: round(100 * rows[a]["top1_agree"], 2))
    line("outside ref top 5 %", lambda a: round(100 * rows[a]["pick_outside_ref_top5"], 3))
    line("p, differs from cur1", lambda a: round(mcnemar(rows["cur1"]["positions_top1"], rows[a]["positions_top1"]), 3))


if __name__ == "__main__":
    cmd, *a = sys.argv[1:]
    {"prepare": prepare, "args": engine_args, "accuracy": lambda r, o, *d: accuracy(r, o, d), "summary": summary}[cmd](*a)
