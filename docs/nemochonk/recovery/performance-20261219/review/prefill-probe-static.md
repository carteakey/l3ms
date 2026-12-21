> Sanitized archive of `.local/nemochonk-recovery/performance-20261219/review/prefill-probe-static.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Wave 10 independent static review: bounded direct-prefill probe

Reviewer seat: `nemoprefill-design` (independent read-only code review) · Performed 2026-12-20 (UTC)
Deliverable: `review/prefill-probe-static.md`
Constraints honored: read-only. No source edits, no builds, no binary execution, no GPU, no model, no service/governor changes, no commits, no push, no dispatch. Only this report was written.

## Citation convention

- `P:L` = probe source `nc_prefill_probe.cu` (`<L3MS_ROOT>-wt/nemochonk-prefill-probe/engine/src/nemochonk/nc_prefill_probe.cu`)
- `E:L` = fix2 `nc_engine.cu` (`<L3MS_ROOT>-wt/nemochonk-decode-port/engine/src/nemochonk/nc_engine.cu`)
- `K:L` = fix2 `nc_kernels.cu`
- `CMake:L` = probe worktree `CMakeLists.txt`
- `RB` = builder report `receipts/nemo-prefill-probe/result.md`

## Integrity verification (re-performed, read-only)

| Check | Result |
|---|---|
| Binary SHA-256 | `c7bbea2b…485c7` — matches dispatch ✔ |
| Increment patch SHA-256 | `730f5468…8265e` — matches dispatch ✔ |
| `nc_prefill_probe.cu` SHA-256 | `da85e485…cf0c5` — matches `source-and-binary-sha256.txt` ✔ |
| `nc_probe_sha256.hpp` SHA-256 | `58f23f4b…143ade` — matches ✔ |
| `CMakeLists.txt` SHA-256 | `670dee49…b33c29` — matches ✔ |
| `nc_kernels.cu` probe vs fix2 | `08b4ed63…0f60fc` both — **byte-identical** ✔ |
| `nc_kernels.cuh` probe vs fix2 | `ce850940…1c31` both — **byte-identical** ✔ |
| SHA-256 self-test | FIPS 180-4 vectors + incremental equivalence PASS (`sha256-selftest.log`) ✔ |
| JSON format self-test | 3 cases parse with `python3 json.loads` PASS (`json-format-selftest.log`) ✔ |
| Synthetic example labeling | `json-schema-example.json` carries `_example_notice` field: "SYNTHETIC EXAMPLE…NOT a measurement" ✔ |

---

## Q1 — Converter identity, geometry, launch count, source pointers, arena layout

**Verdict: PASS. No defects.**

- **Converter identity**: The probe links `nemochonk_core` (CMake:180-181) and calls `strata::nemochonk::nc_convert_mxfp4_raw_to_ocp_gpu`. `nc_kernels.cu` is byte-identical between the probe and fix2 worktrees (SHA `08b4ed63…` both, verified above). The only kernel the probe defines is `k_probe_compare_bytes` (P:~185), a byte-equality checker for the parity gate — not a converter rewrite.
- **Geometry**: L=768, I=4096, raw_w1=raw_w2=1,671,168 B, pair=3,342,336 B, eb_total=3,342,336 B (P:~63-80). Static asserts pin these values. Matches GGUF metadata (`nemochonk.moe_latent_size=768`, `expert_feed_forward_length=4096`) and THEORY.md.
- **Converter call args**: Probe `convert_one_expert` (P:~200) passes `(raw_w1, raw_w2, dst, dst+kW1Packed, dst+kW1Packed+kW1Scale, dst+kW1Packed+kW1Scale+kW2Packed, kHidden, kLatent, kLatent, kHidden, stream)`. Fix2 `upload_expert_raw_async` (E:1121-1128) passes `(d_raw_stage, d_raw_stage+raw_w1_bytes, dst_split, dst_split+w1_packed, dst_split+w1_packed+w1_scale, dst_split+w1_packed+w1_scale+w2_packed, I, L, L, I, stream)`. Identical argument structure and dimension order.
- **One launch per expert**: `convert_one_expert` is called exactly once per expert per pass loop (P:~355, P:~370). The converter's internal launch config (grid 768 × block 256 = 196,608 threads) is computed inside `nc_convert_mxfp4_raw_to_ocp_gpu` (K:4677-4684), not by the probe.
- **Direct source pointers**: `ctx.arena_dev + w1_off` and `ctx.arena_dev + w2_off` (P:~345-346), where `arena_dev` is the UVA device pointer asserted equal to the host pointer (P:~505-515, fail-closed exit 4). `w1_off = e * kRawW1`, `w2_off = n_experts * kRawW1 + e * kRawW2`.
- **Arena layout**: `[w1 span: N experts × raw_w1][w2 span: N experts × raw_w2]`. Matches the engine's alloc-mode span order (E:2748-2753 pushes `{raw_w1, raw_w1_bytes * E}` then `{raw_w2, raw_w2_bytes * E}` per layer). The engine's per-layer device bases are `alloc_dev_base + span_off[s1]` and `alloc_dev_base + span_off[s2]` (E:2949-2950) — same layout semantics.
- **Bounce source**: `g_stage.d_raw` and `g_stage.d_raw + kRawW1` (P:~380-381), matching fix2's `d_raw_stage` and `d_raw_stage + m.raw_w1_bytes` (E:1122-1123).

---

## Q2 — Bounce fidelity vs `upload_expert_raw_async`

**Verdict: PASS with one fidelity note (non-blocking).**

### Faithful reproduction (verified line-by-line)

| Step | Fix2 `upload_expert_raw_async` (E:1109-1131) | Probe `bounce_expert` (P:~365-390) | Match |
|---|---|---|---|
| Stage guard | `cudaEventSynchronize(raw_stage_ev[i])` if armed (E:1113) | `guard_stage` → `cudaEventSynchronize` if armed | ✔ |
| Host memcpy w1 | `memcpy(slot, m.raw_w1 + e*raw_w1_bytes, raw_w1_bytes)` (E:1118) | `memcpy(slot, src_w1, kRawW1)` | ✔ |
| Host memcpy w2 | `memcpy(slot+raw_w1_bytes, m.raw_w2 + e*raw_w2_bytes, raw_w2_bytes)` (E:1119) | `memcpy(slot+kRawW1, src_w2, kRawW2)` | ✔ |
| H2D | `cudaMemcpyAsync(d_raw_stage, slot, raw_stage_bytes, H2D, stream)` (E:1120) | `cudaMemcpyAsync(g_stage.d_raw, slot, kPair, H2D, g_stream)` | ✔ |
| Converter | from `d_raw_stage` (E:1121) | from `g_stage.d_raw` | ✔ |
| Stage event | `cudaEventRecord(raw_stage_ev[i], stream)` + arm (E:1129-1131) | `cudaEventRecord(g_stage.ev[stage_slot])` + arm | ✔ |
| Staging allocator | `cudaMallocHost` for `h_raw_stage` (E:1086) | `cudaMallocHost` for `g_stage.h` | ✔ |
| Device raw buffer | single `d_raw_stage` (E:1085) | single `g_stage.d_raw` | ✔ |
| Ring depth | `RAW_STAGE_RING = 8` (E:1057) | default `ring = 8` | ✔ |

### Fidelity note (non-blocking): per-expert destination guards

The probe adds two operations per expert that fix2's `upload_expert_raw_async` does **not** have:
1. `guard_dst(g_dst_bounce, dst_slot, …)` — a host-blocking `cudaEventSynchronize` on the destination slot (P:~378)
2. `cudaEventRecord(g_dst_bounce.ev[dst_slot], g_stream)` + arm (P:~386-387)

In fix2, destination reuse is guarded at the **batch level** in the cold-stage loop: `cudaEventSynchronize(g.ev_cold_compute[buf])` once per batch of `cold_stage_slots` (4-32) experts (E:4042), with `COLD_STAGE_BUFS = 2` ping-pong buffers (E:390). The probe instead guards per-expert with a ring of 8 destination slots.

**Impact assessment**: This overhead is **symmetric** — the direct path has the identical `guard_dst` + dst event record per expert (P:~347-349). Since both paths pay the same destination-management cost, the **relative** comparison (direct vs bounce) is not biased. The absolute timings will differ from the engine's batch-level guard pattern, but the probe's purpose is the relative comparison, not absolute engine replication.

**Second-order concern**: The dst guard is host-blocking. With ring=8, every 8 experts the host blocks on a sync. If the direct path's GPU work is faster, the host may block *more* frequently on dst guards for the direct path (GPU catches up faster), partially masking the direct advantage. This is a real but second-order effect that cannot be quantified without running. Noted for the supervisor's interpretation.

---

## Q3 — Timing audit

**Verdict: FAIL. One blocking defect (B1).**

### Correct elements

- **Event placement**: `g_ev_start` recorded before the pass loop, `g_ev_end` after, both on `g_stream`; `cudaEventSynchronize(g_ev_end)` before `cudaEventElapsedTime` (P:~355-365, P:~370-380). Correct.
- **Host memcpy timing**: separate `std::chrono` measurement between h0/h1, reported as `host_ms` alongside `stream_ms` (P:~362-363). The host memcpy time is also implicitly captured in `stream_ms` because the GPU idles waiting for enqueues — this correctly reproduces the engine behavior where host memcpy is on the critical path.
- **Warmup**: 2 warmup pairs per path before measurement (default, P:~560-563). Discarded.
- **Alternating order**: `direct_first = (p % 2 == 0)`, alternating which path runs first within each pair (P:~570-575). Correct.
- **Interleaved pairs**: direct and bounce passes run back-to-back within each pair. Correct.
- **Component passes**: host_memcpy, H2D, converter-from-device measured as separate micro-passes once per size (P:~525-558). Does not perturb the paired measurement.
- **Median/spread math**: standard sorted-median and minmax-spread implementations (P:~245-265). Correct.

### Blocking defect B1: `stopped_early` exits 0 with `"pass": true`

When the stop rule (`--stop-after-secs`, default 900) triggers — either between sizes (P:~885-890) or between pairs within a size (P:~567-573) — the probe:
1. Sets `g_stopped_early = true` and records `g_stop_reason`
2. Finishes the current pair (if mid-size)
3. Emits JSON with `"stopped_early": true`, `"stop_reason": "…"`, and per-size `"stopped_mid_size": true`
4. **Exits with code 0 and `"pass": true`** (P:~140: `"pass": exit_code == 0`)

The top-level `"pass"` field is `exit_code == 0`, which does not account for early stop. A supervisor reading only the exit code or the top-level `"pass": true` would mistake a partial run for a complete pass. The `stopped_early` and `stop_reason` fields ARE present in the JSON, but they are easy to miss when scanning for `"pass"`.

Additionally, when the stop triggers mid-size, the summary statistics (median, spread, mean delta) are computed over `pairs_completed < pairs_requested` pairs. This is recorded in the JSON (`pairs_completed` vs `pairs_requested`) but the median values look like normal results.

**Minimal fix**: When `g_stopped_early` is true at exit, either (a) exit with a distinct code (e.g., 9) instead of 0, or (b) set `"pass": false` in the JSON. Option (a) is cleanest — one line in `write_json_and_exit` or at the final call site.

**Can a tie, regression, or win be trusted?** Yes for completed sizes with full pairs — the interleaved alternating-order design with median/spread is sound. No for partial sizes — the supervisor must check `stopped_early`, `stop_reason`, and `pairs_completed == pairs_requested` per size.

---

## Q4 — Parity and bounds audit

**Verdict: PASS. No defects.**

- **Every-expert comparison**: The parity loop iterates all `n_experts` at each size (P:~518-530). Each expert is converted via both direct and bounce paths, then compared byte-for-byte on device.
- **Exact span-end**: Default size 6,684,672 B = 2 × 3,342,336 (exact multiple, `tail_bytes=0`, `exact_span_end=true`). All other default sizes are non-multiples with tail canaries.
- **Tail canaries**: Host arena tail (beyond `used` bytes) filled with 0xA5 (P:~520), verified after all measurement (P:~595-598). Fail-closed exit 8 on modification.
- **Device guard bands**: 256 B prefix + 256 B suffix per destination ring, filled with 0xA5 at allocation (P:~305-306), verified after measurement (P:~405-418). Fail-closed exit 8 on overwrite.
- **Source range checks**: `check_range` called before every converter launch for both w1 and w2 sources, in both direct (P:~343-344) and bounce (P:~372-373) paths. Fail-closed exit 8. The check is `off > limit || len > limit - off` — no overflow possible since `off > limit` is checked first.
- **Sentinel initialization**: `g_d_cmp[0]` (mismatch count) memset to 0, `g_d_cmp[1]` (first offset) memset to 0xFF before each compare (P:~395-396). Correct — no uninitialized reads.
- **Error drains**: Every CUDA call wrapped in `check_cuda` with stage-tagged error identity. `cudaGetLastError()` after the compare kernel launch (P:~400). No unchecked CUDA calls found.
- **No uninitialized reads**: The converter writes exactly kEbTotal bytes per expert (verified: n1×16 + n1×1 + n2×16 + n2×1 = 98,304×17 + 98,304×17 = 3,342,336 = kEbTotal). Destination rings are memset to 0xA5 at allocation, so any unwritten byte would mismatch against the converter output in the parity compare. The compare kernel reads exactly kEbTotal bytes.
- **Parity compare correctness**: Both paths write to slot 0 of their respective separate rings (`direct_expert(ctx, e, 0)` and `bounce_expert(ctx, e, …, 0)` at P:~392-393). The compare reads `g_dst_direct.slots[0..kEbTotal]` vs `g_dst_bounce.slots[0..kEbTotal]`. Guard syncs ensure previous iterations' work completes before slot reuse.

---

## Q5 — RAM accounting

**Verdict: FAIL. One blocking defect (B2).**

### Allocation inventory per size

| Allocation | Size at 1 GiB arena | Pinned? |
|---|---|---|
| Arena (`cudaHostAlloc`) | 1,073,741,824 B (1 GiB) | Yes |
| Pageable source (`ctx.src`) | 1,072,889,856 B (~1.0 GiB, = 321 × 3,342,336) | No |
| Staging ring host (fixed, once) | 8 × 3,342,336 = 26,738,688 B (~25.5 MiB) | Yes (`cudaMallocHost`) |
| Device allocations (fixed, once) | ~56.6 MiB (2 dst rings + 1 d_raw + cmp) | N/A (VRAM) |

### Blocking defect B2: MemAvailable pre-check ignores the pageable source buffer

The pre-allocation check (P:~478-483):
```cpp
if (ctx.mem_before != ~0ull && ctx.mem_before < floor_b + arena_bytes) {
    fail("mem_floor", 7, ...);
}
```
This reserves only `arena_bytes` (1 GiB at the largest size), but the probe then allocates BOTH the arena (1 GiB pinned) AND the pageable source `ctx.src` (~1 GiB, allocated at P:~490 via `ctx.src.resize(used)`). Actual peak new host usage is ~2 GiB + 25.5 MiB staging, not 1 GiB.

At 1 GiB arena size: the check requires MemAvailable ≥ 9 GiB. If MemAvailable is 9.5 GiB, the check passes, but after both allocations MemAvailable drops to ~7.5 GiB — violating the 8 GiB floor. The post-allocation check (`mem_after < floor_b`, P:~522-526) catches this **after** the memory is already committed.

**Practical impact on this box**: MemAvailable is typically ~49 GiB, so even at 1 GiB arena the ~2 GiB total usage leaves ~47 GiB — far above the 8 GiB floor. The defect is theoretically wrong but practically harmless on this host. It would matter on a more memory-constrained machine.

**Minimal fix**: Change the pre-check to account for both allocations:
```cpp
if (ctx.mem_before != ~0ull && ctx.mem_before < floor_b + arena_bytes + used) {
```
(where `used = n_experts * kPair` is computed before the check). Or more conservatively: `floor_b + 2 * arena_bytes`.

---

## Q6 — JSON receipts and hashes

**Verdict: PASS. No defects.**

- **Synthetic examples unmistakably labeled**: `json-schema-example.json` opens with `"_example_notice": "SYNTHETIC EXAMPLE - schema illustration only. Every timing, throughput, pointer, hash, and memory value below is fabricated compile-time example data, NOT a measurement. The probe was built but NOT run by the builder seat; real values are produced only by the supervisor's GPU-window run."` — about as clear as it can be.
- **Runtime fields actually populated**: `generated_utc` (from `utc_now_iso()`), `hostname` (from `gethostname()`), device name/capability/driver/runtime (from CUDA API), arena pointers (from actual allocations), all timings (from CUDA events and chrono), MemAvailable before/after (from `/proc/meminfo`). All populated at runtime, not hardcoded.
- **Throughput units match bytes timed**: `direct_gbps = raw_bytes / (med_d / 1000.0) / 1e9` where `raw_bytes = used` (total raw bytes across all experts in the pass). This is GB/s of raw source bytes read, **including conversion compute time**. The builder report (RB) explicitly warns: "`direct_raw_read_gbps` is the converter's raw-byte read rate from pinned host memory **including conversion compute** — report it separately and do not compare it naively to the old 25 GB/s `cudaMemcpyAsync` probe." Correct and honest.
- **Binary hash**: Self-hashes `/proc/self/exe` at runtime (P:~845-846). Fail-closed if hashing fails.
- **Source hashes**: `--hash-file` arguments SHA-256'd into the receipt. SHA-256 implementation verified against FIPS 180-4 test vectors plus incremental-update equivalence (`sha256-selftest.log`: PASS).
- **All receipt hashes verified**: Every SHA-256 in `source-and-binary-sha256.txt` re-computed and matched (see Integrity Verification table above).
- **JSON format self-test**: 3 test cases (normal pass, stopped-early with partial size, empty sizes) all parse with `python3 json.loads` (`json-format-selftest.log`: PASS).

---

## Q7 — GO/NO-GO for one supervisor-run GPU probe

### Verdict: **NO-GO until B1 and B2 are fixed. GO after both fixes.**

Both blocking defects are small, targeted, one-line fixes. No architectural changes needed.

### Blocking defects

| # | Defect | Location | Minimal fix |
|---|---|---|---|
| **B1** | `stopped_early=true` exits 0 with `"pass": true` — partial run indistinguishable from complete pass at the exit-code/top-level-pass level | P:~140 (`"pass": exit_code == 0`), P:~895 (`write_json_and_exit(0)`) | When `g_stopped_early` is true, exit with a distinct code (e.g., 9) or set `"pass": false` |
| **B2** | MemAvailable pre-check reserves only `arena_bytes`, not `arena_bytes + used` (pageable source is equal-size) | P:~481 (`floor_b + arena_bytes`) | Change to `floor_b + arena_bytes + used` (compute `used` before the check) |

### Non-blocking observations

| # | Observation | Impact |
|---|---|---|
| N1 | Per-expert destination guards vs engine's per-batch guards (Q2) | Symmetric across paths; doesn't bias relative comparison; absolute timings differ from engine |
| N2 | Mid-size stop computes summary stats over fewer pairs (Q3) | Visible in JSON (`pairs_completed` vs `pairs_requested`); supervisor must check |
| N3 | Host-blocking dst guards may mask direct-path advantage if GPU catches up faster (Q2) | Second-order; cannot quantify without running |

### What the probe WILL prove (after fixes, if run)

1. Whether direct kernel reads of raw MXFP4 rows from a `cudaHostAlloc(Mapped|Portable)` pinned arena are bandwidth-competitive with the bounce path (host memcpy → pinned staging → H2D → converter from device memory) for the **exact fix2 converter** at **real model geometry** (L=768, I=4096, 3,342,336 B/expert).
2. Byte-exact parity between direct and bounce outputs for **every expert at every size** (up to 321 experts at 1 GiB).
3. The bandwidth scaling curve across arena sizes (4 MiB → 2-pair exact boundary → 64 MiB → 256 MiB → 1 GiB).
4. Component cost breakdown (host memcpy, H2D, converter-from-device) to explain the full-path result.

### What the probe will NOT prove (even if GO and run)

1. **End-to-end prefill speedup** at pp512/pp2048/pp4096 — requires model load and full inference; this probe loads no model.
2. **Real GGUF byte behavior** — source bytes are deterministic synthetic (mt19937); real-byte PCIe sensitivity (page cache effects, actual scale byte distributions) is untested.
3. **Engine cold-stage loop fidelity** — the probe uses per-expert destination guards with ring=8; the engine uses per-batch guards with `COLD_STAGE_BUFS=2` ping-pong and `cold_stage_slots` 4-32. Absolute timings will differ.
4. **Whether a larger arena helps** — max arena is 1 GiB by default; the probe cannot answer whether 8-16 GiB arenas change the picture.
5. **Multi-GPU behavior** — single device 0 only.
6. **Quality impact** (top-1/KLD) — parity is direct-vs-bounce byte equality, not model quality.
7. **The 2 GiB coverage question from the design review** — this probe measures per-expert transport bandwidth, not how many layers a budget covers.

### Recommended supervisor action

1. Dispatch a fix pass to the builder seat for B1 and B2 (both one-line changes).
2. Re-verify the increment patch hash after fixes.
3. Then run the probe once under the GPU lock with the builder's planned command (RB: "Exact supervisor command planned for the GPU window").
4. When reading the receipt, check: exit code, `stopped_early`, `stop_reason`, and per-size `pairs_completed == pairs_requested` — not just `"pass": true`.
5. Interpret `direct_raw_read_gbps` as raw-byte read rate **including conversion compute** — do not compare naively to the 25 GB/s `cudaMemcpyAsync` ceiling.
6. A surprising win must be repeated in a fresh process before any larger arena or pp512 bracket is designed (per RB acceptance criteria).
