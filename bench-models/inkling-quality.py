#!/usr/bin/env python3
"""Compare teacher-forced Inkling 2 Mini logits between builds (bench-models/inkling-quality.sh).

Each arm dir holds c<N>/decode_logits.f32: one float32 row of 200,058 logits per decode position.
Against a reference arm (default: lean) this reports, over every position of every chunk:
  top1_agree   share of positions where both builds pick the same token
  kld_mean     mean KL(ref || arm) over the full vocabulary, kld_p99 its 99th percentile
  next_acc     share of positions where the arm's top-1 is the actual next corpus token
The reference rerun (lean2) gives the noise floor: a build that matches the reference as well as
the reference matches itself does not change the model's output distribution.

  inkling-quality.py --ref lean lean2 main main2 mainall0 mainasync0 [--out kld.jsonl]
"""
import argparse, datetime, json, sys
from pathlib import Path

import numpy as np

K = Path("/mnt/dev/kld-tmp/inkling")
VOCAB = 200058


def rows(arm, chunk):
    f = K / arm / f"c{chunk}" / "decode_logits.f32"
    data = np.fromfile(f, dtype=np.float32)
    if data.size % VOCAB:
        sys.exit(f"{f}: {data.size} floats is not a multiple of {VOCAB}")
    return data.reshape(-1, VOCAB)


def log_softmax(x):
    x = x.astype(np.float64)
    x = x - x.max(axis=1, keepdims=True)
    return x - np.log(np.exp(x).sum(axis=1, keepdims=True))


def _load_fingerprint(fingerprint_json, fingerprint_file):
    if fingerprint_file:
        return json.loads(Path(fingerprint_file).read_text(encoding="utf-8"))
    if fingerprint_json:
        if fingerprint_json.startswith("@"):
            return json.loads(Path(fingerprint_json[1:]).read_text(encoding="utf-8"))
        return json.loads(fingerprint_json)
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("arms", nargs="+")
    ap.add_argument("--ref", default="lean")
    ap.add_argument("--floor-arm", default="lean2")
    ap.add_argument("--chunks", default="0,1,2,3")
    ap.add_argument("--profile", default="", help="served llama-swap profile id")
    ap.add_argument("--profile-arm", default="", help="only tag this arm with --profile (default: all when --profile is set)")
    ap.add_argument("--profile-signature", default="", help="resolved profile sha256 signature")
    ap.add_argument("--engine-build", default="", help="engine build string (BUILD.json or git describe)")
    ap.add_argument("--fingerprint-json", default="", help="JSON object or @path to experiment fingerprint JSON")
    ap.add_argument("--fingerprint-file", default="", help="path to experiment fingerprint JSON")
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    chunks = [int(c) for c in a.chunks.split(",")]
    fp_base = _load_fingerprint(a.fingerprint_json, a.fingerprint_file)
    sig = a.profile_signature or (fp_base.get("profile_signature") if isinstance(fp_base, dict) else "") or ""
    eb = a.engine_build or (fp_base.get("engine_build") if isinstance(fp_base, dict) else "") or ""
    floor = None
    results = []
    for arm in a.arms:
        klds, agree, nxt, n = [], 0, 0, 0
        for c in chunks:
            r, x = rows(a.ref, c), rows(arm, c)
            m = min(len(r), len(x))
            lr, lx = log_softmax(r[:m]), log_softmax(x[:m])
            klds.append((np.exp(lr) * (lr - lx)).sum(axis=1))
            agree += int((r[:m].argmax(1) == x[:m].argmax(1)).sum())
            truth = [int(t) for t in (K / f"c{c}.decode").read_text().split(",")]
            # row i scores the token after decode token i
            picks = x[:m].argmax(1)
            nxt += sum(int(picks[i] == truth[i + 1]) for i in range(min(m, len(truth) - 1)))
            n += m
        kld = np.concatenate(klds)
        arm_profile = a.profile if (a.profile and (not a.profile_arm or arm == a.profile_arm)) else ""
        res = {"label": f"inkling-{arm}", "profile": arm_profile, "date": datetime.date.today().isoformat(),
               "reference": f"polystrata-lean ({a.ref}), same GGUF", "metric": "poly_logits_dump teacher-forced decode",
               "positions": n, "chunks": len(chunks), "top1_agree": round(agree / n, 5),
               "kld_mean": round(float(kld.mean()), 6), "kld_p99": round(float(np.percentile(kld, 99)), 6),
               "next_acc": round(nxt / n, 5)}
        if sig:
            res["profile_signature"] = sig
        if eb:
            res["engine_build"] = eb
        if arm == a.floor_arm:
            floor = res["top1_agree"]
        results.append(res)
    for res in results:
        res["floor"] = floor
        if fp_base is not None:
            fp_out = dict(fp_base) if isinstance(fp_base, dict) else fp_base
            if isinstance(fp_out, dict) and fp_out.get("method") is None:
                fp_out["method"] = {
                    "metric": res["metric"],
                    "reference": res["reference"],
                    "floor": floor,
                    "chunks": res["chunks"],
                    "positions": res["positions"],
                }
            res["fingerprint"] = fp_out
        print(f"{res['label']:<22} top1 {res['top1_agree']:.2%}  KLD {res['kld_mean']:.6f}  p99 {res['kld_p99']:.5f}  "
              f"next {res['next_acc']:.2%}  ({res['positions']} positions)")
        if a.out:
            with open(a.out, "a") as f:
                f.write(json.dumps(res) + "\n")


if __name__ == "__main__":
    main()
