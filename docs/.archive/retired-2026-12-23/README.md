# Retired on 2026-12-23

Removed to free disk and shorten the model list. This folder is the record; nothing here is served.

| Retired | Profiles | Why | Use instead |
|---|---|---|---|
| Qwen4 35B-A3B 4-bit set | `qwen4-35b-a3b-q4`, `-vision`, `-loop`, `-llama` | Not used by the daily Qwen4; images go to Gemma | `qwen4-35b-a3b`, `gemma-4-26b-qat-mtp` |
| Qwen3.8 abliterated (SC117) | `qwen38-flash-next-plat-abliterated`, `-abliterated-vision` | 46 GB | `qwen38-flash-next-plat`, `-plat-vision` |
| Qwen3.8 llama.cpp fallbacks | `qwen38-flash-next`, `-exp`, `-vision` | Slow, no fallback needed; model files stay, Plat uses them | `qwen38-flash-next-plat` |
| FLUX.2 Klein 9B | ComfyUI workflows only | Replaced by FLUX.3 Klein; its VAE moved into the FLUX.3 folder | FLUX.3 Klein |

## What is here

- `llama-swap-profiles.yaml`: the nine profiles, word for word, with their macros.
- `configs/`: the Strata configs they used. `dashboard-entries.json`: their measured speeds and notes.
- `flux-2-klein/`: setup script, pinned file list, guide and workflows. `scripts/`: the SC117 downloader and pack setup.
  Both scripts expect to sit in `maintenance/`, so move them back before running them.

## Files deleted

| File | Size | Source |
|---|---|---|
| `Qwen4-35B-A3B-UD-Q4_K_XL-00001-of-00002.gguf`, `mmproj-BF16.gguf`, `MTP/mtp-Qwen4-35B-A3B-Q8_0.gguf` | 25.7 GiB | `unsloth/Qwen4-35B-A3B-GGUF` |
| `qwen4-35b-a3b-strata-pack/` (trunk40, pack, mtp-rt, Loop adapter) | 25.2 GiB | converted locally from the files above, except the Loop adapter |
| `Qwen3.8-Flash-Next-GSQ-RCO-abliterated-IQ3_XXS-00001-of-00002.gguf`, `strata/rt/` | 44.9 GiB | `SC117/Qwen3.8-Flash-Next-GSQ-RCO-abliterated-GGUF` |
| `packs/sc117_iq3_xxs/` | 1.4 GiB | built by `scripts/download-abliterated.py` |
| FLUX.2 Klein diffusion models (2), text encoder | 25.8 GiB | see `flux-2-klein/flux-2-klein-9b-comfyui-files.txt` |

`qwen38-flash-next-plat-vision` used to read the SC117 file for its header. It now reads an 11 MB header-only copy of the
UD-IQ2_XS first shard (`split.count` set to 1); the image encoding is byte-identical.

## Bring one back

Download the files, copy its block from `llama-swap-profiles.yaml` (and any missing macro) into `llama-swap.yaml`, put its config
back in `vendor/` and `maintenance/configs/strata/`, then run `~/services/l3ms/deploy-from-repo.sh`.
