> Sanitized archive of `.local/nemochonk-recovery/performance-20261219/takeover-20261220/upstream-wave/vanilla/strata-review.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Vanilla strata-nemochonk 0.1.87: one-change review (2026-12-20)

## Recommendation

Add `--expert-profile <path>` pointing at the existing calibrated NCEPROF1 profile. Keep `--promote 0 --chunk 256`. No build, no other flag changes.

## Why (local evidence)

- Both vanilla arms run with `eprof=0`: `--expert-profile auto` (default) resolves to `<model>.gguf.eprof` next to the weights (tag source `src/nemochonk/nc_engine.cu:705-713`); no such file exists in `<MEDIA_ROOT>/models/`, so `read_eprof_file` fails and the banner prints `eprof=0` (`strata-lean/engine.log`). VRAM slots then fill in natural order 0..69 per MoE layer.
- Measured on the vanilla tag binary (`strata-lean` arm, `--promote 0 --chunk 256`, ctx 6144): VRAM hit **14.5-15.9%**, decode **22.6-31.3 t/s**, pp1776 **111-122 t/s**, load **29.07 s** (`strata-lean/rows.jsonl`, `engine.log`).
- The same calibrated profile family measured in the Dec 18 champ-v4 sweep (`logs/results/nemochonk-20261218/sweep/champ-v4/README.md`): steady hit **74-77%**, decode **42.4-50.2 t/s**, short-prompt median up to **42.4 t/s**, startup **7.0 s**, 0.68 GiB read-at-load.
- Mechanism verified in the vanilla tag source: with a profile loaded, `gguf_load_moe_experts_placed` stable-sorts experts hottest-first and fills the 70 VRAM slots/layer with them (`nc_engine.cu:1908-1933`; `hot_ptr` wired at `4069-4076`). This is independent of `--promote`, so it works with the arm's existing `--promote 0` static mode — which the source notes saves 35+ GiB host RAM on Nano-95B and is what let `strata-lean` load under the 8 GiB guard while `strata-stock` (dynamic promote=3) was guard-killed at 7,926 MiB available mid-load (`strata-stock/ram`).
- Profiles exist and are format-compatible: NCEPROF1, 28 layers x 512 experts, 114,704 B, sha256 `514a0964...b580` — byte-identical copies at `logs/results/nemochonk-20261218/nemochonk-calibrated.eprof` and `.local/nemochonk-recovery/performance-20261219/frozen-nemochonk-calibrated.eprof` (same hash already pinned as `profile_sha256` in the arm `plan.json` preflight). Tag `read_eprof_file` checks the same magic + geometry (`nc_engine.cu:715-727`); the engine banner confirms 28 MoE layers / 512 experts.

## Exact change

```bash
cp logs/results/nemochonk-20261218/nemochonk-calibrated.eprof \
  .local/nemochonk-recovery/performance-20261219/takeover-20261220/upstream-wave/vanilla/nemochonk-calibrated.eprof
```

In `run.py`/`retry.py` strata branch, append to `cmd`:

```python
cmd += ['--expert-profile', str(root/'nemochonk-calibrated.eprof')]
```

Full arm: `tag/build/strata-nemochonk --model <MEDIA_ROOT>/models/NemoChonk-Nano-95B-A7B-Preview-MXFP4_MOE-00001-of-00002.gguf --ctx 6144 --port <p> --promote 0 --chunk 256 --expert-profile <vanilla>/nemochonk-calibrated.eprof`

Use a **copy**, not the original: `unload()` merges run hits back into the profile file on clean exit (`nc_engine.cu:3063-3075`); pointing at `logs/results/` would mutate a recorded artifact, and `auto` mode writes next to the weights on `<MEDIA_ROOT>` (99% full).

Suggested A/B: arm A = current lean cmd (eprof auto -> 0), arm B = A + this flag, then A again as end bracket. Match page-cache residency between arms (NEXT-PLAN: "match file residency before retesting"); >5% control drift blocks a verdict (`upstream-wave/README.md`).

## Caveats

- Champ-v4 numbers came from the modified OMNI-V4 source, not vanilla 0.1.87; treat 42-50 t/s as directional. The hit-rate mechanism itself is verified line-by-line in the tag source.
- Placement changes only which experts are VRAM-resident, not any math; no quality/KLD impact expected. Greedy output is already non-deterministic across runs on this box.
- Host RAM stays the binding constraint (lean arm guard-killed at 8,139 MiB available during request #5); the profile does not change host arena size.

## Runner-up and rejected alternatives

- `--cuda-graph 1` (env `STRATA_NC_CUDA_GRAPH=1`, present in the binary): +18% steady in champ v4_10c -> v4_10c_cg (42.35 -> 50.17) but no-cg base brackets scored 45.6-47.4, inside the sweep's noise caveats; it does nothing for the ~85% cold-expert misses that dominate vanilla decode. Second priority after the profile.
- Rejected: `--kv q8_0/q4_0` (kv+scratch is only 0.12 GiB at ctx 6144 -> under one extra 87 MiB expert slot, plus quality-gate risk); `--elastic 1` (no measured payoff at fixed ctx 6144); MTP (NEXT-PLAN: "MTP-2 is still neutral on 12 GB even pinned... Shelve MTP for this card"); `--lookup 3` (no local measurements on this model).
