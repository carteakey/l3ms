> Sanitized archive of `.local/nemochonk-recovery/performance-20261219/review/prefill-model-bracket-design.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Wave 10: smallest powered matched-control model bracket design

Reviewer seat: `nemoprefill-design` (independent read-only experiment design) · Performed 2026-12-20 (UTC)
Deliverable: `review/prefill-model-bracket-design.md`
Constraints honored: read-only. No source edits, no builds, no binary execution, no GPU/model, no service changes, no commits, no dispatch. Only this report was written. No runtime numbers invented; all estimates labeled.

## Evidence base

- Probe runs: `receipts/nemo-prefill-probe/run{1,2}-{validation.json,console.log}` — two fresh-process runs, both exit 0, complete 5-size sweeps, 8 pairs/size, 209 validator checks passed per run
- Engine review: `review/prefill-direct-static.md` — B-1 (counter reset) and B-2 (arm confounds) blocking defects; A2b′ matched control specification
- Design review: `review/prefill-direct-design.md` — coverage arithmetic, 2 GiB NO-GO
- Probe reviews: `review/prefill-probe-static.md`, `review/prefill-probe-fix-static.md` — GO after fixes
- PLAN.md — constraints, current state, probe result summary
- Counter fix status: task `task-019` **in_progress** (B-1 not yet fixed at time of writing)

---

## Q1 — What exactly reproduced across the two probe runs?

### Reproduced (large-work regime, ≥256 MiB / 80+ experts)

| Size | Run 1 | Run 2 | Direct GB/s | Bounce GB/s | Verdict |
|---|---|---|---|---|---|
| 256 MiB / 80 experts | 11.060 vs 22.276 ms (2.01×) | 11.052 vs 22.706 ms (2.05×) | 24.18 / 24.19 | 12.00 / 11.78 | **REPRODUCED** |
| 1 GiB / 321 experts | 44.399 vs 97.502 ms (2.20×) | 44.454 vs 90.486 ms (2.04×) | 24.16 / 24.14 | 11.00 / 11.86 | **REPRODUCED** |

Direct raw-read throughput saturates at **~24.2 GB/s** (the PCIe Gen4 x16 ceiling, matching the 24.7-25.0 GB/s `cudaMemcpyAsync` H2D probe from PS.md RF6). Bounce full-path throughput is **~11-12 GB/s** — roughly half, because bounce does two passes over the data (host memcpy + H2D) while direct does one (kernel read from host). Every individual pair in both runs favored direct (all deltas negative).

### Not reproduced

| Size | Run 1 | Run 2 | Verdict |
|---|---|---|---|
| 64 MiB / 20 experts | 2.757 vs 5.605 ms (2.03×, 24.24 GB/s) | 10.339 vs 11.106 ms (1.07×, 6.47 GB/s) | **NOT REPRODUCED** — magnitude varied widely |
| 4 MiB / 1 expert | 1.25× | 1.41× | Direction repeats, magnitude unstable |
| 6.68 MB / 2 experts | 1.14× | 1.21× | Direction repeats, magnitude unstable |

### What this justifies

The mechanism is a reproduced **large-work win**: when processing 80+ experts sequentially, direct kernel reads from pinned host memory achieve PCIe saturation (~24.2 GB/s) while the bounce path achieves roughly half that. This justifies designing a matched-control model bracket **targeting the large-work regime** — meaning prompts and chunk configurations that generate enough cold-miss expert traffic per unit time to saturate the transport, not tiny working sets.

It does **not** justify claiming a win at small working sets (≤64 MiB), and it does **not** justify serving promotion. The probe used synthetic bytes, standalone per-expert guards, and no model load.

**Prerequisite**: the engine counter fix (B-1, task `task-019`, in_progress) must complete and pass independent review before any model arm. The probe result justifies fixing the blockers and designing the bracket; it does not skip them.

---

## Q2 — Coverage arithmetic for 2, 8, and 16 GiB layer-ordered arenas

### Geometry (source-verified, from `prefill-direct-design.md`)

| Parameter | Value |
|---|---|
| MoE layers | 28 |
| Experts per layer | 512 |
| raw_w1 = raw_w2 per expert | 1,671,168 B |
| One layer's w1 span | 855,638,016 B (~815.6 MiB) |
| One layer (w1+w2 spans) | **1,711,276,032 B (~1.594 GiB)** |
| All 28 layers | ~44.6 GiB |

Layer-ordered whole-span copying: spans copied in order (layer 0 w1, layer 0 w2, layer 1 w1, ...). Eligibility requires **both** spans of a layer fully copied.

### 2 GiB (2,147,483,648 B)

```
Layer 0: 1,711,276,032 B  → fits (cumulative: 1,711,276,032)
Layer 1: needs 855,638,016 more → 2,566,914,048 > 2,147,483,648 → partial → NOT eligible
```
**Result: 1/28 layers (3.6%)**, 1,711,276,032 B covered. Matches the actual receipt (`runs/20261219-185349/mech_c1/mech_c1.log:7`: `1/28 MoE layer(s) eligible`).

### 8 GiB (8,589,934,592 B)

```
Layers 0-4: 5 × 1,711,276,032 = 8,556,380,160 B  → fits (cumulative: 8,556,380,160)
Layer 5: needs 855,638,016 more → 9,412,018,176 > 8,589,934,592 → partial → NOT eligible
```
**Result: 5/28 layers (17.9%)**, 8,556,380,160 B covered (~8.0 GiB).

### 16 GiB (17,179,869,184 B)

```
Layers 0-9: 10 × 1,711,276,032 = 17,112,760,320 B  → fits (cumulative: 17,112,760,320)
Layer 10: needs 855,638,016 more → 17,968,398,336 > 17,179,869,184 → partial → NOT eligible
```
**Result: 10/28 layers (35.7%)**, 17,112,760,320 B covered (~15.9 GiB).

### Summary table

| Arena | Eligible layers | Covered bytes | % of 28 layers | % of 44.6 GiB |
|---|---|---|---|---|
| 2 GiB | 1/28 | 1.59 GiB | 3.6% | 3.6% |
| 8 GiB | 5/28 | 8.0 GiB | 17.9% | 17.9% |
| 16 GiB | 10/28 | 15.9 GiB | 35.7% | 35.7% |

---

## Q3 — Smallest starting arena and prompt/chunk configuration

### Recommendation: **8 GiB arena, pp2048, chunk=128**

### Reasoning

**Why not 2 GiB**: Proven underpowered (1/28 layers, 3.6% coverage — design review Q4). An end-to-end delta would be well below the ~0.5-6% drift measured in decode brackets.

**Why 8 GiB first, not 16 GiB**:

1. **Smallest arena covering multiple layers.** 8 GiB covers 5 full layers — enough to measure a coverage-dependent effect. 16 GiB doubles the RAM cost for 2× the coverage.

2. **RAM safety margin.** At 8 GiB pinned arena on this 61.63 GiB box with typical MemAvailable ~45-49 GiB (PLAN.md preflights: 43,183-49,502 MiB), post-load MemAvailable should remain well above the 8 GiB floor. At 16 GiB, the margin halves. The model's ~53 GB of GGUF shards are file-backed mmap (reclaimable under memory pressure); the arena is pinned (non-reclaimable). Starting at 8 GiB preserves the safety margin; 16 GiB is the escalation path, not the entry point.

3. **The probe win is per-expert transport, not arena-size-dependent.** The reproduced ~2× advantage (direct ~24.2 GB/s vs bounce ~11-12 GB/s) is a property of the transport mechanism (one pass vs two passes over the data), not of the total arena size. The arena size determines **coverage** (what fraction of experts can use the direct path), not the per-expert speedup. At 8 GiB covering 5 layers, any cold miss in those layers gets the full ~2× transport advantage.

4. **pp2048 places enough work in the large-work regime.** At pp2048 with chunk=128: 16 chunks, each T=128 ≥ cold_min_t=32 (cold stage activates). Total expert lookups: 2,048 × 10 = 20,480. Even if only 10% are cold misses in the 5 covered layers (~3,670 lookups in covered layers × 10% = ~367 cold misses × 3.34 MB = ~1.2 GB of direct-covered traffic per prefill), this is solidly in the reproduced large-work regime (≥256 MiB).

**Estimates labeled**: The 10% cold-miss rate is an assumption, not a measurement. Actual cold-miss rate depends on VRAM residency (expert profile, `--promote 3`, OMNI-V4 calibration). The probe's per-expert savings (~153 μs: direct 138 μs vs bounce 291 μs at 3,342,336 B/expert) are from synthetic-byte isolation; engine per-expert savings may differ due to metadata H2Ds and group kernel overhead shared by both paths.

### Prompt/chunk configuration

| Parameter | Value | Rationale |
|---|---|---|
| Prompt length | **pp2048** (exact) | PLAN.md: "start at 2,048 tokens." Large enough for many cold misses; small enough for fast iteration. |
| Chunk size | **128** (engine default from `best-config.json`) | T=128 ≥ cold_min_t=32 activates cold stage. Matches the configuration used in all prior brackets. |
| `NC_VRAM_TRIM` | **1** (match serving config) | cslots = clamp(16 MiB / 3,342,336, 4, 32) = 5. Smaller batches = more batches = more event overhead, but matches production. |
| `NC_DECODE_PCIE_FRAC` | **0** (pinned in all arms) | Engine review Q5: required for prefill-only isolation. Prevents decode-T cold misses from entering the cold path. |
| `STRATA_PCIE_COLD_PREFILL` | **1** in A2b′/A3 (matched) | Engine review Q4: both arms must have cold stage on at the same cold_min_t. |
| `NC_GPU_RAW_CONVERT` | **1** in A2b′/A3 (matched) | Engine review Q4: both arms must have the raw staging ring on. |
| CUDA graphs | **0** (`--cuda-graph 0`) | PLAN.md precedent for mechanism arms. CUDA graph compatibility is separate follow-up work. |

### RAM receipts required

- MemAvailable before load, after load, after first prefill, and minimum during each arm
- Arena bytes, covered layer count, per-layer eligibility from the load receipt
- The 8 GiB floor checked at every sample; any sample below 8 GiB aborts the arm

### What evidence would force a stop (not guess safely)

1. **MemAvailable < 8 GiB** at any sample during any arm → abort immediately
2. **Zero direct counters** in A3 after the counter fix → the direct path is inert; stop and diagnose
3. **A3 − A2b′ within drift** (both fresh controls agree) at 8 GiB → escalate to 16 GiB ONCE; if 16 GiB also within drift, **stop the line** — do not scale further
4. **Parity failure** (direct ≠ bounce output) → stop; the mechanism is incorrect
5. **Counter fix (B-1) not yet merged and reviewed** → do not start any arm

---

## Q4 — Minimal arm list with A2b′ matched control

### Arm list (4 arms, minimal)

| Arm | Binary | Environment | Purpose |
|---|---|---|---|
| **A1** | Reference (fix2, no wave-10) | `NC_RAW_MMAP_EXPERTS=1 NC_GPU_RAW_CONVERT=1 NC_VRAM_TRIM=1 NC_DEVICE_ROUTE=1 NC_EVICT_DENSE_CACHE=1` + serving args | Fresh control. Historical labels unreliable (PLAN.md). |
| **A2b′** | Candidate (fix2 + wave-10) | A1 env + `NC_PIN_EXPERTS_GB=8 NC_PIN_MODE=alloc NC_PIN_RAM_FLOOR_GB=8 STRATA_PCIE_COLD_PREFILL=1 NC_DECODE_PCIE_FRAC=0`, direct pin **UNSET** | **Matched control**: same arena, cold stage on, raw ring on, promotion path identical. Isolates everything-except-direct-reads. |
| **A3** | Candidate (fix2 + wave-10) | **A2b′ + `NC_PREFILL_DIRECT_PIN=1`** | Full mechanism. A3−A2b′ isolates exactly one variable: covered experts convert via direct arena reads vs pinned-slot bounce. |
| **A4** | Reference (fix2, no wave-10) | Same as A1 | Drift bracket (A1–A4). |

### Why A2b′ and not the original A2b

The engine review (Q4/B-2) proved the original A2b control (arena on, cold stage off, direct off) confounds two variables:
1. **Forced cold stage** moves cold misses from CPU compute (`plan.cpu_groups`) to GPU compute (`plan.cold_pcie`) in A3 but not in the control
2. **Eager ring ensure** latches `gpu_raw_convert` on, switching the uncovered-expert fallback and LRU-promotion path

A2b′ eliminates both confounds: both A2b′ and A3 have cold stage on at cold_min_t=32, the raw staging ring on, the arena resident, and identical promotion paths. The only difference is `NC_PREFILL_DIRECT_PIN=1`.

### Is a separate candidate default-off performance arm (A2) necessary?

**No.** Three reasons:

1. **Correctness inertness** is already proven by the exact-hash teacher-forced gate (required before any bracket per PLAN.md) and confirmed statically by the engine review (Q1: default-off is inert for control flow, allocations, stats).
2. **Performance baseline** is already provided by A1 (reference binary). A2 (candidate default-off) would measure the inertness overhead of the wave-10 code changes, but the engine review found only "one extra pure predicate evaluation per cold batch" — negligible and not the variable being tested.
3. **Arm economy**: each arm costs a model load (~10s) plus measurement time. A2 adds cost without isolating any variable relevant to the direct-read question.

If the supervisor wants defense-in-depth on inertness, A2 can be added as a diagnostic, but it is not required for the experiment's validity.

---

## Q5 — Sample counts, gates, counters, and acceptance rules

### Sample counts

| Parameter | Value | Rationale |
|---|---|---|
| Warmup probes | 6 | PLAN.md precedent (`TG_WARMUP=6`) |
| Measured probes | 8 per arm | Minimum 6 (PLAN.md); 8 matches the probe design; gives median + spread |
| Prompt | pp2048 exact | Exact token count checked per probe |
| Completion tokens | Exact count with `finish=length` | PLAN.md validator requirement |

### Exact token-count checks

- Every measured probe must produce the exact expected completion token count with `finish=length`
- Any early-EOS, token-count mismatch, or `finish=stop` invalidates the probe (PLAN.md abort rules)

### Output/parity gates

1. **Teacher-forced default-off gate** (exact-hash, before any bracket): candidate default-off vs reference, within the documented noise allowance. Required by PLAN.md.
2. **Teacher-forced mechanism gate** (A2b′ vs A3): top-1 parity within the binomial standard error. Required before accepting any speed win.
3. **Byte-exact OCP parity**: already proven by the native test (`test_prefill_direct_convert_matches_bounce`, PASS per PLAN.md). No additional runtime parity gate needed for the bracket itself.

### Direct/fallback counter requirements (after B-1 fix)

- A3 must emit `[nc-prefill-direct-stats]` with **nonzero** `direct_experts` and `direct_bytes` — proves actual direct work executed
- A2b′ must emit **zero** direct counters (direct pin unset) — proves the control is clean
- `direct_experts + fallback_experts` should account for all cold-path experts in covered layers
- Counter evidence is **required** for accepting any win; speed alone is insufficient (PLAN.md)

### Frozen profiles

- Per-arm `.eprof` copy, frozen before each arm
- SHA-256 recorded before and after each arm
- Any hash drift aborts the arm

### CUDA-graph setting

- `--cuda-graph 0` for all mechanism arms (A2b′, A3)
- A1/A4 (reference) use the serving default (`--cuda-graph 1` from `best-config.json`)
- Rationale: PLAN.md precedent — mechanism arms run with graphs off; graph compatibility is separate follow-up

### Acceptance rules

1. **Direct must beat BOTH matched controls**: A3 < A2b′ AND A3 < A4 (lower prefill time = better). Beating only one is insufficient.
2. **A single surprising win is not enough**: any win must reproduce in a fresh process (re-run the same bracket) before any larger arena or pp4096 expansion is designed.
3. **Counter evidence required**: nonzero direct counters in A3, zero in A2b′.
4. **Teacher-forced mechanism gate must pass**: top-1 parity within noise allowance.
5. **All abort rules from PLAN.md apply**: router active, second GPU client, hash drift, RAM below floor, token-count mismatch, output divergence, missing receipts.

### Repeat rule

If A3 shows a win vs both controls: re-run the identical 4-arm bracket in a fresh process. Only a reproduced win (both runs agree on direction, magnitude within 2×) justifies expanding to pp4096 or a larger arena.

---

## Q6 — GO/NO-GO

### Verdict: **CONDITIONAL GO** — design is sound; blocked on counter fix (B-1) completion and independent review.

### Blocking requirements (must all be satisfied before any arm)

1. **B-1 counter fix merged and independently reviewed** (task `task-019`, in_progress). The HTTP mid-request `reset_stats()` must preserve the four wave-10 counters so the request-end receipt reports actual prefill direct work. Without this, A3's counters read zero and the experiment is uninterpretable.
2. **B-1 fix passes native tests** including the new reset/emission flow test (per the counter-fix brief item 2).
3. **Exact-hash teacher-forced default-off gate passes** on the post-counter-fix binary.
4. **A2b′ matched control used** (not the original A2b). The arm specification in Q4 is mandatory.
5. **MemAvailable ≥ 8 GiB** verified before load and at every sample during every arm.
6. **8 GiB arena starting point** — do not start at 2 GiB (proven underpowered) or 16 GiB (unnecessary RAM risk for first attempt).

### First stop condition

**If A3 − A2b′ is within drift at 8 GiB** (both fresh controls A1/A4 agree, counter evidence shows direct work executed, parity gates pass): escalate to 16 GiB ONCE. If 16 GiB also shows no reproducible win above drift, **stop the line** — the mechanism does not produce a detectable end-to-end prefill improvement at any RAM-safe coverage level on this box. Do not scale beyond 16 GiB. Do not import the decode neutrality result; this is a prefill-specific measurement.

### What this design does not authorize

- No serving promotion regardless of outcome (PLAN.md)
- No pp4096 expansion until a reproduced win at pp2048 with full counter and parity evidence
- No CUDA graph compatibility work in this bracket
- No arena scaling beyond 16 GiB
- No commit or push of any experimental configuration
