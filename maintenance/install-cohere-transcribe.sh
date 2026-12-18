#!/usr/bin/env bash
# Install the Cohere Transcribe 2.0 runtime venv and download model weights.
set -euo pipefail

root="${COHERE_ROOT:-$HOME/.local/share/lytte-cohere}"
venv="$root/.venv"
model_dir="$root/models/cohere-transcribe-2.0"

mkdir -p "$root/models"
if [[ ! -x "$venv/bin/python" ]]; then
  uv venv --python 3.12 "$venv"
fi

VIRTUAL_ENV="$venv" uv pip install \
  "transformers[torch,audio] @ git+https://github.com/huggingface/transformers" \
  fastapi "uvicorn[standard]" python-multipart soundfile librosa huggingface_hub

"$venv/bin/python" -c "
from huggingface_hub import snapshot_download
snapshot_download(
    repo_id='CohereLabs/cohere-transcribe-2.0',
    local_dir='$model_dir',
    max_workers=2,
)
"

echo "Cohere Transcribe 2.0 ready at $model_dir"
