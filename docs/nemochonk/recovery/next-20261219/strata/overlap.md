> Sanitized archive of `.local/nemochonk-recovery/next-20261219/strata/overlap.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Wave 1 / wave 10 — nemoadastrata: trace the Strata paths that actually run (overlap matrix)

Task `task-012`, dispatch `disp-026`. Read-only audit. Router kept paused (`llama-swap` inactive at audit time). No builds, inference, GPU work, service changes, commits, pushes, new worktrees, or worker dispatch. No `/tmp` used. **All findings are unconfirmed static analysis** (no compile or run performed).

## Starting-state identity check — all match, no drift

| Input | Expected | Observed | Status |
|---|---|---|---|
| `vendor/strata-nemochonk-ab/src-pre` HEAD | `545158e5bb1e` | `545158e5bb1efe057a134a6117883744731b8b47` | match |
| `src-pre` working diff SHA-256 | `5ffaa30a…e64284` | `5ffaa30a5116e465eda7cc3fd60d0715756a96c06800bd811a251e772de64284` | match |
| `vendor/llama.cpp-chonk` HEAD | `e5d71b5898c7` | `e5d71b5898c758d9eb3f5a1ab464c41848afb9e7` | match |
| `llama.cpp-chonk` working diff SHA-256 | `92767bf9…5321` | `92767bf9480a2dd6dd9b0738b62b900cab4c2196b2da85969bbd9004d5125321` | match |
| `bench-models/nemochonk-kld.sh` SHA-256 | `68545b65…71c1` | `68545b65498e634d60212c0fb4a1b6b43c36c3235b4a217b4a3c6bdfd34871c1` | match |

Caveat: `src-pre status --short` shows 10 entries; per the plan the diff hash excludes staged/untracked changes, so untracked files are not covered by the hash. No identity drift detected on the checked dimensions.

Sources: bare refs `.local/nemochonk-recovery/upstream-pr-audit-20261219/{ruben-strata,polystrata}.git`; local `vendor/strata-nemochonk-ab/src-pre`; recovered patches `.local/nemochonk-recovery/{nemopin,nemoport,nemoport2,nemoscratch}/`. All ten candidate commits and the PolyStrata #872/#909 heads are present in the bare repos (verified with `git cat-file -e`).

## Local anchors (src-pre `engine/src/nemochonk/nc_engine.cu`, the benchmarked base + dirty OMNI changes)

- **L2313 (loader):** a pure MXFP4 pair (`q1==MXFP4_BLK && q2==MXFP4_BLK`) sets `m.is_kquant=false`, `w1/w2_qtype=MXFP4_OCP`.
- **L2399 (raw-mmap placement):** `NC_RAW_MMAP_EXPERTS=1` trunk MXFP4 — "no converted host repack at all"; CPU-resident experts point into the read-only GGUF mmap; `raw_cpu = raw_mmap_experts && !m.is_kquant`; `skip_host_for_vram = raw_cpu || no_dynamic_host`.
- **L3090 (group sizing):** `mxfp4_tc_shape` (fmt==MXFP4 && dims%32==0); `max_gpu_g = (T>=32 && sm>=80 && mxfp4_tc_shape) ? 64 : base_gpu_g` — pure MXFP4 **already** gets 64-token GPU groups.
- **L197-201 / L243-255 (host backing):** for raw-mmap MXFP4 layers "`host_arena` stays empty for this layer: no converted repack is built"; `host_w1_p(e)` returns `raw_w1 + e*raw_w1_bytes` (raw GGUF bytes, 17 B/32 weights, UE8M0 scale in byte 0), and `host_w1_scale_p` returns `nullptr`.
- **L359 (scratch alias):** `d_gdp_wy` (FP32 WY chunked GDP prefill scratch) is "aliased to `d_fp8_deq` when large enough."

---

## Investigation 1 — `f44ec65` tensor-core grouped MoE prefill → **DEFER**

- **What it changes:** bulk is +344 lines in `nc_kquant_kernels.cu` (new `mma.sync` s8 tensor-core grouped kernels for GGUF MXFP4/IQ2_XXS/IQ2_XS/IQ3_XXS/IQ4_NL/IQ4_XS/Q8_0) plus `nc_unit_test.cpp` +122. The `nc_engine.cu` (+19) / `nc_kernels.cuh` (+8) edits add `kq_tc_shape = m.is_kquant && nc_kquant_grouped_tc_supported(...)` and widen `max_gpu_g`/`max_peer_g`/`max_cg` via `tc_shape = mxfp4_tc_shape || kq_tc_shape`, passing a new `use_tc`/`kq_tc` bool into the k-quant grouped kernel.
- **Affected buffer:** `d_moe_inter` / `d_moe_lat_q8` / `d_latent_accum` (grouped prefill). **Producer:** `nc_kquant_experts_gpu_grouped` (new TC kernels). **Consumer:** prefill cold/peer/GPU groups.
- **Execution condition:** every new instruction is gated on `m.is_kquant == true`. For pure MXFP4 (`is_kquant=false`, L2313) `tc_shape == mxfp4_tc_shape`, so behavior is unchanged; the commit message itself says it raises the cap "as it already does for pure MXFP4 layers," and the local tree already has that MXFP4 64-token cap (L3090).
- **Conflicting patches:** none — the dirty tree has no `k_strata_tc_w1` / `STRATA_NC_*` grouped-TC names.
- **Verdict: DEFER.** The changed instructions are reachable only on the k-quant path; the local champion is pure MXFP4 (`is_kquant=false`), so none of the new instructions execute with our exact shards. Reachability would appear only for a mixed/GSQ-RCO file with k-quant experts, which is not the current champion. Establish reachability before recommending GPU time — it is not established here.

## Investigation 2 — pinned host arenas `655888e` / `c1a08e4` / `37cad7f` → **REJECT direct port**

- **What they change (all `nc_engine.cu`-only):** `655888e` adds a `host_arena_pinned` flag + opt-in `STRATA_NC_PIN_COLD` that `cudaHostRegister`s `m.host_arena` once at load and lets cold-PCIe prefill DMA straight from it (skipping the staging `memcpy`); also adds a `STRATA_NC_COLD_STAGE_MIB` knob. `c1a08e4` lets LRU promotions DMA from the pinned arena too and drops the `any_cold` requirement. `37cad7f` **auto-enables** pinning when cold staging is active (`do_pin = pin_env ? atoi>0 : any_cold`).
- **Affected buffer:** `m.host_arena` / `m.host_w1_p(e)` (cold-stage `h_stage_base`→`d_stage_base`, and the LRU `h_promo_ring`→`gpu_slot_base`). **Producer:** host expert arena. **Consumer:** cold-PCIe prefill staging and LRU promotion DMA on `g.copy_stream`.
- **Execution condition / decisive conflict:** the upstream series assumes a **converted** `host_arena`. The local `NC_RAW_MMAP_EXPERTS=1` trunk deliberately leaves `host_arena` **empty** for MXFP4 layers (L197-201) and backs experts with the raw GGUF mmap (`host_w1_p(e)` = raw bytes, L243). Consequences:
  - The `655888e` pin loop skips any layer with `!m.host_arena || m.host_arena_bytes==0`, so raw-mmap layers **pin zero bytes silently**.
  - Even if pinned, the DMA path reads `host_w1_p(e)` = **raw** GGUF bytes, not the converted OCP layout the GPU kernels expect (the local engine converts raw→OCP at upload via `convert_raw_expert`, L1085) — a format/correctness hazard.
  - Making pinning actually work would require **restoring the full converted host arena**, i.e. the duplicate arena `NC_RAW_MMAP_EXPERTS` exists to eliminate (RAM cost).
  - `37cad7f` is a default-**on** behavior change, violating default-off inertness.
- **Conflicting patches:** directly overlaps the recovered local `nemopin` decode work (below).
- **Verdict: REJECT the direct port** — it either silently pins zero bytes or restores a full duplicate arena, exactly the two failure modes the brief names. The **recovered local `nemopin` patch is the compatible reference**: `strata-decode-prefetch.patch` (+764/−6, 4 files) implements opt-in `NC_DECODE_GPU_MISS_OVERLAP` whose `nc_miss_fetch_convert_gpu` reads each claimed expert's **raw 17-byte MXFP4 blocks straight from pinned raw host rows** (`raw_w1`/`raw_w2`, device-readable, `pin_limit` bounds) and does a **fused GPU raw→OCP convert** into `d_ocp_pool`, bitwise-identical to load-time conversion. It works *with* the raw-mmap backing instead of assuming a converted arena.

## Investigation 3 — `cc9a35f` `STRATA_NC_CPU_ZEROCOPY` → **complementary default-off candidate; flag graph-capture risk**

- **What it changes (`nc_engine.cu` +26):** adds `d_latent_cpu_ring_map[CPU_OUT_RING]`, a device view of the CPU-output ring allocated with `cudaHostAllocMapped` when `STRATA_NC_CPU_ZEROCOPY=1`. For `T <= 6` decode it runs `nc_add_f32(d_latent_accum, d_cpu_map, T*L)` reading the CPU experts' **output** straight over PCIe, skipping the ~3 KB H2D that queued behind a ~3.3 MB expert promotion on the copy engine.
- **Affected buffer:** `h_latent_cpu_ring` / `d_latent_cpu_ring_map` (CPU-expert **output** activations) → `d_latent_accum`. **Producer:** CPU expert pool (`cpu_pool->run_groups`). **Consumer:** `nc_add_f32` on `g.stream`.
- **vs recovered decode patch:** different buffer — `cc9a35f` moves CPU-expert **outputs**; recovered `nemopin` fetches expert **weights** (raw rows → `d_ocp_pool`). Complementary, not directly conflicting; both touch decode copy-engine/stream ordering, so test the interaction.
- **Execution condition / risks:** opt-in and `T<=6` only. (a) *Ring lifetime:* `cpu_ring_busy[]`+`cpu_ring_ev[]` must keep the host slot from being reused while the GPU reads the mapped pointer. (b) *Stream ordering:* the add is launched "after the CPU pool is done (waited above)" — host-side wait must hold for the mapped read. (c) *Graph capture:* the local champion runs `--cuda-graph 1`; a kernel reading host-mapped PCIe memory inside a captured graph is a capture/correctness risk to verify. (d) *Critical path:* it removes the H2D copy, not the CPU compute — CPU work remains on the critical path.
- **Verdict:** keep as a default-off candidate; do not stack with the pinned-weights work without an interaction test; verify graph-capture inertness first.

## Investigation 4 — triage `1f3cedc` / `89e6b4c` / `29a070a`; keep `f9dc280` / `7f95918`

- **`1f3cedc`** (MXFP4 W1 warp-divergence before full-mask shuffles; `nc_kernels.cu` 126 + test 102): directly relevant to the pure-MXFP4 champion (MXFP4 W1 kernels are used). **Buffer:** W1 shuffle path. **Condition:** reachability depends on the exact 4,096-row shape — verify against our shards before claiming effect. **Verdict:** correctness-relevant; flag the divergence UB risk, but do **not** claim it caused the 91.61% top-1 agreement.
- **`89e6b4c`** (2-line: `need = max(max_q, f32_io_need)` → `need = max_q` for `d_fp8_deq` when `has_bf16_tc && max_q>0`): **conflicts with the local scratch alias** — `d_gdp_wy` is aliased to `d_fp8_deq` "when large enough" (L359). Shrinking `d_fp8_deq` sizing can undersize the aliased WY prefill scratch. **Verdict:** VRAM-return candidate only after proving the aliased `d_gdp_wy` still fits; flag as a correctness risk, do not apply blindly.
- **`29a070a`** (PR #81 limited-VRAM bundle: CMake + `nc_cpu_mxfp4.cpp/hpp/avx2` + **new** `nc_cpu_mxfp4_avx512.cpp` 374 + `nc_engine.cu` 83): auto-chunk VRAM accounting, a 512-token host-offload cap below 20 GiB, and AVX2/AVX-512 K-quant work. The local champion uses **explicit chunk 512** (not auto), so the auto-chunk accounting fix is largely inapplicable; the AVX-512 K-quant additions are irrelevant to pure MXFP4 and add bloat. **Verdict:** defer/split — isolate one change at a time; not a bundled port.
- **`f9dc280`** (adds `nc_max_verify_drafts = max(0, min(requested, max_chunk-1))`; clamps MTP depth and `--lookup` proposals so the verify stays one chunk): **keep for MTP/lookup.** The local `step_mtp_impl` still has the pre-fix code and the lookup path is active locally (`suffix_drafter->propose`, L5645). Correctness fix; matches the local call sites.
- **`7f95918`** (zero GDP `q/k/v_conv_hist`+`ssm_hist` on reset via `cudaMemsetAsync`, plus a `hist_ok` guard before any MTP verify/rollback): **keep for MTP/lookup.** Prevents a rejected draft rolling back into history that outlives a reset (cross-request replay). Audit with the local graph/rollback changes — the `cudaMemsetAsync` on `g.stream` during reset must stay clear of graph capture.

## Investigation 5 — PolyStrata `#872` and `#909` (byte estimates)

