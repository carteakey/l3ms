> Sanitized archive of `.local/nemochonk-recovery/upstream-chonk-20261219/review-2/port-audit-v2.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# chonk.cpp v1.2.0 + newer NemoChonk llama.cpp work — port audit, **v2 (corrected)**

Task `task-016`, dispatch `disp-016` (correction round 2), seat `nemollama`.
Supersedes `../port-audit.md`; that file is preserved unmodified. Read-only, CPU-only. No
builds, inference, GPU work, fetches, service changes, commits, pushes or worktrees; router
verified `inactive` and left paused. Corrections are itemised in `correction-log.md`.

Line numbers are **patch-file lines** unless marked "tree". Evidence paths are relative to
`.local/nemochonk-recovery/upstream-chonk-20261219/` for the patch bundle and to the L3MS root
for source, logs and receipts.

---

## 1. Drift

| Identity | Expected | Measured | Verdict |
| --- | --- | --- | --- |
| `vendor/llama.cpp-chonk` HEAD | `e5d71b5898c7…` | same | MATCH |
| its dirty diff sha256 | `92767bf9480a2dd6dd9b0738b62b900cab4c2196b2da85969bbd9004d5125321` | same, 23 files, +691/−82 | MATCH |
| `vendor/strata-nemochonk-ab/src-pre` | `545158e5bb1e…` / `5ffaa30a…4284` | same, 10 files | MATCH |
| `bench-models/nemochonk-kld.sh` | `68545b65…d34871c1` | same | MATCH |
| `llama-swap.service` | paused | `inactive` | MATCH |

Base-commit drift, unchanged and material: chonk.cpp pins upstream `80ca635e13fe`
(`LINUX.v1.2.md`, build step 1; both receipts' `pinned_baselines`), our tree is `e5d71b5`,
`NEXT-PLAN.md:106` records ours as **35 commits ahead** of `80ca635` and master
`a5377922fc65` as 53 ahead of ours. `80ca635e13fe`, `a5377922fc65`, `fc811bad2d1c`,
`67c5ad3dd50d` are all absent from the shallow clone → **unverified** here.

**The bundle does not apply to our tree** (`apply-core.log`, `apply-v2.log`): v1.1 fails at
`src/llama-moe-cache.cpp:2102`; broadening at `src/llama-graph.cpp:2625` and
`src/llama-moe-cache.cpp:1120`; sniper at `ggml/include/ggml-cuda.h:30`,
`ggml/src/ggml-cuda/graph.cuh:6`, `ggml/src/ggml-cuda/internal-ops.cu:101`,
`src/llama-moe-cache.cpp:1120`, `src/llama-moe-cache.h:116` — the same files our 23-file delta
owns. The local delta applies cleanly (`apply-local-plus-core.log`, `local_apply_rc=0`).
`apply-pinned-control.log` is invalid evidence (every path "does not exist in index").
**We have never benchmarked v1.1/v1.2 on this box**; the benched control is `e5d71b5` + local
delta.

## 2. What v1.2.0 is

`build_linux_cuda.sh` applies only `chonk-v1.1.patch` by default; `--v1.2`/`--v2` adds
broadening + sniper. Three independent stacks, switches opt-in:

| Stack | Lines / files | Switches |
| --- | --- | --- |
| `chonk-v1.1.patch` | 4,186 / 39 | `LLAMA_CHONK_GRAPH_CACHE`, `LLAMA_CHONK_PROFILE`, `LLAMA_DRAFT_GPU_ARGMAX`, `LLAMA_MMVQ_MXFP4_REUSE`, `LLAMA_MOE_CACHE_BORROW`, `…_FILL_CTAS`, `…_MAX_IN_GRAPH`, `…_STATS`, `LLAMA_MOE_PREFILL_STREAM`, `…_SELECTIVE`, `…_MIN_TOKENS`, `…_PREFILL_TRACE`, `LLAMA_NEMOCHONK_GDP3`, `LLAMA_TARGET_GREEDY_ARGMAX` |
| `chonk-v2-broadening.patch` | 1,050 / 13 | `LLAMA_CHONK_MOE_PREFETCH`, `LLAMA_NEMOCHONK_MOE_PREFETCH`, `LLAMA_MOE_CACHE_STATS` |
| `chonk-v2-sniper-strikes.patch` | 927 / 8 | `LLAMA_MOE_CACHE_SPLIT_JOIN`, `LLAMA_MOE_PREFILL_STREAM_LOOKAHEAD`, `…_LOOKAHEAD_K`, `LLAMA_CUDA_GRAPH_SLOTS`, `LLAMA_SPEC_VERIFY_BUCKETS`, `…_MAX_IN_GRAPH` (default changed) |

Helpers: `enabled()` requires the literal `"1"` (`chonk-v1.1.patch:2661-2664`);
`enabled_default_true()` is true unless `"0"` (`chonk-v2-sniper-strikes.patch:480-483`).
`CUDA_CACHE_FILL_STREAMS` is a compile-time `#define … 3`
(tree `ggml/src/ggml-cuda/internal-ops.cu:69`), re-striped by the sniper patch
(`:299-346`) — not a switch.

