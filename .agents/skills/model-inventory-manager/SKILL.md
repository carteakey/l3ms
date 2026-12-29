---
name: model-inventory-manager
description: Audit and cleanup model files and configurations. Use when identifying old models, cleaning up disk space, or reconciling serving configs with physical files.
---

# Model Inventory Manager

This skill provides workflows for inspecting homelab model footprints across `/home`, `/mnt/dev`, and `/mnt/media`, cross-referencing against active serving tiers (`llama-swap.yaml`, `vendor/polystrata-lean/*.json`, `vendor/strata-q4-next/*.json`, `vendor/strata-ncx-0244/*.json`, `vendor/strata-ncx-patched/*.json`, `vendor/strata-glimmer/*.json`) and media/decision pipelines (`media-runtimes.json`, `decision-runtimes.json`, ComfyUI symlinks), and safely retiring or pruning models.

Engine layout boundary (`docs/engine-map.md`, `docs/adastrata-consolidation.md`):
- **Source-built `adastrata`**: `vendor/polystrata-lean` (`polystrata-lean` baseline) and `vendor/adastrata-integration` (`develop` integration worktree). Keep `vendor/strata-lean` (`v0.1.45`) untouched as archived fallback.
- **External Strata packages**: `vendor/strata-q4-next` (`0.1.97`), `vendor/strata-glimmer` (`0.1.90`), and the paired `ncx` control/binary checkouts (`vendor/strata-ncx-0244`, `vendor/strata-ncx-patched`, `vendor/strata-ncx-topk`) carry their own runtime controls and templates — do not delete their companion directories while referenced in `llama-swap.yaml`.

## Workflow

### 1. Check Disk Headroom & Directory Footprints
Always use `df -hlT` (local filesystems only, per `AGENTS.md` so unreachable NFS mounts never hang):

```bash
df -hlT /mnt/dev /mnt/media /home
du -sh /mnt/dev/models/* /mnt/dev/models/unsloth/* /mnt/media/models/* ~/models/* 2>/dev/null | sort -hr
```

### 2. Audit Active vs Unreferenced Models
Run the audit script and cross-reference `llama-swap.yaml` plus engine JSONs (`vendor/polystrata-lean/*.json`, `vendor/strata-q4-next/*.json`, `vendor/strata-ncx-0244/*.json`, `vendor/strata-ncx-patched/*.json`, `vendor/strata-glimmer/*.json`):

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
- **Primary (`qwen4-35b-a3b`):** `ISTA-DASLab/Qwen4-35B-A3B-GSQ-RCO-GGUF` (`IQ3_XXS` + symlinked `Q8_0` PLE) and `/mnt/dev/models/strata-data/` (`models/qwen4-35b-a3b/prepared/GSQ-RCO-IQ3_XXS`, `packs/qwen4-35b-a3b-gsq-rco-iq3_xxs`, `dflash2`)
- **Deep Reasoning (`qwen38-flash-next-plat`):** `Qwen3.8-Flash-Next-UD-IQ2_XS`, and `Qwen3.8-Flash-Next-GSQ-RCO-Q8_0-PLE`
- **Optional Prose / Second Opinions (`inkling-2-mini`):** `Inkling-2-Mini-GSQ-RCO-IQ3_S.gguf`, `dflash2-Inkling-2-Mini-Q8_0.gguf`, plus shared `poly-pack/tokenizer` and `mmproj-F16.gguf`
- **Fast VLM / General (`gemma-4-26b-qat-mtp`):** `gemma-4-26B-A4B-it-qat-UD-Q4_K_XL.gguf`, `mtp-gemma-4-26B-A4B-it.gguf`, and `mmproj-BF16.gguf`
- **NemoChonk 95B (`nemochonk-95b-a7b-iq3s-vision`, `nemochonk-95b-a7b`):** `GSQ-RCO-IQ3_S` + `DMTP5.strata` + `NemoChonk-Nano-95B-A7B-Vision.strata` + vision tokenizer on `/mnt/dev`, plus AtomicChat `MXFP4_MOE` + BF16 `mmproj` on `/mnt/media/models`
- **Dense Second Opinion (`muse-glimmer-1.5-30b`):** weights and tokenizer referenced by `vendor/strata-glimmer/`
- **Active media & decision models:** ComfyUI media weights, `audio.cpp`, `vllm-d3-flash`, `Clef-Flash`
