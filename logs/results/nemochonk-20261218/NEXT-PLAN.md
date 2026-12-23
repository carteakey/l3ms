# NemoChonk 95B-A7B on RTX 4070 12 GB: Next-Steps Continuation Plan

## December 21 memory and kernel follow-up

[Receipts, patch details and next test](../../../.local/nemochonk-recovery/replay-20261221/NEON-AND-TINY-K.md). No promotion. The router was restored.

- Zero process swap did not eliminate disk reads. The auto loader used file mappings and the driver rejected read-only CUDA registration. Prioritize fitting the working set in RAM. Log warm process reads and swap independently.
- With PR 35314 enabled, chonk.cpp reached 977.22 tok/s median on six exact pp4096 requests in a swap-disabled scope. The off/on/off medians with normal swap were 798.86 / 1034.81 / 941.84. The controls drifted and the historical pinned prompt was longer.
- Strata split-src pp4096 measured 244.50 / 348.47 / 263.51 tok/s. Neon W2 sparse decode measured 38.04 / 43.00 / 42.78 tok/s with off/on/off. Neither comparison met the control stability requirement.

## December 21 upstream replay

[Local receipts and replay patches](../../../.local/nemochonk-recovery/replay-20261221/README.md). Native MXFP4 on the RTX 4070. No promotion.

- Strata v0.2.36 GGUF plus local changes passed unit tests and 7/7 smoke prompts. Decode 40.12 versus OMNI-V4 41.38 tok/s. Disk reads differed and compilation overlapped the end of the control. Long greedy outputs differed.
- pp2048 at chunk 256 gave 262.64 / 351.28 / 231.64 tok/s for CPU / 25% GPU / CPU. Repeat with stable residency. Control drift exceeded 5%.
- chonk.cpp 1.2.2 plus the registered-mmap fix averaged 23.65 tok/s with 4.34 GiB of timed reads. The GPU lookup path stayed inactive. The installed driver rejected explicit read-only registration. The separate release streaming screen reached 255.84 tok/s on 1776 tokens.
- Next test bounded pinned staging with matched disk reads. Keep the existing champions and require teacher-forced quality checks before serving.

## December 20 evening handoff

Read [the next-session handoff](../../../.local/nemochonk-recovery/performance-20261219/takeover-20261220/NEXT-SESSION.md) and [Vibe worker review](../../../.local/nemochonk-recovery/performance-20261219/takeover-20261220/VIBE-REVIEW.md) first. The local chonk.cpp build finished. The unmodified release with manual batch and cache settings measured 29.89 tok/s decode versus 28.01 on the stock repeat. Control drift prevents a decode win claim. Strata hybrid prefill reached 420.63 tok/s at exact pp2048 with 25% GPU share, up 45.8% from the control midpoint. The teacher-forced top-1 screen passed. Full KLD remains open. Next run the prepared pp4096 bracket. No serving promotion.

## December 20 GPU follow-up

Start with the [paired measurements and upstream ports](../../../.local/nemochonk-recovery/performance-20261219/takeover-20261220/upstream-wave/README.md). The earlier router hold was superseded by the user's GPU approval. All five Vibe workers returned isolated ports. Serving defaults remain unchanged.

- **Prefill** at exact pp2048 improved 26.3% on the Strata reference. Warm medians were 236.87 / 298.18 / 235.17 tok/s for chunks 128 / 256 / 128. Check quality and longer contexts before adopting 256.
- **Decode** with six 384-token probes per arm averaged 45.37 / 50.47 / 53.38 tok/s. All three scored 7/7. Control drift precludes a speed claim.
- **Routing-copy port** from Strata 693deb08f0b1 built on sm_89 and passed native tests. Off/on/off decode means were 54.66 / 54.82 / 51.16 tok/s. Leave off. Measured disk reads varied from 66 to 1,029 MiB. Match file residency before retesting. No serving changes. Router restored.
- Defer the [direct prefill path](../../../.local/nemochonk-recovery/performance-20261219/takeover-20261220/upstream-wave/../gpu-quick/README.md). Its short screen lost to standard prefill. Keep the GPU scale-255 change isolated until CPU handling matches.

## December 20 takeover, 18:42 UTC

Start with [the performance ledger](../../../.local/nemochonk-recovery/performance-20261219/PLAN.md) and [final static review](../../../.local/nemochonk-recovery/performance-20261219/review/prefill-bench-final-static.md). The December 19 snapshot below predates Wave 10. Previous supervisor was Vibe session `7eb04fb0-d408-3dab-15d8-4e93350ff7b2` (Post-restart GPU recovery). Codex session `01a29030-a456-7140-83e3-25fc3f2af3ac` took over. The router was active at takeover. Leave it unchanged.

The [12-probe repeat](../../../.local/nemochonk-recovery/performance-20261219/runs/20261219-195735/README.md) rejected the decode miss-fetch change. Direct prefill conversion reproduced about 2× on 256 MiB and 1 GiB probes only. No model speedup established. The bench-receipt engine and unit binaries still match the build receipt (`36abc9cf` and `815bef23`). Earlier tests do not qualify these binaries.

Both Vibe seats hit sign-in. Fenced those dispatches and verified both replacement Orcherd Codex workers read the same assigned tasks. [Offline outputs and receipts](../../../.local/nemochonk-recovery/performance-20261219/takeover-20261220/) belong to `nc-parser` (`task-5e449117977c`, t161) and `nc-manifest` (`task-f59b6844ee11`, t162). Check tasks before redispatch. Review synthetic tests together against the final addendum. Use context 2176 for pp2048 plus generation. Native parity, smoke and teacher-forced checks on the exact candidate remain pending before a timed comparison. No GPU or service changes during takeover.

## Historical snapshot, 2026-12-19 17:48 EST (22:48 UTC)
Workspace: `/home/kchauhan/repos/l3ms` (`HEAD dec3d57`, two commits ahead of `origin/main`, not pushed)
Blog repo: `/home/kchauhan/repos/carteakey.dev` (hidden draft; minimal worker edit authorized, no publish; original `nemoscribe` remains paused)
Unified Ada engine repo: `carteakey/adastrata` (`vendor/adastrata-nc`, branch `nemochonk-engine` at `688ffeeb1`; `vendor/polystrata-lean` remains on `polystrata-lean`).