## 3. Feature matrix — **corrected observability column**

| Capability | local `e5d71b5`+23 | v1.1 | broadening | sniper | What we can actually read today |
| --- | --- | --- | --- | --- | --- |
| **text cache stats (hits, misses, CPU misses, hit rate, uploaded MiB, per ubatch class)** | **yes, unconditional** — tree `src/llama-moe-cache.cpp:1726` (`log_stats()` in `~impl()`) and `:2875-2896` | yes | yes | yes | 4 `llama_moe_cache:` INFO lines per run |
| large-batch copies, direct-I/O bytes, per-borrowed-group slots/fills | yes — same `log_stats()`, `:2888-2896` | yes | yes | yes | `large batches …`, `direct I/O …`, `CUDA0 compute buffer: N layers, S slots, filled K times` |
| JSON counters (`session_cache_stats`) incl. `prefill_fallback_count`, `prefill_stream_batches`, `selected/skipped_pairs`, `hit_rate_pct`, `h2d_mib_per_tok` | absent | yes (`chonk-v1.1.patch:2822`) | +prefetch/dir-io | — | nothing local |
| **streaming prefill** | absent | yes (`:2672`; gate `:3051-3136`) | — | — | nothing local |
| selective streaming | absent | yes (`:2673`) | — | — | nothing local |
| split-join (default **on**) | absent | — | — | yes (`:255-262`) | no counter, no log line |
| stream lookahead (default **on** when selective) | absent | — | — | yes (`:500`) | prestage pairs only in the v1.2 JSON |
| lookahead K override | absent | — | — | yes (`:619`) | — |
| MXFP4 reuse kernel, GDP3 profiles, graph cache/profile | absent | yes | — | — | env only |
| `MAX_IN_GRAPH` | `LLAMA_MOE_CACHE_IN_GRAPH` (different name) | default 8 | — | **default `max_batch`** (`:553-569`) | env only |

Mechanically verified this round: `grep -rl` over `vendor/llama.cpp-chonk/{src,ggml}` returns
**0 files** for `LLAMA_MOE_CACHE_STATS`, `LLAMA_MOE_PREFILL_STREAM`,
`LLAMA_MOE_CACHE_SPLIT_JOIN`, `LLAMA_MOE_PREFILL_STREAM_LOOKAHEAD`,
`LLAMA_CHONK_MOE_PREFETCH`, `LLAMA_MOE_CACHE_MAX_IN_GRAPH`, `LLAMA_SPEC_VERIFY_BUCKETS`,
`LLAMA_CUDA_GRAPH_SLOTS`. `chonk-ab/run-chonk-followup.py:20` exports
`LLAMA_MOE_CACHE_STATS=1` — a **no-op** in our build; the text block appears regardless.

