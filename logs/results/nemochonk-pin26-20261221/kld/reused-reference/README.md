# Reused f16 reference provenance

The reference base is reused read-only from `.local/nemochonk-recovery/context-128k-20261221/kld-4096/ref-nemo-f16.kld`; this experiment does not regenerate or overwrite it.

Verified on 2026-12-21 before the new floor/control/candidate arms:

- Model path and first-shard byte count match `ref-nemo-f16.kld.meta`: `/mnt/media/models/NemoChonk-Nano-95B-A7B-Preview-MXFP4_MOE-00001-of-00002.gguf`, 31,282,506,496 bytes.
- Corpus SHA-256 prefix matches metadata: `d37db21bfd3a0f56`.
- Shape matches: requested 8 chunks, `n_ctx=4096`, `ubatch=512`; the corpus schedules 2 actual chunks.
- Reference binary SHA-256 is `e09e89f3d40623d8b5bbae23aa916b5c7024bea86105e203eae43d140714192d`, matching the prior 128K receipt.
- Reference base SHA-256 is `9bb41034b856bc0716bb7d833b6262dd71e3413e668895190e5a523b4c18f1a1`.

The copied `reference.*` files are the original reference receipts. The copied `floor.*` files are the prior floor, not the new floor. A fresh floor rerun is performed in the parent directory before the new 24-layer control and 26-layer candidate arms.
