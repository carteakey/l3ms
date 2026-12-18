#!/usr/bin/env python3
"""Pinned (-lm none) RTX 4070 12 GB ceiling + native KLD gate for V3sr/chonk.cpp:
  1. chonk_pinned_ub512    : -lm none, -ub 512,  cache 5888, cpu-share 0.00 (no MTP)
  2. chonk_pinned_mtp2_q2k : -lm none, -ub 512,  cache 4096, cpu-share 0.00, V3sr 1.80 GiB MTP-2
  3. chonk_pinned_ub2048   : -lm none, -ub 2048, cache 5376, cpu-share 0.00 (sweet-spot decode + pp!)
"""
import json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import run_chonk_lib as rc


def main():
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    base_env = {
        "LLAMA_NEMOCHONK_GDP3": "compact",
        "LLAMA_NEMOCHONK_MOE_PREFETCH": "1",
        "LLAMA_MOE_CACHE_STATS": "1",
    }
    arms = [
        ("chonk_pinned_ub512",
         ["-c", "4096", "-b", "512", "-ub", "512", "--load-mode", "none",
          "--moe-cache-mib", "5888", "--moe-cache-cpu-share", "0.00"],
         base_env, False),
        ("chonk_pinned_ub2048",
         ["-c", "6144", "-b", "2048", "-ub", "2048", "--load-mode", "none",
          "--moe-cache-mib", "5376", "--moe-cache-cpu-share", "0.00"],
         base_env, True),
        ("chonk_pinned_mtp2_q2k",
         ["-c", "4096", "-b", "512", "-ub", "512", "--load-mode", "none",
          "--moe-cache-mib", "4096", "--moe-cache-cpu-share", "0.00",
          "--spec-type", "draft-mtp", "--spec-draft-model", str(rc.DRAFT),
          "--spec-draft-n-max", "2", "--spec-draft-sampling", "greedy",
          "--spec-draft-ngl", "99", "--spec-draft-n-ubatch", "64"],
         base_env, False),
    ]
    results = []
    for name, args, env, long_pp in arms:
        avail = rc.avail_mib()
        if avail < 47000:
            msg = f"SKIP {name}: avail={avail} MiB < 47000 MiB"
            print(msg, flush=True)
            results.append({"arm": name, "skipped": msg})
            continue
        try:
            results.append(rc.run_arm(name, args, env, out / name, do_long_pp=long_pp))
        except Exception as e:
            print(f"  ARM {name} FAILED: {e}", flush=True)
            results.append({"arm": name, "error": str(e)})
    (out / "summary.json").write_text(json.dumps(results, indent=2) + "\n")


if __name__ == "__main__":
    main()
