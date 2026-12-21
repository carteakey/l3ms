> Sanitized archive of `.local/nemochonk-recovery/performance-20261219/review/prefill-model-bracket-design-v3.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Wave 10 v3: exact-bench matched-control bracket design

Reviewer seat: `nemoprefill-design` · Performed 2026-12-20 (UTC)
Deliverable: `review/prefill-model-bracket-design-v3.md`
Supersedes: `review/prefill-model-bracket-design-v2.md` (not approved — cold-traffic forecast used assumed miss rates; HTTP exact-token construction unnecessary)
Constraints honored: read-only. No source edits, no builds, no binary execution, no GPU/model, no service changes, no commits, no dispatch. Only this report was written. No numeric traffic forecast — miss counters are measured, not predicted.

---

## 1. Benchmark path: `--bench` (exact token IDs, no HTTP)

The engine's `do_bench` (`nc_main.cpp:864-960`) already provides everything needed:

- **Exact token-ID prompts**: `make_prompt(pp_n)` builds a deterministic sequence (BOS + INST + repeated seed text + tail + INST_END) resized to exactly `pp_n` tokens. Same prompt bytes across all arms and repeats → identical MoE routing.
- **True cold prefill per repeat**: `eng.reset_state()` clears KV cache and all state; `eng.reset_stats()` clears counters. Each repeat is a fresh full prefill — no prefix cache, no `reuse_prefix`, no `prompt_n=delta_n` complications.
- **Direct timing**: `t0 → forward_tokens(prompt, pp_n) → t1`, then `pp_tps = pp_n / (t1-t0)`. No HTTP overhead, no network stack.
- **CLI**: `--bench --pp CSV --tg N --repeats N`. The bench-receipt patch (brief: `briefs/nemo-prefill-bench-receipt.md`) adds opt-in marker + miss/direct receipt lines after `t1` and before the post-prefill `reset_stats()`, gated on `NC_HTTP_MISS_STATS=1`.

**All HTTP-specific concerns from v2 (prefix cache, `cached_tokens`, `prompt_n == prompt_tokens`, unique prompt variants) are eliminated by construction.** The bench path never calls `reuse_prefix`.

### Prompt length choice: **pp2048**

| Factor | pp512 | pp2048 |
|---|---|---|
| PLAN.md context target | "start at 2,048 tokens" | **Matches** |
| Per-repeat wall time | ~0.75 s (at 750 t/s) | ~2.7 s (at 750 t/s) |
| 8 repeats + 2 warmup | ~7.5 s/arm | ~27 s/arm |
| 5-arm bracket total | ~40 s | ~135 s |
| Lookup count (tokens × 280) | 143,360 | 573,440 |
| Cold-miss sample size | Smaller | **4× larger** — better statistical power |

**Choice: pp2048.** It matches the PLAN.md context target, provides 4× the cold-miss samples for statistical power, and the full 5-arm bracket fits comfortably in one GPU window (~3–5 minutes including model load per arm). pp512 is rejected: the per-repeat time saving does not justify 4× fewer cold-miss samples. pp4096 is not considered initially — expansion only after a reproduced win at pp2048.

**Repeats**: `--repeats 10` = 2 discarded warmups + 8 measured. The first 2 repeats absorb clock ramp, PCIe link training, and expert-promotion warmup. 8 measured repeats exceed the PLAN.md minimum of 6.

**`--tg 1`**: One decode token after prefill. The prefill metric (`pp_tps`) is fully determined at `t1`; the decode token is required by the bench loop structure but contributes negligible time. No extended generation needed.

---

## 2. Arm table (5 arms, matched controls on both sides)

| # | Arm | Binary | Direct pin | Role |
|---|---|---|---|---|
| 1 | **Ref-start** | src-pre reference | N/A | Drift context (start) |
| 2 | **A2b′-pre** | Wave-10 candidate | UNSET | **Matched control (pre)** |
| 3 | **A3** | Wave-10 candidate (same binary) | **SET** | Mechanism |
| 4 | **A2b′-post** | Wave-10 candidate (same binary) | UNSET | **Matched control (post)** |
| 5 | **Ref-end** | src-pre reference | N/A | Drift context (end) |

**All arms**: `--cuda-graph 0 --chunk 128 --vram-reserve-gb 0.375 --cpu-threads 10 --promote 3 --ctx 2048`

**Common env** (all arms): `NC_RAW_MMAP_EXPERTS=1 NC_VRAM_TRIM=1 NC_DEVICE_ROUTE=1 NC_EVICT_DENSE_CACHE=1 NC_DECODE_PCIE_FRAC=0`

**A2b′/A3 additional env**: `NC_PIN_EXPERTS_GB=8 NC_PIN_MODE=alloc NC_PIN_RAM_FLOOR_GB=8 STRATA_PCIE_COLD_PREFILL=1 NC_GPU_RAW_CONVERT=1 NC_HTTP_MISS_STATS=1`

**A3 only**: adds `NC_PREFILL_DIRECT_PIN=1`

**Reference arms**: `NC_HTTP_MISS_STATS` unset (reference binary predates wave-10 counters; the miss-stats line format may differ). Reference arms provide drift context only.

### Binary identity

| Role | Path | SHA-256 |
|---|---|---|
| Reference (src-pre) | `vendor/strata-nemochonk-ab/src-pre/build-pre/strata-nemochonk` | `035dbdf0aa47933b3da06ff63af0bbc070ce3ecdad4173ef097b84a75a6a82e4` |
| Wave-10 candidate | `<L3MS_ROOT>-wt/nemochonk-prefill-port/build-prefill-direct/strata-nemochonk` | **Mark for preflight verification** — current build is `ac531967…` (post-counter-fix), but the bench-receipt patch will change it. Record the exact SHA at preflight; do not hardcode. |

The candidate SHA **will change** when the bench-receipt patch is applied. The harness must hash the binary at preflight and record it in every arm receipt. The teacher-forced gates must be run against the exact same SHA.

---

## 3. Exact command shape

```bash
# Per arm (example: A3):
<binary> --model <MEDIA_ROOT>/models/NemoChonk-Nano-95B-A7B-Preview-MXFP4_MOE-00001-of-00002.gguf \
  --bench --pp 2048 --tg 1 --repeats 10 \
  --ctx 2048 --chunk 128 --cuda-graph 0 \
  --vram-reserve-gb 0.375 --cpu-threads 10 --promote 3 \
  --expert-profile <private-per-arm-copy.eprof>
