# Where the models live

Three NVMe drives, checked 2026-12-23. Identify them by model or mount point: `nvme0`, `nvme1` and `nvme2` can swap between boots.

| Mount | Drive | Holds | Sequential read | Watch out for |
|---|---|---|---|---|
| `/mnt/dev/models` | Transcend 256 GB, ext4 | Language and decision models | 1.7 GB/s | Heavy writes stall reads, and Qwen4 reads from here while serving |
| `/mnt/media/models` | Samsung 980 500 GB, ext4 | Speech, image, video and music models, plus NemoChonk | 2.7 GB/s | Shared with the K² workspace, so it fills up |
| `~/models` | WD SN770 1 TB, btrfs | Smaller models and ComfyUI weights | not measured | Compressed: `du` sizes overstate what a delete frees |

## What is where

| Model | Place |
|---|---|
| `qwen4-35b-a3b` | `/mnt/dev/models/strata-data` (model, pack, drafter); lookup table in `/mnt/dev/models/unsloth/Qwen4-35B-A3B-GGUF/Q8_0` |
| `qwen38-flash-next-plat`, `-vision` | `/mnt/dev/models/unsloth/UD-IQ2_XS` and `PLE-Q8`; pack and MTP in `vendor/Strata-data`; image files in `~/models/unsloth/Qwen3.8-Flash-Next-GGUF` |
| `inkling-2-mini` | `/mnt/dev/models/ISTA-DASLab/Inkling-2-Mini-GSQ-RCO-GGUF`, image file in `/mnt/dev/models/unsloth/Inkling-2-Mini-GGUF` |
| `nemochonk-95b-a7b-iq3s` | `/mnt/dev/models/ISTA-DASLab/NemoChonk-Nano-95B-A7B-Preview-GSQ-RCO-GGUF`; drafter and tokenizer in `/mnt/dev/models/strata-engine/NemoChonk-Nano-95B-A7B-Preview-Strata` |
| `nemochonk-95b-a7b-iq3s-vision` | Same files, plus `NemoChonk-Nano-95B-A7B-Vision.strata` in the same folder; its tokenizer in `/mnt/dev/models/strata-engine/NemoChonk-Nano-95B-A7B-Preview-Strata-vision` links to the first one |
| `nemochonk-95b-a7b`, `-vision` | `/mnt/media/models/` (top level) |
| `gemma-4-26b-qat`, `-mtp`; `muse-glimmer-1.5-30b`; `humanizer-12b`; `embeddinggemma-2` | `~/models` |
| `vllm-d3-27b`, `liquid-d1-2b` | `/mnt/dev/models/turintech`, `/mnt/dev/models/liquid`, linked from `~/models` |
| `vllm-d3-flash`, `cloudflare-clef-flash` | `~/models/ggml-org` |
| Qwen-Image 2.1, FLUX.3 Klein, Breeze TTS | `~/models/media` |
| MiniMax-H3, ACE-Step, Kokoro | `/mnt/media/models/media` |
| Speech to text (Cohere, Nemotron) | `/mnt/media/models/asr` |

## Rules

- **NemoChonk stays on `/mnt/media`** although it is a language model. It rereads its file whenever RAM is short, and that drive reads
  large files faster.
- **Copying onto `/mnt/dev`:** cap the speed (`rsync --bwlimit=20M`) or stop the router first. An uncapped copy stalled Qwen4 on
  2026-12-23 ([retro](retro-2026-12-23.md)). Run `sudo fstrim -v /mnt/dev` after large deletes.
- **Before deleting a model folder,** look for links into it and for other configs that name it (`-vision` configs especially).
- Quality-test reference files are in `/mnt/dev/kld-tmp`. Keep the `ref-*.kld` files; the test scripts read them.
