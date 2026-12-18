#!/usr/bin/env python3
"""Follow-up chonk.cpp 12 GB ceiling test:
  1. chonk_cpushare25_ub512  : -lm auto, -ub 512,  cache 5888, cpu-share 0.25, -lv 4
  2. chonk_cpushare25_ub4096 : -lm auto, -ub 4096, cache 4608, cpu-share 0.25, -lv 4 (pp512/2048/4096)
  3. chonk_pinned_ub4096     : -lm none, -ub 4096, cache 4608, cpu-share 0.00, -lv 4 (100% pinned CUDA_Host)
"""
import json, os, sys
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
        ("chonk_cpushare25_ub512",
         ["-c", "4096", "-b", "512", "-ub", "512", "--load-mode", "auto", "-lv", "4",
          "--moe-cache-mib", "5888", "--moe-cache-cpu-share", "0.25"],
         base_env, False, 0),
        ("chonk_cpushare25_ub4096",
         ["-c", "6144", "-b", "4096", "-ub", "4096", "--load-mode", "auto", "-lv", "4",
          "--moe-cache-mib", "4608", "--moe-cache-cpu-share", "0.25"],
         base_env, True, 0),
        ("chonk_pinned_ub4096",
         ["-c", "6144", "-b", "4096", "-ub", "4096", "--load-mode", "none", "-lv", "4",
          "--moe-cache-mib", "4608", "--moe-cache-cpu-share", "0.00"],
         base_env, True, 47000),
    ]
    results = []
    for name, args, env, long_pp, min_avail in arms:
        avail = rc.avail_mib()
        if min_avail and avail < min_avail:
            msg = f"SKIP {name}: avail={avail} MiB < required {min_avail} MiB"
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
