#!/usr/bin/env bash
# Sequential downloader and verifier for MiniMax-H3 Uncensored and LTX-2.5.
# YuE2 weights install through ComfyUI (docs/comfyui-ltx-yue2.md).
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"

log() { printf '\n\033[1;34m==> %s\033[0m\n' "$*"; }

log "1/2: Downloading MiniMax-H3 Uncensored (Base Ref2VA + Uncensored NVFP4 Text Encoder)..."
bash "$ROOT/maintenance/setup-minimax-h3-uncensored.sh"

log "2/2: Downloading LTX-2.5 synchronized video model (INT8 ConvRot DiT, Gemma 4, VAEs)..."
bash "$ROOT/maintenance/setup-ltx-2.5.sh"

log "All downloads completed! Generating storage and audit report..."
df -h /home /mnt/dev /run/media/kchauhan/Games 2>/dev/null || true
python3 "$ROOT/.agents/skills/model-inventory-manager/scripts/audit_models.py"

log "Media stack download and verification complete."
