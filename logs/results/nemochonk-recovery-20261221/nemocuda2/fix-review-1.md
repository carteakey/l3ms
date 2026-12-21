> Sanitized archive of `.local/nemochonk-recovery/nemocuda2/fix-review-1.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# nemocuda2 fix round: independent review blockers K1-K4

Resume your existing chat and fix the recovered KLD/logits work. The independent review is `<L3MS_ROOT>/.local/nemochonk-recovery/review/patch-review-1.md`; read K1-K4 and the disk-budget section first. Verdict: changes required, not ready for gate use.

## Required fixes

1. K1: check final flush and close, verify actual rows/vocab/byte count, write to a temporary file and atomically rename only after successful close, and remove/quarantine partial output on every failure. Add write-failure/disk-full fixtures where feasible without GPU.
2. K2: gate comparison must require exactly `n_chunk` files, exactly `n_scored` rows per file, matching token/chunk identity, exact byte length, and expected vocab. Add missing-file, short-file, extra-row, and wrong-vocab fixtures. Harden `read_dump()` against declared-size lies.
3. K3: either restrict `--score-logits` to the reference default `n_sid/2` or store/pass `score_first` and require an exact reference match. Add a non-default-`score_first` refusal test.
4. K4: produce the actual end-to-end gate integration, not just an engine CLI suggestion. Wire candidate `--score-logits` and `compare --follow`, add the intended top-level row `metric`, and update affected row-schema/README consumers. First compare your plan with the pre-existing dirty `<L3MS_ROOT>/bench-models/nemochonk-kld.sh` and `.local/nemochonk-recovery/nemokldwire/kld-gate-wiring.patch`; preserve that work and report overlap instead of overwriting or duplicating it.

Keep the default binary layout and default `--follow` mapping that the review found sound. Do not claim a KLD pass without GPU evidence.

## Persistent baseline and allowed paths

- Exact engine baseline: `<L3MS_ROOT>/.local/nemochonk-recovery/src-pre-baseline.patch`, HEAD in `src-pre-baseline.head`, diff SHA-256 in `src-pre-baseline.sha256` (`5ffaa30a5116e465eda7cc3fd60d0715756a96c06800bd811a251e772de64284`). There are no untracked baseline files.
- Original recovered engine patch: `.local/nemochonk-recovery/nemocuda2/nemocuda-logits.patch`.
- You may create one detached engine worktree at `<L3MS_ROOT>-wt/nemocuda2-fix` from the saved HEAD, then apply the saved baseline and original patch. If that path exists, stop and ask; do not delete or reuse it blindly.
- For l3ms gate scripts, work on copies under `.local/nemochonk-recovery/nemocuda2/` and generate separate patches with explicit intended baselines. Do not edit the shared main checkout.
- Write deliverables only under `.local/nemochonk-recovery/nemocuda2/` or the approved worktree. Never use `/tmp` for deliverables.

## Verification and constraints

CPU-only static/Python fixture tests are allowed. No GPU, model launch, benchmark, router/service change, heavy build, commit, or push while NemoChonk is resident. Do not edit shared `src-pre`, another seat's worktree, or the live blog.

Deliver:
- `nemocuda-logits-v2.patch` for the engine;
- `kld-gate-integration-v2.patch` (or clearly separated script patches) for the gate;
- `fixtures/` and an offline verification log;
- `fix-review-1-result.md` with exact changes, intended baselines, SHA-256 values, `git apply --check` commands/results, tests run, and what still requires build/GPU.

Expected 8-chunk fp32 output is about 4.0 GiB per arm; use `/home`, not the nearly full `<DEV_ROOT>` or `<MEDIA_ROOT>`, and do not generate the matrix without GPU authorization.

When finished, call `orcherd done --result-file <L3MS_ROOT>/.local/nemochonk-recovery/nemocuda2/fix-review-1-result.md`.
