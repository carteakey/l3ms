> Sanitized archive of `.local/nemochonk-recovery/upstream-chonk-20261219/port-audit.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# chonk.cpp v1.2.0 + newer NemoChonk llama.cpp work — port audit

Task `task-016`, dispatch `disp-019`, seat `nemollama`, wave 1.
Read-only, CPU-only audit. No builds, no inference, no GPU work, no service or router
changes, no fetches, no commits, no worktrees. Router (`llama-swap.service`) verified
`inactive` at 2026-12-19T22:27:10Z and left untouched. Nothing outside this directory and
`candidate-arms.md` was written.

Evidence bundle: `<L3MS_ROOT>/.local/nemochonk-recovery/upstream-chonk-20261219/`
(`chonk-v1.1.patch`, `chonk-v2-broadening.patch`, `chonk-v2-sniper-strikes.patch`,
`local-e5d71b5-plus-patches.patch`, `LINUX.v1.2.md`, `README.main.md`,
`build_linux_cuda.main.sh`, `rtx3090-v2-sniper-abba-receipt.json`,
`rtx3060-12gb-v1.1-receipt.json`, `apply-*.log`, `audit-index-*`, `SHA256SUMS`).
Host measurements: `logs/results/nemochonk-20261218/chonk-ab/run{2,3,4}/summary.json`.

All line numbers below are **patch-file line numbers** (`file:line` of the `.patch` itself)
unless they say "tree", in which case they are `vendor/llama.cpp-chonk/<path>:<line>`.

---

## 1. Drift check (reported before any conclusion)

| Identity | Dispatch expected | Measured now | Verdict |
| --- | --- | --- | --- |
| `vendor/llama.cpp-chonk` HEAD | `e5d71b5898c758d9eb3f5a1ab464c41848afb9e7` | same | MATCH |
| that tree's dirty diff | sha256 `92767bf9480a2dd6dd9b0738b62b900cab4c2196b2da85969bbd9004d5125321` | same (`local-diff.sha256`, 23 files, +691/−82) | MATCH |
| `vendor/strata-nemochonk-ab/src-pre` HEAD | `545158e5bb1efe057a134a6117883744731b8b47` | same | MATCH |
| its dirty diff | sha256 `5ffaa30a5116e465eda7cc3fd60d0715756a96c06800bd811a251e772de64284` | same (10 files) | MATCH |
| `bench-models/nemochonk-kld.sh` | sha256 `68545b65…` | same (uncommitted modifications preserved) | MATCH |
| `llama-swap.service` | paused | `inactive` | MATCH |
| `MemAvailable` | 48,461 MiB | 44,731 MiB | benign drift (buff/cache churn, no new process) |

Two drifts that **do** change the analysis, both pre-existing and neither caused by this audit:

1. **Base-commit drift.** chonk.cpp v1.2.0 pins upstream llama.cpp `80ca635e13fe0baadbb82861e5937b0400ce7ba2`
   (`LINUX.v1.2.md`, "Build" step 1; confirmed independently in both receipts,
   `pinned_baselines.upstream_llama_cpp_commit`). Our tree is `e5d71b5…`, which is **not**
   that commit, and `80ca635e13fe`, `a5377922fc65`, `fc811bad2d1c` (PR #34768, CUDA few-row
   MMQ MXFP4) and `67c5ad3dd50d` (PR #35206, NemoChonk recurrent rollback) are all **absent
   from the shallow clone**. Fetching was out of scope, so everything about those four
   commits is **unverified** in this report.
2. **The bundle does not apply to our tree.** The recorded apply attempts are unambiguous:
   * `apply-core.log`: `chonk-v1.1.patch` → `error: patch failed: src/llama-moe-cache.cpp:2102`,
     `error: src/llama-moe-cache.cpp: patch does not apply`,
     `tests/test-backend-ops.cpp: does not exist in index`.
   * `apply-v2.log`: broadening → `src/llama-graph.cpp:2625`, `src/llama-moe-cache.cpp:1120`
     do not apply (`broadening_apply_rc=1`); sniper → `ggml/include/ggml-cuda.h:30`,
     `ggml/src/ggml-cuda/graph.cuh:6`, `ggml/src/ggml-cuda/internal-ops.cu:101`,
     `src/llama-moe-cache.cpp:1120`, `src/llama-moe-cache.h:116` (`sniper_check_rc=1`).
   * `apply-local-plus-core.log`: `local_apply_rc=0` (the local 23-file delta applies
     cleanly), then `core_check_rc=1` on the same 23 files.
   * `apply-pinned-control.log` is **not** evidence of anything: every file reports
     "does not exist in index", i.e. `git apply` ran against an unpopulated index. Treat the
     benched control as **`e5d71b5` + the local 23-file delta**, not as a bundle control.

Consequence that governs the rest of this audit: **we have never benchmarked chonk.cpp
v1.1/v1.2 on this box.** Our `chonk_pinned_*` arms are the local fork slice (`-lm none`,
pinned expert residency), so every receipt number below is somebody else's binary on
somebody else's silicon.

---

## 2. What "v1.2.0" actually is

`build_linux_cuda.sh` applies **only** `chonk-v1.1.patch` by default; `--v1.2` / `--v2` adds
`chonk-v2-broadening.patch` + `chonk-v2-sniper-strikes.patch` (`LINUX.v1.2.md`, build options
table). So "v1.2.0" is a bundle of three independent stacks, and the v1.2 switch surface is
**opt-in, not default** — the receipts differ in which stack they carry (see §6).

| Stack | Size | Files | Runtime switches it introduces |
| --- | --- | --- | --- |
| `chonk-v1.1.patch` | 4,186 lines | 39 | `LLAMA_CHONK_GRAPH_CACHE`, `LLAMA_CHONK_PROFILE`, `LLAMA_DRAFT_GPU_ARGMAX`, `LLAMA_MMVQ_MXFP4_REUSE`, `LLAMA_MOE_CACHE_BORROW`, `LLAMA_MOE_CACHE_FILL_CTAS`, `LLAMA_MOE_CACHE_MAX_IN_GRAPH`, `LLAMA_MOE_CACHE_STATS`, `LLAMA_MOE_PREFILL_STREAM`, `…_STREAM_SELECTIVE`, `…_STREAM_MIN_TOKENS`, `…_PREFILL_TRACE`, `LLAMA_NEMOCHONK_GDP3`, `LLAMA_TARGET_GREEDY_ARGMAX` |
| `chonk-v2-broadening.patch` | 1,050 lines | 13 | `LLAMA_CHONK_MOE_PREFETCH`, `LLAMA_NEMOCHONK_MOE_PREFETCH`, `LLAMA_MOE_CACHE_STATS` |
| `chonk-v2-sniper-strikes.patch` | 927 lines | 8 | `LLAMA_MOE_CACHE_SPLIT_JOIN`, `LLAMA_MOE_PREFILL_STREAM_LOOKAHEAD`, `LLAMA_MOE_PREFILL_LOOKAHEAD_K`, `LLAMA_CUDA_GRAPH_SLOTS`, `LLAMA_SPEC_VERIFY_BUCKETS`, `LLAMA_MOE_CACHE_MAX_IN_GRAPH` (default changed) |

Two helper semantics matter for every arm design:

* `enabled(name)` — `chonk-v1.1.patch:2661-2664` — returns true **only** if the value is
  exactly `"1"`. All v1.1 switches (`STREAM`, `SELECTIVE`, `STATS`, `TRACE`) are opt-in.
* `enabled_default_true(name)` — `chonk-v2-sniper-strikes.patch:480-483` — true unless the
  value is literally `"0"`.

`CUDA_CACHE_FILL_STREAMS` is **not** a switch: it is a compile-time
`#define … 3` (tree `ggml/src/ggml-cuda/internal-ops.cu:69`). The sniper patch reworks how
fills are striped across those streams (`chonk-v2-sniper-strikes.patch:299-346`, new
`fill_next` round-robin and per-fill `stream` bookkeeping) — code change, no env gate.