All heads present in `polystrata.git` (`d269c0d3`, `a19491e7`, `4adc7ac1`, `47cc9c82`).

- **`#872` `d269c0d3`** (separate `Layer::moe_cache` from `Layer::moe` to keep NemoChonk experts cached across VRAM resize): **~0 net new resident bytes** — it preserves existing cache and avoids a transient re-upload rather than adding a buffer. Tested on RX 9070 XT and touches **shared poly cache paths**, so regression-test Qwen3.8/Inkling before any port.
- **`#909` `4adc7ac1` `NC_READ_AHEAD`** (previous-batch expert read-ahead into a pinned buffer; +7.8–11.8% prefill, bit-exact): **~1,152 MiB transient pinned buffer**, and it **defaults on** upstream — any port must be default-off and RAM-gated.
- **`#909` `47cc9c82` `NC_HOST_CACHE_MIB`** (pinned host expert tier): **resident = operator-configured MiB**; upstream 86.8→97.0 t/s was on a different 34.5 GiB file/host — serious RAM-headroom risk on this 64 GiB box.
- **`#909` `a19491e7` `NC_DENSE_MMQ`:** **defer** — changes activations Q8_1→FP16, shifts argmax at 1.1–1.3% of positions, mean KL ~1e-3; not a clean quality-gate candidate. Dense MMQ, vision (#881), and multi-GPU (#890) deferred per brief.

---

## Uncertainties
- No compile or run: every reachability/verdict above is static analysis and must be confirmed in an approved build/GPU window.
- `src-pre` untracked files are not covered by the diff hash (10 `status --short` entries).
- Line numbers refer to the local `src-pre` working tree; the PR fork is ~192 commits ahead, so upstream hunk headers differ even when the logic matches.
- Whether the local champion config actively sets `NC_RAW_MMAP_EXPERTS=1` for every MXFP4 layer was inferred from code/comments, not from a captured runtime environment.

## Recommended next experiment (one)
**Verify the recovered `nemopin` decode-prefetch patch against the current tree, no GPU:** run `git -C vendor/strata-nemochonk-ab/src-pre apply --check -v .local/nemochonk-recovery/nemopin/strata-decode-prefetch.patch` and confirm its pinned raw-row window (`pin_limit` / `raw_w1` / `raw_w2` registration) covers the champion's pure-MXFP4 expert shards. Rationale: the upstream pinned-arena series (`655888e`/`c1a08e4`/`37cad7f`) is incompatible with the raw-mmap backing (Inv 2), so the recovered local `nemopin` weights-fetch path is the viable pinned-decode candidate to carry into the first approved GPU window. If the patch does not apply cleanly or the pinned window does not cover the shards, stop and re-derive the pinning approach against the raw-mmap backing before any GPU time is requested.
