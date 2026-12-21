> Sanitized archive of `.local/nemochonk-recovery/upstream-chonk-20261219/port-audit-task.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Audit chonk.cpp v1.2.0 and newer llama.cpp NemoChonk work (read-only)

Seat: `nemollama`, using the existing chat and its llama.cpp context. The seat is currently paused; do not resume or start this task until the supervisor explicitly approves. This is an audit and port-plan task only: no build, GPU, model launch, router change, commit, push, or shared-tree edit.

## Verified starting evidence

All downloaded public artifacts and local apply receipts are under:
`<L3MS_ROOT>/.local/nemochonk-recovery/upstream-chonk-20261219/`

- Local benchmarked tree: llama.cpp `e5d71b5898c758d9eb3f5a1ab464c41848afb9e7` plus the local six-patch stack. Local diff SHA-256: `92767bf9480a2dd6dd9b0738b62b900cab4c2196b2da85969bbd9004d5125321`.
- Upstream chonk.cpp `main`: `d6880da1361c20d867adf6bd500a3d260f30b189`; release `v1.2.0`: `f9a7420f132d60898240eb4c72d39b1c8c3da371`; `v1.1.0`: `97bdcac91f739dcfb51c682fd6ff922d6fd369bf`.
- Upstream chonk pinned llama.cpp base: `80ca635e13fe0baadbb82861e5937b0400ce7ba2`. Our local base is 35 commits ahead of that pinned base. Current llama.cpp master checked: `a5377922fc65d365f423e58a6999dbbfddbda2bd`, 53 commits ahead of our local base. The local clone is shallow, so the older pinned object is absent.
- Read-only `git apply --cached --check` of `chonk-v1.1.patch` against our exact `e5d71b5` base failed at `src/llama-moe-cache.cpp:2102` and because `tests/test-backend-ops.cpp` no longer exists. Likely drift commits to inspect: `000778bffea1` (MoE cache lookup after pinning) and `ef5421c58de4` (test-backend-ops split). Stacking upstream core on top of our existing local diff also conflicts. Do not claim a clean upgrade.
- New local-absent toggles confirmed by `git grep`: graph cache, fill CTAs, cache borrow, max-in-graph, selective prefill stream, target/draft GPU argmax, MXFP4 reuse, split-join, prefill lookahead, CUDA graph slots, and speculative verify buckets.
- Relevant newer llama.cpp master commits to evaluate independently: `fc811bad2d1c` (CUDA few-row MMQ for MXFP4, PR #34768) and `67c5ad3dd50d` (NemoChonk recurrent rollback, PR #35206).

## Required audit

1. Build a feature-by-feature matrix: our local six-patch stack versus `chonk-v1.1.patch`, `chonk-v2-broadening.patch`, `chonk-v2-sniper-strikes.patch`, and the two newer master commits. Identify exact overlap, missing functionality, likely conflict sites, and what can be isolated as default-off changes.
2. Read the saved RTX 3090 A/B receipt critically. `base_off_repeat` itself varies about +4.67% to +8.49% decode, so do not treat small deltas as noise-free. `strike1_graph` has cold decode -5.23% and cold prefill -22.12%; `strike2_lookahead` and `strike3_splitjoin` look more promising but still need local paired controls. All listed comparisons claim token parity, but that is not our mandatory KLD gate.
3. Read the saved RTX 3060 12 GB receipt critically: sm_86, 251.73 GiB host RAM, 8K context, MTP-2, diverse 4K median 18.27 t/s decode / 388.83 t/s prefill, repeated 4K 20.95 / 483.66. Do not compare those numbers directly with our RTX 4070 pinned 6K no-MTP result.
4. Recommend a base strategy: port isolated features onto our known `e5d71b5` base, reproduce the clean upstream stack on its pinned `80ca635` reference first, or stage current master `a537792`. Explain conflict cost and which upstream fixes would be lost or gained. Do not fetch or create the staging tree in this audit.
5. Produce a minimal candidate ladder for our RTX 4070 12 GB, no MTP first because MTP has been flat here. One change per arm, default-off inertness control, bracketed warm-pass controls, and no more than a few high-value arms. Include selective prefill stream/lookahead and split-join only if the code audit supports them; do not start with `strike1_graph`. Include the two master commits as separate candidates, not bundled.
6. State the mandatory promotion gates: full sm_89 build, exact-output/default-off checks, paired speed A/B, teacher-forced top-1/KLD against the same reference plus noise floor, frozen per-arm profiles, RAM/disk guards, and no serving promotion on speed alone.

## Deliverables

Write only:
- `<L3MS_ROOT>/.local/nemochonk-recovery/upstream-chonk-20261219/port-audit.md`
- `<L3MS_ROOT>/.local/nemochonk-recovery/upstream-chonk-20261219/candidate-arms.md`

Include exact source links/commit SHAs, file/line citations, a clear go/no-go recommendation, and what remains unverified. Never use `/tmp` for deliverables. When finished, call `orcherd done --result-file <L3MS_ROOT>/.local/nemochonk-recovery/upstream-chonk-20261219/port-audit.md`.