---

## 3. Feature matrix: local tree vs each stack

| Capability | local `e5d71b5`+23 | v1.1 | broadening | sniper | Runtime signal we can read today |
| --- | --- | --- | --- | --- | --- |
| MXFP4 reuse kernel `mul_mat_vec_q_mxfp4_reuse` | absent | yes (`:1799-1957`) | — | — | `LLAMA_MMVQ_MXFP4_REUSE` |
| GDP3 profiles | absent | yes | — | — | `LLAMA_NEMOCHONK_GDP3` |
| graph cache / profile dump | absent | yes | — | — | `LLAMA_CHONK_GRAPH_CACHE`, `LLAMA_CHONK_PROFILE` |
| MoE prefetch | yes (`LLAMA_NEMOCHONK_MOE_PREFETCH`) | yes | adds `LLAMA_CHONK_MOE_PREFETCH` | — | env only |
| MoE cache borrow / fill CTAs | absent | yes | — | — | env only |
| max-in-graph | `LLAMA_MOE_CACHE_IN_GRAPH` (different name) | `LLAMA_MOE_CACHE_MAX_IN_GRAPH`, default 8 | — | **default changed to `max_batch`** (`:553-569`) | env only |
| numbered cache stats JSON | absent | yes (`:2822` etc.) | +prefetch/dir-io counters | — | `LLAMA_MOE_CACHE_STATS=1` → `session_cache_stats` |
| **streaming prefill** | **absent** | yes (`:2672`, gate `:3051-3136`) | — | — | `prefill_stream_batches`, `prefill_fallback_count` |
| selective streaming | absent | yes (`:2673`) | — | — | `prefill_selective/selected_pairs/skipped_pairs` |
| **split-join, default ON** | absent | — | — | yes (`:255-262`) | none — invisible |
| **stream lookahead, default ON when selective** | absent | — | — | yes (`:500`) | `prefill_prestaged_pairs`, `prefill_prestage_hit_pairs` |
| lookahead K override | absent | — | — | yes (`:619`) | env only |
| spec-verify buckets / graph slots | absent | — | — | yes | env only |

