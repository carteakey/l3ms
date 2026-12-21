> Sanitized archive of `.local/nemochonk-recovery/nemoreview2/recovery.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Wave 9 recovery / completion report — nemoreview2

Task: `task-029` (quality-gap root-cause audit, wave 9) · Seat: `nemoreview2` · Performed 2026-12-19 on 2026-12-18 evidence
Supervisor recovery note (inbox seq 1680) followed: fresh start from the archived spec, deliverables written to this directory (not `/tmp`), run4 chonk evidence used, wave-8 closed defects not re-litigated.

## Status: complete (read-only audit delivered)

- **Deliverable:** `quality-gap-audit.md` (this directory) — full audit with file:line citations on both engines, eliminated hypotheses, ranked root causes, impact estimates, fix plans, caveats, and the verification command list.
- **Repo state:** no repository file was modified, created, or deleted by this seat; no commit, push, build, GPU job, model launch, benchmark, or service change was performed. The repo had pre-existing dirty state before this seat ran (e.g. `bench-models/nemochonk-kld.sh`, `llama-swap.yaml`, `docs/dashboard-meta.json`); none of it was touched. (Working artifact only: `/tmp/<WORK_DIR>`, the chonk working-tree patch diff used for citation; not a deliverable.)
- **Source identity checked:** current `vendor/strata-nemochonk-ab/src-pre` hashes match the run-era records in `omni4pre8/harness.txt`, so citations describe the scored binary's source.

## Headline findings (details and citations in quality-gap-audit.md)

Measured gap: chonk.cpp 97.994% same-top-p / KLD 0.003345 vs Strata 91.61% top-1-only, identical tokens and identical reference logits (6.38 pp). Metric and row alignment verified equivalent; no off-by-one; state-reset semantics match.

Top-3 root causes (static analysis; impact estimates are mechanism-based, not re-measured):

1. **RC-1 (dominant): systematic bf16 activation rounding at every sublayer boundary in Strata vs F32 activations in chonk/reference** — residual-stream read/write (`nc_kernels.cuh:41-46`), all projections (`nc_kernels.cu:1201-1206`), GDP q/k/v + decay/beta + outputs, DSA attention outputs, MoE inter-activations. Explains the measured margin-amplified deficit pattern (1.6–2.9 pp on high-margin chunks 0/3/6 vs 8.4–10.0 pp on low-margin chunks 1/2/4/5/7; chunks 0/3/6 are top-3 for both engines, so the pattern is text-intrinsic).
2. **RC-2: scorer shape mismatch** — (a) BOS context mismatch on chunks 1–7: reference substitutes BOS at each chunk's position 0 (`tekken-num3` → `add_bos=true`; verified in GGUF metadata and `llama-vocab.cpp:2688-2693`; write path `perplexity.cpp:564-579`) while Strata's scorer feeds raw ids (`nc_main.cpp:768-843`); chunk 0 aligned (starts with id 1), chunks 1–7 not. Bounded to ≤~1 pp by the deficit correlation, but a one-line fix is indicated. (b) 510/511 rows scored as 1-token decode steps vs an all-prefill reference; Strata's prefill and decode paths are numerically different.
3. **RC-3: expert compute structure** — reference/chonk int8 (q8_0) activation dots vs Strata bf16/fp32 FMA (CPU) and bf16 + non-deterministic atomicAdd (GPU decode); MXFP4 weight decode itself is bit-exact on both sides. Attribution conditional on chonk's unrecorded `--cpu-moe` flag.

Eliminated with evidence: lightning-indexer/Patch-01 precision (GGUF `indexer.top_k=2048` > 1024 — indexer never activates in this gate), KV type (Strata bf16 is closer to the f16 reference than chonk's q8_0), MXFP4 weight decode (bit-exact), fast-math (parity), GDP recurrence structure (parity), row alignment, argmax tie-breaks (parity except latent NaN mapping).

## Verification performed (all read-only, CPU-only)

- Log/evidence reads listed in Appendix A of the audit; per-chunk and per-position recomputation from `omni4pre8/kld.jsonl` (matches wave-8's per-chunk numbers).
- Read-only GGUF header parse (tokenizer pre, bos id, indexer top_k, norm epsilons, ssm sizes, absence of decay key).
- Chunk token-file sampling (`<DEV_ROOT>/kld-tmp/nemochonk/tok/chunk*.tok` first ids).
- Source-hash identity check vs run-era harness records; chonk/master-next `perplexity.cpp` byte-identity diff.
- Three parallel child source audits (GDP recurrence, DSA/indexer/attention, MXFP4/KV/scorer alignment); load-bearing citations spot-verified by the seat.

## Not run / remaining risks

- No candidate re-run, no GPU work, no new measurements; impact magnitudes (except the BOS bound and the per-chunk deficit arithmetic) are static estimates.
- Strata row remains top-1-only, unpaired, no candidate KLD — no gate pass/fail verdict is claimed or implied.
- chonk run4's exact command line (notably `--cpu-moe`) is not recorded in the logs; RC-3 attribution is conditional on it.
- E8M0 e=0/e=255 absence was sampled (~2–3% of blocks), not exhaustively verified.
- Recommended next steps (in the audit §6): BOS one-liner, prefill-mode scoring path, per-chunk eprof isolation, gate re-run with full-vocab logits, then one-at-a-time A/B of the RC-1/RC-3 precision items.
