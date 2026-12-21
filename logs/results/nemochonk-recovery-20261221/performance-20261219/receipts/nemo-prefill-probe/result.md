> Sanitized archive of `.local/nemochonk-recovery/performance-20261219/receipts/nemo-prefill-probe/result.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Wave 10 — bounded direct-converter bandwidth + parity probe (build result)

Seat: `nemoprefill-probe` (builder) · Dispatch `disp-011` · Mode: implementation and CPU build only.
**The probe was built but NOT run. No GPU executable, model, or service was started by this seat.**

## Base and scope verification

- Worktree: `<L3MS_ROOT>-wt/nemochonk-prefill-probe` (detached HEAD `545158e5bb1efe057a134a6117883744731b8b47`, created with `git worktree add --detach` from the main checkout `<DEV_ROOT>/nemochonk-builds.q3ANvlPZ/strata-nemochonk-cand`; the base worktree was not modified).
- fix2 tracked diff applied from `receipts/nemo-prefill-direct/fix2-base-tracked.patch`; post-apply `git diff` SHA-256 over the ten fix2 files = `da1adda3e3cf688cf7efd92b1f82da1e20bbc762ca2cc7068f8ddaef180d2552` — **matches the dispatch exactly** (receipt: `source-and-binary-sha256.txt`).
- My increment relative to fix2 touches exactly three paths: `engine/src/nemochonk/nc_prefill_probe.cu` (new), `engine/src/nemochonk/nc_probe_sha256.hpp` (new), `engine/src/nemochonk/CMakeLists.txt` (append-only target block). Patch: `nemo-prefill-probe-increment.patch` (SHA-256 `730f54683e3ab3fb1e162e8cd916cbb01ff850522be7d34577f584a325e8265e`). No engine serving behavior changed; no commits, no push.

## Build (exact command)

```bash
bash <L3MS_ROOT>/.local/nemochonk-recovery/performance-20261219/receipts/nemo-prefill-probe/run-build.sh
# which runs:
cmake -S <L3MS_ROOT>-wt/nemochonk-prefill-probe/engine/src/nemochonk \
      -B <L3MS_ROOT>-wt/nemochonk-prefill-probe/build-prefill-probe -G Ninja \
      -DCMAKE_BUILD_TYPE=Release -DCMAKE_CUDA_ARCHITECTURES=89 \
      -DCMAKE_CUDA_COMPILER=/opt/cuda/bin/nvcc
ninja -C <L3MS_ROOT>-wt/nemochonk-prefill-probe/build-prefill-probe all -j6
```

Same recipe as the sibling fix2 build (`receipts/nemo-pin-fix2/run-build.sh`). Full log: `build.log`.

**Result: PASS (clean build from scratch, exit 0).** Built artifacts: `nc_prefill_probe`, `nc_unit_test`, `strata-nemochonk`, `libnemochonk_core.a`.

**Warnings:** 5, all pre-existing third-party `stb_image.h` `#550-D` (set-but-unused) notes inside the `nc_engine.cu` TU. **Zero warnings from the probe TUs** (`nc_prefill_probe.cu`, `nc_probe_sha256.hpp`).

## Converter identity (brief item 1)

The probe links `nemochonk_core` and calls `strata::nemochonk::nc_convert_mxfp4_raw_to_ocp_gpu` — the exact fix2 implementation, no rewritten or simplified kernel. Evidence:

- `nc_kernels.cu` SHA-256 `08b4ed63930c8153a28ae703658a7db59f073459db44c65a5f7584f8db0f60fc` and `nc_kernels.cuh` `ce85094009ba3bcda0ac342353826cd1234487b0614424732b9ec9476c991c31` — **byte-identical to the sibling fix2 worktree** `nemochonk-decode-port`.
- The host wrapper's disassembly in my `nc_kernels.cu.o` is **instruction-identical** (102 lines) to the sibling's `build-decode-fix2` object (object-file hashes differ only via embedded absolute build paths).
- The only kernel the probe defines itself is `k_probe_compare_bytes`, a byte-equality checker for the parity gate (probe infrastructure, not converter code).
- Real geometry reused: 28 MoE layers, 512 experts/layer, L=768, I=4096; raw w1 = raw w2 = 1,671,168 B/expert; raw pair = OCP output = 3,342,336 B/expert; converter launch = grid 768 × block 256 = 196,608 threads/expert, one launch per expert (static asserts in the source pin these numbers).

## Hashes

Full list in `source-and-binary-sha256.txt`. Key values:

| Artifact | SHA-256 |
|---|---|
| `nc_prefill_probe.cu` | `da85e48575f18b0e7c39b2d5fa521fea32032686fa4c4fd19db6eeaa4e2cf0c5` |
| `nc_probe_sha256.hpp` | `58f23f4bb61ea81921a39b79da74eb4121421c2c8c078f0580cc400572143ade` |
| `CMakeLists.txt` (with probe target) | `670dee4945c6aba53bdb2e26aededaf10855dbab46208c21912dd74974b33c29` |
| `build-prefill-probe/nc_prefill_probe` | `c7bbea2bcc054143ad7e41d4ee608ef8ab2bfcc84562ea583465ec7c16e485c7` |
| `build-prefill-probe/nc_unit_test` | `9c90bc28ee53e4ccc3e26c12ad17f073575e6858b748466a8959ce5028aa1171` |
| `build-prefill-probe/strata-nemochonk` | `7773a69e64176189b78281285563f159e887e112833614b4848a36df240f9329` |

The probe also self-hashes `/proc/self/exe` at runtime and SHA-256s every `--hash-file` into the JSON receipt, so the supervisor's run receipt carries source and binary hashes recorded by the running binary itself. The SHA-256 implementation (`nc_probe_sha256.hpp`) was verified on CPU against the four classic FIPS 180-4 vectors plus incremental-update equivalence before being linked (`sha256-selftest.log`: PASS).

## What the probe does (mapping to the brief)

- **Direct path**: converter reads raw w1/w2 straight from a `cudaHostAlloc(Mapped|Portable)` arena's UVA device addresses (identity asserted fail-closed, exit 4); no raw H2D, no per-expert host staging memcpy. Arena layout `[w1 span: N experts][w2 span: N experts]` matches the engine's pinned-span layout (`miss_raw_w1_dev + e*raw_w1_bytes` semantics).
- **Bounce path**: reproduces `upload_expert_raw_async` steady state exactly — pageable source (GGUF-mmap stand-in) → pinned staging ring slot host memcpy (adjacent `[w1|w2]` slot layout, `cudaMallocHost` ring of 8 like `h_raw_stage`), raw H2D `cudaMemcpyAsync` into the single device raw buffer (`d_raw_stage` pattern), then the same converter from device memory into the same split-OCP destination layout.
- **Paired measurement**: one non-blocking stream (engine `copy_stream` pattern), one converter launch per expert, 8-slot destination rings per path reused under per-slot event guards (engine discipline), warmup 2 + **8 interleaved direct/bounce pairs** (minimum 6 enforced at the CLI), alternating which path runs first, per-pair deltas, median/spread/mean reported. Component micro-passes (host memcpy only, H2D only, converter-from-device only) recorded once per size so the full-path result can be explained.
- **Size sweep (default)**: 4 MiB, **6,684,672 B = 2 × raw pair (exact span-end boundary)**, 64 MiB, 256 MiB, 1 GiB. Every size except the exact-boundary one is a non-multiple of the raw pair (staging-ring slot size) and carries a tail canary; the exact-boundary size ends precisely at the last expert's last 17-byte block. Interpretation note: "non-multiple-of-ring" is implemented as arena size not a multiple of the 3,342,336 B pair; per-expert source ranges are asserted inside the arena before every launch (fail-closed, exit 8).
- **Parity gate first**: byte-exact direct-vs-bounce OCP comparison for **every** expert at every size, on-device compare kernel, before any timed pair. Any mismatch aborts with exit 6 and invalidates the performance result. Device guard bands (256 B prefix/suffix per ring, 0xA5 canary) verify no out-of-bounds writes; host tail canary verifies no host-side writes past the used region.
- **Safety**: no listener, no model load, no env config; device allocations fixed (~57 MiB) independent of arena size; host allocations bounded by the selected arena (arena + equal-size pageable source + 27 MB staging ring); MemAvailable floor 8 GiB enforced fail-closed before every arena allocation (exit 7) and recorded before/after per size; every CUDA call checked with stage-tagged error identity; distinct exit codes 2/3/4/5/6/7/8.
- **Receipts**: machine-readable JSON (`--json`) with per-size iterations, pair deltas, median/spread, raw-byte and full-path throughput, parity/UVA results, source/binary hashes, RAM receipts, device/driver identity; plus a concise human summary on stdout. Schema example with **synthetic, clearly labeled values**: `json-schema-example.json` (the JSON assembly code was verified offline with a real parser: `json-format-selftest.log` PASS — the probe binary itself was not run).