Verified mechanically, one line per switch (`grep -rl <name> vendor/llama.cpp-chonk/{src,ggml}`):
**local file count is 0 for every one of `LLAMA_MOE_PREFILL_STREAM`,
`LLAMA_MOE_CACHE_SPLIT_JOIN`, `LLAMA_MOE_PREFILL_STREAM_LOOKAHEAD`, `LLAMA_MOE_CACHE_STATS`,
`LLAMA_CHONK_MOE_PREFETCH`, `LLAMA_MOE_CACHE_MAX_IN_GRAPH`, `LLAMA_SPEC_VERIFY_BUCKETS`,
`LLAMA_CUDA_GRAPH_SLOTS`.** Only `CUDA_CACHE_FILL_STREAMS` exists locally, and only as the
`#define` above. That matches the benchmark logs: no `MOE_CACHE_STATS` line appears anywhere
in `logs/results/nemochonk-20261218/chonk-ab/**` (that switch does not exist in our build).

**So today we are blind to group structure, fallback reasons, hit accounting and split-join
effects.** Any arm on our current binary can only measure wall-clock deltas.

---

## 4. The sniper stack changes behaviour even with every switch "off"

Two exact lines, both default-ON:

```c
/* chonk-v2-sniper-strikes.patch:256-260 */
const char * env = std::getenv("LLAMA_MOE_CACHE_SPLIT_JOIN");
return env == nullptr || *env == '\0' || strcmp(env, "0") != 0;     // default: enabled
```
```c
/* chonk-v2-sniper-strikes.patch:500 */
const bool stream_lookahead = stream_selective && enabled_default_true("LLAMA_MOE_PREFILL_STREAM_LOOKAHEAD");
```

and one default **change** that also moves the baseline:

```c
/* chonk-v2-sniper-strikes.patch:553-569 */
static constexpr int64_t max_in_graph = 8;
static constexpr int64_t default_max_in_graph = max_batch;          // was: max_in_graph
```

Therefore: an "all switches off" arm on a sniper build is **not** v1.1. Split-join must be
disabled explicitly (`LLAMA_MOE_CACHE_SPLIT_JOIN=0`) and, if `MAX_IN_GRAPH` matters for the
comparison, set to `8` explicitly to reconstruct the v1.1 default. Note also that
`stream_lookahead` can only be true when `STREAM=1` **and** `SELECTIVE=1` — both of which
require the literal `"1"`.

---

## 5. Streaming prefill: the gate, and why 12 GB probably cannot open it

`llama_moe_cache::begin_prefill` (`chonk-v1.1.patch:3051`) refuses in this order:

