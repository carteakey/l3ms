# Local evidence preservation index (2026-12-21)

This index records the fail-closed preservation pass for reusable evidence that would otherwise exist only in disposable local scratch. It applies the all-agent rule in `AGENTS.md` and the detailed [local workspace policy](../../../docs/local-workspace-policy.md).

## Result

[manifest.json](manifest.json) contains 337 source records:

| Disposition | Files | Meaning |
|---|---:|---|
| Preserved byte-identical | 115 | Destination bytes exactly match the original. |
| Preserved sanitized | 100 | Redaction was required; original and sanitized SHA-256 values are both recorded. |
| Covered duplicate | 37 | Identical output already exists at the recorded canonical path. |
| Covered or disposable document | 21 | Markdown and patch artifacts were triaged in their own manifests. |
| Excluded | 60 | Disposable scratch, caches, regenerable binaries, Git indexes, or non-reusable material. |
| Withheld | 2 | Private migration manifest and migration script; no destination copy was created. |
| Covered existing, privacy review | 2 | Pre-existing vision scripts already matched their sources but still contain local paths. |

Newly preserved output totals **3,402,005 bytes**. No existing destination was overwritten. Independent verification found zero source-hash, destination-hash, byte-identity, duplicate-target, or privacy-scan issues in the newly preserved set and in this manifest.

## Important destinations

- NemoChonk recovery evidence remains under `logs/results/nemochonk-recovery-20261221/`, mirroring source-relative paths.
- Vision evidence belongs with `logs/results/nemochonk-vision-128k-20261221/`.
- Seven raw logs supporting the tracked Qwen3.8 post are under `logs/results/qwen38-flash-next-202608-raw/`; the other 50 raw logs are recorded as disposable scratch.
- Sanitized serving snapshots are with their 128K context or vision evidence.
- The migration summary is historical evidence under `logs/results/nemochonk-doc-migration-20261221/`; the private migration manifest and script remain withheld.

Related indexes:

- [NemoChonk patch artifact manifest](../nemochonk-recovery-20261221/artifacts-manifest.json): all 101 patch/diff files classified into 30 reusable preserved files, 4 withheld, 45 exclusions, and 22 duplicates.
- [NemoChonk recovery evidence](../nemochonk-recovery-20261221/README.md)
- [Current NemoChonk implementation gaps](../../../docs/nemochonk/IMPLEMENTATION-GAPS-20261221.md)
- [Private fine-tuning metadata](../../../docs/finetune/README.md)
- [Hosted Notion removal receipt](../notion-mcp-removal-20261221/README.md)

## Exceptions and cleanup blockers

1. **Two pre-existing vision scripts** remain flagged in the manifest as `covered-existing-privacy-review`. Their sources and destinations are byte-identical, but the existing files contain home/local paths. The credential alert in `live_vision_probe.py` is its key-reading regex, not a literal key. These files need sanitation before publication.
2. **59 preserved text files** still contain `.local` references. These are historical evidence and provenance, not supported maintenance scripts. They must not be represented as runnable without the original workspace. Their dependencies need copying, an explicit historical/non-reproducible label, or a private home before cleanup.
3. **Three binary artifacts** are preserved: a calibrated expert profile, a 228-byte synthetic KLD fixture, and a synthetic vision-test PNG. Binary strings scans found no private flags; the KLD fixture was also reviewed byte-by-byte. The expert profile is included because tracked reviews cite it for profile-dependent reproduction. It still requires deliberate binary-evidence approval before any force-add, as required by `logs/README.md`.
4. **Two migration files remain withheld** because sanitization cannot faithfully preserve their private exclusion logic and original operational metadata. Their original hashes and reasons are recorded; no altered copies were published.
5. Excluded and withheld records do **not** authorize deletion. Private fine-tuning JSONL, personal editorial originals, Notion scripts/reports, operational-ID payloads, and the four patch-manifest withholdings still need approved private homes or explicit publication decisions.

## Status

`.local/` is **not yet safe to delete**. The all-agent rule is now permanent, and the reusable document/patch/evidence sets have tracked homes with verification receipts. Cleanup still requires the checklist in `docs/local-workspace-policy.md`, resolution of the exceptions above, a clean-workspace verification, and explicit user authorization for the specific deletion.
