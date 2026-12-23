# NemoChonk worker plan for December 19, 2026

**First decision** — Can the RTX 4070 keep most of chonk.cpp’s pinned decode speed while leaving enough RAM for normal desktop use? Start with three independent audits. Then prepare a repeatable benchmark and quality check on copies. The first GPU window should use the existing binary.

**Status: ADOPTED by the user on 2026-12-19. Wave 1 completed supervisor review at 22:38 UTC. Wave 2 was approved and dispatched at 22:40 UTC.** Benchmark work runs on `nemoquant` as `task-9f28939f1d0a` / recovery dispatch `disp-6a3282889c34` on `t15s`. KLD work runs on `nemokldwire` as `task-e873226a857e` / `disp-76c49b542f27` on `t153`. Both seats were resumed at 22:48 UTC and verified working with zero unread items. The independent reviewer remains gated until both deliverables arrive. Wave 3 remains separately gated and was not dispatched. See `.local/nemochonk-recovery/next-20261219/review/` for Wave 1 acceptance and `wave2-receipts/cleanup-incident.md` for the terminal-release incident and recovery.

| Worker | Task | Dispatch | Assigned deliverable |
|---|---|---|---|
| nemollama | `task-6223b8cd45a5` | `disp-70ff301e17e2` | `.local/nemochonk-recovery/upstream-chonk-20261219/{port-audit,candidate-arms}.md` |
| nemoadastrata | `task-4a1f10733780` | `disp-e4292b7d638b` | `.local/nemochonk-recovery/next-20261219/strata/overlap.md` |
| nemopin | `task-dfd3719276e8` | `disp-d3c4b409eac9` | `.local/nemochonk-recovery/next-20261219/pinning/design.md` |

Exact briefs and spawn/resume receipts are under `.local/nemochonk-recovery/next-20261219/{briefs,receipts}/`. At dispatch the router was inactive, MemAvailable was 48,461 MiB, Vibe preflight matched version 3.2.3, and all three source identities below matched. No build, GPU job, serving change, commit or push was authorized or performed.

It accompanies the [inference review](INFERENCE-REVIEW-20261219.md), [framework assessment](../../../docs/inference-optimization-framework-20261219.md), [chonk.cpp audit](chonk-upstream-update-20261219.md) and [Strata and PolyStrata audit](../../../.local/nemochonk-recovery/upstream-pr-audit-20261219/README.md). Use the [handoff](NEXT-PLAN.md) for recovery context. Paths under `vendor/` and `.local/` require the original host.

## Dispatch these three first

Wave 1 reused all three existing chats together. If a seat is short of context, give its brief to a fresh reviewer with the same output boundary.

### Shared instructions

Work from the L3MS root. Read existing source, diffs, receipts and saved upstream refs. Only write your assigned report files. Preserve the dirty checkout, vendor trees, recovered artifacts and other workers’ outputs. If a destination exists, use a fresh suffixed directory and report its path. No builds, inference, GPU work, service changes, commits, pushes, new worktrees or worker dispatch. Keep the router paused. Return paths, file and line evidence, uncertainties, and exactly one recommended next experiment or a reason to stop.

Use `R=.local/nemochonk-recovery` and `W=$R/next-20261219`. The following identities were checked before drafting. Report any drift before drawing conclusions.

| Input | Expected identity |
|---|---|
| `vendor/llama.cpp-chonk` | `e5d71b5898c7`, working diff SHA-256 `92767bf9480a2dd6dd9b0738b62b900cab4c2196b2da85969bbd9004d5125321` |
| `vendor/strata-nemochonk-ab/src-pre` | `545158e5bb1e`, working diff SHA-256 `5ffaa30a5116e465eda7cc3fd60d0715756a96c06800bd811a251e772de64284` |
| `bench-models/nemochonk-kld.sh` | SHA-256 `68545b65498e634d60212c0fb4a1b6b43c36c3235b4a217b4a3c6bdfd34871c1` |

Use `git -C <tree> rev-parse HEAD`, `git -C <tree> status --short` and `git -C <tree> diff | sha256sum`. The diff hash alone excludes staged and untracked changes. A source hash cannot establish which binary produced an old row.

### 1. nemollama — isolate the chonk.cpp changes

Continue existing paused task `task-6223b8cd45a5` when dispatched. Follow its [original brief](../../../.local/nemochonk-recovery/upstream-chonk-20261219/port-audit-task.md) and retain its two assigned filenames, `$R/upstream-chonk-20261219/{port-audit,candidate-arms}.md`. Do not duplicate the task.

