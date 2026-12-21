> Sanitized archive of `.local/nemochonk-recovery/performance-20261219/review/prefill-bench-final-static.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Wave 10 final static review: bench receipts + exact-bench bracket (design v3)

Reviewer seat: `nemoprefill-review` · Performed 2026-12-20 (UTC)
Deliverable: `review/prefill-bench-final-static.md`
Constraints honored: read-only. No edits except this report, no builds, no binary execution, no GPU/model, no service changes, no commits, no dispatch. All claims verified against actual source. No performance claims made.

## Citation convention

- `M:L` = `<L3MS_ROOT>-wt/nemochonk-prefill-port/engine/src/nemochonk/nc_main.cpp` (current, post-bench-receipt)
- `E:L` = `nc_engine.cu`; `S:L` = `nc_http_server.hpp`; `H:L` = `nc_engine.hpp`; `T:L` = `nc_unit_test.cpp` (same worktree)
- `V3` = `review/prefill-model-bracket-design-v3.md`

## Q1 — Hashes, three-patch composition, bench helper review

**Provenance: PASS. Bench increment: sound, with one parsing-relevant note (Q3).**

- All four SHA-256 values match the dispatch: bench increment `9a2cff63…162b`, full-vs-fix2 `dad0833d…1293`, engine `36abc9cf…d0f5a`, unit `815bef23…2097`. Binaries hashed, not executed.
- **Three-patch composition verified byte-for-byte independently**: fix2 base files (5 files incl. `nc_main.cpp`) + `nemo-prefill-direct-incremental.patch` (`a5762903…`) + `wave10-counter-fix-increment.patch` (`f82e401a…`) + `wave10-bench-receipt-increment.patch` reproduces the current tree exactly on all 5 files. Base worktree `nemochonk-decode-port` unchanged (HEAD `545158e`, diff SHA `da1adda3…` = original dispatch value). Exactly 5 files differ between worktrees.
- **Emission point** (M:928-935): inside the prefill repeat loop, after `t1` and the `pp_tps` math (M:915-917), before the post-prefill `eng.reset_stats()` (M:936) and `tg0` (M:937). Receipt I/O is outside the measured `t0→t1` interval and outside `tg0→tg1`; it adds wall time only between phases (builder-disclosed; the required `--bench` smoke must confirm rates unchanged with receipts on vs off). Receipts-on is matched between A2b′ and A3 (both set `NC_HTTP_MISS_STATS=1` per V3), so I/O perturbation is controlled inside the acceptance comparison; reference arms run receipts-off, which is acceptable because they are drift context only.
- **Env gating**: `bench_miss_stats_on` computed once from the existing `http_detail::nc_miss_stats_env_on()` (M:868; helper reads `NC_HTTP_MISS_STATS`, S:641-645). With it unset the helper returns an empty vector and nothing is emitted — zero new I/O, default-off behavior unchanged. The HTTP request-end path (`nc_http_end_request`) is untouched by this increment.
- **Helper** `nc_bench_prefill_receipt_lines` (S:685-699): pure, reuses `nc_miss_stats_line` / `nc_prefill_direct_stats_line` (no second format); marker `[nc-bench-prefill] pp_n=%d rep=%d`; direct line included only when `direct_armed`. Additive only (+80/−0 across 3 files).
- **CPU test** `test_bench_prefill_receipt_lines` (T:3606-3648, registered T:3870): gate-off → empty (both armed values); gate-on + not armed → exactly 2 lines (marker + miss-stats), no direct line; gate-on + armed → 3 lines; exact full-string equalities — I verified the expected `[nc-miss-stats]` and `[nc-prefill-direct-stats]` strings character-by-character against the actual format functions; marker distinctness per pp_n and per rep. No false-pass structure. **Added but not run** — supervisor native suite must run on the new binary.

## Q2 — V3 command vs `do_bench`: the pp2048 row is skipped at `--ctx 2048`

**Confirmed blocking defect in V3's exact command.**

- `do_bench` skips any pp length where `pp_n + bench_tg > opts.max_ctx` (M:903-906, receipt `[bench] skipping pp=%d + tg=%d > ctx=%d`). V3 specifies `--pp 2048 --tg 1 --ctx 2048`: 2048 + 1 = 2049 > 2048 → **the pp2048 block is skipped entirely — no table rows, no markers, nothing measured.** The bracket as written measures nothing.
- **Minimum corrected context: `max_ctx ≥ pp_n + bench_tg` = 2049.**
- **Concrete recommendation: `--ctx 2176`** (17 × 128, chunk-aligned) — minimal VRAM delta over 2048, keeps the PLAN.md ~2048-token workload shape, gives 127 tokens of headroom. Alternative `--ctx 4096` only if load receipts confirm KV-cache VRAM headroom on the 12 GB card.
- **Tradeoff labeled**: KV-cache VRAM scales with `max_ctx`; a larger ctx reduces expert-slot headroom (fewer VRAM-resident experts → more cold misses → more cold-PCIe traffic). All arms must use the identical ctx (intra-bracket comparability preserved); cross-bracket comparability with any prior `--ctx 2048` runs is broken by the fix itself — but note those prior runs would also have been skipped at pp2048+tg≥1, so no valid prior pp2048@ctx2048 data exists to compare against.
- **MTP must stay off** (V3's command already omits all `--mtp*` flags; verified `opts.load_mtp` is set only by `--mtp`/`--mtp-dir`/`--mtp-gguf`, M:625-627): with MTP/lookup on, `step_mtp_greedy` can overshoot `bench_tg` within one step and the ctx guard no longer bounds positions exactly. Keep MTP off for this bracket.
- Other command options verified against the parser: `--chunk`→`max_chunk` (M:597), `--promote`→`promote_thresh` (M:616), `--cuda-graph 0` (M:629), `--cpu-threads` (M:619), `--vram-reserve-gb` (M:599), `--repeats`→`bench_repeats` (M:642, default 1). Model shards exist on disk (2 × GGUF, 31 GB + 22 GB); the loader auto-discovers sibling shards (`shard_paths()`, M:183) and prior mech_c1 runs used this exact path.

## Q3 — Marker spelling, parsing rule, repeat-to-row association

**V3's `[nc-bench] pp=2048 rep=3` spelling is wrong; the implemented marker is `[nc-bench-prefill] pp_n=<n> rep=<r>`.**

Exact parsing rule for the harness:
1. Capture **stderr and stdout separately** (markers/receipts go to stderr via `fprintf`+`fflush`, M:928-934; table rows go to stdout via `printf`+`fflush`, M:~975-981). Do not rely on merged-stream interleaving.
2. Marker regex on stderr: `^\[nc-bench-prefill\] pp_n=(\d+) rep=(\d+)$`. `rep` is **0-based** (`for (int rep = 0; rep < bench_repeats; ++rep)`, M:908). Immediately following lines on stderr: exactly one `[nc-miss-stats] …` line, then optionally one `[nc-prefill-direct-stats] …` line (present iff the engine armed the direct path — A3 only).
3. **Repeat-to-row association is positional**: the table row carries no rep index. Within each pp_n block, the r-th table row on stdout (0-based) corresponds to marker `rep=r`. Per rep, the stderr marker block is emitted before that rep's stdout row (marker after prefill `t1`; row after the decode loop).
4. **Warmup discard is harness-side** — `do_bench` prints a row for every rep including 0 and 1 (no built-in discard). For `--repeats 10`: discard reps 0-1, measure reps 2-9 (8 measured) — V3's rule is correct but must be implemented positionally as above.
5. **Reference arms (receipts off / predating wave-10)**: no markers exist; associate rows positionally only (r-th row = rep r). V3 correctly runs reference arms with `NC_HTTP_MISS_STATS` unset.
6. Every measured repeat must have exactly one marker with the correct `pp_n`/`rep`; missing or duplicate markers invalidate the repeat (V3 rule 5, kept).
7. **Do not use the table row's `VRAM Hit%` / `Promotes` columns for prefill conservation**: those are computed from `eng.stats()` AFTER the post-prefill `eng.reset_stats()` (M:936) and the decode loop — they are decode-phase values. Prefill counters exist only in the stderr receipt lines.

## Q4 — Counter conservation re-derived from actual dispatch code (matched config)

**V3's CPU-AVX2 claim is rejected for the matched config; the valid conservation check is an inequality between different units, plus new cross-arm checks.**

Derived from source (matched config: `STRATA_PCIE_COLD_PREFILL=1`, `NC_GPU_RAW_CONVERT=1`, frac=0, T=128 chunks, single GPU, no decode-overlap → `gpu_fetches=0`, `peer_hits=0`):

- Dispatch has two paths selected by `plan.use_grouped_gpu = (T > 1)` (E:3589). Prefill chunks (T=128) take the grouped path (E:3740+); the T=1 decode token takes the ungrouped path (E:3609+), which routes cold misses straight to `cpu_groups` (E:3705-3716) — irrelevant to prefill receipts.
- **Bucket fill (E:3760-3800)**: every cold lookup increments `cpu_expert_misses` (E:3794) and lands in `cpu_buckets[e]` — **before** any routing decision. So `cpu_expert_misses` = ALL cold lookups (token-expert pairs), in lookups units.
- **Routing (E:3931-3945)**: `cpu_buckets[e]` → `plan.cold_pcie` (bucket moved, E:3943) iff `use_pcie_cold && flag && fmt∈{MXFP4,KQUANT}` (E:3881-3885, E:3931-3933); otherwise → `plan.cpu_groups` (CPU AVX2). **`use_pcie_cold` does not depend on arena coverage** — with cold stage forced on at `cold_min_t=32` and T=128 ≥ 32, covered AND uncovered MXFP4 layers alike route cold misses into the cold-PCIe loop.
- **Cold loop (E:4231-4281)**: each `cold_pcie` entry (one expert per chunk per layer, carrying ≥1 lookups) increments exactly one counter when armed: direct on launch success (E:4266-4268), fallback otherwise (E:4273, E:4279); a failed direct launch increments neither (FAILED receipt, E:4261-4265). In A2b′ (pin unset) the engine is not armed: fallback counters are not incremented and no direct line is emitted at all.

**Consequences:**
1. **V3's claim "uncovered layers route cold misses to CPU AVX2, outside the cold-stage loop entirely" is WRONG in the matched config.** Uncovered layers' cold misses enter the cold loop and are processed via the GPU bounce (`NC_GPU_RAW_CONVERT=1` → `upload_expert_raw_async`), counted as `fallback_experts` in A3. CPU AVX2 (`cpu_groups`) receives only layer-chunks where `use_pcie_cold` is false: `pinned_mxfp4_no_host` layers, non-MXFP4/KQUANT formats, T < `cold_min_t`, or zero cold slots — none expected for this model at pp2048/chunk 128, but treat any shortfall as investigate-not-assert.
2. **Units differ**: `direct_experts + fallback_experts` counts cold_pcie **entries** (expert-chunk-layer tuples); `cpu_expert_misses` counts **lookups**. Each entry carries ≥1 lookup, so the strongest valid relationship is: `direct_experts + fallback_experts = C − failed_launches ≤ cpu_expert_misses` (with the FAILED-abort guard, `= C ≤ cpu_expert_misses`). V3's inequality direction is valid but weak; **equality is invalid** and must not be required.
3. **Harness must check**: (a) A3: `direct_experts > 0` every measured repeat; (b) A3: `direct_experts + fallback_experts ≤ cpu_expert_misses` per repeat (conservation bound); (c) no `[nc-prefill-direct-stats]` line in A2b′-pre/post or reference arms; (d) any FAILED receipt aborts the arm; (e) **new — routing identity across arms**: `cpu_expert_misses` in A3 vs A2b′-pre/post must agree within run-to-run noise (same deterministic prompt ⇒ same routing); material divergence invalidates the pp_tps comparison before any acceptance judgment; (f) **new — attribution sanity**: at 8 GiB only ~5 of 28 layers are arena-covered, so `direct_experts` should be a minority of `direct+fallback`; if `direct_experts ≥ fallback_experts` at 8 GiB, investigate counter attribution before trusting the arm.
4. **What requires investigation rather than blind equality**: any repeat where `direct+fallback` drops materially vs other repeats (routing change or failed launches), any `cpu_misses` divergence across arms, any nonzero `cpu_groups` evidence (visible only indirectly — via `cpu_misses` growing while `direct+fallback` stays flat).

## Q5 — Warmup/repeat parsing, profile flush, identity, RAM guards, acceptance

- **Warmup/repeats**: covered in Q3 — V3's discard rule is correct but harness-side and positional; rep is 0-based.
- **Profile flush rules: verified correct.** `unload()` calls `flush_expert_profile()` first (E:4536-4537); flush writes to `eprof_save_path` if `NC_EPROF_SAVE` is set, else to the `--expert-profile` path (E:4498-4501, E:5668-5673); it reads the existing file, merges with decay (`dst*7/8 + h`), and rewrites only if any new hits (E:4502-4526). `profile_hits` increments on every lookup (E:3629, E:3767), so the private copy's hash WILL change — V3 rules 1-5 are correct. **Additions**: (a) always pass `--expert-profile` explicitly — the default `auto` resolves to a `.eprof` next to the model on shared storage (E:1260-1268), which must never be written by a bench arm; (b) verify `NC_EPROF_SAVE` is unset in every arm (or points at the private copy); (c) master-hash-unchanged check after the bracket stays mandatory.
- **Reference/candidate identity: verified.** Reference binary exists at the V3 path with SHA-256 `035dbdf0…82e4` matching V3's table. Candidate SHA is now `36abc9cf…d0f5a` (post-bench-receipt); V3's instruction to hash at preflight and record per arm (not hardcode) is correct and must be followed; teacher-forced gates must run against that exact SHA.
- **RAM guards: mostly sound; one addition required.** The alloc-mode clamp (E:2873-2881) needs `MemAvailable ≥ arena + floor` to avoid clamping: an 8 GiB arena with the 8 GiB floor requires **≥ 16 GiB** MemAvailable at load (16 GiB escalation requires ≥ 24 GiB). V3's ≥ 8 GiB sampling threshold is the floor guard, not the clamp guard. **Harness must additionally verify from load receipts that no clamp occurred** (no `alloc mode clamped` line; ARMED receipt shows `arena=8.00 GiB`) — a clamped arena silently shrinks coverage and invalidates the arm's interpretation. GPU-idle ≤ 1 GiB and `/proc/<pid>/io` recording are sound.
- **Acceptance vs matched pre/post controls**: sound as specified (A3 median > both A2b′ medians; pre-vs-post within drift; fresh-process reproduction of any win). Add the Q4(e) routing-identity check as a precondition to any acceptance judgment, and the Q2 ctx fix as a precondition to running at all.
- **Remaining issues that would invalidate the bracket if unaddressed**: (1) the ctx skip (Q2) — blocking; (2) marker spelling/parsing (Q3) — blocking for the harness; (3) the counter-rule corrections (Q4) — blocking for acceptance validity; (4) the no-clamp receipt check (above); (5) **the bounded direct-converter bandwidth/parity probe is absent from V3's gate table** — per the prior reviews it remains the standing gate for any full-model bracket (it determines whether direct arena reads are bandwidth-competitive with the ~25 GB/s H2D ceiling; without it, an 8 GiB / ~5-of-28-layer bracket may be uninterpretable even if executed perfectly). Either run the probe first or record an explicit supervisor waiver with reasoning; (6) the required real `--bench` smoke (builder's own list) before the bracket.

## Q6 — Verdicts

| Gate | Verdict |
|---|---|
| Supervisor native tests on the new unit binary (`815bef23…2097`) | **GO** — increment is purely additive, the new CPU test is sound, all previously reviewed code is byte-identical (composition-verified); run the full suite on this exact binary including the GPU parity test |
| Bracket implementation | **CONDITIONAL GO** — after the blocking corrections: (1) ctx ≥ 2049 (recommend `--ctx 2176`, MTP off); (2) harness implements the Q3 marker/parsing rules with the `[nc-bench-prefill]` spelling; (3) acceptance uses the Q4 counter rules (inequality + routing-identity + attribution sanity, no equality); (4) no-clamp receipt check added; (5) native tests PASS on the exact candidate SHA; (6) `--bench` smoke PASS; (7) teacher-forced default-off and mechanism gates PASS on the exact SHA; (8) bandwidth/parity probe run or explicitly waived by the supervisor |

---

## Harness addendum (implement without another design round)

**Command context (per arm, all arms identical except env):** `<binary> --model <MEDIA_ROOT>/models/NemoChonk-Nano-95B-A7B-Preview-MXFP4_MOE-00001-of-00002.gguf --bench --pp 2048 --tg 1 --repeats 10 --ctx 2176 --chunk 128 --cuda-graph 0 --vram-reserve-gb 0.375 --cpu-threads 10 --promote 3 --expert-profile <arm_dir>/profile.eprof` — no `--mtp*` flags. Common env: `NC_RAW_MMAP_EXPERTS=1 NC_VRAM_TRIM=1 NC_DEVICE_ROUTE=1 NC_EVICT_DENSE_CACHE=1 NC_DECODE_PCIE_FRAC=0`. A2b′/A3 add: `NC_PIN_EXPERTS_GB=8 NC_PIN_MODE=alloc NC_PIN_RAM_FLOOR_GB=8 STRATA_PCIE_COLD_PREFILL=1 NC_GPU_RAW_CONVERT=1 NC_HTTP_MISS_STATS=1`. A3 adds only `NC_PREFILL_DIRECT_PIN=1`. Reference arms: `NC_HTTP_MISS_STATS` unset. `NC_EPROF_SAVE` unset everywhere. Fresh private profile copy per arm from the master; master hash verified unchanged after the bracket.

**Marker spelling and parsing:** stderr marker `^[nc-bench-prefill] pp_n=<n> rep=<r>$` (rep 0-based), followed by one `[nc-miss-stats] …` line and, only in A3, one `[nc-prefill-direct-stats] …` line. Table rows on stdout carry no rep — associate positionally (r-th row in a pp_n block = rep r). Discard reps 0-1; measure reps 2-9. Reference arms: positional rows only, no markers. Never use the table's VRAM Hit%/Promotes columns for prefill counters (they are decode-phase).

**Counter rules:** A3 requires `direct_experts > 0` every measured repeat and `direct_experts + fallback_experts ≤ cpu_expert_misses` per repeat (entries ≤ lookups; equality is NOT required and NOT valid). No direct line in any control arm. Any `direct converter launch FAILED` receipt aborts the arm. `cpu_expert_misses` must agree across A3/A2b′-pre/A2b′-post within noise (routing identity) before any pp_tps comparison. At 8 GiB, `direct_experts` should be a minority of `direct+fallback` (~5 of 28 layers covered); `direct ≥ fallback` triggers investigation. Verify from load receipts: no RAM-floor clamp (arena = requested GiB; needs MemAvailable ≥ 16 GiB at load for 8 GiB arena + 8 GiB floor; ≥ 24 GiB for the 16 GiB escalation), MemAvailable ≥ 8 GiB at all samples, GPU idle ≤ 1 GiB before each arm.

**Acceptance:** A3 median pp_tps > both A2b′-pre and A2b′-post medians, pre-vs-post within drift, all counter rules above green, teacher-forced mechanism gate passed on the exact candidate SHA, master profile hash unchanged; any win must reproduce in a fresh-process re-run of the full 5-arm bracket before expansion to pp4096 or 16 GiB. Reference arms are drift context only. Hard limits unchanged: max arena 16 GiB, no ~45 GiB pin, no serving promotion, no commit/push.
