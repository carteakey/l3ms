> Sanitized archive of `.local/nemochonk-recovery/performance-20261219/takeover-20261220/parser/report.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Wave 10 offline bench parser

Completed `task-015` in `.local/nemochonk-recovery/performance-20261219/takeover-20261220/parser/` on `main` at `dec3d57d8263395efc909723d853f8ea65045c7f`. New ignored files are `bench_parser.py`, `test_bench_parser.py` and this report. `git diff --stat -- .` in this directory was empty. No commit or existing file changes.

## Interface

From this directory run `python3 -B bench_parser.py ARM stdout.log stderr.log`. ARM is one of `Ref-start`, `A2b-pre`, `A3`, `A2b-post`, `Ref-end`. Supply separate, unprefixed streams including load messages. Success emits JSON. Invalid input exits 2. Python callers use `parse_arm(arm, stdout_text, stderr_text)` and catch `ValueError`.

The parser targets the reviewed 8 GiB, Base, one-GPU, pp2048/tg1, ten-repeat bracket with recommended ctx 2176. It checks the alloc budget and pinned size for all matched arms and the ARMED arena and floor for A3. It rejects clamps, skipped pp, engine errors, failed direct launches, wrong rows and missing, extra or misordered receipt blocks. Each matched row requires the exact zero-based `[nc-bench-prefill] pp_n=2048 rep=N` marker and adjacent miss counters. Only A3 requires and permits adjacent direct counters. References use positional rows alone.

All repeats must conserve lookups with zero peer hits and GPU fetches. A3 direct plus fallback entries may equal or fall below CPU misses. Measured A3 repeats require positive direct experts and bytes. Direct experts at least as numerous as fallback experts block parsing for investigation. Output includes reps 2–9 with pp_tps and available counters, median, min, max, spread and spread_pct (100 × spread / median).

Before comparing medians, call `check_routing(pre, a3, post, max_delta=0)` on the three parsed matched results. It raises `ValueError` if any measured repeat's CPU miss range exceeds the tolerance. Exact agreement is the conservative default because no noise threshold was supplied. The CLI parses one arm only.

## Verification

Python 3.14.10, synthetic CPU fixtures only. Nine tests passed, zero failed. Both CLI checks passed (valid JSON and empty input rejected with exit 2).

```sh
python3 -B -m unittest -v
python3 -B bench_parser.py A3 <(python3 -B -c 'from test_bench_parser import OUT; print(OUT)') <(python3 -B -c 'from test_bench_parser import fixture; print(fixture("A3"))') | python3 -B -c 'import json,sys; a=json.load(sys.stdin); assert a["median"]==104.5 and len(a["repeats"])==8; print("CLI JSON OK")'
python3 -B bench_parser.py A3 /dev/null /dev/null
```

No builds, GPU, model, service operations or live logs. The caller must verify process status, command and profile identity, memory and GPU samples, quality gates, timing drift and reproducibility separately. No performance verdict.