- Compare the local six patches with the saved core, broadening and sniper patches. Map each useful change to the actual NemoChonk call site, dependencies and a runtime signal that proves execution. Keep the two newer llama.cpp commits separate.
- Verify the defaults in [the saved sniper patch](../../../.local/nemochonk-recovery/upstream-chonk-20261219/chonk-v2-sniper-strikes.patch#L256). Split-join defaults **on** when unset. [Lookahead](../../../.local/nemochonk-recovery/upstream-chonk-20261219/chonk-v2-sniper-strikes.patch#L498) defaults **on once both streaming and selective streaming are enabled**. Design an explicit all-off control. Check stream selection and bookkeeping for changes even with split-join disabled.
- Inspect [the prefill pool constraint](../../../.local/nemochonk-recovery/upstream-chonk-20261219/chonk-v1.1.patch#L3049). The patch rejects a second non-borrowed cache pool. Explain whether splitting pinned and pageable groups would silently disable streaming, and give a fallback counter to detect it.
- Return the smallest independently testable change. For lookahead, compare selective streaming with lookahead explicitly off against the same setup with it on. Count prestage hits and fallback batches. Do not attribute the whole streaming stack to lookahead.

### 2. nemoadastrata — trace the Strata paths that actually run

Write `$W/strata/overlap.md`. Use `$R/upstream-pr-audit-20261219/ruben-strata.git`, local `src-pre`, and the recovered `nemopin`, `nemoport`, `nemoport2` and `nemoscratch` patches. For each candidate, give the affected buffer, producer, consumer, condition for execution, conflicting patches and verdict. Mark missing objects unverified.

- Check [f44ec65](https://github.com/RubenTorney/Strata/commit/f44ec652f07c82f85727cd8270a5790dcbc3246c) against the [local loader](../../../vendor/strata-nemochonk-ab/src-pre/engine/src/nemochonk/nc_engine.cu#L2313) and [group sizing](../../../vendor/strata-nemochonk-ab/src-pre/engine/src/nemochonk/nc_engine.cu#L3090). Pure MXFP4 pairs select `is_kquant=false` and already support 64-token GPU groups. The upstream extension targets the k-quant path. Defer it unless you identify changed instructions reachable with our exact shards.
- Compare [655888e](https://github.com/RubenTorney/Strata/commit/655888ecaded4082635459113511d93d8ff8de4d), [c1a08e4](https://github.com/RubenTorney/Strata/commit/c1a08e4120984ce4ba7a772c052eb747d1888617) and `37cad7f` to [raw mmap placement](../../../vendor/strata-nemochonk-ab/src-pre/engine/src/nemochonk/nc_engine.cu#L2399). The local trunk skips allocating the converted host arena. Trace raw W1/W2, conversion, LRU promotion, fallback and cleanup. Reject a port that silently pins zero bytes or restores a full duplicate arena.
- Evaluate [cc9a35f](https://github.com/RubenTorney/Strata/commit/cc9a35f9af3bf7c7f87312bb382ba7e8a9daaff2) separately. It maps CPU expert **outputs** for short decode steps. The recovered decode patch fetches expert **weights**. Check ring lifetime, stream ordering, graph capture and whether CPU work remains on the critical path.
- Triage `1f3cedc` against the actual 4,096-row shape, `89e6b4c` against scratch aliases, and `29a070a` against explicit chunk 512. Keep `f9dc280` and `7f95918` for the MTP/lookup path. Flag correctness risks without claiming they caused the 91.61% agreement result.
- Limit PolyStrata to #872 cache preservation and #909 host cache/read-ahead. Estimate extra resident and transient bytes. Defer dense MMQ, vision, multi-GPU work and wholesale engine updates.

### 3. nemopin — design the smallest useful partial-pinning experiment

Write `$W/pinning/design.md`. Focus on the current chonk.cpp binary and [run 3 log](chonk-ab/run3/chonk_pinned_ub4096/chonk_pinned_ub4096.log#L177). Leave upstream streaming compatibility to worker 1 and Strata transport to worker 2.

- Trace [Linux registration defaults](../../../vendor/llama.cpp-chonk/ggml/src/ggml-cuda/ggml-cuda.cu#L189), [whole-group eligibility](../../../vendor/llama.cpp-chonk/src/llama-moe-cache.cpp#L2101), [prefetch](../../../vendor/llama.cpp-chonk/src/llama-moe-cache.cpp#L2944) and borrowed compute-buffer groups. Separate requested switches, initialized groups and actual execution. Treat the launcher's 61% pinning comment as unverified. Do not force registration on this host.
- Compare bounded staging with pinning complete layers in separate groups. Account for page alignment, both matrices, pinned bytes, pageable fallback, duplicated pages, allocation failure, teardown and prompt-cache growth. A fully pinned layer costs 1,632 MiB before overhead. Give feasible whole-layer budgets and a way to select layers by measured miss bytes.
- Propose observable counters and a RAM admission rule. The old run started at 50,037 MiB available and fell to 1,553 MiB. That observed drop plus an 8 GiB target suggests **56,676 MiB** available before a repeat under similar conditions. This estimate is not a guarantee. Distinguish a diagnostic full-pin run from an everyday configuration. Never weaken the existing checks to make an arm run.

## Prepare the next window after the audits

These are separate follow-up assignments. Use isolated copies under the assigned output directory, synthetic fixtures and offline tests only. Supply a reviewable patch, test results and a dry-run example. Do not apply changes to shared files. Keep the first implementation small enough to reuse on a second model.

| Owner | Deliverable | Acceptance test |
|---|---|---|
| Benchmark worker | `$W/bench/` with one experiment definition and a dry-run adapter for [the existing harness](chonk-ab/run_chonk_lib.py). Reuse [profile fingerprints](../../../maintenance/profile_resolver.py#L914). | Replay run 2 and run 3 summaries offline. Flag 4,325 actual tokens under the 4,096 label. Give auto and pinned distinct runtime identities under the same profile. Mark absent fields unknown. Refuse a mismatched workload or overwritten run. |
| nemokldwire | `$W/quality/` with **one** merged script patch based on the live dirty script. Coordinate with nemocuda2 for the engine interface. Use [round 2 findings](../../../.local/nemochonk-recovery/review/patch-review-2-kld.md). | Test actual sequential application on copies, legacy top-1 mode, strict full-logit mode, wrong token IDs, missing/truncated chunks, insufficient disk and repeated labels. Preserve frozen profiles. Refuse to call top-1-only results a KLD pass. Budget about 4 GiB per Strata logits arm. |
| Independent reviewer | `$W/review/verdict.md` after the two patches arrive. | Reproduce fixture results from fresh copies. Verify the control fails the new negative tests where expected. Report separate go/no-go decisions for existing-binary benchmarks, Strata build and serving. |

The native chonk.cpp KLD run can proceed independently of the Strata patch once a GPU window and memory budget are approved. Keep [scratch/skew](../../../.local/nemochonk-recovery/review/patch-review-2-scratch.md) blocked pending geometry and MTP cap fixes.

## First approved GPU window

Use the existing chonk.cpp build. Keep one slot, context 6,144, batch and microbatch 4,096, 4,608 MiB expert cache, zero CPU share, q8_0 KV, compact GDP3, the same template, no MTP and the same greedy token IDs. Record the actual executable, effective environment, model hashes, workload hash and mode after the launcher makes its decision.

| Arm | Load mode | `LLAMA_MOE_CACHE_IN_GRAPH` | `LLAMA_NEMOCHONK_MOE_PREFETCH` | Comparison |
|---|---|---:|---:|---|
| S | auto | default | 1 | Reproduce current launcher fallback |
| A | auto | 0 | 0 | Explicit host-lookup baseline |
| B | none | 0 | 0 | A → B measures load mode with graph lookup and prefetch held off |
| C | none | 1 | 0 | B → C measures GPU lookup and fill eligibility |
| D | none | 1 | 1 | C → D measures shortcut prefetch |

S is a separate serving check. Adding A corrects a confound in the earlier four-arm sketch. Use control–candidate–control for each adjacent comparison. If full pinning lacks headroom, skip B–D, run S and A if safe, and test a prompt-cache cap separately. Never substitute an auto result for a skipped pinned arm.

- Before each arm, check the GPU lock, router state, CPU governor, RAM, swap activity and local disk. Use the repository preflight and a runtime memory watchdog. Preserve the initial router state. Record PCIe probe speed where available and reject cold-link runs below 20 GB/s.
- Separate startup, first request and warm samples. Use six warmups and at least six valid measured decodes of 384 generated tokens. Record completion counts and timed counts separately. Verify prompt lengths after templating, use identical workloads, and report medians and spread. Preserve raw outputs, failures, time to first token, cache hits, disk reads and peak VRAM.
- Use the same-GGUF f16 reference, fresh floor and identical token IDs for top-1, KLD and next-token accuracy. Confirm eight 1,024-token chunks and 4,088 scored positions. The previous chonk.cpp KLD used auto and a 5,632 MiB cache. Match the candidate’s mode and cache, document scoring-shape differences, and separately exercise real decode because batched scoring can bypass the small-batch graph path.
- Require accuracy within the reference binomial standard error, KLD well below 0.013, exact-output checks, one-switch ablations and retrieval at half and full usable context before serving. A speed result alone cannot qualify a build.

## Decision after the first window

The [fidelity evaluation](FIDELITY-EVAL-20261219.md) records the AtomicChat and ggml-org header comparison and separates engine checks, conversion loss and working fixes per hour. Keep the existing shards for the first window. Cross-quant task results are still outstanding.

If B recovers most of D’s advantage over A, prioritize bounded transfers. If C contributes most, preserve whole-group GPU eligibility. If D contributes most, preserve shortcut overlap and test isolated split-join next. Require counters and repeatable effects above control drift before choosing. If results are noisy, repeat the controls before writing a kernel.

For daily use, aim for at least **45 tok/s decode, 750 tok/s at an actual 4,096 prompt tokens and 8 GiB available RAM** throughout the workload. These are proposed targets. Any new engine patch still requires a separately approved isolated sm_89 build, unit tests, disabled-feature parity and the same speed and quality checks.
