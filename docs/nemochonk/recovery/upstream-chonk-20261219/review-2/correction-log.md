> Sanitized archive of `.local/nemochonk-recovery/upstream-chonk-20261219/review-2/correction-log.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Correction log — round 2, `task-016`

Dispatch `disp-016`. Read-only, CPU-only correction review. Original deliverables
(`../port-audit.md`, `../candidate-arms.md`) left untouched; this round writes only
`review-2/{port-audit-v2.md, candidate-arms-v2.md, correction-log.md}`.
No builds, inference, GPU work, fetches, service changes, commits, pushes or worktrees.
`llama-swap.service` verified `inactive`; router left paused.

Evidence rechecked first-hand in this round, not taken on trust:
`vendor/llama.cpp-chonk/src/llama-moe-cache.cpp:1726` and `:2875-2896`;
`logs/results/nemochonk-20261218/chonk-ab/run3/chonk_pinned_ub4096/chonk_pinned_ub4096.log:1078-1081`;
`vendor/llama.cpp-chonk/common/arg.cpp:2805-2811` (`--moe-cache-mib`);
`common/common.cpp:1242` (`common_moe_cache_fit`);
an independent header parse of **both** GGUF shards (below);
`logs/results/nemochonk-20261218/WORKER-PLAN-20261219.md:3,25-31,74-101` and
`NEXT-PLAN.md:33,124,287` (authorization).

Drift: unchanged from round 1. `vendor/llama.cpp-chonk` `e5d71b5…`, diff sha
`92767bf9…5321`, 23 files; `src-pre` `545158e5…`, diff `5ffaa30a…284`;
`bench-models/nemochonk-kld.sh` `68545b65…34871c1`; router `inactive`.

---

## Correction 1 — the local tree *does* have cache statistics (claim withdrawn)

**What I wrote (wrong).** `../port-audit.md` §3: "local file count is 0 for
`LLAMA_MOE_CACHE_STATS` … That matches the benchmark logs: no `MOE_CACHE_STATS` line appears
anywhere in `logs/results/nemochonk-20261218/chonk-ab/**`", under the heading that we are
"blind to group structure, fallback reasons, hit accounting and split-join effects".

**What the source and logs show.**

* `vendor/llama.cpp-chonk/src/llama-moe-cache.cpp:1726` — `log_stats();` is called
  **unconditionally** from `~impl()`, after the final `download(g)` loop and before the trace
  file is closed. No env gate.
* `vendor/llama.cpp-chonk/src/llama-moe-cache.cpp:2875-2896` — `log_stats()` emits
  hits, misses, CPU misses, hit rate, uploaded MiB for two ubatch classes
  (`ubatch <= 8`, `ubatch  > 8`), large-batch copies (`stats_copy`), direct-I/O bytes and the
  compute-buffer line (`groups[d.borrow.ig].layers.size()`, `n_slots`, `d.n_fill`).
* `logs/results/.../run3/chonk_pinned_ub4096/chonk_pinned_ub4096.log:1078-1081` — all four
  lines present, with real numbers quoted in Correction 3.
* `LLAMA_MOE_CACHE_STATS` genuinely has **no reader** in the local `src/` or `ggml/`
  (`grep -rl` → 0 files), while `chonk-ab/run-chonk-followup.py:20` exports it. So the run3
  driver sets a variable that does nothing, and the text block is emitted regardless.

**Conclusion that changes.** "Blind to hit accounting" is **withdrawn**. Basic hit/miss,
per-ubatch-class hit rate, uploaded MiB, large-batch copies, direct-I/O bytes and per-group
slot/fill counts are all observable **today, with the existing binary**. What remains absent
in the local tree, and is a real blind spot: (a) eligibility **reasons** for streaming
prefill refusals; (b) any per-group identity beyond one line per borrowed device
(no group count, no expert count per group, no list of layers per group); (c) split-join
effects; (d) machine-readable JSON counters (the local block is human-readable text only,
so a harness must scrape it); (e) lookahead prestage accounting. Sections of the v2 audit are
rewritten accordingly.

## Correction 2 — full-model geometry is 40 blocks / 28 MoE layers, not 16

**What I wrote (wrong).** `../candidate-arms.md` §0 and `../port-audit.md` §5b describe the
model as "608 tensors … 16 MoE layers", and §5b's `grep` of the load log presented shard-1
metadata as if it were the model.

**Independent recheck (this round).** I parsed the GGUF headers of **both** shards with a
standalone reader and reproduced the review's numbers exactly:

| | shard 1 | shard 2 | combined |
| --- | --- | --- | --- |
| tensors | 608 | 440 | **1,048 rows, 1,048 unique names, 0 duplicates** |
| block indices present | 24 (`blk.0-23`) | 17 (`blk.23-39`) | **40 blocks (`0-39`)** |
| MoE layers (expert tensors) | 16 (32 tensors) | 12 (24 tensors) | **28 layers, 56 expert matrices** |
| expert tensor type | `GGML_TYPE_MXFP4` = 39 | 39 | all 39 |

Shard-1 metadata: `nemochonk.block_count = 40`, `expert_count = 512`,
`expert_feed_forward_length` has **28 nonzero entries out of 40** (so the 40-block model has
28 MoE blocks, matching the tensor evidence), `moe_latent_size = 768`.
Cross-check with `../next-20261219/review/gguf-verification.txt`: identical
(1,048 / 40 / 28 / 56, `duplicate_names=0`).

**Conclusions that change.**

* Every "16 MoE layers" / "608 tensors" / "32 expert matrices" statement is corrected to
  **28 MoE layers / 1,048 tensors / 56 expert matrices** across 40 blocks.
* The **per-slot arithmetic does not change**: one expert pair is `2 × (4096×768 weights)`
  at MXFP4 ≈ **3.19 MiB**, and the head floor `head × pair_bytes ≥ 1 GiB` still needs
  `head ≥ 322`, i.e. `n_slots ≥ 322 + 2×(512+1) = 1,348` for a group with 512 experts. These
  are **per-pool** quantities and are independent of how many layers the model has.
* What **does** change with 28 layers: (i) the same MiB budget buys each layer fewer slots —
  `1,445` slots spread over the non-moved MoE layers is ~76 experts per layer of 512 (~15%),
  not the ~90 of a 16-layer mental model; (ii) the pool must therefore place **all 28 routed
  layers in one non-borrowed group** to satisfy the single-pool predicate, or leave the moved
  layers in a borrowed group that is exempt — and the local build's measured layout is exactly
  that two-group shape (Correction 3); (iii) low per-layer residency is the mechanical reason
  the measured prefill hit rate is 18.87%.
* `p->routes.size() < 2` is trivially satisfied at 28 layers; `banks.size() != 2` is a per-pool
  property and unchanged.

## Correction 3 — self-correction: the 1 GiB head floor is *marginal*, not unreachable

The dispatch did not ask for this, but the geometry recheck (#2) exposed an over-claim in my
own §5b and it changes the recommendation, so it is logged here rather than silently edited.

**What I wrote (too strong).** "≈4.2 GiB of VRAM just to satisfy the head floor … A 4.2 GiB
pool cannot fit next to the trunk and KV", presented as "the 1 GiB head floor looks
unreachable on 12 GB".

**What the evidence shows.**

* The floor is `n_slots ≥ 1,348` ≈ **4,297 MiB ≈ 4.20 GiB** of *source* pool at 3.188 MiB/slot.
* Our own pinned arm runs `--moe-cache-mib 4608`
  (`chonk-ab/run-chonk-followup.py:32-35`), which is **above** that floor:
  `(4608 − 1026×3.188)/3.188 ≈ 419` slots of head ≈ 1.30 GiB ≥ 1 GiB, ~30% margin.
* The existing binary's own stats line confirms a two-group layout with a borrowed group of
  **9 layers, 631 slots, filled 15 times**
  (`run3/…/chonk_pinned_ub4096.log:1081`), so 631-slot groups are real and `n_slots` is
  computed from MiB via `common/common.cpp:1242` → `--moe-cache-mib` (`common/arg.cpp:2805-2811`,
  "GPU cache size in MiB for the MoE experts kept in the CPU").
* The vendor's 12 GB receipt instead uses `--moe-cache-fit -fitt 2304`
  (`rtx3060-12gb-v1.1-receipt.json`, `server_commands`), i.e. a ≈2,304 MiB pool ≈ 722 slots,
  which is **below** 1,348 → `prefill_head() < 0` → refusal at `chonk-v1.1.patch:3110`.

**Conclusion that changes.** Streaming prefill on a 12 GB card is **capacity-marginal, not
categorically impossible**: it needs ≥ ~4.3 GiB of the 12 GiB expert pool, which our own
4,608 MiB configuration would clear by ~30%, whereas the vendor's 2,304 MiB 12 GB profile
cannot. The 3060 receipt's `prefill_stream_batches = 0` / `prefill_fallback_count = 12` is
therefore *consistent with a head-memory refusal at its own cache size* — a far better
explanation than my "unreachable" claim, and still only a hypothesis until a reason counter
exists. Practical consequence: the first thing worth measuring on this box is the
**pool-size ↔ hit-rate ↔ hit-rate-per-ubatch** curve with the existing binary, because that is
the same knob the head floor depends on.

Also corrected here: round 1's recommendation described our control arm as
"same `-lm none`/`-cmoe`/`--moe-cache-fit` config as `chonk_pinned_ub4096`". Those flags belong
to the **3060 receipt**, not our arm; `chonk-ab/run-chonk-followup.py:32-35` shows our pinned
arm as `--load-mode none --moe-cache-mib 4608 --moe-cache-cpu-share 0.00 -c 6144 -b 4096
-ub 4096 -lv 4` with `LLAMA_NEMOCHONK_GDP3=compact`,
`LLAMA_NEMOCHONK_MOE_PREFETCH=1`, `LLAMA_MOE_CACHE_STATS=1`. The v2 files use the actual flags.

## Correction 4 — recommendation realigned to the governing plan (no build, existing binary)

**What I wrote (out of authorization).** `../port-audit.md` §11 recommended, as *the* next
experiment, "the reason-counter arm": build the bundle on `80ca635` and add an
eligibility-reason enum. `../candidate-arms.md` §0 likewise listed router stop/restart and a
fresh CUDA build as prerequisites.

**Governing constraints (verified).** `WORKER-PLAN-20261219.md:3` — "The first GPU window
should use the existing binary"; `:25` (shared instructions) — no builds, no GPU work, keep
the router paused; `NEXT-PLAN.md:33` — Wave 3 is "a separately approved GPU window using the
**existing chonk.cpp binary**, arms S/A/B/C/D … No new engine patch is authorized by Wave 1";
`NEXT-PLAN.md:124` — "do not introduce new upstream code in that window";
`NEXT-PLAN.md:287` — exclusive window via `require_router_down` + `flock`, restored on exit.

**Conclusion that changes.** The bundle build and the reason-counter arm are reclassified as
**alternatives requiring separate explicit approval**, not the automatic next step. The
recommended next experiment is now inside arms S/A/B/C/D with the existing binary
(see `port-audit-v2.md` §11): **arm C vs arm B** (`LLAMA_MOE_CACHE_IN_GRAPH` 0 → 1 at
`--load-mode none`, prefetch 0), control–candidate–control, with the unconditional
`llama_moe_cache:` text stats captured per run — the only per-run eligibility/hit visibility
we have without a new build, and the arm the plan itself labels "GPU lookup and fill
eligibility".

---

## Preserved findings (re-verified, unchanged)

1. **The v1.2.0 bundle does not apply to our tree.** `apply-core.log`
   (`src/llama-moe-cache.cpp:2102`), `apply-v2.log` (`src/llama-graph.cpp:2625`,
   `src/llama-moe-cache.cpp:1120`, `ggml/include/ggml-cuda.h:30`, `graph.cuh:6`,
   `internal-ops.cu:101`, `llama-moe-cache.h:116`), while the local delta applies
   (`local_apply_rc=0`). `apply-pinned-control.log` remains invalid evidence (all files
   "does not exist in index", i.e. unpopulated index).
2. **Split-join defaults on.** `chonk-v2-sniper-strikes.patch:256-260`
   (`env == nullptr || *env == '\0' || strcmp(env,"0") != 0`).
3. **Lookahead defaults on once streaming and selective streaming are both `"1"`.**
   `chonk-v2-sniper-strikes.patch:500` together with `enabled()` requiring the literal `"1"`
   (`chonk-v1.1.patch:2661-2664`). Note for the reviewer: the plan's anchor for this is
   `…#L498`; the statement itself is at **L500** (L480-483 is `enabled_default_true`). Same
   fact, 2-line anchor drift.
4. **Sniper also moves the baseline**: `default_max_in_graph = max_batch`
   (`chonk-v2-sniper-strikes.patch:553-569`), so an "all-off" sniper arm is not v1.1.
5. **Control-drift criticism of the 3090 ABBA receipt stands**: `base_off` 86.3 → `base_off_repeat`
   92.1 cold (+6.7%) and 103.9 → 109.8 warm (+5.7%) on an identical config; the +7.2% (lookahead)
   and +7.0% (split-join) point estimates are inside that drift, and +1.5%/+1.3% against the
   repeat arm. Lookahead's 17,188 prestaged pairs with `prefill_stream_batches = 2` remains
   mechanistically implausible as a decode win.
6. **`strike1_graph` is a regression**: cold prefill 27.6 → 21.5 t/s (−22.1%), decode −5.2%.
7. **Commits absent from the shallow clone stay unverified**: `80ca635e13fe`, `a5377922fc65`,
   `fc811bad2d1c` (PR #34768), `67c5ad3dd50d` (PR #35206). `NEXT-PLAN.md:106` adds that our
   `e5d71b5` is 35 commits ahead of chonk's pinned `80ca635`, and master `a5377922fc65` is 53
   ahead of ours — consistent with my drift note, still not verifiable without a fetch.

## Remaining uncertainties

* Whether the pool-conflict predicate (`chonk-v1.1.patch:3082-3087`) or the head floor
  (`:3110`) is what refuses streaming on a 12 GB card — the 2,304 MiB arithmetic says head,
  but `-fitt` sizing and borrowed-group creation can both alter `n_slots`; unproven without a
  reason counter.
* My 3.188 MiB/pair estimate assumes each bank holds one expert matrix (`nb[2]` = per-expert
  stride) and that `n_slots` counts expert pairs; the measured "631 slots / 9 layers" line is
  consistent but does not prove the unit.
* Whether a ported build would see all 28 MoE layers in one non-borrowed group under
  `--load-mode none`; the local build's measured layout has two groups, and borrowed groups
  are exempt from the pool predicate but must still pass the per-layer checks.
* The vendor receipts' prefill columns remain non-comparable across suites (short-prompt
  "prefill" is first-token latency; 4K prefill is 388–484 t/s there vs 850–855 t/s measured
  here).
* `LLAMA_MOE_CACHE_STATS` is a no-op in our build, so run3/log rows cannot be assumed to have
  been gated by it; the text block appears in every run whether or not the env var is set.

## Recommended next experiment (one, inside the governing plan)

**Arm C vs arm B of the approved window, with the unconditional cache-stats block captured.**
Existing binary, no build, router paused, exclusive GPU window per `NEXT-PLAN.md:287`
(`require_router_down`, `L3MS_GPU_ALLOW="hex"`, `flock`, restore on exit). Fixed per
`WORKER-PLAN-20261219.md:74-77`: one slot, `-c 6144`, `-b/-ub 4096`, `--moe-cache-mib 4608`,
`--moe-cache-cpu-share 0.00`, q8_0 KV, compact GDP3, no MTP, same template, same greedy token
ids.

* B: `--load-mode none`, `LLAMA_MOE_CACHE_IN_GRAPH=0`, `LLAMA_NEMOCHONK_MOE_PREFETCH=0`
* C: `--load-mode none`, `LLAMA_MOE_CACHE_IN_GRAPH=1`, `LLAMA_NEMOCHONK_MOE_PREFETCH=0`
* shape: B → C → B (control–candidate–control), six warmups, ≥6 measured decodes of 384
  tokens, pp at an actual 4,096 templated tokens, PCIe probe ≥ 20 GB/s, RAM watchdog,
  medians + spread.

Read after each run, from the log, not inferred: `llama_moe_cache: ubatch <= 8 …`,
`ubatch  > 8 …`, `large batches …`, `direct I/O …`, `CUDA0 compute buffer: N layers, S slots,
filled K times`. Question answered: does GPU-side lookup/fill eligibility move decode and
prefill on 12 GB, and what does the per-ubatch hit rate do while it does — the same quantity
the (unavailable) streaming prefill would have to improve. Stop rule: if B and C differ by
less than the B–B control spread on steady decode, record "no measurable effect from
`IN_GRAPH` at 4,608 MiB" and stop the ladder; do not open a build to chase it.
