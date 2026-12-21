> Sanitized archive of `.local/nemochonk-recovery/performance-20261219/review/prefill-model-bracket-design-v2.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Wave 10 v2: corrected powered bracket design

Reviewer seat: `nemoprefill-design` · Performed 2026-12-20 (UTC)
Deliverable: `review/prefill-model-bracket-design-v2.md`
Supersedes: `review/prefill-model-bracket-design.md` (v1, rejected — arithmetic and control errors)
Constraints honored: read-only. No source edits, no builds, no binary execution, no GPU/model, no service changes, no commits, no dispatch. Only this report was written.

---

## 1. Corrected MoE lookup math

### v1 error

v1 stated "total expert lookups = tokens × K" (e.g., 2,048 × 10 = 20,480). This is wrong by a factor of 28.

### Correct math

Each token routes to **top-K = 10 experts at every one of the 28 MoE layers**. Total expert-token lookups:

```
Total lookups = tokens × 28 layers × 10 experts/token = tokens × 280
```

| Prompt | Total lookups | Selections per layer | Distinct experts/layer (cap 512) | Avg reuse/expert |
|---|---|---|---|---|
| pp512 | 512 × 280 = **143,360** | 512 × 10 = 5,120 | ≤ 512 | ~10× |
| pp2048 | 2,048 × 280 = **573,440** | 2,048 × 10 = 20,480 | ≤ 512 | ~40× |

**Distinct experts are capped at 512 per layer.** With 5,120–20,480 selections per layer across only 512 distinct experts, there is massive reuse (10–40× average). The routing distribution is non-uniform — some experts are far more popular than others.

**VRAM residency and cold misses**: A lookup is a "cold miss" when the selected expert is not resident in a VRAM slot (and not on the peer GPU). The miss rate depends on VRAM slot count, the expert profile, and routing distribution. **Assumption (labeled, not measured)**: prefill-chunk miss rate is 30–70%. Decode-bracket hit rates were 65–76% (`hit=65.0%` etc. in mech_c1.log), but those are T=1 decode rates; prefill-chunk (T=128) hit rates are unmeasured and expected to be lower (larger working set per chunk).

**Reuse across chunks**: The engine processes the prompt in chunks of 128 tokens. Experts touched in earlier chunks may be VRAM-resident (via LRU promotion) when later chunks need them, reducing cold misses in later chunks. The prefix-checkpoint mechanism may also cache KV state across requests. **Assumption (labeled)**: first-chunk cold-miss rate is highest; later chunks benefit from promotion and reuse. The net effect reduces total cold misses below the naive `lookups × miss_rate` estimate.

### Corrected covered-traffic arithmetic

| Arena | Covered layers | Coverage % | pp2048 lookups in covered layers | Direct-eligible cold misses (30–70% miss) |
|---|---|---|---|---|
| 2 GiB | 1/28 | 3.6% | 573,440 × 0.036 = 20,600 | ~6,200–14,400 |
| 8 GiB | 5/28 | 17.9% | 573,440 × 0.179 = 102,400 | ~30,700–71,700 |
| 16 GiB | 10/28 | 35.7% | 573,440 × 0.357 = 204,800 | ~61,400–143,400 |

At pp512, all figures are 4× smaller (143,360 total lookups).

**Detectability assessment (labeled estimates)**: The probe measured ~153 μs/expert transport savings in isolation (direct 138 μs vs bounce 291 μs per 3,342,336 B). In the engine, copy-stream overlap with compute reduces the end-to-end per-miss savings — the true value is unknown and is what the bracket measures. For detection above the ~0.5–6% drift band:

- **8 GiB at pp2048**: ~30,700–71,700 direct-eligible cold misses. Even at a conservative 10 μs/miss end-to-end savings: 0.3–0.7 s. Against a ~3 s pp2048 prefill (750 t/s target), that is 10–23% — comfortably above drift.
- **8 GiB at pp512**: ~7,700–17,900 direct-eligible cold misses. At 10 μs/miss: 0.08–0.18 s against ~0.75 s prefill = 10–23% — also above drift in percentage terms, but the absolute delta (80–180 ms) is smaller and more sensitive to per-probe noise.
- **2 GiB at pp2048**: ~6,200–14,400 direct-eligible cold misses. At 10 μs/miss: 0.06–0.14 s = 2–5% — marginal against the 0.5–6% drift band.

**Conclusion**: 8 GiB is the smallest arena with comfortable detection margin. pp2048 is preferred over pp512 for 4× the absolute delta and better signal-to-noise, at 4× the per-probe cost. pp512 remains acceptable if bracket wall-time is constrained.

---

## 2. Corrected arm list — matched controls on both sides

### v1 error

v1 had 4 arms (A1/A2b′/A3/A4) with only one matched control (A2b′) before A3, and incorrectly called A4 (reference repeat) a "matched control." A4 is a different binary — it is drift context, not a matched control.

### Corrected 5-arm list

| # | Arm | Binary | Environment | Role |
|---|---|---|---|---|
| 1 | **Ref-start** | Reference (src-pre) | Serving env, `--cuda-graph 0` | Drift context (start) |
| 2 | **A2b′-pre** | Wave-10 candidate | `NC_RAW_MMAP_EXPERTS=1 NC_PIN_EXPERTS_GB=8 NC_PIN_MODE=alloc NC_PIN_RAM_FLOOR_GB=8 STRATA_PCIE_COLD_PREFILL=1 NC_GPU_RAW_CONVERT=1 NC_VRAM_TRIM=1 NC_DECODE_PCIE_FRAC=0 NC_DEVICE_ROUTE=1 NC_EVICT_DENSE_CACHE=1`, direct pin **UNSET**, `--cuda-graph 0` | **Matched control (pre)** — same arena, cold stage, raw ring as A3 |
| 3 | **A3** | Wave-10 candidate | **A2b′-pre env + `NC_PREFILL_DIRECT_PIN=1`**, `--cuda-graph 0` | Mechanism — only variable vs A2b′ is the direct pin |
| 4 | **A2b′-post** | Wave-10 candidate | Identical to A2b′-pre | **Matched control (post)** — drift check on the control itself |
| 5 | **Ref-end** | Reference (src-pre) | Same as Ref-start | Drift context (end) |

**Acceptance rule**: A3 must beat **both** A2b′-pre and A2b′-post on the prefill metric. The reference arms (Ref-start, Ref-end) provide drift context only — they are a different binary and are NOT used for mechanism acceptance. A2b′-pre vs A2b′-post measures control-arm drift; if the two A2b′ controls disagree beyond drift, the bracket is invalid.

**Why both matched controls**: A single pre-control cannot distinguish "A3 is faster" from "the machine got faster between arm 2 and arm 3." The post-control brackets A3 from both sides. This is the same control-candidate-control pattern used in the decode brackets (PLAN.md: "control-candidate-control brackets").

---

## 3. Control receipts — absence, not zero

### v1 error

v1 stated "A2b′ must emit zero direct counters." This is wrong: the `[nc-prefill-direct-stats]` line is **armed-gated** — emitted only when `eng.prefill_direct_armed()` is true (S:683-686 in `nc_http_server.hpp`). With the direct pin unset, A2b′ emits **no line at all**, not a zero-valued line.

### Corrected receipt requirements

| Arm | `[nc-prefill-direct-stats]` line | Load receipts |
|---|---|---|
| A2b′-pre | **Must be ABSENT** (armed-gated, pin unset) | Arena bytes, covered layer count (5/28), UVA identity, allocator, cold-stage force receipt |
| A3 | **Must be PRESENT with nonzero** `direct_experts` and `direct_bytes` | Same load receipts + ARMED line with `NC_DECODE_PCIE_FRAC=0` and `STRATA_PCIE_COLD_PREFILL=1` |
| A2b′-post | **Must be ABSENT** | Same as A2b′-pre |
| Ref-start/end | **Must be ABSENT** (reference binary has no wave-10 code) | Standard load receipts |

The harness must grep for **absence** of the line in control arms, not parse a zero-valued line. Presence of the line in any control arm invalidates the bracket.

---

## 4. CUDA graphs — consistent setting

### v1 error

v1 specified `--cuda-graph 1` for reference arms and `--cuda-graph 0` for mechanism arms, then used both in the same acceptance comparison. This mixes two different execution modes.

### Corrected: `--cuda-graph 0` for ALL arms

Every arm in the bracket uses `--cuda-graph 0`. This applies to Ref-start, A2b′-pre, A3, A2b′-post, and Ref-end. No mixing.

**Rationale**: CUDA graphs change the execution model (capture vs eager). The mechanism under test (direct arena reads in the cold-stage loop) interacts with stream ordering that differs between graph and eager modes. Comparing a graph-mode reference against an eager-mode mechanism conflates the graph setting with the mechanism. All arms at `--cuda-graph 0` ensures the only variables are the binary and the direct pin.

**Serving-baseline context (optional, separate)**: If the supervisor wants to know how the mechanism compares to the serving configuration (`--cuda-graph 1`), that is a **separate, explicitly labeled comparison** — not used for mechanism acceptance. It answers "does the win survive in serving mode?" not "does the mechanism work?"

---

## 5. Actual prefill metric and harness

### v1 error

v1 did not define the prefill metric and implied the existing decode-oriented harness could be reused. The existing `run_bracket.py` + `steady.py` measures **decode** steady-state t/s (`predicted_per_second` from 384-token generations), not prefill.

### Corrected: prefill metric from server timings

The HTTP server reports prefill timing in two places:

1. **JSON response `timings` field** (`nc_http_server.hpp:1296-1305`):
   - `prompt_n` = uncached prompt tokens (`delta_n = prompt_ids.size() - cache_n`)
   - `prompt_ms` = wall time from `t_pp0` (after `reuse_prefix`) to `t_pp1` (after prefill forward)
   - `prompt_per_second` = `prompt_n / (prompt_ms / 1000.0)` — **this is the prefill metric**
   - `cached_tokens` = `cache_n` (prefix cache hits)

2. **`[nc-http]` log line** (`nc_http_server.hpp:1347`):
   - `pp=N (X.X tok/s)` — same `prompt_n` and `prompt_per_second`

**Prefill metric**: `prompt_per_second` = `prompt_n / (prompt_ms / 1000)`. Higher is better.

### Harness requirements for prefill measurement

The existing `steady.py` measures decode t/s from long generations. A prefill bracket needs a **different probe design**:

| Requirement | Specification |
|---|---|
| Prompt | Exact **pp2048 templated tokens** (or pp512). Verified via `usage.prompt_tokens` in the response. |
| Generation length | **`max_tokens=1`** (minimal). The first token is sampled from prefill; no extended decode needed. The prefill metric (`prompt_per_second`) is reported regardless of generation length. |
| Prefix cache | **Unique prompt variant required for every measured pass.** `nc_http_server.hpp` always calls `reuse_prefix`; repeated identical prompts report warm/cache-hit prefill, not full prefill. **Required per measured pass**: (a) unique prompt variant (e.g., append a unique nonce token to the templated prompt), (b) verify `cache_n == 0` via `usage.prompt_tokens_details.cached_tokens`, (c) verify `timings.prompt_n == usage.prompt_tokens == exact target` (all three equal), (d) verify `timings.prompt_ms > 0`. **Record all three values** (`prompt_n`, `prompt_tokens`, `cached_tokens`) plus `prompt_ms` per pass in the receipt. Any deviation invalidates the probe. |
| Warmup | 2 warmup probes (discarded) to stabilize clocks, PCIe link state, and expert promotion. Warmup probes may reuse prompts; measured probes must not. |
| Measured probes | 6–8 per arm, median + spread reported. Each uses a unique prompt variant. |
| Exact token check | `timings.prompt_n == usage.prompt_tokens == exact templated target` (all three equal); `usage.prompt_tokens_details.cached_tokens == 0`; `timings.prompt_ms > 0`. Any deviation invalidates the probe. |
| Timing source | Prefill t/s computed as `timings.prompt_n / (timings.prompt_ms / 1000.0)` from exact uncached tokens. Cross-check against `timings.prompt_per_second` and the `[nc-http]` log `pp=` line. Record `prompt_n`, `prompt_ms`, `prompt_tokens`, `cached_tokens` per pass. |

**What this does NOT require**: long completion generation. The prefill metric is fully reported after the first token is sampled. `max_tokens=1` is sufficient. This makes each probe fast (~1–3 s at pp2048) and the full 5-arm bracket feasible in one GPU window.

---

## 6. Reference identity — exact binaries and provenance

### Three distinct binaries

| Role | Path | SHA-256 | Provenance |
|---|---|---|---|
| **Reference** (src-pre) | `vendor/strata-nemochonk-ab/src-pre/build-pre/strata-nemochonk` | `035dbdf0aa47933b3da06ff63af0bbc070ce3ecdad4173ef097b84a75a6a82e4` | Original pre-wave-9 baseline. Source HEAD `545158e5…`. Used in all prior decode brackets as `REF`. |
| **Fix2** (decode-port) | `<L3MS_ROOT>-wt/nemochonk-decode-port/build-decode-fix2/strata-nemochonk` | `8f045fbe933cfe4659f6d90cfaf7d3b8154777573563af1056e47406d4c34c94` | fix2 = src-pre + wave-9 decode miss-fetch fixes. Used as `CAND` in prior decode brackets. **Not** the wave-10 candidate. |
| **Wave-10 candidate** (prefill-port) | `<L3MS_ROOT>-wt/nemochonk-prefill-port/build-prefill-direct/strata-nemochonk` | `ac531967ab2eff2d960ca740dc820cff17d04e6a096825651973b141c96afcbe` (post-counter-fix rebuild, 2026-12-19 21:10) | fix2 + wave-10 direct-prefill branch + B-1 counter fix. **SHA must be re-verified at bracket time** — the counter-fix task (`task-019`) is still in_progress and the binary may be rebuilt. |

**Critical**: The wave-10 candidate SHA will change when the counter fix is finalized. The bracket harness must record the exact SHA at preflight and the teacher-forced gate must be run against that exact SHA. Do not use the PLAN.md SHA `17c49255…` — that was the pre-counter-fix build; the current binary is `ac531967…`.

**Reference arms use the src-pre reference** (`035dbdf0…`), not fix2. Fix2 is the base of the wave-10 candidate but is not itself an arm in this bracket — the comparison is reference (src-pre) vs wave-10 candidate, with the A2b′ matched controls isolating the direct-read variable within the candidate binary.

---

## 7. Stop rules and arena escalation

### Arena decision (corrected arithmetic supports 8 GiB)

The corrected lookup math (`tokens × 280`) increases the total lookup count by 28× vs v1's error. At pp2048, 8 GiB coverage yields ~30,700–71,700 direct-eligible cold misses (labeled assumption: 30–70% miss rate). Even at a conservative 10 μs/miss end-to-end savings, this produces a 10–23% delta against a ~3 s prefill — comfortably above the 0.5–6% drift band. **8 GiB is retained as the starting arena.**

### Escalation and stop rules

| Condition | Action |
|---|---|
| A3 beats both A2b′ controls, counters nonzero, parity passes | **Reproduced win candidate** → re-run entire 5-arm bracket in a fresh process. Only a reproduced win justifies pp4096 or 16 GiB expansion. |
| A3 within drift of both A2b′ controls at 8 GiB | Escalate to **16 GiB ONCE** (same 5-arm design, `NC_PIN_EXPERTS_GB=16`). |
| A3 within drift at 16 GiB | **Stop the line.** The mechanism does not produce a detectable end-to-end prefill improvement at any RAM-safe coverage. No further scaling. |
| MemAvailable < 8 GiB at any sample | **Abort immediately.** No exceptions. |
| `[nc-prefill-direct-stats]` present in any control arm | **Abort.** Control is contaminated. |
| `[nc-prefill-direct-stats]` absent or zero in A3 | **Abort.** Direct path is inert; diagnose before re-running. |
| `cached_tokens > 0` or `prompt_n != prompt_tokens` in any measured probe | **Invalidate probe.** Prefix cache contaminated the prefill measurement. Unique prompt variants are mandatory for measured passes. |
| Parity failure (teacher-forced top-1 outside noise allowance) | **Abort.** Mechanism produces incorrect output. |
| A2b′-pre vs A2b′-post disagree beyond drift | **Invalid bracket.** Control-arm drift too high; re-run. |
| Binary SHA drift at preflight | **Abort.** Hash mismatch. |

### Hard limits

- **No full ~45 GiB pin.** Maximum arena is 16 GiB.
- **No serving promotion** regardless of outcome (PLAN.md).
- **No commit or push** of experimental configurations.
- **Counter fix (B-1) must be merged and independently reviewed** before any arm. Task `task-019` is in_progress at time of writing.

---

## Summary: corrected arm table and acceptance rule

### Arm table

| # | Arm | Binary SHA | Direct pin | CUDA graph | Role |
|---|---|---|---|---|---|
| 1 | Ref-start | `035dbdf0…` (src-pre) | N/A | 0 | Drift context |
| 2 | A2b′-pre | `ac531967…` (wave-10, re-verify) | UNSET | 0 | **Matched control (pre)** |
| 3 | A3 | `ac531967…` (same binary) | **SET** (`NC_PREFILL_DIRECT_PIN=1`) | 0 | Mechanism |
| 4 | A2b′-post | `ac531967…` (same binary) | UNSET | 0 | **Matched control (post)** |
| 5 | Ref-end | `035dbdf0…` (src-pre) | N/A | 0 | Drift context |

All arms: `NC_RAW_MMAP_EXPERTS=1 NC_VRAM_TRIM=1 NC_DEVICE_ROUTE=1 NC_EVICT_DENSE_CACHE=1 NC_DECODE_PCIE_FRAC=0`, `--cuda-graph 0`, pp2048 exact, `max_tokens=1`, unique prompt variant per measured pass, `cached_tokens=0` + `prompt_n == prompt_tokens == target` required.

A2b′/A3 additionally: `NC_PIN_EXPERTS_GB=8 NC_PIN_MODE=alloc NC_PIN_RAM_FLOOR_GB=8 STRATA_PCIE_COLD_PREFILL=1 NC_GPU_RAW_CONVERT=1`.

### Acceptance rule

**A3 `prompt_per_second` median must exceed BOTH A2b′-pre and A2b′-post medians**, with:
- Nonzero `direct_experts` in A3's `[nc-prefill-direct-stats]`
- Absence of that line in A2b′-pre, A2b′-post, Ref-start, Ref-end
- `cached_tokens=0` AND `prompt_n == prompt_tokens == exact target` in every measured probe (unique prompt variants mandatory)
- Teacher-forced mechanism gate passing (top-1 within noise allowance)
- A2b′-pre vs A2b′-post within drift (control stability)
- All RAM samples ≥ 8 GiB

**Any single surprising win must be reproduced in a fresh process** (re-run all 5 arms) before any expansion. Reference arms are drift context only — they are not part of the acceptance comparison.
