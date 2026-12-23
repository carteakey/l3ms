# Private fine-tuning dataset metadata

This directory preserves **metadata only** for the private fine-tuning artifacts formerly held only in local scratch. The original JSONL payloads, prompts, messages, tool outputs, host paths, and personal teacher-model history are intentionally not tracked here.

The training design, hygiene rules, evaluation gates, and phased roadmap live in [the Inkling 2 Mini fine-tuning plan](../inkling-2-mini-finetune-plan.md). Exact record counts, schemas, aggregate statistics, byte counts, and SHA-256 hashes are in [dataset-manifest.json](dataset-manifest.json).

## Aggregate record

| Version | Input sessions | SFT windows | Approx. assistant tokens | Holdout probes | DPO pairs | Template pass | Second-pass redactions | JSONL bytes |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `v1` | 464 | 1,623 | 3,318,239 | 97 | 6 | 1,623 / 1,623 | 1,080 | 38,131,027 |
| `v2-fleet` | 2,193 | 4,504 | 9,897,963 | 220 | 31 | 4,504 / 4,504 | 4,966 | 103,105,062 |

These are separate pack versions and may overlap; do not sum them as unique sessions or tokens. Their combined on-disk JSONL size is 141,236,089 bytes.

The manifest covers three files per version:

- `sft_train.jsonl`: supervised fine-tuning windows;
- `eval_holdout.jsonl`: temporally held-out evaluation probes;
- `dpo_candidates.jsonl`: mined preference-pair candidates.

## Privacy and preservation rule

These datasets contain personal agent trajectories and must remain in approved private storage. The tracked hashes identify the exact originals so a future private-storage move can be verified without publishing the payloads. Moving or deleting the originals requires a separate explicit destination and cleanup decision; this metadata commit does not authorize either action.
