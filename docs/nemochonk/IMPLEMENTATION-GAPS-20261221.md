# NemoChonk implementation gap audit (2026-12-21)

Read-only cross-check of the NemoChonk documents against the working tree, serving configuration, vendor source, and Git state at approximately 19:28 UTC. This is the current-status addendum for the dated historical documents in this archive.

## Bottom line

The MegaChonk engine and the 128K main/vision profiles are real and present. The main missed work is not another broad speed sweep; it is a small set of correctness, quality-gate, upstream-PR, and tracking items. The most important immediate decision is the production use of cache-borrow while the patch catalog still marks that change held.

## 1. Resolved: cache-borrow production policy (`2026-12-21`)

- Controlled 128K diagnostic (`logs/results/nemochonk-borrow-div-20261221/README.md`, `MemorySwapMax=0`, `swap_peak=0`): at `-c 131072 -ub 512`, `LLAMA_MOE_CACHE_BORROW=1` added only `+0.70 t/s` (`42.52` vs `41.82 t/s`, `+1.7%`) while carrying unsoaked long-session Issue #9 / same-address compute-buffer reuse risk.
- **Decision applied:** `maintenance/nemochonk-chonk-serve.sh` now defaults `LLAMA_MOE_CACHE_BORROW="${LLAMA_MOE_CACHE_BORROW:-0}"` (safe default off in production, opt-in for experiments), reconciling serving with the patch catalog's hold.
- The same diagnostic captured token #100 top-5 logprobs for the `24/28` vs `26/28` essay hash difference: `' di'` (`p=0.1633`) vs `' dial'` (`p=0.1601`) with identical #3-#5 ranks (`balance`, `alarm`, `watches`), proving benign near-tie FP rounding rather than an `in_graph=1` bug. `24/28` remains deployed.

## 2. Validated fixes and measured candidates not integrated

| Item | Current state | What remains |
|---|---|---|
| Strata `d_slot` eviction fix | The patch passed GPU unit tests and live decode, but the helper functions are absent from the `src-pre` and `src-v3` trees that implement `NC_DEVICE_ROUTE`. The path is opt-in/default-off. | Apply the appropriate preserved patch before any future `NC_DEVICE_ROUTE=1` run on those trees; keep the default-off path untouched otherwise. |
| Strata quality-gap fix | The quality audit root-caused the 91.61% versus 97.99% top-1 gap, but the scorer BOS injection and prefill-mode scoring path are not present in the checked vendor source. | Implement the scorer correction, then rerun teacher-forced top-1/KLD and the reference noise floor. This is deferred while MegaChonk is the serving engine, not completed. |
| Hybrid CPU/GPU split prefill | The local `--pcie-frac` patch produced a measured prefill win, but it is not integrated into the vendor engine and its full KLD gate remains open. | Integrate deliberately, run the full quality gate, and refresh the stale pp4096/status rows from the newest receipts. |
| W2 blk8 sparse AVX2 | Unit-exact and faster on synthetic missed-expert W2 work; live 95B decode is drift-confounded and the patch is not applied to the vendor tree. | Run a controlled single-binary ABBA only if this engine line remains active. Existing upstream PRs #10438/#10604 overlap; do not open a competing PR. |
| GPU top-k histogram sampling | Staged but unbuilt. | Build and test with nonzero temperature and top-k before claiming a fix or speed result. |
| Strata v0.2.36 replay | Built, but longer-prompt greedy divergence and confounded decode remain. | Explain divergence and pass KLD before considering promotion. |
| Unified adastrata NemoChonk build | The separate experimental branch exists; the main `polystrata-lean` tree does not contain the NemoChonk engine target. | Finish `STRATA_BUILD_NEMOCHONK` integration if this engine line is still wanted. |

## 3. Upstream PR work is still blocked

- **Sparse-attention draft:** the 20:48 UTC follow-up pass completed release-job pinned-base provisioning, the combined-rerun guard, and dynamic bundle metadata, with 45 targeted CPU-only tests passing and 3 skipped. Exact-v2.0 compilation, GPU/runtime KLD and retrieval validation, and remote CI/release runs remain unrun. See `pr-drafts-20261221/STATUS.md` for the newer receipt.
- **Partial-pin review-fix:** B1 double RAM budgeting is confirmed and unfixed. B2 is also fundamental: the exact review-fix SHA has never been built or run. Prefetch, override ordering, failure paths, and mixed-group streaming remain open.
- **Borrow draft:** held for realloc invalidation, margin, split-graph semantics, Issue #9, and long-session soak concerns. Its presence in local serving makes the decision in section 1 more urgent, not less.
- **Strata `d_slot` and W2 sparse:** no new competing upstream PR should be opened in their current form.

No fork, push, external PR, or external comment was created by this audit.

## 4. Forward queue, not missed completed work

- `ggml-org/llama.cpp#34174` (`--kv-offload-dir`) remains relevant only beyond the qualified 128K envelope.
- Context above 128K, including 256K, is unqualified.
- `V3sr/chonk.cpp#10`, `Niko1221/Strata#10548`, and the strata-nano-p100 techniques remain candidate research, not promoted work.
- Basalt-Ada-for-NemoChonk has no tracked decision. The parked Basalt-Ada note in `TODO.md` concerns Qwen4 and does not answer the NemoChonk question.

## 5. Already landed; do not redo these as new work

- MegaChonk is present in `vendor/llama.cpp-chonk` at `76a8362` on `megachonk-ada`, with the documented functional commits.
- `#35314`, `#35176`, `#35301`, partial-layer pinning, and the other listed MegaChonk cherry-picks are present.
- Main text and vision profiles are configured for 131,072 tokens.
- The pinned chonk.cpp KLD gate and the 128K main/vision qualification receipts exist.
- The sparse-attention release provisioning, rerun guard, and bundle-metadata code/CI follow-ups are complete as of 20:48 UTC; do not redo them.

## 6. Tracking and documentation hygiene

- At audit time, the L3MS serving integration, serve script, result bundles, and NemoChonk documentation were modified or untracked rather than committed. A clean clone would not contain that L3MS integration even though the separate MegaChonk repository contains the engine.
- `TODO.md` and the open GitHub issues had no NemoChonk-specific forward items. The forward plan existed only in dated documents.
- `docs/nemochonk-upstream-research-20261221.md` is a pre-promotion snapshot, not a current serving report: its router, 6K-context, recipe, and pending-KLD statements are stale.
- The replay/performance plans contain historical next-dispatch lists. Use this audit and the newest receipts for current status.
- The serve-script header describes automatic full-pin versus partial-pin policy accurately, but the main 128K profile's forced 24/28 override must be included when describing actual production behavior.
- Minor terminology should be normalized to **24/28 MoE layers**, not the ambiguous **24/24 pinned layers**.

## Recommended order

1. Keep the document-only cache-borrow decision explicit; revisit risk acceptance before long-session reliance and make no serving change without a new decision.
2. Commit the already-qualified L3MS integration and receipts as a reviewed bundle, without staging unrelated dirty files.
3. Create tracked issues for the remaining correctness and quality-gate items.
4. Apply the `d_slot` fix before any opt-in device-route run; finish the Strata scorer/KLD path only if that engine line remains active.
5. Run exact-v2.0 compilation, GPU/runtime validation, and remote CI for the sparse PR; resolve or explicitly accept partial-pin B1 before any draft submission.
6. Refresh the remaining dated preparation/status rows so historical snapshots are not mistaken for current state.
