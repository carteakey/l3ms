> Sanitized archive of `.local/nemochonk-recovery/performance-20261219/takeover-20261220/upstream-wave/decode/result.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# NemoChonk upstream decode — result (seat nc-decode, task task-021, dispatch disp-023)

Date: 2026-12-20 19:40 UTC. Static-only work: no GPU, no builds, no services, no commits, no vendor or git-state modification. All writes confined to this directory.

## Verdict

**Viable port found and staged: upstream Strata PR #10138 commit `693deb08f0b1671bd671c86da2f4359bbef11bab` — "perf(nemochonk): opt-in STRATA_NC_KCOPY, router D2H and group packet H2D copied by a kernel through mapped memory" (2026-12-19T05:54:20Z).** One new no-MTP greedy decode speed port, isolated, default-off. Patch applies cleanly to the dirty `vendor/strata-nemochonk-ab/src-pre` baseline (`git apply --check` rc=0, receipt below).

## Upstream verification (gh api, read-only)

- PR #10138 head re-verified at report time: `d50d1cb290b4fb4a21dc987c75245852d7915d4f`, state open, updated 2026-12-20T19:33:34Z (unchanged since the 19:15 UTC upstream note). Receipt: `upstream/pr10138-head-at-report.json`.
- Full 229-commit list of the PR captured: `upstream/pr10138-commits-229.txt`.
- Selected commit metadata: `upstream/693deb08f0b1.json`; raw upstream diff: `upstream/693deb08f0b1.diff` (sha256 `0146bc712b5f5370726940758ac651cec9cd91ca79c49f129903d0464ac65c8e`).

## Local baseline identity (actual dirty files used as baseline)

- Source HEAD `545158e5bb1efe057a134a6117883744731b8b47`, dirty diff sha256 `5ffaa30a5116e465eda7cc3fd60d0715756a96c06800bd811a251e772de64284` (matches `../base.diff.sha256`), reference binary sha256 `035dbdf0aa47933b3da06ff63af0bbc070ce3ecdad4173ef097b84a75a6a82e4`.
- Private copies of the three touched files taken before any edit (`.orig`): `priv-copy/engine/src/nemochonk/{nc_engine.cu,nc_kernels.cu,nc_kernels.cuh}.orig` — sha256 `db07627b331f…`, `016102bfafc2…`, `f651bd2a772d…` respectively. Vendor files re-hashed after all checks: byte-identical (not modified).

## Decode-trace evidence (why this port targets the live bottleneck)

From `../../gpu-quick/decode/ref_champ_a/` (OMNI-V4 Strata reference, binary above): config `--vram-reserve-gb 0.375 --cpu-threads 10 --cuda-graph 1 --promote 3`, env `NC_RAW_MMAP_EXPERTS=1 NC_GPU_RAW_CONVERT=1 NC_VRAM_TRIM=1 NC_EVICT_DENSE_CACHE=1 NC_DEVICE_ROUTE=1`, MTP=0, greedy. Only **75/512 expert slots per MoE layer are VRAM-resident (14.6%, 2100/14336 experts)**; `vram_hit_pct` 68.9–83.6% across probes, so roughly every 4th–5th routed expert per token is computed by the 10-thread CPU AVX2 pool. Decode mean 49.53 / median 48.48 t/s (6 measured 384-token probes, spread 40.86–57.06). Per token this forces the event-pipelined MoE dispatch round trip: single fused router D2H (`single_d2h`, T≤6 device-route path) plus H2D group/task packets for the CPU groups — both currently `cudaMemcpyAsync` on the copy engine. KCOPY moves exactly these two small control copies onto one SM block through `cudaHostAllocMapped` memory, in-stream, removing copy-engine queueing from the per-token critical path. It does not change which experts are fetched or when (the rejected miss-fetch mechanism is untouched); the group packet is the task descriptor, not expert weights.

## Scope of the staged patch

File: `strata-nc-kcopy-693deb08f0b1.patch` — sha256 `eecf2542097f2788025c353b508d1fc585f5c717c9de7d19adf8ab09599513dd`, 96 lines, **+40/−1** (identical net stats to upstream: nc_engine.cu +20/−1, nc_kernels.cu +18/0, nc_kernels.cuh +2/0), 3 files, all under `engine/src/nemochonk/`:

1. `nc_kernels.cu` / `nc_kernels.cuh`: new `k_copy_bytes_sm` kernel + `nc_copy_bytes_sm()` host wrapper (uint4/uint2/byte paths by alignment, `__threadfence_system()` at the end).
2. `nc_engine.cu` `GpuCtx`: new `dm_router_d2h`, `dm_group_pkt` device views.
3. `nc_engine.cu` decode forward: when `dm_router_d2h` is set, the single fused router D2H runs as `nc_copy_bytes_sm` instead of `cudaMemcpyAsync`; when `dm_group_pkt` is set, the per-group H2D packet copy runs as `nc_copy_bytes_sm` from the mapped ring.
4. `nc_engine.cu` `load()`: opt-in via env `STRATA_NC_KCOPY` (any value > 0). When set, `h_router_d2h` and `h_group_pkt` are allocated with `cudaHostAlloc(..., cudaHostAllocMapped)` + `cudaHostGetDevicePointer` instead of `cudaMallocHost`, and a stderr line announces the mode. **When unset, every code path is byte-identical to today** (else-branches keep `cudaMallocHost`/`cudaMemcpyAsync`).

Produced by applying the raw upstream diff to the private copies (`patch -p1`, all 6 hunks placed at verified-correct locations; upstream hunk line numbers carried offsets −61…−818 because the local cut is older, context matched) and re-diffing `.orig` vs patched copies, so the staged patch carries exact local context (the raw upstream diff needs fuzz 1 on one hunk against this baseline; the staged diff needs none).

## git apply --check receipt (read-only, against the real dirty tree)

```
$ cd <L3MS_ROOT>/vendor/strata-nemochonk-ab/src-pre
$ git apply --check --verbose .../upstream-wave/decode/strata-nc-kcopy-693deb08f0b1.patch
Checking patch engine/src/nemochonk/nc_engine.cu...
Checking patch engine/src/nemochonk/nc_kernels.cu...
Checking patch engine/src/nemochonk/nc_kernels.cuh...
rc=0
$ sha256sum -c <pre-check hashes>   # all three vendor files: OK (unmodified)
```

## Exclusions respected

- **Sampling** (lane `../sampling`): not touched — no logits/top-k/sampler changes; `e431c81d2f05`, `30348a14ce89`, `27f206ca2be9` left to that lane.
- **Scale** (lane `../scale`): not touched — `7a89b57843a2` left to that lane.
- **PCIe split** (lane `../split`): not touched — `f83f8efc821f`/`549b51775f34`/`984442ace399` are prefill staging; KCOPY is decode control-copy mechanism only.
- **Rejected miss fetch**: not re-attempted — no change to miss/fetch/promotion policy, counters, or prefetch (`NC_DECODE_GPU_MISS_MAX`, nemopin `strata-decode-prefetch.patch` untouched). `cc9a35f9af3b` (STRATA_NC_CPU_ZEROCOPY) was deliberately **not** selected because it reads CPU-expert outputs behind promotions — that is the rejected miss-fetch path.
- **MTP**: not touched — reference config is MTP=0 and both copies live in the base greedy forward path.
- **mmq lane** (`../mmq`, vendor/llama.cpp-chonk): not touched.

## Alternatives considered (evidence in `upstream/`)

- `6acfac9b2a58` STRATA_NC_CPU_SIGNAL (GPU stream waits on a mapped flag raised by the CPU pool): viable — all context present locally incl. `nc_wait_flag_ge` — but more invasive (changes `CpuMxfp4Pool::start_groups_async` signature, copies group arrays, adds a 2 s timeout abort). Recommended as the follow-up port after KCOPY is measured. Patch text saved at `upstream/6acfac9b2a58-cpusignal.patch.txt`.
- `1f3cedc1031f` MXFP4 W1 full-mask shuffle warp-divergence: correctness/UB fix, not a speed port.
- `85992f422e4a` slot-ordered combine: local `latent_accum` still uses `atomicAdd` (nc_kernels.cu:3338, 3533, 3927–3936) — confirmed **not** in the local baseline; it is a determinism/correctness fix and belongs in the pre-quality-gate audit listed in `../../../upstream-20261220/strata.md`, not in a speed lane.
- `5b5d178cdfa0` branch-free fp8 e4m3 block32 decode GEMV: fp8 e4m3 path, not the native-MXFP4 decode path this bracket runs.

## Test plan (not executed — no GPU/build authorized in this dispatch)

1. Apply `strata-nc-kcopy-693deb08f0b1.patch` in an isolated copy/worktree of `src-pre`, rebuild `strata-nemochonk` + `nc_unit_test`.
2. Native unit tests: `nc_unit_test` must print `ALL UNIT TESTS: PASS` (receipt saved).
3. Default-off parity arm (env unset): must reproduce `ref_champ_a` within noise — mean ≈49.5 / median ≈48.5 t/s, 6 warmup + 6 measured 384-token probes, identical completion-token counts and output sha256 per probe; confirms the else-branches preserve behavior.
4. Candidate arm `STRATA_NC_KCOPY=1`: same bracket, control–candidate–control, adjacent arms, same frozen `.eprof`; record PCIe probe ≥20 GB/s, `/proc/<pid>/io`, VRAM, MemAvailable ≥8 GiB floor.
5. Correctness: exact output hashes vs control on every probe; before any promotion, the mandatory teacher-forced top-1/KLD gate vs the f16-KV reference per repo quality-gate rules.
6. Specific risks to verify on GPU: (a) `--cuda-graph 1` capture compatibility of the new in-stream copy kernels (ref config captures GDP decode segments as CUDA graphs); (b) host visibility ordering — host reads `h_router_d2h` after `ev_router` and writes `h_group_pkt` before launch; mapped-zero-copy coherence on this x86+ADA platform; (c) `cudaHostAllocMapped` vs `cudaMallocHost` pagination behavior over long sessions.

## Not run / remaining risks

- No build, no unit tests, no GPU measurement performed (not authorized). Speed win is upstream's claim mechanism-only; unmeasured locally.
- Upstream provides no benchmark numbers for this commit; expected win is latency removal on small per-token copies, magnitude unknown on sm_89.
- PR #10138 is moving fast (+57 commits/~18 h earlier today); re-verify head before any cherry-pick session.
