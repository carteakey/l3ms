> Sanitized archive of `.local/nemochonk-recovery/review/patch-review-2-kld-brief.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Independent re-review: revised NemoChonk KLD engine and gate patches

Read-only CPU-only review. Do not edit source, patches, fixtures, shared checkouts, or services. No GPU, model launch, benchmark, heavy build, commit, or push. Write only `<L3MS_ROOT>/.local/nemochonk-recovery/review/patch-review-2-kld.md`; never use `/tmp` for deliverables.

## Inputs

Original review: `.local/nemochonk-recovery/review/patch-review-1.md` (K1-K4).
Author report: `.local/nemochonk-recovery/nemocuda2/fix-review-1-result.md`.
Revised patches:
- `.local/nemochonk-recovery/nemocuda2/nemocuda-logits-v2.patch`
- `.local/nemochonk-recovery/nemocuda2/kld-gate-integration-v2.patch`
Fixtures: `.local/nemochonk-recovery/nemocuda2/fixtures/run_fixtures.py` and `offline-verification.log`.
Engine baseline: `.local/nemochonk-recovery/src-pre-baseline.patch` and sidecars; live dirty tree `vendor/strata-nemochonk-ab/src-pre`.
Other gate work to stack/test: `.local/nemochonk-recovery/nemokldwire/kld-gate-wiring.patch`, `.local/nemochonk-recovery/nemokldwire/eprof-readonly.patch`, and the current dirty `bench-models/nemochonk-kld.sh`.

## Verify actual code and integration

1. Verify engine v2 applies to the saved dirty baseline, not an unrelated commit. The author mentions worktree commit `5ccc521` while the saved baseline HEAD is `545158e5bb1e...`; establish the exact intended baseline and whether any local commit violates the no-commit constraint. Run read-only apply checks and confirm the live dirty hash remains `5ffaa30a5116e465eda7cc3fd60d0715756a96c06800bd811a251e772de64284`.
2. Verify gate v2 applies to the current live dirty `bench-models/nemochonk-kld.sh` and current `bench-models/qwen4-strata-kld.py`; record their SHA-256 values. Test stacking with nemokldwire's gate/eprof patches in both orders where baselines permit. This is CPU-only and does not need GPU; do not accept the author's untested stacking claim.
3. K1: inspect actual C++ temp/rename/cleanup logic, checked flush/close, row/vocab/byte validation, failure paths, concurrent-output collision risk, and whether a failed run can leave a misleading final file. Source-pattern fixtures alone are insufficient.
4. K2/K3: verify exact file size/row/chunk/token identity checks, `--follow` position mapping, wrong-vocab handling, and non-default `score_first` refusal. Run lightweight Python fixtures if useful.
5. K4: verify actual CLI wiring and top-level `metric`, README/row-schema consumers, and reference-base compatibility. Assess whether `GATE_KLD` default `1` improperly changes the existing gate's default behavior or breaks unpatched/legacy engines; default-off/auto-detection may be required to preserve behavior.
6. Disk safety: 8-chunk fp32 output is 4,286,578,752 bytes per arm, with temp/output and multiple arms multiplying usage. Determine whether the script enforces a real free-space budget and safe output location or merely prints a note. Check behavior when a final file already exists.
7. Run `bash -n` and `python3 -m py_compile` only on copies if needed; do not edit live files. Do not run nvcc or a full build.

## Deliverable

Give per-item fixed/partial/blocking verdicts with exact file/line citations and command results. Separate static correctness from full build/GPU requirements. End with a clear promote-to-build yes/no recommendation; do not promote to serving.

When finished, call `orcherd done --result-file <L3MS_ROOT>/.local/nemochonk-recovery/review/patch-review-2-kld.md`.
