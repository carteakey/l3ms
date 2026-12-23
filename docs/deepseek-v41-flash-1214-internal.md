# DeepSeek-V4.1-Flash-1214: internal page

Living page for this model: what is live, history, what was dropped and why, and next steps.

**Live:** nothing. No weights, engine or `llama-swap.yaml` profile on KPC.

Status: **parked 2026-12-23, not enough storage.** Nothing has been downloaded, moved or deleted.
Sizes and free space below are from that day. Re-check them before acting.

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

- [ ] The 1.25-bit file is on Hugging Face, or we accept `IQ1_S` ([Strata #11061](https://github.com/Niko1221/Strata/issues/11061)).
- [ ] `strata launch` starts this model ([#11095](https://github.com/Niko1221/Strata/issues/11095), [#11110](https://github.com/Niko1221/Strata/issues/11110)). Reported workaround: start `serve/server.py` directly with the saved config.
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

## Clearing plan for IQ1_S

Every deletion needs approval on the day.

| Drive | Free on 2026-12-23 | Free after | Would hold |
|---|---|---|---|
| `/mnt/media` (Samsung 980) | 23 GiB | ~129 GiB, after taking `kld-tmp` | Model shards |
| `/mnt/dev` (Transcend 110S) | 10 GiB | ~106 GiB | Engram table |
| `/home` (SN770) | 15 GiB | ~26 GiB | Drafter, vision, engine |

The model goes on the Samsung because its experts are streamed heavily. The Engram table is read lightly, but leaves only about 3 GiB free on `/mnt/dev`.

1. `/mnt/media`: 28 raw PS5 clips in the K2 workspace (~120 GiB). All 28 have Drive copies with matching sizes and are in that repo's archive manifest. Confirm no episode is still being cut from them.
2. `/mnt/dev/models/SC117` (45 GiB): breaks `qwen38-flash-next-plat-abliterated`, `-abliterated-vision` and `qwen38-flash-next-plat-vision`, whose config also loads this file. Plain `-plat` does not use it.
3. `/mnt/dev/models/unsloth/Qwen4-35B-A3B-GGUF/UD-Q4_K_XL/*-00001-of-00002.gguf` (23 GiB): breaks `qwen4-35b-a3b-llama`.
4. `/mnt/dev/models/ISTA-DASLab/Qwen4-35B-A3B-GSQ-RCO-GGUF/*-00001-of-00002.gguf` (14.5 GiB): no config found using it. The daily driver loads a prepared copy from `/mnt/media`. Keep the `00002` symlink, which is in use.
5. `/mnt/dev/kld-tmp` (14 GiB): move to `/mnt/media`, do not delete.
6. `~/models/ISTA-DASLab/Muse-Glimmer-1.5-30B-GSQ-RCO-GGUF/*-IQ2_S.gguf` (11 GiB): no config found using it.

Do not touch:

- `/mnt/dev/models/PLE-Q8`: shared by the Qwen3.8 profiles.
- `Qwen4-35B-A3B-GGUF/Q8_0/*-00002-of-00002.gguf`: shared by the Qwen4 profiles, including the daily driver.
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