Use this file to resume cleanly if a session resets or hits a usage cap. Section 0 below is the older measured baseline; read the post-restart addendum first for current state.

---

## Post-restart supervisor addendum (updated 2026-12-19 22:04 UTC): start here

### Governing worker plan and Wave 1 dispatch (2026-12-19 22:04 UTC)

**`logs/results/nemochonk-20261218/WORKER-PLAN-20261219.md` is now the governing execution plan**, adopted by the user together with `INFERENCE-REVIEW-20261219.md` and `docs/inference-optimization-framework-20261219.md`. Wave 1 completed supervisor review at 22:38 UTC. Wave 2 was approved and dispatched at 22:40 UTC. Wave 3 was not dispatched and still needs separate explicit approval.

| Worker | Task / dispatch | Status | Deliverable |
|---|---|---|---|
| nemollama | `task-6223b8cd45a5` / correction `disp-78fcd89ff75b` | **completed 22:33 UTC; supervisor accepted v2 with binding caveats at 22:38 UTC** | Corrected `review-2/{port-audit-v2,candidate-arms-v2,correction-log}.md`; acceptance review at `.local/nemochonk-recovery/next-20261219/review/nemollama-v2-supervisor-review.md` |
| nemoadastrata | `task-4a1f10733780` / `disp-e4292b7d638b` | completed 22:08 UTC; static review done | `.local/nemochonk-recovery/next-20261219/strata/overlap.md` |
| nemopin | `task-dfd3719276e8` / `disp-d3c4b409eac9` | completed 22:09 UTC; static review done | `.local/nemochonk-recovery/next-20261219/pinning/design.md` |

**Wave 2 dispatch and recovery:** the user approved CPU-only isolated-copy work at 22:40 UTC. `nemoquant` owns `task-9f28939f1d0a` for `.local/nemochonk-recovery/next-20261219/bench/`. Its original `disp-09da4daabcbf` terminal was released by mistake. The same task was recovered as `disp-6a3282889c34` on `t15s`; the old dispatch is stopped. `nemokldwire` owns `task-e873226a857e` / `disp-76c49b542f27` on `t153` for `.local/nemochonk-recovery/next-20261219/quality/`. Both seats were found paused with unread dispatches and were resumed at 22:48 UTC. Latest verification shows both generating with zero unread items. Briefs and receipts live under `.local/nemochonk-recovery/next-20261219/{wave2-briefs,wave2-receipts}/`. The independent reviewer remains gated until both deliverables arrive. No build, GPU work, model launch, service change, commit, push, or new worktree is authorized.

**Terminal cleanup 22:46–22:48 UTC:** the six approved seats `nemostrata`, `nemoport2`, `nemoscratch`, `nemo-review`, `nemocuda`, and `nemodocs` are closed. Every one has address `none`, zero unread items, no active dispatch, and no open task. No task status changed. The `nemodocs` duplicate gate is resolved. One incorrect release initially hit `nemoquant`; no benchmark output existed, and the same task was recovered before the confirmed `nemostrata` release. Full evidence is in `.local/nemochonk-recovery/next-20261219/wave2-receipts/cleanup-incident.md` and `cleanup-post-resume-status.json`.

**Review update 22:19 UTC:** all source identities still match, and the recovered `nemopin` patch passes `git apply --check` with rc=0 against the current dirty tree. Its coverage logic fails closed per layer: both complete W1/W2 raw spans and valid device pointers are required, otherwise that layer stays on the CPU path. The actual eligible-layer count still requires the runtime log and is unverified. The completed audits confirm deferring `f44ec65`, rejecting the direct converted-arena port, Linux auto registration defaulting off (contradicting the 61% launcher comment), and the current all-or-nothing group preventing partial-pin in-graph activation. Full pinning's estimated 56,676 MiB admission requirement is not met. **Wave 1 is complete as of 22:38 UTC.** The corrected `nemollama` v2 audit passed supervisor review with binding caveats in `.local/nemochonk-recovery/next-20261219/review/nemollama-v2-supervisor-review.md`; the two other audits passed independent source/log spot-checks in `accepted-audits-spotcheck.md`. **Wave 2 is approved and running. Wave 3 remains unapproved.**

Exact briefs and spawn/resume receipts: `.local/nemochonk-recovery/next-20261219/{briefs,receipts}/`. All three existing Vibe seats were warm-reused and explicitly unpaused at 22:04:42 UTC. Vibe preflight matched version 3.2.3. At dispatch the router was `inactive`, MemAvailable was 48,461 MiB, only `kwin_wayland` used GPU compute, and every source identity in the plan matched, including chonk diff `92767bf…5321`, src-pre diff `5ffaa30…84284`, and KLD script `68545b65…d34871c1`.

Two review findings override the earlier port ranking:

1. **Defer `f44ec65` unless reachability is proven.** Pure MXFP4 already selects `is_kquant=false` and supports 64-token GPU groups; the upstream improvement primarily extends k-quant. The worker must identify changed instructions that execute with our exact shards before any GPU time is spent.
2. **Do not blindly cherry-pick upstream pinned DMA.** It registers converted host arenas, while OMNI-V4 raw mmap deliberately eliminates them; a straightforward port could pin zero bytes or recreate a full duplicate arena. Recovered `nemopin` and `nemoport2` implementations are therefore first-class candidates for the overlap audit.

Wave 2 is running with the benchmark worker and `nemokldwire` on isolated copies with synthetic fixtures and offline tests. The independent reviewer starts only after both deliverables arrive. Wave 3 remains a separately approved GPU window using the **existing chonk.cpp binary**, arms S/A/B/C/D from the governing plan, adjacent control–candidate–control comparisons, actual tokenized workload lengths, RAM watchdogs, and full quality gates. Proposed daily-use targets are at least 45 tok/s decode, 750 tok/s at an actual 4,096-token prompt, and 8 GiB available RAM throughout; 16K context comes subsequently. These are targets, not measured results. No new engine patch is authorized by Wave 1.

### Current host and authorization state

