#!/usr/bin/env python3
"""Does Strata preserve the model? KL divergence of Strata's logits against llama.cpp's.

The reference is a llama.cpp `--kl-divergence-base` file: the tokens it scored and, for the
second half of every chunk, each position's full log-softmax as uint16 codes
(log p = scale * q + min_log_prob; tools/perplexity/perplexity.cpp:log_softmax).

  tokens  write each chunk's token ids for `strata generate --tokens-file`
  compare read one Strata `--dump-logits` file per chunk and score it against the base

KLD(ref || strata) per position, then mean / p99 / max, top-1 agreement, and the
probability Strata gives the reference's top token. The same numbers as llama-perplexity
prints for a llama.cpp arm, so the rows compare directly.
"""
import argparse, json, math, struct, sys
from pathlib import Path
import numpy as np


def read_base(path):
    f = open(path, "rb")
    if f.read(8) != b"_logits_":
        sys.exit(f"{path}: not a llama.cpp kl-divergence base file")
    n_ctx, = struct.unpack("<i", f.read(4))
    n_vocab, n_chunk = struct.unpack("<ii", f.read(8))
    tokens = np.frombuffer(f.read(4 * n_ctx * n_chunk), dtype=np.int32).reshape(n_chunk, n_ctx)
    nv = 2 * ((n_vocab + 1) // 2) + 4
    first = n_ctx // 2
    n_scored = n_ctx - 1 - first
    import hashlib
    digest = hashlib.sha256(np.ascontiguousarray(tokens).tobytes()).hexdigest()[:16]
    return f, n_ctx, n_vocab, n_chunk, tokens, nv, first, n_scored, digest


def base_chunk(f, nv, n_vocab, n_scored):
    raw = np.frombuffer(f.read(2 * nv * n_scored), dtype=np.uint16).reshape(n_scored, nv)
    hdr = raw[:, :4].copy().view(np.float32)          # [scale, min_log_prob] per row
    q = raw[:, 4:4 + n_vocab].astype(np.float32)
    logp = q * hdr[:, :1] + hdr[:, 1:2]
    logp[q == 0] = -np.inf                             # below max-16: llama treats as ~0 mass
    return logp


def read_dump(path, n_vocab, expected_rows=None):
    # engine/src/program/generate.cpp: int32 [n_vocab, n_rows], then n_rows float32 rows. Written only
    # from the per-token path: a batched --prefill leaves the file empty.
    # K2 hardening: verify the actual file size matches the declared header exactly, rejecting
    # truncated files, extra trailing data, and declared-size lies before memmapping.
    import os
    fsize = os.path.getsize(path)
    h = np.fromfile(path, dtype=np.int32, count=2)
    if h.size < 2 or h[1] == 0:
        sys.exit(f"{path}: no rows (the prompt went through batched prefill, not the per-token path)")
    if h[0] != n_vocab:
        sys.exit(f"{path}: vocab {h[0]}, reference vocab {n_vocab}")
    rows, vocab = int(h[1]), int(h[0])
    expected_bytes = 8 + rows * vocab * 4
    if fsize != expected_bytes:
        sys.exit(f"{path}: file size {fsize} != header-declared {expected_bytes} "
                 f"(8 + {rows}*{vocab}*4); truncated or extra data")
    if expected_rows is not None and rows != expected_rows:
        sys.exit(f"{path}: declared rows {rows} != expected {expected_rows}")
    return np.memmap(path, dtype=np.float32, mode="r", offset=8, shape=(rows, vocab))


def log_softmax(x):
    m = x.max(axis=-1, keepdims=True)
    return x - m - np.log(np.exp(x - m).sum(axis=-1, keepdims=True))


def _load_fingerprint(fingerprint_json, fingerprint_file):
    if fingerprint_file:
        return json.loads(Path(fingerprint_file).read_text(encoding="utf-8"))
    if fingerprint_json:
        if fingerprint_json.startswith("@"):
            return json.loads(Path(fingerprint_json[1:]).read_text(encoding="utf-8"))
        return json.loads(fingerprint_json)
    return None


def _attach_fingerprint(res, args, method):
    fp = _load_fingerprint(args.fingerprint_json, args.fingerprint_file)
    sig = args.profile_signature or (fp.get("profile_signature") if isinstance(fp, dict) else "") or ""
    eb = args.engine_build or (fp.get("engine_build") if isinstance(fp, dict) else "") or ""
    if sig:
        res["profile_signature"] = sig
    if eb:
        res["engine_build"] = eb
    if fp is not None:
        fp_out = dict(fp) if isinstance(fp, dict) else fp
        if isinstance(fp_out, dict) and fp_out.get("method") is None:
            fp_out["method"] = method
        res["fingerprint"] = fp_out


def _pair_positions(row_a, row_b):
    """Return (b, c, n) discordant counts for two rows over the same positions.

    b = a correct and b wrong, c = a wrong and b correct.  Requires both rows to carry
    `positions_top1` (per-position top-1 agreement against the same reference) and to describe the
    same scored positions: same length, and the same base-file token digest when both record one.
    """
    va, vb = row_a.get("positions_top1"), row_b.get("positions_top1")
    if va is None or vb is None:
        raise SystemExit("pairing needs rows written by a compare run that emitted positions_top1")
    if len(va) != len(vb):
        raise SystemExit(f"position counts differ: {len(va)} vs {len(vb)}")
    sa, sb = row_a.get("tokens_sha256_16"), row_b.get("tokens_sha256_16")
    if sa and sb and sa != sb:
        raise SystemExit(f"rows scored different token streams ({sa} vs {sb}); not a paired comparison")
    b = sum(1 for x, y in zip(va, vb) if x == 1 and y == 0)
    c = sum(1 for x, y in zip(va, vb) if x == 0 and y == 1)
    return b, c, len(va)


def _mcnemar(b, c):
    """Two-sided McNemar: exact binomial when discordant pairs are few, else chi-square with
    continuity correction (what the usual reporting expects).  Returns dict with both."""
    n = b + c
    out = {"discordant_b": b, "discordant_c": c, "discordant_total": n}
    if n == 0:
        out.update({"mcnemar_chi2": 0.0, "mcnemar_p": 1.0, "mcnemar_method": "no discordant pairs"})
        return out
    chi2 = (abs(b - c) - 1) ** 2 / n if n > 0 else 0.0
    # chi-square 1 dof survival = erfc(sqrt(chi2/2))
    p_chi = math.erfc(math.sqrt(max(chi2, 0.0) / 2.0))
    k = min(b, c)
    # exact two-sided binomial(n, 1/2)
    p_exact = min(1.0, 2.0 * sum(math.comb(n, i) for i in range(k + 1)) / (2.0 ** n))
    if n <= 25:
        out.update({"mcnemar_chi2": chi2, "mcnemar_p": p_exact, "mcnemar_method": "exact binomial"})
    else:
        out.update({"mcnemar_chi2": chi2, "mcnemar_p": p_chi, "mcnemar_method": "chi-square cc"})
    out["mcnemar_p_exact"] = p_exact
    out["mcnemar_p_chi2_cc"] = p_chi
    return out


def _attach_pairing(res, pair_path):
    base = json.loads(Path(pair_path).read_text(encoding="utf-8"))
    b, c, n = _pair_positions(base, res)
    m = _mcnemar(b, c)
    res.update(m)
    res["paired_label"] = base.get("label", "")
    res["paired_positions"] = n
    res["top1_agree_paired_delta_pp"] = 100.0 * (c - b) / n if n else 0.0
    return res


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("tokens"); t.add_argument("base"); t.add_argument("outdir")
    c = sub.add_parser("compare"); c.add_argument("base"); c.add_argument("dumps", nargs="+")
    mc = sub.add_parser("mcnemar", help="paired McNemar over two saved compare rows")
    mc.add_argument("row_a"); mc.add_argument("row_b"); mc.add_argument("--out", default="")
    c.add_argument("--stride", type=int, default=1, help="the --logits-stride the dumps were written with")
    c.add_argument("--hashes", action="store_true", help="the dumps are --window-hashes files (top-1 only)")
    c.add_argument("--follow", action="store_true",
                   help="dumps from --spec-follow: row k is position n_ctx/2 + k (qwen4-strata-kld.sh)")
    c.add_argument("--strict", action="store_true",
                   help="gate mode: require exactly n_chunk dump files, each with exactly n_scored rows "
                        "and exact byte length (K2: reject incomplete chunk sets and declared-size lies)")
    c.add_argument("--label", default="strata"); c.add_argument("--env", default="")
    c.add_argument("--profile", default="", help="the llama-swap profile this arm IS (only the served arm): the TUI shows it")
    c.add_argument("--reference", default="llama.cpp f16, same GGUF")
    c.add_argument("--floor", type=float, default=None, help="top-1 of the reference against itself (noise floor)")
    c.add_argument("--profile-signature", default="", help="resolved profile sha256 signature")
    c.add_argument("--engine-build", default="", help="engine build string (BUILD.json or git describe)")
    c.add_argument("--fingerprint-json", default="", help="JSON object or @path to experiment fingerprint JSON")
    c.add_argument("--fingerprint-file", default="", help="path to experiment fingerprint JSON")
    c.add_argument("--out", default="")
    c.add_argument("--paired-with", default="",
                   help="a previous compare row JSON to run the paired McNemar against "
                        "(emits discordant_b/discordant_c and mcnemar_p in this row)")
    a = ap.parse_args()

    if a.cmd == "mcnemar":
        ra = json.loads(Path(a.row_a).read_text(encoding="utf-8"))
        rb = json.loads(Path(a.row_b).read_text(encoding="utf-8"))
        b, c, n = _pair_positions(ra, rb)
        res = {"metric": "paired McNemar over positions_top1", "positions": n,
               "row_a": ra.get("label", ""), "row_b": rb.get("label", ""),
               "top1_agree_a": float(np.mean(ra["positions_top1"])),
               "top1_agree_b": float(np.mean(rb["positions_top1"])),
               "tokens_sha256_16": ra.get("tokens_sha256_16") or rb.get("tokens_sha256_16") or ""}
        res.update(_mcnemar(b, c))
        res["top1_agree_paired_delta_pp"] = 100.0 * (c - b) / n if n else 0.0
        print(json.dumps(res))
        if a.out:
            with open(a.out, "a") as o:
                o.write(json.dumps(res) + "\n")
        return

    f, n_ctx, n_vocab, n_chunk, tokens, nv, first, n_scored, tokens_sha = read_base(a.base)
    if a.cmd == "tokens":
        for i in range(n_chunk):
            with open(f"{a.outdir}/chunk{i}.tok", "w") as o:
                o.write(",".join(map(str, tokens[i].tolist())))
        print(f"n_ctx={n_ctx} n_vocab={n_vocab} n_chunk={n_chunk} scored/chunk={n_scored}")
        return

    # K2: in strict (gate) mode, require exactly n_chunk files — a missing chunk must not silently
    # produce a row over the remaining positions while carrying the whole-base token digest.
    if a.strict and len(a.dumps) != n_chunk:
        sys.exit(f"strict: {len(a.dumps)} dumps for {n_chunk} chunks (need exactly {n_chunk})")
    if len(a.dumps) > n_chunk:
        sys.exit(f"{len(a.dumps)} dumps for {n_chunk} chunks")
    if a.hashes:
        # --window-hashes under --spec-follow: "index position size hash argmax..." per verify window; argmax k
        # is the engine's top-1 after position position+k. Qwen4's Strata engine has no logits dump on its
        # native pack and no logprobs, so top-1 is what it can tell: agreement with the reference's top-1, the
        # reference's probability of Strata's pick, and how often that pick sits outside the reference's top 5.
        top1, p_pick, off5, n = [], [], [], 0
        for ci, path in enumerate(a.dumps):
            ref = base_chunk(f, nv, n_vocab, n_scored)
            wins = [w for w in (line.split() for line in open(path)) if len(w) >= 5]
            for wi, w in enumerate(wins):
                p0 = int(w[1])
                # rows past a rejected draft saw the draft, not the followed text; the next window starts at the
                # first such row, so only rows before it are teacher-forced
                valid = int(wins[wi + 1][1]) - p0 if wi + 1 < len(wins) else len(w) - 4
                for k, am in enumerate(int(x) for x in w[4:4 + valid]):
                    j = p0 + k - first
                    if not 0 <= j < n_scored:
                        continue
                    lp = ref[j]
                    order = np.argsort(-lp)[:5]
                    top1.append(am == int(order[0]))
                    p_pick.append(float(np.exp(lp[am])) if np.isfinite(lp[am]) else 0.0)
                    off5.append(am not in order)
                    n += 1
        res = {"label": a.label, "profile": a.profile, "date": __import__("datetime").date.today().isoformat(),
               "reference": a.reference, "floor": a.floor, "env": a.env, "metric": "top1-only (window hashes)", "positions": n,
               "chunks": len(a.dumps), "n_ctx": n_ctx, "top1_agree": float(np.mean(top1)),
               "p_ref_of_pick_mean": float(np.mean(p_pick)), "pick_outside_ref_top5": float(np.mean(off5)),
               "tokens_sha256_16": tokens_sha,
               "positions_top1": [1 if x else 0 for x in top1]}
        _attach_fingerprint(
            res,
            a,
            {
                "metric": res["metric"],
                "reference": a.reference,
                "floor": a.floor,
                "chunks": len(a.dumps),
                "positions": n,
            },
        )
        if a.paired_with:
            _attach_pairing(res, a.paired_with)
        print(json.dumps(res))
        if a.out:
            with open(a.out, "a") as o:
                o.write(json.dumps(res) + "\n")
        return
    klds, top1, p_top, nll = [], [], [], []
    for ci, path in enumerate(a.dumps):
        ref = base_chunk(f, nv, n_vocab, n_scored)
        # K2: in strict mode, require exactly n_scored rows per file.
        dump = read_dump(path, n_vocab, expected_rows=n_scored if a.strict else None)
        # row k holds position k*stride; with stride > 1 the last row is the final input position
        if a.follow:
            pos = [first + k for k in range(dump.shape[0])]
        else:
            pos = [k * a.stride for k in range(dump.shape[0])]
            if a.stride > 1:
                pos[-1] = n_ctx - 1
        for k, p in enumerate(pos):
            j = p - first
            if j < 0 or j >= n_scored:
                continue
            lq = log_softmax(dump[k].astype(np.float64))
            lp = ref[j].astype(np.float64)
            pr = np.exp(lp); m = np.isfinite(lp)
            klds.append(float((pr[m] * (lp[m] - lq[m])).sum()))
            r_top = int(np.argmax(lp))
            top1.append(int(np.argmax(lq)) == r_top)
            p_top.append(float(np.exp(lq[r_top])))
            nll.append(float(-lq[tokens[ci][p + 1]]))
    k = np.array(klds)
    res = {"label": a.label, "profile": a.profile, "date": __import__("datetime").date.today().isoformat(),
           "reference": a.reference, "floor": a.floor, "env": a.env, "positions": int(k.size), "chunks": len(a.dumps), "n_ctx": n_ctx,
           "metric": "llama-perplexity --kl-divergence",
           "kld_mean": float(k.mean()), "kld_median": float(np.median(k)),
           "kld_p99": float(np.percentile(k, 99)), "kld_max": float(k.max()),
           "top1_agree": float(np.mean(top1)), "p_ref_top_mean": float(np.mean(p_top)),
           "ppl": float(math.exp(np.mean(nll))), "tokens_sha256_16": tokens_sha,
           "positions_top1": [1 if x else 0 for x in top1]}
    _attach_fingerprint(
        res,
        a,
        {
            "metric": "llama-perplexity --kl-divergence",
            "reference": a.reference,
            "floor": a.floor,
            "chunks": len(a.dumps),
            "positions": int(k.size),
        },
    )
    if a.paired_with:
        _attach_pairing(res, a.paired_with)
    print(json.dumps(res))
    if a.out:
        with open(a.out, "a") as o:
            o.write(json.dumps(res) + "\n")


if __name__ == "__main__":
    main()
