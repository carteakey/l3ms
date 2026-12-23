# NemoChonk recovery evidence archive

This directory contains the sanitized operational record migrated from the Git-ignored recovery workspace, plus a follow-up preservation set for artifacts that must not exist only in disposable storage.

## Start here

- [Documentation archive index](../../../docs/nemochonk/README.md)
- [Current implementation gap audit](../../../docs/nemochonk/IMPLEMENTATION-GAPS-20261221.md)
- [Patch and quality catalog](../../../docs/nemochonk-patch-catalog-20261221.md)
- [Preserved artifact manifest](artifacts-manifest.json)
- [Disposable-workspace policy](../../../docs/local-workspace-policy.md)

## Original migration

The original migration copied 190 documents: 66 durable documents under `docs/nemochonk/` and 124 operational records here. Originals remain in the local recovery workspace. Operational IDs and host-specific paths were redacted, and local-only evidence links were retained as plain-text provenance.

## Follow-up artifact preservation

`artifacts-manifest.json` records 30 reusable patch files (1,038,300 bytes) with their original repo-relative source, tracked destination, status, byte count, and SHA-256. The set covers active, validated-but-unapplied, held, blocked, queued, and upstream-draft work, including:

- the Strata `d_slot` correctness fix and its two tree-specific ports;
- W2 sparse, SLRU, hybrid split prefill, sampling, and scratch experiments;
- KLD/gate wiring that still needs consolidation;
- the sparse-attention and partial-pin upstream drafts;
- the borrow patch whose production risk needs an explicit decision;
- the queued post-128K KV-offload patch.

The patch/diff disposition is complete: all 101 source files are represented by 79 unique hashes, with 30 reusable preserved files, 4 withheld originals, 45 classified exclusions, and 22 duplicate mappings. Withheld files contain operational IDs in exact application context; their originals remain local and no altered copies were published. Exclusions cover upstream-recoverable, rejected, superseded, generated, and third-party artifacts, including one temporary consolidated patch explicitly marked do-not-commit. Exclusion records explain the reason and do not authorize deletion.

Two preserved patches retain `/mnt/media` and `/mnt/dev` default paths. Those mount defaults already appear in tracked serving configuration; the preserved files contain no home-directory paths, hostnames, usernames, operational IDs, non-loopback IPs, or detected credentials. Their bytes and original SHA-256 values are preserved exactly.

## Cleanup warning

Historical documents still contain plain-text `.local` references to raw logs, source trees, fixtures, and evidence that has not all been copied. Treat those references as provenance, not as proof that cleanup is safe. See `docs/local-workspace-policy.md` for the required cleanup gate. No original local file was deleted by this preservation pass.