| # | Predicate | Line |
| --- | --- | --- |
| 1 | `!c.stream_prefill` (env unset or not `"1"`) | `:3053` |
| 2 | token count: `tokens <= 65` guard, then `< threshold` (default 128, `LLAMA_MOE_PREFILL_STREAM_MIN_TOKENS`) | `:3055-3062` |
| — | **`++c.bulk.fallback;` fires here, before any of the checks below** | `:3061` |
| 3 | `!eligible` | `:3064` |
| 4 | `c.devices.size() != 1` | `:3064` |
| 5 | `c.cpu_share != 0` | `:3064` |
| 6 | `c.reader` | `:3064` |
| 7 | `ggml_backend_sched_get_n_copies(sched) != 1` | `:3065` |
| 8 | not a CUDA backend | `:3065` |
| 9 | per layer: `l.phys_il != il`, `!g.host`, `l.experts.size() != 2`, both experts `GGML_TYPE_MXFP4`, equal `ne[2]`, contiguous | `:3068-3079` |
| 10 | per layer: expert buffer not host, host buffer type unknown | `:3088-3094` |
| 11 | **pool conflict**: for a non-borrowed group, `if (p->pool && p->pool != &g) return false;` — a second non-borrowed pool silently disables streaming; borrowed groups are exempt (`c.is_borrowed`) | `:3082-3087` |
| 12 | `!p->pool \|\| p->routes.size() < 2 \|\| p->pool->banks.size() != 2` | `:3098` |
| 13 | layout mismatch against `pool.ref` | `:3099-3104` |
| 14 | `prefill_head(...) < 0`, i.e. `head*pair_bytes < 1 GiB` | `:3110`, `:3039-3042` |
| 15 | `ggml_cuda_prefill_new` returns null | `:3129-3136` |

Two facts follow.

**(a) `prefill_fallback_count` cannot tell you why.** Because `++c.bulk.fallback` sits at
`:3061`, the JSON counter `prefill_fallback_count` (`:2822`) merges predicates 3–15 into one
number. The stats block exposes `prefill_stream_batches`, `prefill_selective`,
`prefill_selected_pairs`, `prefill_skipped_pairs`, `hit_rate_pct`, `h2d_mib_per_tok` — and
**no reason field**. A pool conflict, a foreign tensor type, a `n_copies != 1` scheduler and a
too-small pool head are indistinguishable in the receipt.

**(b) The 1 GiB head floor looks unreachable on 12 GB at 512 experts.** Derived, inputs
measured from our own GGUF header (read-only parse of
`<MEDIA_ROOT>/models/NemoChonk-Nano-95B-A7B-Preview-MXFP4_MOE-00001-of-00002.gguf`): 608
tensors, expert tensors are `GGML_TYPE_MXFP4` (id 39), e.g.
`blk.3.ffn_down_exps.weight` dims `[4096, 768, 512, 1]` and `blk.3.ffn_up_exps.weight`
dims `[768, 4096, 512, 1]`; `expert_count = 512`, `moe_latent_size = 768`,
`expert_feed_forward_length = 4096`. So predicate 9 passes for us (both matrices MXFP4,
`ne[2] = 512` on both).

* weights per matrix = 4096 × 768 = 3,145,728; MXFP4 = 4 bits + one E8M0 byte per 32 values
  → 0.53125 B/weight → **≈ 1.594 MiB per expert per bank**
* `pair_bytes` = both banks ≈ **3.19 MiB**
* `prefill_head` needs `head × pair_bytes ≥ 1 GiB` → `head ≥ 322`
* sentinel reserve = `2 × (experts + 1)` = 1,026 slots
* → `n_slots ≥ 1,348` → pool ≈ 1,348 × 3.19 MiB ≈ **4.2 GiB of VRAM just to satisfy the head floor**

Our best measured arm already peaks at **11,742 MiB of 12,288 MiB**
(`run3/summary.json`, `chonk_pinned_ub4096`). A 4.2 GiB pool cannot fit next to the trunk and
KV. Treat the arithmetic as an estimate (it assumes the two banks hold one expert matrix
each and that `nb[2]` is the per-expert stride), but the order of magnitude is robust: the
conclusion does not survive a 2× error only if the pool could be built at ~2 GiB, which still
does not fit our peak.