**Corrected blind-spot list** (this replaces round 1's "blind to hit accounting"):
we *can* see per-ubatch hit rate, misses, uploaded MiB, large-batch copies, direct-I/O bytes and
one borrowed-group line. We *cannot* see (a) **why** a streaming-prefill attempt was refused,
(b) per-group structure beyond the single borrowed-device line — no group count, no
experts-per-group, no layer membership, (c) split-join or lookahead behaviour, (d) any
machine-readable JSON (harness must scrape text), (e) fill-eligibility decisions.

## 4. Sniper defaults change behaviour with every switch "off"

```c
/* chonk-v2-sniper-strikes.patch:256-260 */
const char * env = std::getenv("LLAMA_MOE_CACHE_SPLIT_JOIN");
return env == nullptr || *env == '\0' || strcmp(env, "0") != 0;    // ON by default
/* chonk-v2-sniper-strikes.patch:500 */
const bool stream_lookahead = stream_selective && enabled_default_true("LLAMA_MOE_PREFILL_STREAM_LOOKAHEAD");
/* chonk-v2-sniper-strikes.patch:553-569 */
static constexpr int64_t max_in_graph = 8;  →  static constexpr int64_t default_max_in_graph = max_batch;
```
An all-off sniper arm is **not** v1.1: set `LLAMA_MOE_CACHE_SPLIT_JOIN=0` explicitly and
`LLAMA_MOE_CACHE_MAX_IN_GRAPH=8` to reconstruct the v1.1 default.

## 5. Geometry of the served model — corrected to 28 MoE layers

Read-only header parse of both shards this round (independent of, and identical to,
`next-20261219/review/gguf-verification.txt`):

| | shard `00001` | shard `00002` | full model |
| --- | --- | --- | --- |
| tensors | 608 | 440 | **1,048 (1,048 unique, 0 duplicates)** |
| blocks | 24 (`0-23`) | 17 (`23-39`) | **40** |
| MoE layers | 16 (32 expert tensors) | 12 (24) | **28 (56 expert matrices)** |
| expert type | `GGML_TYPE_MXFP4` (39) | 39 | all MXFP4 |

`nemochonk.expert_count = 512`, `moe_latent_size = 768`,
`expert_feed_forward_length` = 28 nonzero entries of 40, `block_count = 40`,
`general.size_label = 512x5.2B`. Expert tensors: `ffn_down_exps [4096, 768, 512]`,
`ffn_up_exps [768, 4096, 512]`, contiguous.

**Per-slot arithmetic (per pool, unchanged by layer count):** 4096 × 768 = 3,145,728 weights
per matrix; MXFP4 = 4 bits + one E8M0 byte per 32 values = 0.53125 B/weight → **1.594 MiB per
expert per bank**, **pair_bytes ≈ 3.19 MiB**. The head floor `head × pair_bytes ≥ 1 GiB`
(`chonk-v1.1.patch:3039-3042`) needs `head ≥ 322`, i.e. **`n_slots ≥ 322 + 2×(512+1) = 1,348`**
≈ **4,297 MiB ≈ 4.20 GiB** of source pool.

**What 28 layers changes:** the same MiB buys fewer slots per layer — 1,445 slots over 19
non-moved MoE layers ≈ 76 of 512 experts per layer (~15%) — which is the mechanical reason
measured prefill hit rate is 18.87% (§7). It does not change `pair_bytes`, the 1,348-slot
floor, `banks.size() == 2`, or the `routes ≥ 2` predicate.

## 6. Streaming prefill: the gate, and the capacity verdict (revised)

`begin_prefill` (`chonk-v1.1.patch:3051`) refuses in this order; `++c.bulk.fallback` fires at
`:3061`, **before** every check below, so `prefill_fallback_count` cannot say which one fired.

| # | Predicate | Line |
| --- | --- | --- |
| 1 | `!c.stream_prefill` | `:3053` |
| 2 | `tokens <= 65`, then `< LLAMA_MOE_PREFILL_STREAM_MIN_TOKENS` (default 128) | `:3055-3062` |
| 3-8 | `!eligible`; `devices.size() != 1`; `cpu_share != 0`; `reader`; `n_copies != 1`; not CUDA | `:3064-3065` |
| 9-10 | per layer: `phys_il == il`, `g.host`, `experts.size() == 2`, both `GGML_TYPE_MXFP4`, equal `ne[2]`, contiguous; host buffer present | `:3068-3094` |
| 11 | **pool conflict** — for a non-borrowed group `if (p->pool && p->pool != &g) return false;`; borrowed groups exempt via `c.is_borrowed` | `:3082-3087` |
| 12-13 | `!p->pool \|\| routes.size() < 2 \|\| banks.size() != 2`; layout match vs `pool.ref` | `:3098-3104` |
| 14 | `prefill_head(...) < 0` (the 1 GiB floor) | `:3110` |
| 15 | `ggml_cuda_prefill_new` null | `:3129-3136` |

Our model passes 9-10 (all 56 expert tensors are MXFP4, `ne[2] = 512`, contiguous).

**Revised capacity verdict (this replaces round 1's "unreachable").** The floor is
**marginal but reachable**, not categorical:

* floor ≈ **4,297 MiB** of source pool (1,348 slots × 3.188 MiB);
* our pinned arm uses `--moe-cache-mib 4608` (`chonk-ab/run-chonk-followup.py:32-35`),
  `--moe-cache-cpu-share 0.00`, `--load-mode none` → ≈1,445 slots → head ≈ 419 slots ≈
  **1.30 GiB**, clearing the 1 GiB floor by ~30%;
* the vendor's 12 GB profile uses `--moe-cache-fit -fitt 2304`
  (`rtx3060-12gb-v1.1-receipt.json`, `server_commands`) → ≈722 slots → head negative →
  refusal at `:3110`;
* `--moe-cache-mib` is the knob that sets this (tree `common/arg.cpp:2805-2811`: "GPU cache
  size in MiB for the MoE experts kept in the CPU"), and `common_moe_cache_fit`
  (`common/common.cpp:1242`) derives it when `--moe-cache-fit` is used.

The 3060 receipt's `prefill_stream_batches = 0` with `prefill_fallback_count = 12` in every 4K
suite (and `prefill_selective = 0`) is therefore **consistent with a head-memory refusal at its
own cache size**, not proof that 12 GB can never run it. Cost if we ever port it: ≥ ~4.2 GiB of
a 12 GiB card (34%) goes to expert pool for the floor alone, on top of a measured 11,742 MiB
peak in the best arm — so a port would have to trade context or pool for it.

**Proposed upstream-quality fix (needs separate approval; not authorized now):** an
eligibility-reason counter incremented at each `return false` (STREAM_OFF, TOKENS, NO_ELIGIBLE,
MULTI_DEVICE, CPU_SHARE, READER, N_COPIES, NON_CUDA, LAYER_SHAPE, LAYER_TYPE, GROUP_NOT_HOST,
POOL_CONFLICT, NOT_PINNED, POOL_MISSING, BANKS, LAYOUT, HEAD_MEM, CUDA_PREFILL) surfaced with
`pool_group_id`, `pool_groups`, `pool_n_slots`, `pool_head`, `pair_bytes`, `head_mib_required`
in the stats output. Without it, no 12 GB operator can distinguish a misconfiguration from a
capacity refusal.

## 7. What our own runs already prove (new in v2)

The unconditional `log_stats()` block gives first-hand 12 GB evidence that round 1 missed
(`logs/results/nemochonk-20261218/chonk-ab/run3/chonk_pinned_ub4096/chonk_pinned_ub4096.log:1078-1081`,
arm `--moe-cache-mib 4608`, cpu-share 0, `-c 6144 -b/-ub 4096`, no MTP):

```
ubatch <= 8: hits = 584001, misses = 149510 (0 on the CPU), hit rate = 79.62%, uploaded = 476563.12 MiB
ubatch  > 8: hits =   4528, misses =  19471 (0 on the CPU), hit rate = 18.87%, uploaded =  62063.81 MiB
large batches: 38218 experts copied from the cache, 60909.94 MiB
CUDA0 compute buffer: 9 layers, 631 slots, filled 15 times
```

Readings that matter for any v1.2 decision:

* **Decode is cache-competent (79.62%) but prefill is not (18.87%)** — prefill misses 19,471
  times and accounts for 60.6 GiB uploaded, with 38,218 large-batch expert copies (60.9 GiB);
  decode accounts for 465 GiB. The counters are not documented as disjoint, so treat the
  large-batch line as possibly a subset of the ubatch-class totals rather than an addend.
  Prefill is a transfer-bound path on this box; that is the cost any streaming/split-join
  change would have to attack.
* The layout is **two groups**: a borrowed compute-buffer group of 9 layers with 631 slots,
  filled 15 times, plus the 4,608 MiB source group. Borrowed groups are exempt from the pool
  predicate (`:3082-3087`), so this shape does not by itself block a ported gate.
* `--moe-cache-mib` is a live, existing-binary knob for exactly the quantity the head floor
  depends on — so the pool question is measurable today without a build.

Speed rows (unchanged from round 1, `summary.json`): `chonk_pinned_ub4096` steady decode mean
**49.33 t/s** (45.41/49.88/50.65/51.38), pp4096 **850.44/854.77/853.96 t/s**, peak VRAM
11,742 MiB, startup 57.41 s, `min_ram_mib` 1,553. `pinned_ub2048` 49.50, pp4096 ≈ 660;
`pinned_ub512` 47.89, pp ≈ 312-316; `pinned_mtp2_q2k` 47.90 (MTP does not pay here).

## 8. The vendor receipts, read critically (unchanged)

**RTX 3060 12 GB** (`rtx3060-12gb-v1.1-receipt.json`; chonk fork `72aae5a`, base `80ca635`;
sm_86; 251.73 GiB RAM; `-c 8192`, MTP-2, q8_0 KV, `-fitt 2304`): `repeated_4k_128` median
decode 20.95 / prefill 483.66 / TTFT 8,468.78 ms; `diverse_prose_4k_128` 18.27 / 388.83 /
10,534.29 ms; `short_code` 18.5 cold / 19.22 warm; multiuser slots 1/2/4/8 decode
17.73/15.34/5.57/3.31, prefill 20.02/19.66/14.18/14.36; peak VRAM 9,729-9,909 MiB;
`h2d_mib_per_tok` 262-369. Its `short_code` "prefill" of 19.9 t/s is
`1/prompt_per_token_ms` on a ~50-token prompt (50.26 ms/token) — **first-token latency, not
throughput**; the same warning applies to the 3090 receipt's 26-95 t/s columns.

**RTX 3090 24 GB** (`rtx3090-v2-sniper-abba-receipt.json`; rentals, 128,942 MiB RAM, 48 cores,
PCIe 25 GB/s; v1.1+broadening+sniper; base `80ca635`): `base_off` 86.3 cold / 103.9 warm,
`base_off_repeat` 92.1 / 109.8, `strike2_lookahead` 91.9 / 111.4, `strike3_splitjoin` 93.4 /
111.2, `strike1_graph` 81.8 / 104.3, `combo_all` 93.8 / 112.7.
Control drift on an identical config is **+6.7% cold / +5.7% warm decode** and +9% warm
prefill, so lookahead (+7.2%) and split-join (+7.0%) are inside noise, and +1.5%/+1.3% against
the repeat arm. Lookahead provably ran (17,188 prestaged pairs, 11,551 hits, 67%) while
`prefill_stream_batches` stayed **2** — a decode gain from a mechanism that fired twice is not
plausible. `strike1_graph` (MAX_IN_GRAPH 32, GRAPH_SLOTS 128, VERIFY_BUCKETS 1,2,3) is a real
regression: cold prefill 27.6 → 21.5 t/s (−22.1%), decode −5.2%.

Maintainer's own Linux numbers (`LINUX.v1.2.md`, RTX 3090, 16K context, 24 GB tier, MTP-2,
median of 3): 4,355 in → 1,264.90 pp / 101.90 decode; 14,675 in → 1,614.06 pp / 102.99 decode;
experts 46,512 MiB pinned in host RAM, "64 GB of RAM is the practical minimum". Our 4K prefill
of 850-855 t/s is 9× the 3090 receipt's "warm prefill" and 0.67× the maintainer's 3090 figure —
further proof that those columns are not comparable to ours.

## 9. Base strategy (unchanged)

* **Reject** hand-porting onto `e5d71b5`: all three patches fail there, at exactly the files our
  delta owns; a hand rebase would confound engine and local changes.
* **Prefer** building the bundle on its pinned base `80ca635` with the vendor script
  (`--cuda-archs 89 --v1.2`), then re-applying our local delta as a separate measured layer.
  Requires a fetch (currently unauthorized) and one build (**not** authorized in the first
  GPU window).
* **Hold** `a5377922fc65`, `fc811bad2d1c` (PR #34768, CUDA few-row MMQ MXFP4), `67c5ad3dd50d`
  (PR #35206, recurrent rollback) as separate later candidates; all unverified here.
  `fc811bad2d1c` touches the MXFP4 expert matmul we actually use and is the most promising
  unexamined item.

## 10. Promotion gates (unchanged)

Speed gate (`cpu-power-state.sh check` = performance, `bench-env.sh` frontmatter,
`TG_WARMUP=6`/`TG_PROBES=4`, `tg_steady_mean`, PCIe ≥ 20 GB/s, `/proc/<pid>/io` for spill, one
change per arm, control repeated in-session); quality gate (teacher-forced top-1/KLD on
identical token ids via `bench-models/nemochonk-kld.sh` sha `68545b65…`, plus a reference
noise-floor rerun; pass = accuracy within the binomial SE and KLD ≪ 0.013); memory gate
(`free -m` available ≥ 12 GB before pinned runs, RAM watchdog — the pinned arm ends at 1,553
MiB); serve gate (`check-serving-configs.py --local-paths`, `--user systemctl`,
`l3ms-ctl.sh smoke`), router paused until a gate passes.

## 11. Go / no-go

* **No-go**: hand-porting the bundle onto `e5d71b5`.
* **No-go**: promoting split-join / lookahead / graph-slots on the 3090 ABBA receipt — every
  effect is inside control drift and lookahead's hard evidence coexists with 2 stream batches.
* **No-go**: assuming streaming prefill is a free win. Even in the best case it costs
  ≈4.2 GiB of pool (34% of the card) and requires a build that is not authorized.
* **Go (authorized)**: the approved existing-binary window, arms S/A/B/C/D, and specifically
  **arm C vs B** — see the recommendation.
* **Needs separate approval**: bundle build on `80ca635`, the eligibility-reason counter, a
  `--moe-cache-mib` ladder outside the window's fixed 4,608 MiB, and any of the three
  unverified commits.

## 12. Open uncertainties

* Pool-conflict (`:3082-3087`) vs head floor (`:3110`) as the actual 12 GB refusal — the
  2,304 MiB arithmetic points at head, but `-fitt` sizing and borrowed-group creation both
  move `n_slots`; unproven without a reason counter.
* 3.188 MiB/pair assumes each bank holds one expert matrix and that `n_slots` counts pairs;
  the measured "631 slots / 9 layers" line is consistent but not conclusive.
* Whether a ported build sees all 28 MoE layers in one non-borrowed group under
  `--load-mode none`; our measured layout is two groups (one borrowed).
* `LLAMA_MOE_CACHE_STATS` has no reader in our build, so no existing log row was gated by it.
* Receipt prefill columns are not comparable across suites or against our numbers.
* Nothing here is backed by a build or a run on this host; every claim is source, log,
  header or receipt text.

## 13. Recommended next experiment (one, inside the governing plan)

**Arm C vs arm B of the approved first GPU window, with the unconditional cache-stats block
captured.** Everything below is authorized by `WORKER-PLAN-20261219.md:3,74-101` and
`NEXT-PLAN.md:33,124,287`; no build, no new code, router paused, exclusive window via
`require_router_down` (`L3MS_GPU_ALLOW="hex"`) + `flock`, restored on exit.

Fixed: existing `vendor/llama.cpp-chonk` binary, one slot, `-c 6144`, `-b 4096 -ub 4096`,
`--moe-cache-mib 4608`, `--moe-cache-cpu-share 0.00`, q8_0 KV, `LLAMA_NEMOCHONK_GDP3=compact`,
no MTP, same template, same greedy token ids.

* B: `--load-mode none`, `LLAMA_MOE_CACHE_IN_GRAPH=0`, `LLAMA_NEMOCHONK_MOE_PREFETCH=0`
* C: `--load-mode none`, `LLAMA_MOE_CACHE_IN_GRAPH=1`, `LLAMA_NEMOCHONK_MOE_PREFETCH=0`
* order: B → C → B (control–candidate–control); six warmups, ≥6 measured decodes of 384
  tokens, pp at an actual 4,096 templated tokens, PCIe probe ≥ 20 GB/s, RAM watchdog,
  medians and spread.

Record per run, verbatim from the log: `llama_moe_cache: ubatch <= 8 …`,
`ubatch  > 8 …`, `large batches …`, `direct I/O …`, `CUDA0 compute buffer: N layers, S slots,
filled K times`, plus peak VRAM, TTFT and `/proc/<pid>/io read_bytes`.

Why this one: it is the plan's own "GPU lookup and fill eligibility" comparison, it is runnable
today, and the stats block is the only per-run visibility we have (79.62% decode / 18.87%
prefill in the pinned run) — the exact quantity a v1.2 streaming or split-join port would have
to improve. A speed delta without a movement in that block is not a mechanism.

Stop rule: if C and B differ by less than the B–B control spread on steady decode, record "no
measurable effect from `LLAMA_MOE_CACHE_IN_GRAPH` at 4,608 MiB on 12 GB", close the ladder, and
take any further work to a separately approved build (starting with `fc811bad2d1c` under the
KLD gate), not to more knob arms.
