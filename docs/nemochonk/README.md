# NemoChonk documentation archive

This directory contains sanitized copies of first-party NemoChonk documentation from `.local/nemochonk-recovery/`. The originals remain in the Git-ignored working area. Operational IDs and host-specific paths are redacted. Local-only evidence links are plain text rather than broken public links.

## Current references

- [v2.1 test session: results and corrections](V21-20261221.md)
- [Current implementation gap audit](IMPLEMENTATION-GAPS-20261221.md)
- [Patch and quality catalog](../nemochonk-patch-catalog-20261221.md)
- [Upstream research](../nemochonk-upstream-research-20261221.md)
- [PR draft status](pr-drafts-20261221/STATUS.md)
- [Sparse-attention PR body](pr-drafts-20261221/PR-BODY.md)
- [PR preparation](pr-drafts-20261221/PR-PREPARATION.md)
- [Main 128K promotion](recovery/context-128k-20261221/CONFIG-PROMOTION.md)
- [Performance plan](recovery/performance-20261219/PLAN.md)
- [Replay report](recovery/replay-20261221/README.md)
- [Vision 128K plan](recovery/vision-128k-20261221/PLAN.md)
- [Operational evidence archive](../../logs/results/nemochonk-recovery-20261221/README.md)
- [Preserved patch artifact manifest](../../logs/results/nemochonk-recovery-20261221/artifacts-manifest.json)
- [Disposable-workspace policy](../local-workspace-policy.md)

## Migration summary

- Durable documents copied under `docs/nemochonk/`: 66.
- Operational documents copied under `logs/results/nemochonk-recovery-20261221/`: 124.
- Total copied: 190.
- Exclusions: {'duplicate': 4, 'empty': 5, 'personal-blog-or-private-note': 14}.
- Third-party source-tree documents, nested clones, backups, redundant generated fixtures, build products, personal blog drafts, private production material, and credential-bearing files are not copied.
- No files were deleted from `.local/`. No commit or push was made by the migration script.

## Directory layout

- `pr-drafts-20261221/`: current upstream PR working documents.
- `recovery/`: durable plans, designs, reviews, audits, and technical reports, preserving source-relative paths.
- `../../logs/results/nemochonk-recovery-20261221/`: operational briefs, receipts, handoffs, task records, and run evidence, also preserving source-relative paths.

## Preservation addendum

A follow-up audit added this current gap analysis and preserved 23 selected active/held/draft patch files with exact SHA-256 records in the operational archive. One ID-bearing consolidated patch remains local pending an explicit publication decision. The local recovery workspace still contains historical patches, raw evidence, and other artifacts that have not all been classified. **`.local/` is not yet authorized or verified as safe to delete**; see the [cleanup gate](../local-workspace-policy.md#cleanup-gate).