## Tests built but NOT run (per dispatch)

`nc_prefill_probe` (this probe), `nc_unit_test` (includes `test_gpu_raw_convert_matches_host`, the converter-vs-CPU-reference gate), `strata-nemochonk`. No model, no server, no GPU executable was started. CPU-only self-tests that were run (no CUDA, no GPU): `sha256_selftest` (FIPS vectors) and `json_format_selftest` (receipt structure vs `python3 json.loads`).

## Exact supervisor command planned for the GPU window

```bash
# Under the GPU lock (no concurrent GPU traffic; per repo hygiene gate on
# maintenance/cpu-power-state.sh check first). Defaults sweep 4 MiB / 2x-pair exact /
# 64 MiB / 256 MiB / 1 GiB, 8 pairs, warmup 2, ring 8, 8 GiB MemAvailable floor,
# 900 s stop rule, 1 GiB max arena.
<L3MS_ROOT>-wt/nemochonk-prefill-probe/build-prefill-probe/nc_prefill_probe \
  --json <L3MS_ROOT>/.local/nemochonk-recovery/performance-20261219/receipts/nemo-prefill-probe/probe-receipt.json \
  --hash-file <L3MS_ROOT>-wt/nemochonk-prefill-probe/engine/src/nemochonk/nc_prefill_probe.cu \
  --hash-file <L3MS_ROOT>-wt/nemochonk-prefill-probe/engine/src/nemochonk/nc_probe_sha256.hpp \
  --hash-file <L3MS_ROOT>-wt/nemochonk-prefill-probe/engine/src/nemochonk/nc_kernels.cu
# expected exit 0 with "pass": true; any nonzero exit carries a stage-tagged FATAL line and a
# partial JSON receipt with the error identity.
```

Acceptance criteria (from the dispatch, for the supervisor's judgment): direct must beat the bounce full-path median on fresh interleaved pairs with byte-exact parity and no RAM/CUDA errors; a tie or regression means no full-model investment yet. `direct_raw_read_gbps` is the converter's raw-byte read rate from pinned host memory **including conversion compute** — report it separately and do not compare it naively to the old 25 GB/s `cudaMemcpyAsync` probe. A surprising win must be repeated in a fresh process (just re-run the same command) before any larger arena or pp512 bracket is designed.

## Expected runtime and stop rule

- Expected total runtime: **~1-3 minutes** for the default sweep. Dominant costs: synthetic byte fill (~1 GiB mt19937 at the 1 GiB size, a few seconds), per-expert parity scan (321 experts at 1 GiB, each = 2 conversions + compare + one sync), and 8 pairs × 2 paths + 2 warmup × 2 paths + 3 component passes per size. GPU work per expert is one 196,608-thread conversion over 3.3 MB in + 3.3 MB out.
- Stop rule: `--stop-after-secs S` (default 900) checked **between sizes and between pairs**; on hit the probe finishes the current pair, emits receipts for completed work with `stopped_early: true` (and `stopped_mid_size` on the partial size), skips the rest, and still exits 0 if all executed work passed. `--max-arena-bytes` (default 1 GiB) caps any single arena; larger requested sizes are skipped with an explicit receipt record. Overlong-probe escape: `Ctrl-C` is safe at any point (no shared state; the arena is process-local pinned memory freed on exit).

## Limitations (stated honestly)

1. **Synthetic source bytes** (brief item 5 permits this with an explicit statement): deterministic mt19937 fill, scale byte per 17 B block in the live UE8M0 range, exactly like the engine's own unit test. Not real GGUF model bytes — the probe loads no model. Access sizes, span layout, and launch geometry match the real model exactly. Real-byte sensitivity of PCIe behavior is untested.
2. **Host tail canary cannot detect GPU over-reads** (reads do not modify host memory). Over-reads are prevented by construction: fail-closed range asserts before every launch plus the kernel's index math; device guard bands detect out-of-bounds *writes*.
3. **Component timings are separate micro-passes**, not inline per-expert splits, so they do not perturb the paired full-path measurement; treat them as explanatory, not additive.
4. **Direct and bounce use separate destination rings** (same layout, same stream) so parity can compare outputs; the engine's eventual direct path would share the cold-stage destinations.
5. **Parity is direct-vs-bounce** per the brief; converter-vs-CPU-reference is covered separately by `nc_unit_test` (`test_gpu_raw_convert_matches_host`), built here but not run.
6. Single-GPU assumption (device 0); multi-GPU is out of scope for this box and the probe fails closed on any CUDA error rather than guessing.
