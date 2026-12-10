#!/usr/bin/env bash
# YuE2 runs only through the shared ComfyUI engine (native YuE2 nodes).
# The standalone YuE checkout and its Python runtime were retired 2026-12-10;
# this script stays because every media profile declares a script path.
set -euo pipefail
cat >&2 <<'MSG'
YuE2 has no standalone runtime. Run it through ComfyUI:

  L3MS_COMFY_SCOPED_JOBS=1 l3ms --run-profile media:yue2-music --task music \
    --input workflows/yue2/audio_yue2_text2music_api.json \
    --output-dir /path/to/private-empty-directory

Status: unverified, no YuE2 weights installed (issue #23).
See docs/comfyui-ltx-yue2.md.
MSG
exit 2
