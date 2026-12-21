> Sanitized archive of `.local/nemochonk-recovery/replay-20261221/brief-helium-l3ms.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Task: L3MS Post-Promotion Docs, Schema & d_slot Audit

You are a Helium worker (`--model gemini-helium-high`) in `<L3MS_ROOT>`.

## Ground Truth Sources (read first)
- `.local/nemochonk-recovery/replay-20261221/TAKEOVER-REPORT.md`
- `logs/results/nemochonk-kld-20261221-chonk-tinyk/README.md`
- `logs/results/nemochonk-kld-20261221-chonk-tinyk/kld.jsonl`
- `.local/nemochonk-recovery/replay-20261221/neon-fix/README.md`
- `docs/nemochonk-patch-catalog-20261221.md`
- `CHANGELOG.md`

## Deliverables
1. **Regenerate stale serve schemas:** Run `python3 maintenance/gen-serve-schema.py` so `polystrata-lean-strata` and `polystrata-lean-strata-poly` are up to date, then confirm `python3 maintenance/gen-serve-schema.py --check` and `python3 maintenance/check-serving-configs.py --local-paths` both exit 0.
2. **Update `docs/nemochonk-patch-catalog-20261221.md`:** Append a concise `## 2026-12-21 Finalized Outcomes` section summarizing:
   - Promoted: `ggml-org/llama.cpp` PR #35314 (`mm-small-k`) in `vendor/llama.cpp-chonk` (`51.78 t/s` steady decode `+4.60%`, `919.55 t/s` `pp4096` `+8.08%`, `KLD 0.002763 / 98.043%` top-1 over 4,088 positions, identical in pinned and auto modes; `logs/results/nemochonk-kld-20261221-chonk-tinyk/`).
   - Verified correctness patch ready for Strata NemoChonk trees: `.local/nemochonk-recovery/replay-20261221/neon-fix/dslot-evict-fix.patch` (`test_device_route_slot_reuse_and_elastic` PASS, 54.1–54.6 t/s decode on 55 GiB RAM). Also audit `vendor/strata-nemochonk-ab/` (read-only!) to note which local Strata NemoChonk checkouts still lack the `d_slot` eviction invalidation.
   - Archived unpromoted experiments (verified unit-exact, kept default-off): `NC_CPU_W2_SPARSE=1` (`neon/w2-blk8-sparse.patch`, `-29.5%` synthetic W2 latency, flat on live 95B decode) and `NC_SLRU=1` (`neon-slru/slru-mxfp4.patch`, `-38.3%` synthetic scan+Zipf misses, `-1.3%` on alternating short-prompt 95B decode).
3. **Update `CHANGELOG.md`:** Add a crisp entry under Unreleased (or latest section matching existing SemVer format) recording the `nemochonk-95b-a7b` PR #35314 `mm-small-k` promotion, KLD receipt, and `llama-swap.yaml` update.
4. **Verify:** Run `python3 maintenance/check-serving-configs.py --local-paths && python3 maintenance/gen-serve-schema.py --check`.

## Strict Guardrails
- Do NOT run GPU workloads, do NOT restart `llama-swap.service`, do NOT edit `vendor/`, and do NOT run `git commit` or `git push`.
- When complete, write a compact factual report to `.local/nemochonk-recovery/replay-20261221/worker-l3ms-report.md` and run `orcherd done --result-file .local/nemochonk-recovery/replay-20261221/worker-l3ms-report.md`, then end your turn.