- At 16:02:22 an exclusive `cohere-transcribe-2.0` request evicted NemoChonk after its successful auto-mode smoke; that ASR profile failed to start. The user then explicitly asked to pause serving for optimization. `llama-swap.service` was stopped and verified `inactive` at 16:13:40, with no model processes and only desktop GPU clients. **The router is intentionally paused and no LLM is resident.** Receipt: `.local/nemochonk-recovery/router-paused-20261219.txt`. Do not restart it, launch a model, run a GPU benchmark, or do a heavy build without a new explicit user approval.
- The reboot deleted `/tmp/nemo-next.*`. Recovered worker artifacts now live under `.local/nemochonk-recovery/`; use persistent paths under `.local/` or approved worktrees under `~/repos/l3ms-wt/`, never `/tmp` for deliverables.
- Preserve every existing dirty/staged file. In particular, `bench-models/nemochonk-kld.sh`, the two `logs/results/nemochonk-kld-20261218-omni4pre*/README.md` files, `.tmp-qwen-demo/`, and the stray root file named `", v)\n\\\" 2>&1 | head -30\"` are uncommitted; audit before changing or removing them.
- The user later explicitly authorized a **minimal hidden-draft post update**. Original Antigravity seat `nemoscribe` remains paused after a prior preflight failure; Vibe seat `nemoscribe-vibe` owns reopened task `task-5d6ac818d12a`. Do not publish, push, commit, or broaden the edit.

### Serving candidate corrected, deployed, and auto-mode smoke-tested

The uncommitted `nemochonk-95b-a7b` profile originally said 64k context and 4352 MiB cache, which was not the measured winner. It has been corrected to the measured recipe:

```text
-c 6144 -b 4096 -ub 4096 --moe-cache-mib 4608 --moe-cache-cpu-share 0.00
--reasoning-effort low --no-warmup -lv 4
LLAMA_NEMOCHONK_GDP3=compact LLAMA_NEMOCHONK_MOE_PREFETCH=1 LLAMA_MOE_CACHE_STATS=1
```

`maintenance/nemochonk-chonk-serve.sh` selects `--load-mode none` only when `MemAvailable >= 50000 MiB`, otherwise `--load-mode auto`. The measured pinned arm (`run3/chonk_pinned_ub4096`) was 49.33 t/s steady decode, 49.10 t/s short-prompt median, 319.33/775.06/854.77 t/s pp512/pp2048/pp4096, 57.41 s startup, 11742 MiB peak VRAM, 1553 MiB minimum RAM, 6/6 exact. Auto mode measured about 29.5 t/s decode and 659 t/s pp4096.

`docs/dashboard-meta.json` now says tested context `6k`, cache `4608`, points to `run-chonk-followup.py`, and records the new profile signature `sha256:0cc9a4c17020063436909d659d1f089f35e98b50b471fec6dbecdd6ba06912ef`; `docs/generated-models.js` was regenerated. These checks pass:

```bash
python3 docs/generate_dashboard_data.py --check
python3 maintenance/check-serving-configs.py --local-paths
bash -n maintenance/nemochonk-chonk-serve.sh
git diff --check
```

The repo YAML backup is `.local/backups/llama-swap.yaml.bak-20261219-154417`; the pre-restart deployed backup is `.local/backups/llama-swap.services.yaml.bak-20261219-160022`. With user approval, only the seven differing NemoChonk YAML lines were synced to `/home/kchauhan/services/l3ms/llama-swap.yaml`, the launcher was verified byte-identical, and `llama-swap` was restarted. Repo and deployed files matched afterward.

Verified router test at 16:01-16:02 local:
- Qwen4 preloaded cleanly before the switch. `wake nemochonk-95b-a7b` returned HTTP 200 in 30.245668 s and health stayed OK.
- Launcher log: `MemAvailable 48770 MiB < 50000 MiB: using --load-mode auto`; `load-mode=auto avail=48770`.
- Engine log: `n_ctx = 6144`, `n_batch = 4096`, `n_ubatch = 4096`, `CUDA0 MoE cache size = 4605.94 MiB`.
- `smoke nemochonk-95b-a7b`: `{"model": "nemochonk-95b-a7b", "content": "OK", "has_reasoning": true}`, rc=0. The cold first-request log measured 5.28 t/s prompt and 12.43 t/s eval over 29 tokens; this is not a steady-state benchmark.
- At 16:02:22 an exclusive `cohere-transcribe-2.0` request evicted NemoChonk. The ASR command then failed repeatedly; the router stayed healthy and no LLM is resident now. Qwen4 is also evicted.

This proves auto-mode serving/smoke only, not pinned-mode serving, steady live performance, or live 49.3 t/s. `gen-serve-schema.py --check` also reports stale `polystrata-lean-strata` and `polystrata-lean-strata-poly` schemas; do not regenerate unrelated schemas blindly. The dashboard test has a pre-existing HEAD failure (`qwen4` expected 218.2 t/s but metadata already says 229.8), unrelated to NemoChonk.

### Quality gate caveat

The chonk.cpp KLD result (mean KLD `0.003345 +/- 0.00048`, top-1 `97.994 +/- 0.219%`, PPL `+0.18%`, 8 chunks) was measured with `--load-mode auto`, **not pinned**. The later router smoke test was also auto mode and is not a quality gate. A pinned KLD rerun and reference noise-floor arm remain open. Strata's 91.61% result is top-1-only, not a candidate KLD pass. No engine promotion is justified yet.

### Worker recovery and recovered patches

