# YuE2 Foundation Music Model Notes

YuE2 (developed by Multimodal Art Projection / M-A-P) is an open-weights foundation model for full-song and long-form music generation, unifying symbolic planning (ABC score) and high-fidelity audio synthesis (48 kHz stereo).

## Architecture

![YuE2 Architecture](https://raw.githubusercontent.com/multimodal-art-projection/YuE/main/assets/architecture.png)

1. **Symbolic Planning (Chain-of-Thought)**:
   - Takes a `style` prompt and `lyrics` (with structural cues like `[Verse]`, `[Chorus]`).
   - Autoregressively plans a melody-and-chord composition expressed in ABC musical notation.
   - Modes: `full` (plans melody + chords), `melody` (melody only), or `off` (direct generation).
   - Alternatively, accepts an explicit `--abc-file` score for exact composition rendering and zero-shot covers.

2. **Mixture-of-Transformers (MoT) Backbone (3B)**:
   - Autoregressively predicts semantic music tokens conditioned on the symbolic plan and lyrics.
   - Synthesizes continuous acoustic latents via non-autoregressive (NAR) flow matching.

3. **Listening Decoder (YuE2-Vae)**:
   - High-fidelity variational autoencoder converting acoustic latents to 48 kHz stereo FLAC.

## Hardware & Quantization on Yeti (RTX 4070 12 GB, retired standalone runtime)

- **FP8 AR Quantization**: On Ada Lovelace architectures (compute capability 8.9), YuE2 dynamically quantizes autoregressive linear projections to E4M3 FP8 via `torch._scaled_mm`, fitting generation inside 12 GB VRAM.
- **Memory Budgeting**: `--budget 12` reserves 2 GiB for system overhead and tunes VAE chunk frames to 512.
- **CPU Offload**: `--offload-ar` unloads the autoregressive weights from GPU to CPU before NAR flow matching begins.

> [!IMPORTANT]
> Always ensure llama-swap and competing GPU workloads are unloaded or paused before starting YuE2 generation.

## Pinned Model Files (retired standalone runtime)

The standalone runtime pinned these files (manifest: [`models/yue2-files.txt`](../models/yue2-files.txt)). The ComfyUI route uses a bundled Comfy checkpoint instead:

| Component | Repository | Revision | Size | SHA-256 |
|---|---|---|---|---|
| YuE2-3B Model | `m-a-p/YuE2-3B` | `8f24312f...` | 7.26 GB | `1d55c42c1a9875c34f5d736e15078449992b044e807ce2a138e6cf289a1e59e9` |
| YuE2-3B Tiktoken | `m-a-p/YuE2-3B` | `8f24312f...` | 2.56 MB | `b2b1b8dfb5cc5f024bafc373121c6aba3f66f9a5a0269e243470a1de16a33186` |
| YuE2-Vae Decoder | `m-a-p/YuE2-Vae` | `152733a1...` | 530 MB | `807ce9d5149fa27c5ad3e6582058469852e908f6c5acc8c8aa338e7ab7751346` |

Weights reside under `L3MS_MEDIA_ROOT/YuE2/` (`$HOME/models/media/YuE2`).

## Status (2026-12-10)

YuE2 runs only through the shared ComfyUI engine, using ComfyUI's native YuE2
nodes and `workflows/yue2/audio_yue2_text2music_api.json`. The profile
(`media:yue2-music`) is marked `unverified`: no YuE2 weights are installed on
this host, and real-generation acceptance is tracked in #23.

The standalone path (the `~/repos/YuE` checkout, its Python 3.12 venv,
`maintenance/setup-yue2.sh`, `media-models/yue2_runner.py`) was retired on
2026-12-10. ACE-Step 1.5 and HeartMuLa cover local music generation today.
`media-models/generate-yue2.sh` remains only because every media profile
declares a script; it prints the ComfyUI route and exits.

To enable YuE2, install a compatible YuE2 Comfy checkpoint under ComfyUI's
`checkpoints` and run the workflow as described in
[LTX-2.5 / YuE2 ComfyUI notes](comfyui-ltx-yue2.md).