**Independent confirmation from a 12 GB card.** The RTX 3060 receipt
(`rtx3060-12gb-v1.1-receipt.json`, chonk fork `72aae5a073e3…`, upstream base `80ca635e13fe`)
runs with `LLAMA_MOE_PREFILL_STREAM=1`, `…_STREAM_SELECTIVE=1`, `LLAMA_MOE_CACHE_STATS=1`,
`-c 8192 -b 2048 -ub 2048`, 4,096-token prompts — i.e. predicates 1–2 satisfied — and reports
**`prefill_stream_batches = 0` in every suite** with **`prefill_fallback_count = 12`** for each
4K suite (`prefill_selective = 0`, `selected_pairs = 0`, `skipped_pairs = 0`). Twelve refusals,
zero batches: streaming was attempted and refused 12 times on a same-class card. The 24 GB
3090 receipt reaches only `prefill_stream_batches = 2`. That is the shape of a
capacity-gated feature, not a throughput win we are leaving on the table.

**Proposed upstream-quality fix (a description, not a patch, per scope):** give the refusal a
reason. Add an enum counter incremented at each `return false` (STREAM_OFF, TOKENS, NO_ELIGIBLE,
MULTI_DEVICE, CPU_SHARE, READER, N_COPIES, NON_CUDA, LAYER_SHAPE, LAYER_TYPE, GROUP_NOT_HOST,
POOL_CONFLICT, NOT_PINNED, POOL_MISSING, BANKS, LAYOUT, HEAD_MEM, CUDA_PREFILL) and publish
`prefill_ineligible_reason`, `pool_group_id`, `pool_groups`, `pool_n_slots`, `pool_head`,
`pair_bytes`, `head_mib_required` in the `LLAMA_MOE_CACHE_STATS` JSON. Without this, no 12 GB
operator can distinguish "my config is wrong" from "this feature needs a 24 GB card".

---

## 6. The receipts, read critically

Neither receipt can be compared with our numbers, and neither supports the claim in the
brief that the v2 switches earn decode speed on 12 GB.

**RTX 3060 12 GB — `rtx3060-12gb-v1.1-receipt.json`.** sm_86, 251.73 GiB host RAM, driver
620.85.02, `-c 8192`, MTP-2, Q8_0 KV, `--moe-cache-fit -fitt 2304 --cache-ram 0 -cmoe`.

| Suite | median decode t/s | prefill t/s (as reported) | TTFT ms | peak VRAM MiB |
| --- | --- | --- | --- | --- |
| `short_code` (256 out) | 18.5 cold / 19.22 warm | 19.9 cold / 27.47 warm | — | 9,909 |
| `repeated_4k_128` (4,096 in) | 20.95 | 483.66 | 8,468.78 | 9,777 |
| `diverse_prose_4k_128` (4,096 in) | 18.27 | 388.83 | 10,534.29 | 9,729 |
| `multiuser` slots 1/2/4/8 | 17.73 / 15.34 / 5.57 / 3.31 | 20.02 / 19.66 / 14.18 / 14.36 | — | 9,751 / 9,791 / 9,791 / 9,791 |

Critical notes: (i) the `short_code` "prefill" of 19.9 t/s is `1/prompt_per_token_ms` on a
~50-token prompt (50.26 ms/token, 36.40 ms/token in `timings`), i.e. **first-token latency, not
throughput** — it must never be compared with a 4K prefill number, and the same warning applies
to the 3090 receipt's 26–95 t/s "pp" columns; (ii) `h2d_mib_per_tok` is 262–369 MiB/token,
i.e. the expert stream dominates and nothing is resident; (iii) concurrency collapses decode
4.7× at 8 slots while prefill stays ~14 t/s; (iv) the receipt's own `greedy_parity_vs_ref` is
`null`, so this campaign did **not** produce a quality datum.

**RTX 3090 24 GB — `rtx3090-v2-sniper-abba-receipt.json`.** Rented, 128,942 MiB RAM, 48 cores,
PCIe 25 GB/s, model `Q8_0-MXFP4` + MTP draft, patches v1.1 + broadening + sniper, base
`80ca635`. Decode/short-window figures: `base_off` 86.3 cold / 103.9 warm, `base_off_repeat`
92.1 / 109.8, `strike2_lookahead` 91.9 / 111.4, `strike3_splitjoin` 93.4 / 111.2,
`strike1_graph` 81.8 / 104.3, `combo_all` 93.8 / 112.7.

The honest reading of that matrix:

* **Control drift on an identical config is +6.7% cold and +5.7% warm decode**
  (`base_off` 86.3 → `base_off_repeat` 92.1; 103.9 → 109.8), with +9% warm prefill drift.
  The reported point estimates of lookahead (+7.2% warm decode vs `base_off`) and split-join
  (+7.0%) are therefore **inside the control's own drift** — and shrink to +1.5% / +1.3% when
  compared with the repeat arm. Two arms, one change each, no repeats: not a verdict.
