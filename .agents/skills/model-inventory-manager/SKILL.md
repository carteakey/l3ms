---
name: model-inventory-manager
description: Audit and cleanup model files and configurations. Use when identifying old models, cleaning up disk space, or reconciling serving configs with physical files.
---

# Model Inventory Manager

This skill provides workflows for inspecting homelab model footprints across `/home`, `/mnt/dev`, and `/mnt/media`, cross-referencing against active serving tiers (`llama-swap.yaml`, `vendor/strata-q4-next/*.json`, `vendor/strata-q4/*.json`, `vendor/polystrata-lean/*.json`) and media/decision pipelines (`media-runtimes.json`, `decision-runtimes.json`, ComfyUI symlinks), and safely retiring or pruning models.

## Workflow

### 1. Check Disk Headroom & Directory Footprints
Always use `df -hlT` (local filesystems only, per `AGENTS.md` so unreachable NFS mounts never hang):

```bash
df -hlT /mnt/dev /mnt/media /home
du -sh /mnt/dev/models/* /mnt/dev/models/unsloth/* /mnt/media/models/* ~/models/* 2>/dev/null | sort -hr
```

### 2. Audit Active vs Unreferenced Models
Run the audit script and cross-reference `llama-swap.yaml` plus engine JSONs (`vendor/strata-q4-next/*.json`, `vendor/strata-q4/*.json`, `vendor/polystrata-lean/*.json`):

```bash
python3 .agents/skills/model-inventory-manager/scripts/audit_models.py
```

Categorize candidates into:
- **`ACTIVE`**: Referenced in `llama-swap.yaml` or an engine JSON config.
- **`SHARED DEPENDENCY`** (critical check before deleting a retired tier's folder!): Check whether another kept config references a `tokenizer`, `poly-pack/`, `mmproj`, or symlinked `PLE` shard inside the target directory (e.g., `polystrata-inkling2-iq3s-256k.json` uses `/mnt/dev/models/unsloth/Inkling-2-Mini-GGUF/poly-pack/tokenizer` and `mmproj-F16.gguf`, and `UD-IQ2_XS` symlinks into `/mnt/dev/models/PLE-Q8/`). Delete only the unused `.gguf` files, not the whole folder, when dependencies are shared.
- **`UNREFERENCED / SUPERSEDED`**: Unused test heads, old backup packs (`mtp-rt-old`), or superseded quants/profiles.

### 3. Retire Profiles & Prune Files Safely
1. **Snapshot `llama-swap.yaml`** before editing:
   ```bash
   cp -a llama-swap.yaml ".local/backups/llama-swap.yaml.bak-$(date +%Y%m%d-%H%M%S)"
   ```
2. **Remove retired profiles** (and any unused macro variables) from `llama-swap.yaml` if retiring whole tiers.
3. **Delete approved files/directories** (or use `python3 .agents/skills/model-inventory-manager/scripts/audit_models.py --delete /path/to/model.gguf` for single unreferenced files).
4. **Validate & reload:**
   ```bash
   python3 maintenance/check-serving-configs.py --local-paths
   systemctl --user restart llama-swap.service
   ./maintenance/l3ms-ctl.sh health
   df -hlT /mnt/dev /home
   ```

### 4. Preserved Infrastructure
Never remove active primary tiers unless explicitly instructed by the user:
- **Primary (`qwen4-35b-a3b`):** `ISTA-DASLab/Qwen4-35B-A3B-GSQ-RCO-GGUF` (`IQ3_XXS` + symlinked `Q8_0` PLE) and `/mnt/media/models/strata-data/` (`models/qwen4-35b-a3b/prepared/GSQ-RCO-IQ3_XXS`, `packs/qwen4-35b-a3b-gsq-rco-iq3_xxs`, `dflash2`)
- **Qwen4 Fallbacks & Peers (`qwen4-35b-a3b-q4`, `vision`, `loop`, `llama`):** `unsloth/Qwen4-35B-A3B-GGUF` (`UD-Q4_K_XL`, `Q8_0` PLE shard 2, `mmproj-BF16.gguf`) + `~/models/qwen4-35b-a3b-strata-pack/` (`trunk40`, `mtp-rt`, `pack`, `Qwen4-35B-A3B-Loop.safetensors`)
- **Deep Reasoning (`qwen38-flash-next-plat` + `abliterated`):** `Qwen3.8-Flash-Next-UD-IQ2_XS`, `Qwen3.8-Flash-Next-GSQ-RCO-Q8_0-PLE`, and `SC117/Qwen3.8-Flash-Next-GSQ-RCO-abliterated-GGUF`
- **Optional Prose / Second Opinions (`inkling-2-mini`):** `Inkling-2-Mini-GSQ-RCO-IQ3_S.gguf`, `dflash2-Inkling-2-Mini-Q8_0.gguf`, plus shared `poly-pack/tokenizer` and `mmproj-F16.gguf`
- **Fast VLM / General (`gemma-4-26b-qat-mtp`):** `gemma-4-26B-A4B-it-qat-UD-Q4_K_XL.gguf`, `mtp-gemma-4-26B-A4B-it.gguf`, and `mmproj-BF16.gguf`
- **Active media & decision models:** ComfyUI media weights, `audio.cpp`, `vllm-d3-flash`, `Clef-Flash`
