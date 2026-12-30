# DeepSeek-V4.1-Flash-1214: internal page

Living page for this model: what is live, history, what was dropped and why, and next steps.

**Live:** nothing. No weights, engine or `llama-swap.yaml` profile on KPC.

Status: **parked since 2026-12-23, not enough storage.** Nothing has been downloaded, moved or deleted for it.
Reviewed again 2026-12-29: still the next large-model experiment, storage is still the blocker. Re-check free space before acting.

## Decision

- Preferred build: the 1.25-bit GSQ-RCO (80.7 GiB), if it is published. It suits 64 GB of RAM best.
- Otherwise: `IQ1_S`. Move up to `IQ1_M` only if `IQ1_S` runs well.
- Skip `IQ2_XXS`: larger than `IQ1_M` with no measured gain.

## Is it worth running?

Not worth deleting working models for. Worth a test once there is space. **NemoChonk is the model to beat**, not Qwen3.8 Plat.

Artificial Analysis results for the full-size models:

| Model | Intelligence Index | Terminal-Bench 4.1 |
|---|---|---|
| DeepSeek V4.1 Flash 1214 | [41](https://artificialanalysis.ai/models/comparisons/mistral-5-0-nano-vs-deepseek-v4-1-flash) | [54%](https://cryptobriefing.com/deepseek-v4-1-flash-coding-agent-index/) |
| NemoChonk Nano (Max) | [35.6](https://huggingface.co/mistralai/NemoChonk-Nano-95B-A7B-Preview) | 32.8% |
| Qwen3.8-Flash-Next | 28.2 | 24.2% |
| Qwen4-35B-A3B (xhigh) | 24.7 | 21.2% |

- NemoChonk and Qwen figures are from Mistral's model card. DeepSeek's come from web search results and its Terminal-Bench score from a news report; the pages were not opened and the test setup may differ. NemoChonk scored 25.8% in a separate coding-agent run.
- No LiveCodeBench v6 score was found for NemoChonk (checked 2026-12-23).
- `IQ1_S` loses most in coding and science on ISTA's card: LiveCodeBench v6 88.95 against 90.67, GPQA-Diamond 89.90 against 91.25.
- Untested: how much of the lead survives at 1.5 bits with 5 experts, long agent sessions, and long context.

## Resume when

- [ ] The 1.25-bit file is on Hugging Face, or we accept `IQ1_S` ([Strata #11061](https://github.com/Niko1221/Strata/issues/11061), closed). Still not in the repository on 2026-12-29.
- [ ] `strata launch` starts this model. Both launcher issues were closed as completed on 2026-12-23; not tested here ([#11095](https://github.com/Niko1221/Strata/issues/11095), [#11110](https://github.com/Niko1221/Strata/issues/11110)). Reported workaround: start `serve/server.py` directly with the saved config.
- [ ] Space is available, from the clearing plan below or a new SSD.

## Files

Source: `ISTA-DASLab/DeepSeek-V4.1-Flash-1214-GSQ-RCO-GGUF`

| File | GiB | Card's task average (original 93.83) |
|---|---|---|
| 1.25-bit | 80.7 | Not published |
| `IQ1_S` (5 shards) | 96.7 | 92.81 |
| `IQ1_M` (5 shards) | 112.7 | 94.00 |
| `IQ2_XXS` (5 shards) | 129.3 | 93.52 |
| `Engram-IQ4_NL`, needed by every published build | 103.0 | |
| `dspark-...-MXFP4` drafter | 7.9 | |
| `mmproj-...-Q8_0` vision | 0.5 | |

`IQ1_S` with companions is about 208 GiB. The card's scores used a BF16 Engram table, not the IQ4_NL one it ships.

## Expected speed

Strata 0.2.39 lists 24 to 32 tok/s on an RTX 3060 12 GB, with the unpublished 1.25-bit build.
The notes do not give that machine's RAM or prompts. Expect less from `IQ1_S` here; it is untested.

- Strata uses 5 of the model's 6 experts per layer on cards with 16 GB or less. `--experts 6` restores the full count and is slower.
- Estimated experts left on SSD with 61 GiB of RAM, using the formula in Strata's `dsv41_fit.py`: 1.25-bit about 22 GiB, `IQ1_S` about 38 GiB, `IQ1_M` about 54 GiB.
- Strata suggests 64 to 96 GB of RAM for the 1.25-bit build, 96 to 128 GB for 1.5-bit (`IQ1_S`) and 128 GB for 1.75-bit (`IQ1_M`).

## Outside report: 149 tok/s on an RTX 5070 12 GB (2026-12-28)

Source: [r/LocalLLM post](https://reddit.com/r/LocalLLM/comments/1yvvu2y/). All figures are the author's own. There is no public code, and nothing here was reproduced on KPC.

- **Machine:** RTX 5070 12 GB, i7-12700K, 64 GB DDR5-5200, NVMe SSD. Private C++/CUDA engine for this model only.
- **Weights:** the 3,000 most sensitive experts at `IQ1_M`, the other 12,360 at `IQ1_S`, shared parts from an uncensored `IQ2_XXS`, Engram `IQ4_NL`.
- **Placement:** about 850 experts (5.8 GB) in VRAM, 5,914 (about 41 GB) in RAM, all of them on SSD.
- **Speed:** 149 tok/s on a short coding prompt, 55 to 115 tok/s at 80 to 95K context. Speculative decoding checks up to 4 tokens per pass and keeps about 3.3 on average (exact vs relaxed draft acceptance was asked in the thread and not answered). One agent run wrote about 67K tokens in 22 minutes, about 51 tok/s including tool time.
- **Not faithful to the model:** about 40% of expert picks (31% of the weight) are swapped for a loaded expert or dropped. The author noted the ~90% VRAM hit rate only looks that high because of swapping, keeping SSD reads near 0 GB/s during decode.
- **Quality evidence is thin:** 57 of 60 private tasks, against 57 and 56 for the author's near-original 2-bit build, with about 25% more tokens per task. No KLD, no full-model comparison, and no scores for Qwen4, NemoChonk, or Glimmer on the same 60 tasks.
- **Blind prompt test (`NightWatch Observatory`, Three.js + RA/DEC geometry + safety state machine):**
  - Author's swapped 1.55-bit DS v4.1 (text only, 22 min, 67K tokens): got the RA/DEC tilt concept, but double-added the pivot height (telescope floats 1.1 m above the mount and pokes through the closed roof), DEC readout off by 42 degrees, roof closes in rain before the scope finishes parking, and scene too dark (no vision).
  - Thread comparisons on the same prompt: `Qwen4-35B-A3B` did better on first try for the prompter (Strata `Q4_K_XL` with vision, ~80 tok/s) and in a second reply (`NVFP4` on 7900 XTX, 14 min, ~170 tok/s, only one obvious unpark bug). Full DS v4.1 Flash (22 min, ~455K tokens) and Opus 5.6 Extra (22 min) produced cleaner mounts and geometry. Another commenter ran `Hy4.1-flash` 2.7 bpw via Maya at 161 tok/s on 2x7900 XTX + MI50 + Threadripper.

**Verdict:** stays parked. Do not copy the swapping. Our milder tail skip on Qwen3.8 Plat gave +32% decode for -1.98 pp top-1 and was rejected ([result](../logs/results/qwen38-tailskip-20261216/README.md)). That is a different model, so it is a warning, not a prediction.

Ideas to test if this model is resumed:

1. Mix `IQ1_M` and `IQ1_S` by expert sensitivity, as an alternative to waiting for the 1.25-bit file. Needs a sensitivity ranking and both source files, so more temporary space than `IQ1_S` alone.
2. Prefetch experts from the draft model's guesses with strict routing. Check first whether the engine already does this.

If the author publishes the engine, test it with swapping and skipping off first.

## Review, 2026-12-29

### Quality

| Quant | Backbone | Score against the original | Verdict |
|---|---:|---:|---|
| `IQ1_S` | 96.7 GiB | 98.9% | First experiment |
| `IQ1_M` | 112.7 GiB | 100.2% | Sweet spot |
| `IQ2_XXS` | 129.3 GiB | 99.7% | Skip |

`IQ1_M` matching the original at 1.75 bits per weight is impressive. Caveat: DASLab scored with BF16 Engram tables. The files ship IQ4_NL Engram tables, and those results do not establish their quality.

### Can Yeti run it?

RTX 4070 12 GB, 64 GB RAM with 43 GiB available at review time. The 12 GB GPU claim is legitimate: Strata overflows experts that do not fit in RAM to SSD.

| Build | Total storage (with Engram, DSpark, Q8 vision) | Estimated experts left on SSD |
|---|---:|---:|
| `IQ1_S` | 208 GiB | ~38 GiB |
| `IQ1_M` | 224 GiB | ~54 GiB |
| `IQ2_XXS` | 241 GiB | ~70 GiB |

The SSD estimates assume most of the RAM (61 GiB) is free. With only 43 GiB available, expect more on SSD. Storage is the immediate blocker; RAM bandwidth and SSD latency are the speed concerns.

### Ideas for adastrata

- Prefetch experts from DSpark predictions. Check first whether upstream already does this.
- Keep experts resident by how often they are routed to.
- Stream from NVMe with reads overlapping computation.
- Cache Engram pages separately from experts.
- Adapt speculative decoding to acceptance rate and free VRAM.

### Hardware upgrades

Priority for this workload: NVMe, then RAM, then GPU.

| Upgrade | Benefit |
|---|---|
| Another 1 TB NVMe | Makes the experiment possible without deleting anything |
| 128 GB RAM | Could remove most of the backbone's SSD spill |
| 192 GB RAM | Room for larger quants and runtime overhead |
| Faster GPU | Worth less while expert loading is limited by storage |

### Recommendation

- NemoChonk stays the daily large-model benchmark. DeepSeek becomes the next experimental reasoning tier.
- Start with `IQ1_S`, all six experts (`--experts 6`; Strata defaults to five on this card), text only. Then turn on DSpark, then vision.
- Compare with NemoChonk on our own coding and agent work. 15 to 20 tok/s with clearly better reasoning would be worth it. That is a target, not a prediction.
- Prefer a dedicated NVMe over deleting working models.

## Clearing plan for IQ1_S

**Not scheduled: decided 2026-12-29 to plan this later. No model is being deleted for it now, and the PS5 clips stay for now.**

Checked 2026-12-29. Replaces the 2026-12-23 plan (in git history): `SC117`, the Qwen4 `UD-Q4_K_XL` shard and the Glimmer `IQ2_S` file are already gone. **Every deletion needs approval on the day.**

Needed: 208 GiB. Free: 108 GiB (`/mnt/dev` 13, `/mnt/media` 40, `/home` 55). The Engram table is one 103 GiB file, so one drive must hold all of it.

Later that day, unrelated cleanup raised free space to 166 GiB (`/mnt/dev` 13, `/mnt/media` 83, `/home` 70). Still not enough. The "left free" figures below predate it.

### Candidates

| Candidate | Drive | Frees | What breaks |
|---|---|---:|---|
| Qwen3.8-Flash-Next: `unsloth/UD-IQ2_XS` + `PLE-Q8` | `/mnt/dev` | 94.5 GiB | `qwen38-flash-next-plat`, `-vision`. Delete both parts together; neither is useful alone |
| NemoChonk `MXFP4_MOE`, 2 shards | `/mnt/media` | 49.7 GiB | `nemochonk-95b-a7b`, `-vision`. The daily `IQ3_S` profiles do not use it. Reverses the 2026-12-24 decision to keep it for comparison |
| MiniMax-H3 video | `/mnt/media` | 39.6 GiB | Local video generation |
| Nemotron 3.5 Transcribe | `/mnt/media` | 17.7 GiB | `nemotron-3.5-transcribe`; Cohere Transcribe remains |
| Unused NemoChonk drafters: `mtp-...-Q8_0`, `NemoChonk-Nano-DFlash2-tlwu-*`, `nemochonk-dflash2-src` | `/mnt/media` | ~5 GiB | No serving profile found |
| Not a model: 28 raw PS5 clips in the K2 workspace | `/mnt/media` | 119.8 GiB | Nothing served. All 28 confirmed on Drive 2026-12-29 (size and MD5). Confirm no episode still needs them |

### Combinations that fit

| Plan | Delete | Layout | Left free (dev / media / home) |
|---|---|---|---|
| A, keeps NemoChonk MXFP4 | Qwen3.8 + PS5 clips | Engram on `/mnt/dev`, shards on `/mnt/media`, drafter on `/home` | 4 / 63 / 46 GiB |
| B, models only | Qwen3.8 + NemoChonk MXFP4 | As A, but the 22.9 GiB shard 5 goes on `/home` with a symlink | 4 / 16 / 23 GiB |
| C, keeps Qwen3.8 | PS5 clips + NemoChonk MXFP4 | Engram and shards on `/mnt/media`, drafter on `/home` | 13 / 10 / 46 GiB |

Deleting Qwen3.8 alone is not enough. In A and B, move `/mnt/dev/kld-tmp` (11 GiB) to another drive for headroom; do not delete it.

**`/mnt/media` risk:** its filesystem was corrupted and repaired on 2026-12-28. The root cause is unproven and bad RAM is not ruled out (homelab wiki incident, 2026-12-28). Run a memory test before deleting local copies or loading that drive heavily, and checksum the download.

Do not touch:

- `Qwen4-35B-A3B-GGUF/Q8_0/*-00002-of-00002.gguf`: the daily driver's lookup table.
- `ISTA-DASLab/Qwen4-35B-A3B-GSQ-RCO-GGUF/*-00001-of-00002.gguf` (14.5 GiB): the old plan listed it as unused, but the live Qwen4 config now names it as `model`.
- `.local/`: blocked by `docs/local-workspace-policy.md`.

## When resuming

1. Re-check `df -hlT`, the Hugging Face file list and the Strata issues above.
2. Get approval, clear space, then download without overwriting existing files.
3. Install the `dsv41` engine in its own `vendor/` directory. Leave the serving engines alone.
4. Test through `maintenance/gpu-slot.sh`: short and long prompts, a topic switch, SSD reads from `/proc/<pid>/io`, and 5 against 6 experts.
5. Compare `IQ1_S` with NemoChonk on 10 to 20 of our own hard prompts. Drop it if it does not clearly win.
6. Run the quality gate in `AGENTS.md` before adding any `llama-swap.yaml` profile.

## History

- **2026-12-23:** reviewed Strata 0.2.39 support and the ISTA-DASLab builds. Parked for lack of storage.
- **2026-12-23:** added published scores. NemoChonk set as the baseline to beat.
- **2026-12-28:** recorded an outside 149 tok/s report on a 12 GB card. Still parked: it swaps or skips about 40% of expert picks.
- **2026-12-29:** added the thread's blind `NightWatch Observatory` prompt results (pivot height, DEC offset, and rain-safety failures against cleaner `Qwen4-35B-A3B` and full-model runs) and speculative-decode details. Verdict unchanged.
- **2026-12-29:** saved a full review (quality, hardware, adastrata ideas, upgrades) and rebuilt the clearing plan from current disk contents. Still parked.
