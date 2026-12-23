# Local workspace and disposable-storage policy

## Rule

This rule applies to **every agent, worker, seat, and automation** in this repository. `AGENTS.md` carries the always-loaded rule; this document is the detailed preservation and cleanup procedure.

`.local/` is **per-host disposable scratch space**, not the system of record. It may contain builds, nested checkouts, caches, backups, temporary probes, migration previews, raw scratch logs, and superseded dispatch briefs.

A durable plan, decision, audit, receipt, active patch, or required evidence file must never have its only copy in `.local/`. Its home is normally:

- `docs/` for durable guides, designs, audits, and current status;
- `logs/results/` for dated evidence, receipts, and preserved operational reports;
- `maintenance/` or `bench-models/` for supported reusable scripts;
- the appropriate engine fork or tracked patch archive for source changes;
- an approved private store for credentials, private datasets, personal drafts, and production material. Those items must not be copied into the public L3MS repository merely to empty `.local/`.

Historical documents may mention `.local/...` as provenance. Such a mention is not a working link and does not make the referenced file disposable if it is still required.

## Current status: cleanup is blocked

The 2026-12-21 audit found that `.local/` is **not yet safe to delete**:

1. The first NemoChonk migration preserved 190 documents, but 113 of those historical files still contain 340 substantive `.local` references beyond their archive headers. Many point to raw evidence, fixtures, source trees, or patches that were not part of the document copy.
2. The recovery workspace contains 101 patch/diff files with 79 unique hashes and 22 duplicate files. The manifest now accounts for every one: 30 byte-identical reusable files, 4 withheld files with operational IDs in exact context, 45 exclusions that are upstream-recoverable, rejected, superseded, generated, or third-party, and 22 duplicate mappings. The four withheld originals still need a publication or private-storage decision.
3. Text files in the current tracked and uncommitted candidate set contain 265 `.local` references. Some are intentional policy/provenance text, some are historical command receipts, and some are executable scripts or configuration with real runtime dependencies. They require classification rather than blind replacement.
4. `.local/finetune/` contains private training and holdout JSONL data. A metadata-only dataset card and hashes are now tracked in `docs/finetune/`; the originals still need an approved private dataset home.
5. `.local/editorial/` contains a personal-blog editorial review. A sanitized review is now tracked in `docs/editorial/`; the personal original still needs an approved private home.
6. The Notion-removal outcome, persistence warning, and sanitized recipe are now preserved in `logs/results/notion-mcp-removal-20261221/`; the original scripts and per-host JSON reports still need an approved private destination.
7. `.local/logs/` contains 57 raw operational/build logs. Seven logs supporting the tracked Qwen3.8 post are preserved with privacy review; the other 50 are recorded as disposable scratch. Separately, 59 preserved evidence files still contain historical `.local` dependencies, two pre-existing vision scripts need sanitation, three binary artifacts need deliberate evidence approval, and two migration files remain withheld.

## Cleanup gate

Before deleting any part of `.local/`, all of these must be true:

- [ ] Every durable document has a tracked home or a documented private/external home.
- [ ] Every active, held, blocked-but-reusable, and draft patch is in an engine fork or tracked artifact archive with an exact SHA-256.
- [ ] Every evidence file required to understand or reproduce a tracked claim is copied, or the claim is explicitly labeled historical and non-reproducible without local artifacts.
- [ ] No supported script, serving configuration, or current runbook requires a `.local` path. Historical command receipts may retain provenance only when clearly labeled.
- [ ] Private datasets, personal drafts, credentials, and production material are in their approved private locations, not published as a side effect of cleanup.
- [ ] A clean-clone or clean-workspace check passes without the deleted directory, including documentation links and any required build/smoke test.
- [ ] The user explicitly authorizes the specific deletion. Preservation is the default; this policy does not authorize cleanup by itself.

## 2026-12-21 preservation addendum

New tracked homes created during the audit include:

- [NemoChonk implementation gap audit](nemochonk/IMPLEMENTATION-GAPS-20261221.md);
- [Historical serving/Rust audit with current revalidation](experiments/2026-12-11-qwen4-iq3xxs-eval-serving-audit.md);
- [NemoChonk recovery evidence index](../logs/results/nemochonk-recovery-20261221/README.md) and [artifact manifest](../logs/results/nemochonk-recovery-20261221/artifacts-manifest.json);
- [Cross-area local evidence index](../logs/results/local-evidence-preservation-20261221/README.md) and [337-record evidence manifest](../logs/results/local-evidence-preservation-20261221/manifest.json), covering 215 newly preserved files;
- [Neon completion-report index](../logs/results/orcherd-neon-20261126/README.md);
- [Hosted Notion MCP removal receipt](../logs/results/notion-mcp-removal-20261221/README.md) and [sanitized recipe](../logs/results/notion-mcp-removal-20261221/RECIPE.md);
- [Private fine-tuning dataset metadata](finetune/README.md) and [sanitized editorial review](editorial/2026-12-19-strata-vs-llama-cpp-review.md).

The user selected **sanitized documents only** for private material on 2026-12-21. Private originals are not to be published in L3MS. The same preservation and no-deletion-without-verification rule is mandatory for every agent, worker, seat, and automation through `AGENTS.md`, not optional guidance for one session.

These additions reduce sole-copy risk; they do not satisfy the cleanup gate yet. No original local file was deleted.
