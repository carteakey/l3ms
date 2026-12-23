import glob
import json
import math
import os
import re
import statistics

REPO = "<L3MS_ROOT>"
WY = REPO + "/logs/results/nemochonk-20261218/sweep/prefill-ab/ab-wy"
ROW = re.compile(r"^\| Base \| 1 \| (\d+) \| (\d+) \| ([0-9.]+) \| ([0-9.]+) \|", re.M)
NAME = re.compile(r"wy-(ctl|cand)-([a-z])-c(\d+)-|wy-(plumb)-c(\d+)-")


def mean(xs):
    return statistics.mean(xs)


def sd(xs):
    return statistics.stdev(xs) if len(xs) > 1 else 0.0


def stat(xs):
    return f"mean={mean(xs):.6f} sd={sd(xs):.6f} n={len(xs)} min={min(xs):.6f} max={max(xs):.6f}"


print("== WY warm-pass recomputation (passes 2 and 3 per prompt) ==")
groups = {}
arm_groups = {}
all_pass_extrema = {}
for path in sorted(glob.glob(WY + "/*.log")):
    name = os.path.basename(path)
    m = NAME.search(name)
    if not m:
        continue
    if m.group(1):
        kind, letter, chunk = m.group(1), m.group(2), int(m.group(3))
        arm = f"{kind}-{letter}"
    else:
        kind, letter, chunk = "plumb", "plumb", int(m.group(5))
        arm = "plumb"
    by_prompt = {}
    for prompt, gen, pp, tg in ROW.findall(open(path).read()):
        by_prompt.setdefault(int(prompt), []).append((float(pp), float(tg)))
    print(name, "chunk", chunk, "arm", arm)
    for prompt, values in sorted(by_prompt.items()):
        print(" prompt", prompt, "all", values)
        if len(values) != 3:
            print(" WARNING expected 3 passes, got", len(values))
        warm = values[1:3]
        key = (chunk, kind, prompt)
        groups.setdefault(key, []).extend(warm)
        arm_groups.setdefault((chunk, arm, kind, prompt), []).extend(warm)
        all_pass_extrema.setdefault((chunk, kind, prompt), []).extend(values)
    flushes = re.findall(r"eprof: flushed.*", open(path).read())
    print(" flushes", flushes)

print("\n-- pooled arms --")
for key, values in sorted(groups.items()):
    pp = [v[0] for v in values]
    tg = [v[1] for v in values]
    print(key, "pp", stat(pp), "tg", stat(tg))

print("\n-- per-arm means --")
for key, values in sorted(arm_groups.items()):
    pp = [v[0] for v in values]
    tg = [v[1] for v in values]
    print(key, "pp", stat(pp), "tg", stat(tg))

print("\n-- leave-one-out deltas, candidate relative to control --")
for chunk, prompt in [(512, 512), (512, 2048), (1024, 2048)]:
    controls = {}
    candidates = {}
    for (c, arm, kind, p), values in arm_groups.items():
        if c != chunk or p != prompt:
            continue
        if kind == "ctl":
            controls[arm] = [v[0] for v in values]
        elif kind == "cand":
            candidates[arm] = [v[0] for v in values]
    ctl_all = [x for xs in controls.values() for x in xs]
    cand_all = [x for xs in candidates.values() for x in xs]
    print("shape", chunk, prompt, "pooled delta %", 100 * (mean(cand_all) / mean(ctl_all) - 1))
    for omitted in sorted(controls):
        kept = [x for arm, xs in controls.items() if arm != omitted for x in xs]
        print(" drop control", omitted, "control", stat(kept), "delta %", 100 * (mean(cand_all) / mean(kept) - 1))
    for omitted in sorted(candidates):
        kept = [x for arm, xs in candidates.items() if arm != omitted for x in xs]
        if not kept:
            print(" drop candidate", omitted, "not applicable: only one candidate arm")
            continue
        print(" drop candidate", omitted, "candidate", stat(kept), "delta %", 100 * (mean(kept) / mean(ctl_all) - 1))
    if controls:
        arm_means = {arm: mean(xs) for arm, xs in controls.items()}
        print(" control arm means", arm_means, "range", max(arm_means.values()) - min(arm_means.values()))
    if candidates:
        arm_means = {arm: mean(xs) for arm, xs in candidates.items()}
        print(" candidate arm means", arm_means, "range", max(arm_means.values()) - min(arm_means.values()))

