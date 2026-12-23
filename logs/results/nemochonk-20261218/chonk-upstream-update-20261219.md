# chonk.cpp upstream update check (2026-12-19)

Checked directly against GitHub, not only search summaries. No build, GPU job, model launch, router change, commit, or push was performed. `llama-swap` remains intentionally stopped.

## Bottom line

There is a real, substantial upstream update, but **it is not a drop-in upgrade for our benchmarked tree**. Keep the current champion until a staged port wins paired A/B and passes the mandatory quality gate.

Current local bests remain:

- Sustained decode: **50.17 t/s**, Strata OMNI-V4; best chonk.cpp pinned result **49.50 t/s**.
- Prefill: **854.77 t/s pp4096**, chonk.cpp pinned `-ub 4096`.

Read-only port audit queued as Orcherd **task `task-6223b8cd45a5`**, assigned to `nemollama` while that seat remains paused.

## Versions and base relationship

| Item | Verified ref |
|---|---|
| Our benchmarked llama.cpp base | `e5d71b5898c758d9eb3f5a1ab464c41848afb9e7` (`e5d71b5`, 2026-12-18 15:48:38 UTC) |
| Our local six-patch diff SHA-256 | `92767bf9480a2dd6dd9b0738b62b900cab4c2196b2da85969bbd9004d5125321` |
| chonk.cpp `v1.1.0` | `97bdcac91f739dcfb51c682fd6ff922d6fd369bf`, published 2026-12-19 01:20:22 UTC |
| chonk.cpp `v1.2.0` | `f9a7420f132d60898240eb4c72d39b1c8c3da371`, published 2026-12-19 07:07:20 UTC |
| chonk.cpp `main` at check time | `d6880da1361c20d867adf6bd500a3d260f30b189`, pushed 2026-12-19 20:26:26 UTC; two commits after `v1.2.0` |
| chonk's pinned llama.cpp base | `80ca635e13fe0baadbb82861e5937b0400ce7ba2` (PR #35028, 2026-12-17 22:02:15 UTC) |
| llama.cpp master at check time | `a5377922fc65d365f423e58a6999dbbfddbda2bd`, 2026-12-19 20:04:58 UTC |

GitHub compare results:

