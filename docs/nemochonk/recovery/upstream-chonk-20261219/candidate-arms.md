> Sanitized archive of `.local/nemochonk-recovery/upstream-chonk-20261219/candidate-arms.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Candidate arms — NemoChonk on RTX 4070 12 GB (chonk.cpp v1.2.0)

Companion to `port-audit.md`. Read-only planning artifact: **nothing here was executed.**
One change per arm, control repeated in-session, quality gate before any promotion.

## 0. Prerequisites (all blocking, in order)

| # | Prerequisite | Why | Cost |
| --- | --- | --- | --- |
| P1 | Fetch upstream `80ca635e13fe0baadbb82861e5937b0400ce7ba2` into the chonk checkout (absent from the shallow clone) — needs explicit authorization, fetching was out of scope for the audit | the v1.2.0 bundle applies to that base, not to our `e5d71b5` (§1, §7 of the audit) | network |
| P2 | Build the bundle with its own script: `./scripts/build_linux_cuda.sh --cuda-archs 89 --v1.2` (`--no-fetch --src` to reuse a tree) | vendor-intended composition: v1.1 + broadening + sniper | one CUDA build, no GPU |
| P3 | `python3 maintenance/cpu-power-state.sh check` → `performance` | benches are void on another governor | seconds |
| P4 | GPU handoff: stop `llama-swap.service`, confirm >11 GiB free VRAM, restart after | pinned NemoChonk needs the whole card; router must stay paused until a gate passes | seconds |
| P5 | Host RAM budget check: pinned experts are 46,512 MiB with 64 GB total; the current pinned arm leaves ~1.5 GiB free | an arm that swaps to zram measures the disk, not the engine | seconds |

Hold constant across every arm: model `<MEDIA_ROOT>/models/NemoChonk-Nano-95B-A7B-Preview-MXFP4_MOE-00001-of-00002.gguf`
(608 tensors, MXFP4 experts, 512 experts, 16 MoE layers), `-lm none`, `-cmoe`,
`--moe-cache-fit`, `-c 6144`, `-ub 4096`, `-ngl all -fa on`, no MTP, driver/harness
`logs/results/nemochonk-20261218/chonk-ab/run-chonk-followup.py` + `nbench.sh` + `bench-env.sh`.
Control = `chonk_pinned_ub4096` numbers from `run3/summary.json`
(steady 49.33 t/s, pp4096 850–855 t/s, peak 11,742 MiB).

## 1. Arm list

Ordered. Each row is one A/B against `C0`; do not stack two rows in one build unless the row
says so.

| Arm | Change vs control | Env / flags | Success signal | Fail signal |
| --- | --- | --- | --- | --- |
| **C0** (control, ×2) | bundle built, **all v2 behaviour disabled**, `MAX_IN_GRAPH` pinned back to the v1.1 default | `LLAMA_MOE_CACHE_SPLIT_JOIN=0`, `LLAMA_MOE_PREFILL_STREAM=0`, `LLAMA_MOE_CACHE_MAX_IN_GRAPH=8`, `LLAMA_MOE_CACHE_STATS=1`, `LLAMA_NEMOCHONK_GDP3=compact`, `LLAMA_MOE_CACHE_BORROW=1`, `LLAMA_MOE_CACHE_FILL_CTAS=4`, `LLAMA_CHONK_GRAPH_CACHE=1`, `LLAMA_MMVQ_MXFP4_REUSE=0` | two runs of the *same* binary within an in-session spread ≤ ~2% steady decode | spread > 5% ⇒ stop, fix harness, do not run later arms |
| **C0b** (bundle floor) | same as C0 but with `LLAMA_MMVQ_MXFP4_REUSE=1` and the rest unchanged | as C0 with `REUSE=1` | isolates the one v1.1 kernel we do not have; only if C0 is at least as fast as `chonk_pinned_ub4096` 49.33 t/s | if C0 is slower than today's local slice, the bundle base itself is a regression — report before going further |
| **A1** (observability, **the gate**) | add eligibility-reason enum + `pool_n_slots`, `pool_head`, `pair_bytes`, `head_mib_required` to the stats JSON; no behaviour change | C0 env + `LLAMA_MOE_PREFILL_STREAM=1`, `LLAMA_MOE_PREFILL_STREAM_SELECTIVE=1` | `prefill_ineligible_reason` names one predicate, and `prefill_stream_batches > 0` or a documented refusal with the required MiB | if the reason is `HEAD_MEM`/`POOL_CONFLICT` and `head_mib_required` > free VRAM: **close the streaming line** on this box |
| **A2** (lookahead only) | only if A1 shows `prefill_stream_batches > 0` | A1 env + `LLAMA_MOE_PREFILL_STREAM_LOOKAHEAD=0` vs `=1` (default is ON, so the *off* arm is the change), plus a repeat of each | decode/pp delta larger than C0 spread **and** `prefill_prestaged_pairs` / `prefill_prestage_hit_pairs` move; report `prefill_fallback_count` per arm | 17,188 prestaged pairs with only 2 batches (3090 receipt) is the shape of a non-effect: no promotion without repeats |
| **A3** (split-join) | split-join off vs on, `MAX_IN_GRAPH` fixed at 8 both sides | `LLAMA_MOE_CACHE_SPLIT_JOIN=0` vs `=1` | steady decode delta > C0 spread, repeated, with unchanged quality | no counter exists for split-join ⇒ it must earn promotion on repeats alone; two arms is not enough |
| **A4** (`fc811bad2d1c`, PR #34768 CUDA few-row MMQ MXFP4) | **separate candidate, its own branch/worktree**, one commit on top of the C0 build | C0 env, no v2 switches | decode + pp delta, plus KLD gate | unverified commit (absent from clone) — needs P1-style fetch authorization first |
| **A5** (`67c5ad3dd50d`, PR #35206 NemoChonk recurrent rollback) | separate candidate; correctness-flavoured change, so quality gate first, speed second | C0 env | KLD/top-1 gate passes and no long-context regression | any top-1 loss beyond the binomial SE ⇒ reject regardless of speed |

Explicitly **not** in the ladder:

* `strike1_graph` (`MAX_IN_GRAPH=32`, `GRAPH_SLOTS=128`, `VERIFY_BUCKETS=1,2,3`) — measured
  −22.1% cold prefill and −5.2% decode on the 3090 receipt. Not a candidate; at most an
  ablation if A3 lands and someone needs to explain a graph interaction.
* **MTP first.** MTP-2 on this box measured 47.90 t/s vs 49.33 without
  (`chonk_pinned_mtp2_q2k`), and its draft path interferes with the counters. Add MTP only
  after a decode win exists.
* Any multiuser/slots arm. The 3060 receipt shows 4.7× decode collapse at 8 slots; that is a
  scheduling question, not a v1.2 switch question.
* Any arm on `e5d71b5` itself. The patches do not apply there (`apply-core.log`,
  `apply-v2.log`), so a "port forward" arm measures our own hand-rebase, not the release.

## 2. Protocol per arm

1. One build per row, `sha256sum` the binary into the result dir; `git -C <tree> rev-parse HEAD`
   plus `git diff | sha256sum` recorded (the audit's identity discipline).
2. Pre-flight: governor, `free -m`, `nvidia-smi` free VRAM, `PCIe probe:` ≥ 20 GB/s.
3. Warm: `TG_WARMUP=6`, `TG_PROBES=4`, judge `tg_steady_mean`; pp at 512 / 2048 / 4096 like
   `run2`–`run4` so the numbers are directly comparable to 49.33 / 850.
4. Counters: `LLAMA_MOE_CACHE_STATS=1` in every arm, and copy the whole
   `session_cache_stats` block, not just hit rate — `prefill_stream_batches`,
   `prefill_fallback_count`, `prefill_selective`, `prefill_selected_pairs`,
   `prefill_skipped_pairs`, `prefill_prestaged_pairs`, `prefill_prestage_hit_pairs`,
   `h2d_mib_per_tok`.
5. Repeat the control in the same session as each candidate arm; compare candidate against
   **both** control runs, and report the control spread next to the delta (the 3090 receipt's
   +5.7%/+6.7% drift is the cautionary example).
6. Quality: `bench-models/nemochonk-kld.sh` (sha `68545b65…`) teacher-forced top-1/KLD against
   the llama.cpp reference on identical token ids, plus a reference noise-floor rerun, for
   **every** arm that changes the graph or the expert path (A1 accepted as behaviour-neutral
   only if its KLD arm confirms it).
7. Record `logs/results/nemochonk-20261219/<arm>/{README.md, summary.json, log}`.

## 3. Stop rules

* C0 spread > 5% steady decode ⇒ environment problem, no arm is readable. Fix, rerun.
* C0b slower than 49.33 t/s steady ⇒ the bundle base loses to the local slice on this box;
  report that as the finding and do not hunt switches on a slower base.
* A1 returns a hard capacity refusal ⇒ close streaming; next spend is A4.
* Two consecutive arms inside the control spread ⇒ record "no measurable effect on 12 GB" and
  stop the ladder rather than adding arms.