The original Vibe chats were resumed successfully with `--model ''` (this clears Orcherd's saved model so the existing session restores its own model). **Swarm accounting: 16 unique NemoChonk seats total (15 Vibe + 1 Antigravity), not 16 simultaneous models.** The work also covered 10 chonk.cpp run2-run4 benchmark arms, separate Strata sweeps, and two MTP draft files. After the user reported RAM pressure and asked to pause other work, seats were paused with their chats/artifacts preserved. At the latest count 15 of 16 are paused; only `nemoscribe-vibe` remains unpaused for the final minimal wording pass. Completed authors, old idle seats, and both completed reviewers are paused. Do not spawn duplicates or resume the paused fleet without checking RAM and router state.

```bash
export ORCHERD_STATE_DIR=/home/kchauhan/.local/state/orcherd
O=/home/kchauhan/.local/bin/orcherd
$O task list
$O seat list
$O seat read nemo-review --lines 30
```

The managed daemon process was `process-376422128549-1a601dfa388dfc19b6ad9d73`; stop it when supervision ends. The exact dirty engine baseline is now preserved as `.local/nemochonk-recovery/src-pre-baseline.patch` with HEAD/hash sidecars; its reverse-apply check and SHA-256 verification passed (`5ffaa30a5116e465eda7cc3fd60d0715756a96c06800bd811a251e772de64284`). Orcherd task `task-a7b4e846a100` was filed to make persistent artifact paths mandatory in future model-launch dispatches. Important recovery outputs:

- `nemocuda2/nemocuda-logits.patch` + `recovery.md`: recovered `--score-logits` patch, SHA-256 `c93b95f4480c60d713fdb0998c8e3e231398a7a2b2bdd0a45f08f8bcd6c910ef`; independent apply check passed.
- `nemoscratch/strata-scratch-skew.patch` + `recovery.md`: compact scratch/skew slots, SHA-256 `d23f3be456d51042b68a4f6a7d1b6f49efe09d74accc7f3f81407966d889457c`; apply check passed, but `Tmax`/`max_chunk`/recurrence and byte-budget review is required.
- `nemopin/strata-decode-prefetch.patch` + report/recovery: reconstructed pinned decode prefetch, SHA-256 `4cff1e844799dadb848782f0513f6a49ffdaebe664677ffeb1c558d65b0d2fce`; apply check passed, original SHA was not recorded.
- `nemoport2/strata-chonk-prefill.patch`, `nemoport/nemoport-prefill.patch`, and `nemokldwire/{kld-gate-wiring,eprof-readonly,eprof-readonly-live-incremental}.patch`: recovered or being recovered; compare overlapping KLD wiring with the pre-existing dirty `bench-models/nemochonk-kld.sh` before applying anything.
- `nemo-review/{recompute.py,recompute.txt,mcnemar.txt,chunk-check.txt,evidence-sha256.txt,recovery.md}`: independent evidence recomputation and corrections.
- Independent review task `task-4c4540b714a6` completed at `.local/nemochonk-recovery/review/patch-review-1.md`. KLD logits: **changes required** (final I/O integrity/atomic output, exact chunk/row validation, non-default `score_first`, end-to-end gate integration/`metric`). Scratch/skew: **block** (minimum slots can exceed budget, compact mode changes compute geometry, zero/tie/MTP/scope issues, unsupported slot arithmetic). Both apply independently and together, but neither is ready for build/promotion. Reopened `task-a6db8aab91f9` (`nemocuda2`) and `task-310d6866bf17` (`nemoscratch`) with CPU-only fix specs at `nemocuda2/fix-review-1.md` and `nemoscratch/fix-review-1.md`.
- `nemoadastrata/gate-answer.md` permits only static preparation and a detached worktree at `/home/kchauhan/repos/l3ms-wt/nemoadastrata`; no build while the router is active.

`nemodocs` rewrote the two `logs/results/nemochonk-kld-20261218-omni4pre*/README.md` files during recovery despite its note saying no shared edits without approval. They are preserved uncommitted for user review; do not revert them silently. Its provenance report is `.local/nemochonk-recovery/nemodocs/recovery.md`.

### Round-2 reviews and upstream chonk watch (2026-12-19 21:18 UTC)

- Scratch/skew re-review `task-c62dea4f5af9` completed at `.local/nemochonk-recovery/review/patch-review-2-scratch.md`: **no promote-to-build**. S1 is fixed statically, but compact geometry and the MTP-cap combination remain blocking, arithmetic/comments need cleanup, and split-patch composition is unproven.
- KLD re-review `task-98f294ac7d0e` completed at `.local/nemochonk-recovery/review/patch-review-2-kld.md`: engine write/compare fixes are largely static-fixed, but gate-script stacking conflicts in both orders, default `GATE_KLD=1` breaks unpatched engines, and disk-space/overwrite/append safety is blocking. A local-commit process violation is also noted for triage.
- Online chonk check is logged at `logs/results/nemochonk-20261218/chonk-upstream-update-20261219.md`. Upstream `v1.2.0` is `f9a7420f132d` and `main` is `d6880da1361c`; the new core patch does **not** apply cleanly to our base. Our `e5d71b5` is 35 commits ahead of chonk's pinned `80ca635`, while current llama.cpp master `a5377922fc65` is 53 ahead of ours. Read-only port audit `task-6223b8cd45a5` is assigned to paused seat `nemollama`; evidence is under `.local/nemochonk-recovery/upstream-chonk-20261219/`.
- Fifteen of 16 NemoChonk seats are paused. Only `nemoscribe-vibe` remains unpaused for the final minimal wording pass. No build or GPU job is authorized.

### Strata / PolyStrata upstream audit (2026-12-19 21:24 UTC)

Full read-only report and blob-less evidence refs: `.local/nemochonk-recovery/upstream-pr-audit-20261219/README.md`. No build, GPU job, router change, commit, or push was performed.

- **Niko1221/Strata:** `main` / `v0.2.35` is `1503ce9f3b2b` with the new NemoChonk `0.1.85` release engine. Our benchmarked base `545158e5bb1e` is an ancestor; main is 481 commits ahead. This is **not a drop-in GGUF upgrade**: upstream issue #10327 reports `0.1.85` rejecting a community GGUF as `not a .strata file` (reported on HIP), so CUDA/GGUF support must be verified explicitly.
- **NemoChonk PR #10138 / RubenTorney fork:** head `5f988b222a66` is exactly the fork's `feat/nemochonk-nano-95b` head, **192 commits ahead of our local base and 0 behind**. Niko main and the PR have diverged (merge-base `2800c85f4b`; 172 vs 461 unique commits). PR #47 is already on main and already ported here; do not duplicate it.
- **Best new Strata candidates:** correctness fixes `f9dc280`, `7f95918`, `1f3cedc`, `89e6b4c`; pinned arena/promotion DMA `655888e` + `c1a08e4` + `37cad7f`; CPU zero-copy `cc9a35f`; mapped copies `693deb0` / isolated parts of Round 6 `b35f178`; GGUF tensor-core grouped prefill `f44ec65` (sm_80+, upstream RTX 3070 IQ3_XXS 355-360 -> 612-633 t/s); limited-VRAM auto-chunk PR #81 / `29a070a`. Round 5/6 are large bundles and Round 6 changes a default, so isolate changes rather than cherry-picking wholesale.
- **PolyStrata:** `main` is `5a3951735137`; stable `v0.2.20-poly.16` is `bb3381bda362`. Our lean base `3649b66fa` is 505 commits behind main and 480 behind poly.16. No NemoChonk engine commits/paths were found on main; recent main is mostly Metal/Qwen4/Windows. No blind re-slice is justified by this audit.
- **PolyStrata NemoChonk PRs, none on main:** #872 expert-cache resize fix; #881 Pixtral vision; #890 broad multi-GPU/512K/MTP draft stack; #909 full poly NemoChonk lot stack based exactly on our old `3649b66fa` but 505 behind main and with no merge ref/status unverified. #909's `NC_HOST_CACHE_MIB` and `NC_READ_AHEAD` are ideas worth semantic review; its `NC_DENSE_MMQ` changes numerics (FP16 vs Q8_1, 1.1-1.3% argmax changes, KL about 1e-3) and has no Ada benchmark, so it is not a clean promotion candidate.
- **Next static step:** make a semantic overlap matrix against dirty OMNI-V4 and recovered `nemopin`/`nemoport2`/`nemoscratch`/KLD patches. Upstream switch names are absent locally, but logical overlap is not yet ruled out. Correctness fixes first, then default-off pinned/zero-copy/grouped-prefill candidates one at a time. Any build still needs explicit approval, full sm_89 tests, paired A/B, and top-1/KLD plus noise floor.

### Immediate next actions

1. **Wait for `nemollama`'s correction round 2; do not poll or spawn a duplicate.** The original audit arrived at 22:27 UTC. Supervisor verification then proved that basic text cache stats exist and that the full two-shard model has 1,048 unique tensors, 40 blocks, and 28 MoE layers, not 608 tensors and 16 layers. Correction `disp-78fcd89ff75b` is running in `t15q` with evidence under `.local/nemochonk-recovery/next-20261219/review/`. Review `review-2/{port-audit-v2,candidate-arms-v2,correction-log}.md` when delivered. The other two reports are complete and statically reviewed. Current measured bests remain 50.17 t/s sustained Strata decode and 854.77 t/s chonk.cpp pp4096 prefill.
2. After the audits return, request approval for Wave 2 only: benchmark worker, `nemokldwire`, and independent reviewer on isolated copies with synthetic fixtures and offline tests. Consolidate the KLD conflicts and preserve legacy top-1 behavior; keep scratch/skew blocked pending geometry and MTP-cap fixes.
3. Request a separate explicit Wave 3 GPU window only after Wave 1/2 evidence is reviewed. Use the existing chonk.cpp binary and S/A/B/C/D arms first; do not introduce new upstream code in that window. Full pinning is skipped if RAM headroom is insufficient, and an auto result may never be substituted for a skipped pinned arm.
4. Finish `nemoscribe-vibe`'s final accuracy wording separately and rerun content/design checks after its last edit. Keep the post hidden and unpushed.
5. Keep `llama-swap` paused as requested. The manual procedure is in `docs/bench-runbook.md` under `Manual router pause for testing or maintenance`. Restart and wake a model only when the user asks. The separate `cohere-transcribe-2.0` startup failure needs its own diagnosis. No build, serving change, commit or push without user approval.

---

## 0. Current Baseline & Ground Truth

- **Model weights (verified SHA-256):**
  - Target (`49.72 GiB` MXFP4_MOE): `/mnt/media/models/NemoChonk-Nano-95B-A7B-Preview-MXFP4_MOE-00001-of-00002.gguf`
  - Unsloth Q8_0 MTP draft (`3.29 GiB`): `/mnt/media/models/mtp-NemoChonk-Nano-95B-A7B-Preview-Q8_0.gguf`
  - V3sr quantized MTP draft (`1.80 GiB`, SHA-256 verified): `/home/kchauhan/models/V3sr/mtp-NemoChonk-Nano-Q3Kout-Q2Kexp.gguf`
- **Best measured Strata (`OMNI-V4` + `src-pre`) numbers on RTX 4070 12 GB:**
  - Decode steady (`v4_10c_cg`, no MTP, `--cuda-graph 1`, calibrated `.eprof`, 10 thr): **50.17 t/s** mean (46.4-55.3), **42.43 t/s** short-prompt median, **7.0 s** startup, 0 SSD spill (`logs/results/nemochonk-20261218/sweep/champ-v4/README.md`).
  - Decode MTP-2 (`v4_mtp2`, Unsloth Q8_0 head, `NC_MTP_VRAM_SLOTS=16`): **49.75 t/s** mean, **67.25 t/s** peak (82.5% accept on best probe, 67.5% mean accept), **8.0 s** startup.
  - Warm steady prefill (`STRATA_PCIE_COLD_PREFILL=0`, `--chunk 512`, `NC_CPU_THREADS_PREFILL=16`): **217.9-247.4 t/s** (`pp512`/`pp2048`).
  - Quality gate so far (`logs/results/nemochonk-kld-20261218-omni4pre8/kld.jsonl`): **91.61% +/- 0.43 pp** top-1 over 4,088 positions vs same-GGUF `llama.cpp` f16 KV (PPL `4.7032`, floor `99.976%`). **NOT a KLD pass yet** (no candidate full-vocab logits/KLD path yet).
- **Active binaries on disk:**
  - `vendor/strata-nemochonk-ab/src-pre/build-pre/strata-nemochonk` (OMNI-V4 + `NC_CPU_THREADS_PREFILL` + `STRATA_NC_GDP_WY_MIN_T` hook).
  - `vendor/llama.cpp-chonk/build/bin/{llama-server,llama-bench,llama-perplexity}` (`llama.cpp` + `V3sr/chonk.cpp` patches 01-06 cleanly applied & built).
  - `vendor/llama.cpp-master-next` (reference `llama-perplexity` f16 KV).
- **Frozen master expert profile:**
  - `logs/results/nemochonk-20261218/nemochonk-calibrated-20261218-postwy.eprof`
  - **CRITICAL RULE:** `strata-nemochonk` rewrites `--expert-profile` on `unload()` even when `NC_EPROF_SAVE` is unset (`nc_engine.cu:3640-3679`). Always copy this frozen file to a fresh per-arm temp path and log before/after SHA-256 hashes!

---

## 1. Immediate Step: Completed `V3sr/chonk.cpp` `run2` + `run3` (`-lm none` Breakthrough!)

### Measured `chonk.cpp` results on RTX 4070 12 GB (6/6 exact on EVERY arm)

Raw logs & JSON receipts:
- `logs/results/nemochonk-20261218/chonk-ab/run2/` (`--load-mode auto`, 4 arms)
- `logs/results/nemochonk-20261218/chonk-ab/run3/` (`cpu-share 0.25` + `--load-mode none` 100% pinned `CUDA_Host`, 3 arms)

| Arm | Load mode / CPU share | Cache MiB | Steady decode | Short-prompt med | `pp512` (warm) | `pp2048` (warm) | `pp4096` (warm) | Startup | Peak VRAM | Min RAM |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **Strata OMNI-V4 (`v4_10c_cg`)** | raw mmap + `.eprof` | ~6,500 (73/512) | **50.17 t/s** | 42.43 t/s | 236.8 t/s | 247.4 t/s | 221.9 t/s | **7.0 s** | 11,798 MiB | ~48 GiB |
| `chonk_nomtp_ub512` | `auto` / `0.00` | 5,888 | 28.08 t/s | 23.38 t/s | - | 207.3 t/s | - | 24.1 s | 11,672 MiB | 48.2 GiB |
| `chonk_nomtp_ub4096` | `auto` / `0.00` | 4,608 | 29.50 t/s | 31.54 t/s | 198.1 t/s | 582.0 t/s | 658.6 t/s | 18.5 s | 11,660 MiB | 47.9 GiB |
| `chonk_cpushare25_ub512` | `auto` / `0.25` | 5,888 | 27.71 t/s | 17.71 t/s | - | 181.3 t/s | - | 27.6 s | 11,676 MiB | 47.7 GiB |
| `chonk_cpushare25_ub4096` | `auto` / `0.25` | 4,608 | 27.04 t/s | 20.07 t/s | 208.4 t/s | 577.9 t/s | 659.6 t/s | 15.0 s | 11,666 MiB | 48.7 GiB |
| `chonk_mtp2_q2k` (`PREFETCH=1`) | `auto` / `0.00` | 4,096 | 26.94 t/s | 25.05 t/s | - | 194.8 t/s | - | 14.5 s | 11,364 MiB | 49.4 GiB |
| `chonk_mtp2_nopref` (`PREFETCH=0`) | `auto` / `0.00` | 4,096 | 26.75 t/s | 19.12 t/s | - | 208.4 t/s | - | 11.5 s | 11,366 MiB | 48.6 GiB |
| **`chonk_pinned_ub4096` (NEW KING!)** | **`none` (100% pinned) / `0.00`** | **4,608** | **49.33 t/s** (peak 51.38) | **49.10 t/s** (cold `q0` 46.48!) | **319.3 t/s** | **775.1 t/s** | **854.8 t/s** (cold 850.4!) | 57.4 s | 11,742 MiB | **1.55 GiB** |

Breakthrough takeaways from `run3`:
- **100% `CUDA_Host` pinning (`--load-mode none`) is a GAME CHANGER on 12 GB:**
  - **Prefill (`pp4096`): `854.8 t/s` (`3.85x` Strata's `221.9 t/s`)**, **`pp2048`: `775.1 t/s` (`3.13x` Strata)**, **`pp512`: `319.3 t/s` (`1.35x` Strata)** — and even cold pass 1 hit `850.4 t/s`!
  - **Decode:** jumped from `29.50 -> 49.33 t/s` steady (peak `51.38 t/s`) and **`49.10 t/s` short-prompt median (`46.48 t/s` cold `q0`!)** — matching Strata's `50.17 t/s` **WITH ONLY `4,608 MiB` MoE cache, ZERO `.eprof` calibration, and NO MTP!**
  - **RAM caveat:** pinning 44.6 GiB into `CUDA_Host` dropped `MemAvailable` to `1,553 MiB` (`3.3 GiB` at ready) while desktop/browser/Eleventy were running. Safe for a single exclusive model on 64 GB RAM, but watch RAM headroom closely (do not run heavy concurrent host jobs while `-lm none` is resident).
- **`--moe-cache-cpu-share 0.25` confirmed slower than `0.00`:** `27.71` vs `28.08` (`ub512`), `27.04` vs `29.50` (`ub4096`), neutral on `pp4096`. Keep `0.00`.
- **Shortcut-MoE prefetch (`LLAMA_NEMOCHONK_MOE_PREFETCH=1`):** `+31%` on cold/short prompts (`25.05` vs `19.12 t/s` median) with identical outputs.

### run4 (2026-12-18 17:04): pinned sweep + FIRST TRUE KLD PASS

`logs/results/nemochonk-20261218/chonk-ab/run4/` (all 6/6 exact):

| Arm (`-lm none`) | Cache MiB | Steady | pp512 | pp2048 | pp4096 | Min RAM |
|---|---:|---:|---:|---:|---:|---:|
| `chonk_pinned_ub512` | 5,888 | 47.89 | - | 316.7 | - | 1.97 GiB |
| `chonk_pinned_ub2048` | 5,376 | **49.50** | 325.8 | 595.8 | 662.2 | 1.40 GiB |
| `chonk_pinned_ub4096` (run3) | 4,608 | 49.33 | 319.3 | **775.1** | **854.8** | 1.55 GiB |
| `chonk_pinned_mtp2_q2k` | 4,096 | 47.90 (peak 56.0) | - | 279.3 | - | **1.01 GiB** |

- Bigger cache did NOT help decode once pinned (5,888 MiB = 47.89 vs 4,608 MiB = 49.33). Pinned PCIe makes misses cheap, so `-ub 4096` is the best all-round config.
- MTP-2 is still neutral on 12 GB even pinned (47.9 mean). Shelve MTP for this card.
- **KLD gate (8 chunks, 8,192 tok, `chonk_kld-8chunk.log`, `-lm auto`, q8_0 KV): mean KLD 0.003345 +/- 0.00048, same-top-p 97.994 +/- 0.219%, PPL 4.7116 vs 4.7030 (+0.18%).** Well under the 0.013 q8_0-KV yardstick. This is the first real KLD pass for NemoChonk on this box. Strata is at 91.61% top-1 with no KLD path yet, so chonk.cpp is ~6.4 pp better on agreement.
- RAM risk: pinned arms leave 1.0-2.0 GiB available. Serving needs a RAM guard (close browsers, or pin less via `-lm auto` and accept 29.5 t/s decode).

**Serving verdict candidate:** `chonk.cpp -lm none -ub 4096 --moe-cache-mib 4608 --moe-cache-cpu-share 0.00`, `LLAMA_NEMOCHONK_GDP3=compact LLAMA_NEMOCHONK_MOE_PREFETCH=1`. Decode ties Strata (49.3 vs 50.2), prefill 3.85x, quality passes. Still to do before llama-swap: rerun the KLD under `-lm none` (numerics should be identical, prove it), a noise-floor arm, and a llama-swap profile with a `free -m` preflight.

### Next immediate `chonk.cpp` arms (superseded by run4 above)
1. **`chonk_pinned_ub512` (`-lm none`, `-ub 512`, `--moe-cache-mib 5888`, `cpu-share 0.00`):** Gives back `+1.25 GiB` of MoE cache vs `ub4096` -> likely **55-60+ t/s steady decode** with NO MTP!
2. **`chonk_pinned_mtp2_q2k` (`-lm none`, `-ub 512`, `--moe-cache-mib 4096`, V3sr `1.80 GiB` Q3Kout-Q2Kexp draft):** Now that PCIe cache fills run at full pinned DMA speed, test whether MTP-2 breaks **60-75+ t/s** on 12 GB!
3. **`chonk_pinned_kld` (`vendor/llama.cpp-chonk/build/bin/llama-perplexity --kl-divergence`):** `llama.cpp-chonk` ALREADY has native `--kl-divergence`! Run it against `/mnt/dev/kld-tmp/nemochonk/` reference f16 KV base so `chonk.cpp` can pass the **mandatory KLD quality gate** immediately (independent of Strata's missing logits path!).

### Active Wave-9 Vibe Workers (porting this to Strata + closing Strata KLD)
- `nemoport2` (`task-a167ce5edbc3`, spawned 16:37): porting `chonk.cpp`'s zero-copy GPU PCIe prefill (`cudaHostRegister` + `__ldcs uint4` / async H2D staging ring + existing 7 us `k_convert_mxfp4_raw_to_ocp` + chunk-scratch reduction) into `strata-nemochonk` (`src-pre` scratch copy) -> `/tmp/nemo-next.87wW99cn/wave9/strata-chonk-prefill.{patch,md}`.
- `nemocuda2` (`task-a6db8aab91f9`, spawned 16:37): implementing opt-in `--kl-base` / streamed fp16 logits in `strata-nemochonk` -> `/tmp/nemo-next.87wW99cn/wave8/nemocuda-logits.patch`.
- `nemo-review`: finished `task-6cfd98aeff87` -> `/tmp/nemo-next.87wW99cn/wave8/nemo-review.result` (read before final promotion).

---

## 2. Decision Tree After `chonk.cpp` 12 GB Numbers

- **Case A: `chonk.cpp` (`-ub 4096`, `-lm auto`/`none`) crushes Strata on prefill (e.g. > 500-1,000 t/s vs 240 t/s):**
  - Port `chonk.cpp`'s zero-copy GPU `cache_fill` (`__ldcs uint4` direct PCIe read of raw 17-byte MXFP4 experts + decoupled prefill batch scratch so big chunks stop stealing expert VRAM slots) into `strata-nemochonk` (`adastrata`).
  - Also evaluate `chonk.cpp` directly with `vendor/llama.cpp-chonk/build/bin/llama-perplexity --kl-divergence` against the reference f16 KV base file in `/mnt/dev/kld-tmp/nemochonk/`.
- **Case B: `strata-nemochonk` stays the clear 12 GB decode champion (50+ t/s vs ~30-40 t/s) and prefill needs host+PCIe work:**
  1. **Re-run profile-controlled Measurement 6 (`NC_CPU_THREADS_PREFILL=16`)** with frozen per-arm `.eprof` copies (per `nemo-review`'s audit) so the exact +19% magnitude is clean and reproducible.
  2. **Hybrid CPU + PCIe prefill split (`NC_PREFILL_PCIE_FRAC`):** collect `nemoport`'s Wave-8 rebased patch (`/tmp/nemo-next.87wW99cn/wave8/nemoport-prefill.patch`) and A/B bracket it at chunk 512/2048 (`STRATA_PCIE_COLD_PREFILL=0` control vs `NC_PREFILL_PCIE_FRAC=0.35..0.55`).
  3. **Block-major cold-expert CPU prefill prototype:** hoist weight reads across the `for (i = 0; i < cb.size(); i += 8)` group boundary in `nc_engine.cu:3200` while keeping only 8 YMM accumulators (`acc[8]`) using L1-resident K-tile partial sums (per `nemo-review` seq 1619; do NOT widen `acc[32]`).
  4. **Skew-aware VRAM slot allocator** (free +0.95 pp decode hit rate by assigning 35-108 slots/layer proportional to `.eprof` layer traffic instead of uniform 73/layer) and **watch upstream Strata PR #61** (`.strata v3.1 Compact` 35.53 GiB container, which cuts host expert traffic directly).

---

## 3. Close the Mandatory Quality Gate (Required Before Serving Promotion)

**No NemoChonk engine or config may be promoted to `llama-swap.yaml` until a true candidate KLD pass is recorded.**

### Blockers from `nemo-review` (seq 1617 & 1619) to close first
1. **Add true KLD output to `strata-nemochonk` (Wave-8 `nemocuda`):**
   - Brief: `/tmp/nemo-next.87wW99cn/wave8/nemocuda.md`
   - Deliverable: `/tmp/nemo-next.87wW99cn/wave8/nemocuda-logits.patch` — opt-in `--kl-base FILE` (streaming incremental KLD against `llama.cpp`'s `--kl-divergence-base` binary file, zero full-matrix RAM) OR streamed fp16 full-vocab logits dump.
2. **Wire `--paired-with` / `mcnemar` + per-arm frozen `.eprof` copies into `bench-models/nemochonk-kld.sh` and `ladder.sh`:**
   - Fix `_attach_pairing()` in `bench-models/qwen4-strata-kld.py` if pointing at multi-row `kld.jsonl` (single-row JSON vs JSONL).
   - Add an explicit engine option (or wrapper copy) so scoring arms never mutate the shared master `.eprof`; log before/after SHA-256 of every arm's profile.
   - Fix `steady.py` so `hit_pct` applies the same validity mask as `tg_steady_mean`, and regenerate `sweep/champ-v4/table.md`.
3. **Run the full 8-chunk (4,088 positions) KLD + top-1 + paired McNemar gate** on the winning engine (`strata-nemochonk` and/or `llama.cpp-chonk`):
   - Reference base already exists on disk (`/mnt/dev/kld-tmp/nemochonk/`); verify hashes before reuse.
   - Pass criteria (`AGENTS.md`): next-token accuracy within binomial SE of reference, KLD well under the `0.013` q8_0-KV yardstick, floor rerun recorded, and `logs/results/nemochonk-kld-<date>/{README.md,kld.jsonl}` written.
4. **Run the missing `llama.cpp` MTP parity row** (same GGUF + Unsloth Q8_0 vs V3sr Q3Kout-Q2Kexp draft) so the comparison table has no empty cells.

---

## 4. Orcherd Team State (How to Restart Wave-8 Workers)

**Historical section: superseded by the post-restart addendum above. The original chats have now been resumed; do not follow the old `/tmp` delivery paths or spawn duplicate seats.**

At handoff, `orcherd daemon` was stopped (`running=false`), so the 4 Wave-8 Vibe seats never processed their inbox dispatches.

**Only restart `orcherd daemon` when the GPU is NOT running a timed benchmark** (so Vibe workers do not add CPU load during timing):
```bash
orcherd daemon start
orcherd status
```
The 4 open Wave-8 tasks (briefs in `/tmp/nemo-next.87wW99cn/wave8/`):
- `nemocuda` (`task-cf62255699a5`, **389k/400k ctx — rebind/fresh seat recommended!**): candidate KLD `--kl-base` / logits patch -> `/tmp/nemo-next.87wW99cn/wave8/nemocuda-logits.patch`.
- `nemoport` (`task-4679b4b7f385`): rebase `NC_PREFILL_PCIE_FRAC` hybrid prefill onto `src-pre` -> `/tmp/nemo-next.87wW99cn/wave8/nemoport-prefill.patch`.
- `nemodocs` (`task-5e1dc6b4d95f`): write `logs/results/nemochonk-kld-20261218-omni4pre8/README.md`.
- `nemo-review` (`task-6cfd98aeff87`, **389k/400k ctx — fresh seat recommended for next audit**): final gate tuple audit before promotion.

Note: `nemocuda` and `nemo-review` are at `389k/400k` context; if they stall or hit context limit, spawn fresh seats for them rather than nursing full sessions.

---

## 5. Finalize `carteakey/adastrata` & Blog Post

### `carteakey/adastrata` (One Repo, One Branch)
1. Currently `vendor/adastrata-nc` (`origin = carteakey/adastrata`) has `nemochonk-engine` pushed (`688ffeeb1`) with the 23 files under `engine/src/nemochonk/`, **not yet self-building** because it needs `sk_codecs_base.cpp` + `sk_codecs_avx2.cpp` from upstream Strata's generation layer. `vendor/polystrata-lean` remains on the separate `polystrata-lean` branch.
2. Once the NemoChonk candidate passes the true KLD gate:
   - Bring over the minimal `sk_codecs_*.cpp` dependency (no web/non-Ada bloat), sync the latest `src-pre` + KLD/prefill winners, verify `build/strata`, `build/strata-poly`, and `build/strata-nemochonk` all build cleanly on `polystrata-lean` (single unified branch).
   - Run `python3 maintenance/gen-serve-schema.py` and `python3 maintenance/check-serving-configs.py --local-paths`.
   - Update `AGENTS.md` to note `carteakey/strata-lean` is archived and `carteakey/adastrata` is the single lean Ada repo.

### `carteakey.dev` Blog Post (Keep `hidden: true` Until User Approves)
- **Update 2026-12-19: the user authorized only a minimal hidden-draft correction through `nemoscribe-vibe`; original `nemoscribe` stays paused. Do not publish, push, commit, or perform a broader rewrite without new approval.**
- Draft path: `/home/kchauhan/repos/carteakey.dev/src/posts/local-inference/2026-12-18-nemochonk-95b-on-an-rtx-4070.md`
- Before asking Kartikey to publish:
  1. Add the `chonk.cpp` RTX 4070 12 GB head-to-head numbers (decode, prefill, MTP-2 trade-off on 12 GB vs 24 GB) and final true KLD gate numbers.
  2. Apply `nemo-review`'s accuracy fixes (qualify 67.25 t/s peak vs 49.75 t/s mean, fix `champ-v4/table.md` comparability mismatch, mention the eprof mutability lesson).
  3. Run content + design checks:
     ```bash
     cd /home/kchauhan/repos/carteakey.dev
     npm run check:content && npm run check:design
     ```
     Ensure zero em dashes (`—`), first-person voice, and accurate receipts. Only flip `hidden: false` and push when Kartikey explicitly says to publish.

---

## 6. Operational Guardrails (Do Not Forget)

- **Exclusive GPU window:** Always stop `llama-swap.service` via `require_router_down` (`bench-models/bench-env.sh`) with `L3MS_GPU_ALLOW="hex"` and `flock -n /tmp/inference-hillclimb.lock`, and restore via `bench_router_restore` on `EXIT` trap + verify `maintenance/l3ms-ctl.sh health`.
- **Never kill desktop/other-project processes:** Leave `hex`, `kwin_wayland`, and any Logan jobs (`propagate_optflow.py`) untouched.
- **Disk pressure:** `/mnt/media` is 99% full (`8.4G` free) and `/mnt/dev` is 96% (`9.9G` free). Keep new downloads/logs on `/home` (`50G` free) or `/tmp`. Use `df -hlT` (never bare `df`).
- **RAM floor:** Gate heavy runs on `free -m` `available >= 12000 MiB` (and `>= 50000 MiB` before attempting `-lm none` on 49.7 GiB weights).