- Our `e5d71b5` base is **35 commits ahead of** chonk's pinned `80ca635` base.
- Current llama.cpp master is **53 commits ahead of our `e5d71b5` base** (88 ahead of chonk's pinned base).
- Therefore the **chonk patch stack is newer**, but our **llama.cpp base is newer than chonk's pinned base**. These are different version axes.

Sources:
- https://github.com/V3sr/chonk.cpp
- https://github.com/V3sr/chonk.cpp/releases/tag/v1.2.0
- https://github.com/V3sr/chonk.cpp/compare/v1.1.0...v1.2.0
- https://github.com/ggml-org/llama.cpp/compare/80ca635e13fe0baadbb82861e5937b0400ce7ba2...e5d71b5898c758d9eb3f5a1ab464c41848afb9e7
- https://github.com/ggml-org/llama.cpp/compare/e5d71b5898c758d9eb3f5a1ab464c41848afb9e7...a5377922fc65d365f423e58a6999dbbfddbda2bd

## What is new

`v1.2.0` contains the existing `release_bundle/chonk-v1.1.patch` plus:

- `patches/chonk-v2-broadening.patch`: generalized deferred expert prefetch and additional MoE architectures.
- `patches/chonk-v2-sniper-strikes.patch`: opt-in graph-cache sizing, prefill lookahead, split-join synchronization, and speculative verify buckets.
- Launcher/build hardening: free-RAM checks, physical-core thread defaults, relocatable Linux/source builds, container support, installer rollback, and additional receipts.

The following toggles were confirmed absent from our local source with `git grep`:

- `LLAMA_CHONK_GRAPH_CACHE`
- `LLAMA_MOE_CACHE_FILL_CTAS`
- `LLAMA_MOE_CACHE_BORROW`
- `LLAMA_MOE_CACHE_MAX_IN_GRAPH`
- `LLAMA_MOE_PREFILL_STREAM` and `LLAMA_MOE_PREFILL_STREAM_SELECTIVE`
- `LLAMA_TARGET_GREEDY_ARGMAX` and `LLAMA_DRAFT_GPU_ARGMAX`
- `LLAMA_MMVQ_MXFP4_REUSE`
- `LLAMA_MOE_CACHE_SPLIT_JOIN`
- `LLAMA_MOE_PREFILL_STREAM_LOOKAHEAD` and `LLAMA_MOE_PREFILL_LOOKAHEAD_K`
- `LLAMA_CUDA_GRAPH_SLOTS`
- `LLAMA_SPEC_VERIFY_BUCKETS`

Two especially relevant newer llama.cpp master commits also need isolated evaluation:

- `fc811bad2d1cf4ddc179b4671fb7a28e81b498ae`: **CUDA few-row MMQ for MXFP4** (PR #34768), 2026-12-19 08:54:49 UTC.
- `67c5ad3dd50d1d26d3bf642fe6389d1bf594704a`: **enable NemoChonk recurrent rollback** (PR #35206), 2026-12-19 15:16:28 UTC.

## Apply-check result

A read-only temporary-index check of `chonk-v1.1.patch` against our exact `e5d71b5` base **failed**:

```text
error: patch failed: src/llama-moe-cache.cpp:2102
error: src/llama-moe-cache.cpp: patch does not apply
error: tests/test-backend-ops.cpp: does not exist in index
```

Applying upstream core on top of our existing local diff also conflicts. Likely drift points to inspect first:

- `000778bffea1f7a7a6cb2148efc115f104c6be2d`: MoE-cache lookup decided after experts are pinned (PR #34577).
- `ef5421c58de4`: split `test-backend-ops` into per-op files (PR #35075).

The local clone is shallow and lacks the older `80ca635` object, so a pinned-base control was **not** completed and is not claimed. Subsequent checks that depended on a failed core application are not evidence of independent broadening/sniper compatibility.

## Upstream A/B evidence, with caveats

Saved RTX 3090 receipt: `rtx3090-v2-sniper-abba-receipt.json`. All listed comparisons report token parity, but that does not replace our top-1/KLD gate.

| Arm | Decode delta vs base-off | Prefill delta vs base-off |
|---|---:|---|
| `base_off_repeat` | +4.67% to +8.49% | -2.45% to +9.07% |
| `combo_all` | +7.47% to +8.69% | -2.29% cold; +5.83% to +11.45% elsewhere |
| `strike1_graph` | -5.23% cold to +7.51% | -22.12% cold, -8.22% warm; +4.73% to +5.24% on 4K suites |
| `strike2_lookahead` | +6.20% to +7.21% | -5.56% cold; +8.73% to +13.72% elsewhere |
| `strike3_splitjoin` | +7.03% to +9.61% | -2.35% cold; +4.94% to +8.96% elsewhere |

The repeat arm itself moves several percent, so these are candidates for a paired local ladder, not proven wins here. `strike1_graph` should not be first. No-MTP should remain first on our 12 GB card because MTP has been flat in our measurements.

The separate 12 GB receipt is **not directly comparable** with ours: RTX 3060 sm_86, 251.73 GiB host RAM, 8K context, MTP-2. It measured diverse-4K median **18.27 t/s decode / 388.83 t/s prefill**, and repeated-4K **20.95 / 483.66 t/s**. Our RTX 4070 pinned 6K no-MTP arm measured **49.33 t/s decode / 854.77 t/s pp4096**.

## Recommendation

1. Do not replace or stack onto the current benchmarked tree blindly.
2. Audit and deduplicate the new features first. Prefer isolated, default-off ports onto the known base, with a clean pinned-upstream reference build only as a comparison arm.
3. Evaluate `strike2_lookahead` and `strike3_splitjoin` before `strike1_graph`; evaluate the MXFP4 few-row MMQ and NemoChonk rollback master commits separately.
4. Use no-MTP bracketed warm-pass A/B first, then default-off inertness and exact-output checks. Promotion requires the full sm_89 build and teacher-forced top-1/KLD plus reference noise floor, not speed alone.

## Evidence saved

Public patches, README, build script, receipts, local diff, hashes, and apply logs are under:

`.local/nemochonk-recovery/upstream-chonk-20261219/`

See `SHA256SUMS`, `apply-core.log`, `apply-local-plus-core.log`, and `port-audit-task.md`. The audit task spec is also the handoff for `nemollama`.
