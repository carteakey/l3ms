> Sanitized archive of `.local/nemochonk-recovery/upstream-chonk-20261219/review-2/candidate-arms-v2.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Candidate arms v2 — NemoChonk on RTX 4070 12 GB (chonk.cpp v1.2.0)

Supersedes `../candidate-arms.md` (preserved unmodified). Read-only planning artifact:
**nothing here was executed.** Corrected geometry, corrected cache-size arithmetic, and
authorization-aligned tiers — see `correction-log.md` items 2-4.

**Model, corrected:** `<MEDIA_ROOT>/models/NemoChonk-Nano-95B-A7B-Preview-MXFP4_MOE-0000{1,2}-of-00002.gguf`
→ 1,048 tensors across 2 shards (1,048 unique names, 0 duplicates), **40 blocks, 28 MoE layers,
56 MXFP4 expert matrices**, `expert_count = 512`, `moe_latent_size = 768`,
`expert_ff = 4096`. Expert pair ≈ 3.19 MiB; the v1.1 head floor needs ≥ 1,348 slots ≈ 4.2 GiB
of source pool.

## Tier 0 — authorized now: the existing binary (per `WORKER-PLAN-20261219.md:74-101`)

One slot, `-c 6144`, `-b 4096 -ub 4096`, `--moe-cache-mib 4608`, `--moe-cache-cpu-share 0.00`,
q8_0 KV, `LLAMA_NEMOCHONK_GDP3=compact`, no MTP, same template, same greedy token ids,
`vendor/llama.cpp-chonk` **as built** (no build, no patch). Router paused; exclusive window via
`require_router_down` + `flock -n /tmp/inference-hillclimb.lock`, `bench_router_restore` on
exit.

| Arm | Load mode | `LLAMA_MOE_CACHE_IN_GRAPH` | `LLAMA_NEMOCHONK_MOE_PREFETCH` | What it measures |
| --- | --- | ---: | ---: | --- |
| S | auto | default | 1 | reproduce today's launcher fallback (serving check, separate) |
| A | auto | 0 | 0 | explicit host-lookup baseline |
| B | none | 0 | 0 | A → B: load-mode effect with lookup and prefetch off |
| **C** | none | 1 | 0 | **B → C: GPU lookup + fill eligibility — the decisive comparison** |
| D | none | 1 | 1 | C → D: shortcut prefetch |

Order: **B → C → B** (control–candidate–control) first, because C is where the audit's
evidence points (see below); then A and D, S separately. Six warmups, ≥6 measured decodes of
384 tokens, pp at an actual 4,096 templated tokens, PCIe probe ≥ 20 GB/s, RAM watchdog,
medians + spread.

Required capture per run (existing binary already emits these; do not infer them):
`llama_moe_cache: ubatch <= 8 …`, `ubatch  > 8 …`, `large batches …`, `direct I/O …`,
`CUDA0 compute buffer: N layers, S slots, filled K times` (tree
`src/llama-moe-cache.cpp:2875-2896`, called unconditionally from `~impl()` at `:1726`),
plus peak VRAM, TTFT, `/proc/<pid>/io read_bytes`, completion vs timed counts.

Baseline for reference (same fixed config, `run3`): steady decode 49.33 t/s, pp4096 850-855 t/s,
peak VRAM 11,742 MiB, decode hit rate 79.62%, prefill hit rate 18.87%, 465 GiB uploaded in
decode and 60.6 GiB in prefill, borrowed group 9 layers / 631 slots / 15 fills.

Why C is the one to run: it is the plan's own "GPU lookup and fill eligibility" arm and the
only place where the existing binary can show whether making the expert cache *decide better*
buys anything on 12 GB — the same question a v1.2 streaming or split-join port would answer,
without a build. A speed delta with no movement in the stats block is not a mechanism.

## Tier 1 — needs separate explicit approval (still the existing binary)

| Arm | Change | Fixed elsewhere | What it answers | Guard |
| --- | --- | --- | --- | --- |
| **P1/P2/P3** | `--moe-cache-mib` 3,584 / 4,608 / 5,632 MiB | all Tier-0 fixed knobs, `--load-mode none`, IN_GRAPH=1, PREFETCH=0 | the pool-size ↔ hit-rate curve, and whether ≥ 1,348 slots (≈4,297 MiB, the v1.1 head floor) is affordable on 12 GB | RAM watchdog; abort if VRAM peak > 11.9 GiB or available RAM < 8 GiB; 5,632 MiB is the upper probe, expected to push peak VRAM past today's 11,742 MiB |
| **Q** | pool-conflict probe: `--moe-cache-fit` (auto-sized) vs fixed 4,608 MiB | as Tier 0 | whether `-fitt`-derived sizing lands below the head floor, which is what the 12 GB vendor receipt suggests | same watchdog |

`--moe-cache-mib` is the exact knob the 1 GiB head floor depends on
(tree `common/arg.cpp:2805-2811`), so P1-P3 is the cheapest way to test the revised capacity
verdict (floor reachable at ≈4.3 GiB, not at the vendor's 2,304 MiB) without any new code.

## Tier 2 — needs a new build **and** separate approval (not the first window)

`NEXT-PLAN.md:33,124`: the first window must use the existing binary and must not introduce
new upstream code; "Any new engine patch still requires a separately approved isolated sm_89
build, unit tests, disabled-feature parity and the same speed and quality checks."

| Arm | Base | Change | Gate |
| --- | --- | --- | --- |
| **R** (diagnostic) | `80ca635` + v1.1 + broadening + sniper | eligibility-reason counter + `pool_n_slots`/`pool_head`/`pair_bytes`/`head_mib_required` in stats | one pinned pp4096 run with `STREAM=1 SELECTIVE=1`; answers *which* predicate refuses. Run **before** any speed arm on this build |
| **T** | same as R | `LLAMA_MOE_CACHE_SPLIT_JOIN=0` vs `=1` (default is ON, so the off arm is the change), `MAX_IN_GRAPH=8` both sides | repeats ≥3 per side; split-join has **no counter**, so it must earn promotion on repeats alone; quality arm required (graph rewrite) |
| **U** | same as R, only if R shows `prefill_stream_batches > 0` | `LLAMA_MOE_PREFILL_STREAM_LOOKAHEAD=0` vs `=1` | report `prefill_prestaged_pairs`, `prestaged_hits`, `prefill_fallback_count`; the 3090 receipt's 17,188 pairs / 2 batches is the null result to beat |
| **V** | `fc811bad2d1c` (PR #34768, CUDA few-row MMQ MXFP4) on the C0 base | one commit | KLD gate first, then speed; **unverified commit** (absent from shallow clone) — needs a fetch authorization |
| **W** | `67c5ad3dd50d` (PR #35206, NemoChonk recurrent rollback) | one commit | correctness-flavoured: KLD/top-1 pass before any speed claim |

Builds must follow the bundle's own script (`./scripts/build_linux_cuda.sh --cuda-archs 89
--v1.2`, or `--no-fetch --src` for a reuse), because the patches do not apply to `e5d71b5`
(`apply-core.log`, `apply-v2.log`).

## Excluded (not candidates)

* `strike1_graph` — `MAX_IN_GRAPH=32`, `GRAPH_SLOTS=128`, `VERIFY_BUCKETS=1,2,3`: −22.1% cold
  prefill, −5.2% decode on the 3090 receipt. At most an ablation if T lands.
* **MTP-first** — MTP-2 measured 47.90 t/s vs 49.33 without (`chonk_pinned_mtp2_q2k`), and its
  draft path muddies the counters.
* Multiuser / multi-slot arms — the 3060 receipt shows 4.7× decode collapse at 8 slots; a
  scheduling question, not a v1.2 switch question.
* Any arm on `e5d71b5` itself — the patches do not apply, so it would measure a hand rebase.

## Protocol and stop rules

1. One build or one knob per arm; record binary `sha256`, tree `rev-parse HEAD` +
   `git diff | sha256sum`, effective env, model shard hashes, workload hash.
2. Pre-flight: `cpu-power-state.sh check` = performance, `free -m`, `nvidia-smi`, PCIe probe
   ≥ 20 GB/s, GPU lock, router state, swap activity.
3. Control repeated in the same session as each candidate; report the control spread beside
   every delta (the 3090 receipt's +5.7%/+6.7% drift is the cautionary example).
4. Quality: `bench-models/nemochonk-kld.sh` (sha `68545b65…`) for every arm that changes the
   graph or the expert path; top-1/KLD on identical token ids against the same-GGUF f16
   reference plus a reference noise-floor rerun.
5. Stop rules: control spread > 5% steady decode ⇒ fix the environment, no arm is readable;
   B vs C inside the B–B spread ⇒ record "no measurable `IN_GRAPH` effect at 4,608 MiB" and
   stop the knob ladder; two consecutive arms inside the control spread ⇒ stop, do not add
   arms; any arm that needs > 8 GiB RAM headroom available ⇒ skip, never substitute an auto
   result for a skipped pinned arm.