* Lookahead **provably executed** (`prefill_prestaged_pairs` 17,188 with 11,551 hits, 67%)
  while `prefill_stream_batches` stayed at **2**. A decode-attributed gain from a mechanism
  that ran twice in the whole run is not mechanistically plausible; the plausible read is that
  lookahead changed host-side staging pressure, not the decode path.
* `strike1_graph` (MAX_IN_GRAPH 32, GRAPH_SLOTS 128, VERIFY_BUCKETS 1,2,3) cold prefill fell
  **−22.1%** (27.6 → 21.5 t/s) and decode −5.2%. It is a regression, not a candidate.

**Our own control, for scale (RTX 4070 12 GB, local fork slice, not the bundle).**
`chonk_pinned_ub4096`: steady decode mean **49.33 t/s** (probes 45.41 / 49.88 / 50.65 / 51.38),
pp4096 **850.44 / 854.77 / 853.96 t/s**, peak VRAM 11,742 MiB, startup 57.41 s, `min_ram_mib`
1,553 (experts fully host-resident). `chonk_pinned_ub2048` 49.50 t/s, pp4096 ≈ 660 t/s;
`chonk_pinned_ub512` 47.89 t/s, pp ≈ 312–316 t/s; `chonk_pinned_mtp2_q2k` 47.90 t/s, pp2048
243–279 t/s. Non-pinned arms sit at 26.7–29.5 t/s. Our 4K prefill is **9× the 3090 receipt's
"warm prefill" and 0.67× the maintainer's own 3090 figure (1,264.90 t/s at 4,355 tokens)**, which
is further proof that the receipts' prefill columns are measured at incompatible operating
points and cannot be used as targets.

Maintainer's own Linux numbers (`LINUX.v1.2.md`, RTX 3090, driver 580.196.07, 64 GB RAM,
16K context, 24 GB tier, MTP-2, median of 3): 4,355 in → 1,264.90 pp / 101.90 decode;
14,675 in → 1,614.06 pp / 102.99 decode; needle pass at 50% depth. Same document states the
experts are 46,512 MiB pinned in system RAM and "64 GB of RAM is the practical minimum" —
relevant because our box has exactly 64 GB and our pinned arm already sits at 1.5 GiB free.

---

## 7. Base strategy

| Option | What it means | Risk / cost | Verdict |
| --- | --- | --- | --- |
| **A. Port forward onto `e5d71b5`** | hand-rebase 3 patches onto our 23-file local delta | all three patches already fail to apply (`apply-core.log`, `apply-v2.log`); the failure points (`src/llama-moe-cache.cpp:2102` / `:1120`, `src/llama-graph.cpp:2625`, `ggml/include/ggml-cuda.h:30`, `graph.cuh:6`, `internal-ops.cu:101`, `llama-moe-cache.h:116`) are exactly the files our delta owns, so a hand port silently mixes our changes with theirs and destroys the A/B | **reject as first move** |
| **B. Build the bundle on its pinned base `80ca635`** | fresh worktree at `80ca635`, apply `chonk-v1.1.patch` (+ optional broadening/sniper) as the vendor intends, re-apply our local delta on top as a second, measured layer | needs `80ca635` present (fetch currently out of scope) and two builds; gives a clean bundle control plus a clean "bundle + our delta" arm | **recommended base** |
| **C. Stage `a5377922fc65` / `fc811bad2d1c` / `67c5ad3dd50d`** | newer upstream work, incl. PR #34768 (CUDA few-row MMQ MXFP4, directly on our expert kernel) and PR #35206 (recurrent rollback) | unverifiable here: all absent from the shallow clone | hold as **separate later candidates**, each its own arm |

The bundle's own build script already does option B correctly (`LINUX.v1.2.md`: fetch pinned
base, verify SHA, apply v1.1, `--no-fetch --src` to reuse), so B costs one fetch plus one build
per arm rather than a rebase.

---

## 8. Mandatory promotion gates (before anything reaches `llama-swap.yaml`)

1. Speed gate: `maintenance/cpu-power-state.sh check` = `performance`; `bench-env.sh`
   frontmatter captured; `TG_WARMUP=6`, `TG_PROBES=4`, judge `tg_steady_mean`; `PCIe probe:`
   ≥ 20 GB/s; `/proc/<pid>/io read_bytes` inspected for SSD spill; one change per arm;
   control arm repeated in the same session (the 3090 receipt shows why: 5.7–6.7% drift).