print("\n-- plumbing deltas vs pooled chunk-512 controls --")
for prompt in [512, 2048]:
    ctl = [v[0] for (c, kind, p), vals in groups.items() if c == 512 and kind == "ctl" and p == prompt for v in vals]
    plumb = [v[0] for (c, kind, p), vals in groups.items() if c == 512 and kind == "plumb" and p == prompt for v in vals]
    print("pp", prompt, "control", stat(ctl), "plumb", stat(plumb), "plumb delta %", 100 * (mean(plumb) / mean(ctl) - 1))

print("\n-- warm vs all-pass extrema (checks cold-pass contamination) --")
for key, values in sorted(all_pass_extrema.items()):
    warm = [v for vals in [values[i:i+3] for i in range(0, len(values), 3)] for v in vals[1:3]]
    # The grouped list above is prompt-major within each file only for single-prompt logs;
    # authoritative warm extrema are printed from groups below.
    print(key, "all pp min/max", min(v[0] for v in values), max(v[0] for v in values))
for key, values in sorted(groups.items()):
    print("warm", key, "pp min/max", min(v[0] for v in values), max(v[0] for v in values))

print("\n== KLD rows and independent pairs ==")
rows = {}
for path in sorted(glob.glob(REPO + "/logs/results/nemochonk-kld-20261218-omni4pre*/kld.jsonl")):
    label = path.split("nemochonk-kld-20261218-", 1)[1].split("/", 1)[0]
    with open(path) as f:
        row = json.loads(f.read())
    rows[label] = row
    pts = row["positions_top1"]
    print(label, "positions", len(pts), "ones", sum(pts), "top1", mean(pts), "tokens", row["tokens_sha256_16"], "floor", row["floor"])


def exact_mcnemar(b, c):
    n = b + c
    if not n:
        return 1.0
    return min(1.0, 2.0 * sum(math.comb(n, k) for k in range(min(b, c) + 1)) / (2 ** n))


def pair(a, b):
    ra, rb = rows[a], rows[b]
    aa, bb = ra["positions_top1"], rb["positions_top1"]
    if len(aa) != len(bb):
        print(a, b, "REFUSE position counts", len(aa), len(bb))
        return
    if ra["tokens_sha256_16"] != rb["tokens_sha256_16"]:
        print(a, b, "REFUSE token digests", ra["tokens_sha256_16"], rb["tokens_sha256_16"])
        return
    bcount = sum(x == 1 and y == 0 for x, y in zip(aa, bb))
    ccount = sum(x == 0 and y == 1 for x, y in zip(aa, bb))
    n = bcount + ccount
    chi = (abs(bcount - ccount) - 1) ** 2 / n if n else 0.0
    pchi = math.erfc(math.sqrt(chi / 2)) if n else 1.0
    print(a, b, "b", bcount, "c", ccount, "total", n, "exact_p", exact_mcnemar(bcount, ccount), "chi2cc", chi, "chi_p", pchi)

for a, b in [
    ("omni4pre-A", "omni4pre-B"),
    ("omni4pre-A", "omni4pre-rawconv0"),
    ("omni4pre-B", "omni4pre-rawconv0"),
    ("omni4pre", "omni4pre-A"),
    ("omni4pre", "omni4pre-B"),
    ("omni4pre", "omni4pre-rawconv0"),
    ("omni4pre-A", "omni4pre8"),
]:
    pair(a, b)

print("\n-- 8-chunk per-chunk agreement and exploratory first-two-chunk comparison --")
r8 = rows["omni4pre8"]["positions_top1"]
for i in range(8):
    chunk = r8[i * 511:(i + 1) * 511]
    print("chunk", i, "n", len(chunk), "ones", sum(chunk), "top1", mean(chunk))
first2 = r8[:1022]
print("8-chunk first two combined", "ones", sum(first2), "top1", mean(first2))
for label in ["omni4pre", "omni4pre-A", "omni4pre-B", "omni4pre-rawconv0"]:
    other = rows[label]["positions_top1"]
    diffs = sum(x != y for x, y in zip(first2, other))
    bcount = sum(x == 1 and y == 0 for x, y in zip(first2, other))
    ccount = sum(x == 0 and y == 1 for x, y in zip(first2, other))
    print("first2 vs", label, "different bits", diffs, "b", bcount, "c", ccount, "exact_p", exact_mcnemar(bcount, ccount), "NOTE row digests differ; exploratory only")