```

Environment per arm as specified in the arm table above. Each arm runs as a separate process (fresh model load per arm). The GPU lock (`/tmp/inference-hillclimb.lock`) is held for the entire bracket. Router must be inactive. Governor `performance` for the GPU window.

---

## 4. Repeat parsing, median/spread, warmup discard

### Output format

The bench prints a markdown table row per repeat:
```
| Base | 1 | 2048 | 1 | <pp_tps> | <tg_tps> | <hit%> | <promotes> |
```

The bench-receipt patch adds (when `NC_HTTP_MISS_STATS=1`), after `t1` and before the post-prefill `reset_stats()`:
- A marker line with exact `pp_n` and `rep` (e.g., `[nc-bench] pp=2048 rep=3`)
- `nc_miss_stats_line(eng.stats())` — prefill lookups/hits/misses
- `nc_prefill_direct_stats_line(eng.stats())` when `prefill_direct_armed()` (A3 only)

### Parsing rules

1. Parse the markdown table rows for `pp_tps` (column 5, `pp (tok/s)`).
2. Parse the `[nc-bench]` marker lines to associate receipt lines with the correct `(pp_n, rep)` pair.
3. **Warmup discard**: repeats 0 and 1 are discarded. Repeats 2–9 (8 repeats) are measured.
4. **Median and spread**: report median, min, max, spread (max−min), and spread% of `pp_tps` across the 8 measured repeats.
5. **Exact marker check**: every measured repeat must have exactly one `[nc-bench]` marker with the correct `pp_n` and `rep` index. Missing or duplicate markers invalidate the repeat.

---

## 5. Counter rules

### Control arms (A2b′-pre, A2b′-post, Ref-start, Ref-end)

- **No `[nc-prefill-direct-stats]` line may appear.** The line is armed-gated (`eng.prefill_direct_armed()`); with the direct pin unset, it is never emitted. Presence in any control arm **aborts the bracket** — the control is contaminated.
- `[nc-miss-stats]` lines (from `NC_HTTP_MISS_STATS=1`) **are expected** in A2b′ arms — they report prefill lookups/hits/misses for conservation checking.

### A3 (direct-on)

- **`[nc-prefill-direct-stats]` must be present with nonzero `direct_experts` and `direct_bytes`** in every measured repeat. Absence or zero **aborts the arm** — the direct path is inert.
- **Any direct-launch FAILED receipt aborts the arm immediately.** A failed launch means the slot holds garbage; the repeat's timing is invalid.

### Conservation check (actual definitions, not assumed equality)

The miss-stats line reports `lookups = vram_hits + peer_hits + cpu_misses + gpu_fetches` (the runtime invariant enforced in the decode harness). For the prefill bench path:

- `lookups` = total expert-token lookups during the prefill forward
- `vram_hits + peer_hits` = resident expert lookups (no transport needed)
- `cpu_misses + gpu_fetches` = cold misses (transport needed)

The direct-stats line reports `direct_experts + fallback_experts` = cold-path experts processed in covered layers. **Conservation requirement**: `direct_experts + fallback_experts` must be ≤ `cpu_misses + gpu_fetches` (the direct path only processes a subset of cold misses — those in arena-covered layers). It will NOT equal total cold misses because uncovered layers' cold misses use the CPU AVX2 path, not the cold-stage PCIe path.

**What invalidates an arm**: `direct_experts + fallback_experts > cpu_misses + gpu_fetches` (impossible — more direct-path work than total cold misses). Also invalidates: `direct_experts > 0` in a control arm, or `direct_experts == 0` in A3.

**What is NOT required**: equality between direct+fallback and total cold misses. The direct path only covers arena-eligible layers; uncovered layers route cold misses to CPU AVX2, which is outside the cold-stage loop entirely.

---

## 6. Profile rules

`NcEngine::unload()` flushes expert hit histograms to the active `--expert-profile` path on process exit. Therefore:

1. **Master frozen source is never passed as `--expert-profile` directly.** The master copy at `logs/results/nemochonk-20261218/nemochonk-calibrated.eprof` is read-only reference.
2. **Private per-arm copy**: before each arm, copy the master to `<arm_dir>/profile.eprof`. Record the initial SHA-256.
3. **Final hash recorded, not required to match**: after the arm exits, record the private copy's final SHA-256. It **will differ** from the initial hash (hit counts were flushed). This is expected and correct — the dispatch explicitly states not to falsely require byte-identical private copies.
4. **Master hash verified unchanged** after the full bracket: the master frozen source must be byte-identical before and after all arms. Any change aborts and invalidates the bracket.
5. **No cross-arm profile sharing**: each arm gets a fresh private copy from the master. No arm reads another arm's private copy.

---

## 7. RAM and I/O receipts

| Receipt | When | Threshold |
|---|---|---|
| MemAvailable before load | Arm start | ≥ 8 GiB (abort if below) |
| MemAvailable after load | After model load, before first repeat | ≥ 8 GiB |
| MemAvailable min during arm | Sampled every 0.5 s during repeats | ≥ 8 GiB (abort if below) |
| MemAvailable after arm | Arm exit | ≥ 8 GiB |
| `/proc/<pid>/io read_bytes` | Before/after load | Recorded (SSD spill verification) |
| GPU memory used | Before arm | ≤ 1 GiB (idle check) |

---

## 8. Gates (before any bracket arm)

| Gate | Requirement |
|---|---|
| **Bench-receipt patch** | Independent review GO + native tests PASS. The patch adds the `[nc-bench]` marker and receipt lines. **Not yet applied** at time of writing. |
| **Counter fix (B-1)** | Completed (task `task-019`). `reset_stats_mid_request()` preserves wave-10 counters across the mid-request reset. |
| **Native tests** | `nc_unit_test` PASS on the exact candidate binary SHA used in the bracket. Includes `test_prefill_direct_convert_matches_bounce` (direct == bounce == host, byte-exact). |
| **Teacher-forced default-off** | Exact-hash gate: candidate default-off vs src-pre reference, top-1 within noise allowance. Run against the exact candidate SHA. |
| **Teacher-forced mechanism** | Exact-hash gate: A2b′ vs A3 configuration, top-1 within noise allowance. Run against the exact candidate SHA. |

---

## 9. Acceptance rule

**A3 median `pp_tps` must exceed BOTH A2b′-pre and A2b′-post medians**, with all of:

1. Nonzero `direct_experts` in every A3 measured repeat's `[nc-prefill-direct-stats]`
2. Absence of `[nc-prefill-direct-stats]` in A2b′-pre, A2b′-post, Ref-start, Ref-end
3. No direct-launch FAILED receipt in any A3 repeat
4. Conservation: `direct_experts + fallback_experts ≤ cpu_misses + gpu_fetches` per repeat
5. A2b′-pre vs A2b′-post medians within drift (control stability check)
6. Teacher-forced mechanism gate passed on the exact candidate SHA
7. All RAM samples ≥ 8 GiB
8. Master profile hash unchanged after the bracket

**Reference arms (Ref-start, Ref-end) are drift context only.** They are a different binary and are NOT part of the acceptance comparison. Their purpose is to measure machine drift across the bracket window.

**Repeat rule**: Any win must be reproduced by re-running the entire 5-arm bracket in a fresh process. Only a reproduced win (both runs agree on direction) justifies expansion to pp4096 or 16 GiB.

---

## 10. Stop rules

| Condition | Action |
|---|---|
| A3 beats both A2b′ controls, all gates pass | Reproduced win candidate → fresh-process repeat of full bracket |
| A3 within drift of both A2b′ controls at 8 GiB | One escalation to **16 GiB** (`NC_PIN_EXPERTS_GB=16`), same 5-arm design, only if RAM receipts are safe (MemAvailable ≥ 8 GiB at all samples with the larger arena) |
| A3 within drift at 16 GiB | **Stop the line.** No further scaling. |
| MemAvailable < 8 GiB at any sample | **Abort immediately** |
| `[nc-prefill-direct-stats]` in any control arm | **Abort** — control contaminated |
| `[nc-prefill-direct-stats]` absent/zero in A3 | **Abort** — direct path inert |
| Direct-launch FAILED in A3 | **Abort arm** — invalid timing |
| Conservation violation (`direct+fallback > cpu_misses+gpu_fetches`) | **Abort arm** — counter logic error |
| Master profile hash changed | **Abort bracket** — profile contamination |
| Binary SHA drift at preflight | **Abort** — hash mismatch |
| A2b′-pre vs A2b′-post beyond drift | **Invalid bracket** — re-run |
| Bench-receipt patch not yet reviewed/passed | **Do not start** — blocking prerequisite |

**Hard limits**: No full ~45 GiB pin. Maximum arena 16 GiB. No serving promotion regardless of outcome. No commit or push.

---

## GO/NO-GO

**CONDITIONAL GO** — design is complete and correct. Blocked on:

1. **Bench-receipt patch** (`briefs/nemo-prefill-bench-receipt.md`): must be applied, pass independent review, and pass native tests. Not yet applied at time of writing.
2. **Native tests** on the post-bench-receipt binary.
3. **Teacher-forced default-off and mechanism gates** on the exact candidate SHA.

Once all three pass, the bracket is ready to run as specified. No numeric traffic forecast is made — the miss counters are measured by the bracket itself, not predicted.