2. Quality gate (AGENTS.md, non-negotiable): teacher-forced top-1/KLD on identical token ids,
   candidate vs reference, plus a noise-floor rerun of the reference, via
   `bench-models/nemochonk-kld.sh` (sha `68545b65…`, retained uncommitted). Pass = next-token
   accuracy within the binomial standard error and KLD well under the 0.013 yardstick.
   `strike1_graph`-style graph changes and any `MAX_IN_GRAPH`/split-join change are graph
   rewrites and must carry a quality arm.
3. Memory gate: `free -m` available ≥ 12 GB before each pinned Strata-class run; on this box
   the pinned NemoChonk arm leaves ~1.5 GiB, so the host-RAM budget is the binding constraint,
   not VRAM alone.
4. Serve gate: `python3 maintenance/check-serving-configs.py --local-paths`, `--user`
   `systemctl`, `l3ms-ctl.sh smoke`; the router stays paused until a gate passes.

---

## 9. Go / no-go

* **No-go** on porting the bundle by hand onto `e5d71b5` (option A): the patches do not apply,
  and the conflict sites are ours.
* **No-go** on promoting split-join / lookahead / graph-slots on the strength of the 3090
  ABBA receipt: every effect is inside control drift, and lookahead's only hard evidence
  (17,188 prestaged pairs) coexists with `prefill_stream_batches = 2`.
* **No-go** on expecting streaming prefill to help this box as configured: the 1 GiB head
  floor implies ≈4.2 GiB of pool against a measured 11,742 MiB peak, and a 12 GB Ampere card
  already shows 0 batches / 12 refusals with the switch on.
* **Go** on one narrow, decisive step: make the refusal legible and measure it once. See
  `candidate-arms.md`.

## 10. Open uncertainties

* `80ca635e13fe`, `a5377922fc65`, `fc811bad2d1c`, `67c5ad3dd50d` unverified (shallow clone,
  fetch out of scope). PR #34768 touches the MXFP4 expert matmul we depend on; it is the most
  promising unexamined item.
* The `prefill_head` arithmetic is derived, not executed. It also assumes `banks[i]->nb[2]` is
  the per-expert stride; a 2× error does not change the conclusion, but a bank layout where a
  bank holds a *pair* would.
* Whether `-fitt`/`--moe-cache-fit` (predicate 11 territory: a second non-borrowed pool) or the
  head floor is what refuses streaming on a 12 GB card — unresolved without the reason counter.
* The vendored 3060/3090 receipts are `chonk` fork commit `72aae5a` / patch stack on
  `80ca635`; we cannot rebuild them from this clone, so their numbers stay second-hand.
* `apply-pinned-control.log` is invalid evidence (unpopulated index); the benched control's
  exact provenance is `e5d71b5 + local 23-file delta` by HEAD/diff identity only.
* This audit read patch text and headers only. No claim here is backed by a build or a run on
  this host.

## 11. Recommended next experiment (exactly one)

**The reason-counter arm**: build the bundle on its pinned base `80ca635` (v1.1 +
broadening + sniper), add only an eligibility-reason enum plus `pool_n_slots` / `pool_head` /
`pair_bytes` / `head_mib_required` to the `LLAMA_MOE_CACHE_STATS` JSON, then run **one** pinned
pp4096 prefill (same `-lm none`/`-cmoe`/`--moe-cache-fit` config as `chonk_pinned_ub4096`) with
`LLAMA_MOE_PREFILL_STREAM=1`, `…_SELECTIVE=1`, `LLAMA_MOE_CACHE_STATS=1`.

It answers the one question that gates every other arm — *can streaming prefill ever begin on
12 GB, and if not, which predicate refuses* — and it does so without touching decode, quality
or serving. It needs: one fetch of `80ca635` (currently out of scope), one CUDA build, one
`gpu-handoff` (VRAM > 1 GiB), and no router change.

Stop rule: if the reason comes back `HEAD_MEM`/`POOL_CONFLICT` with `head_mib_required` > free
VRAM, close the streaming line for this box and spend the budget on PR #34768
(`fc811bad2d1c`) instead, as a standalone `MXFP4` matmul arm with the existing KLD gate.
