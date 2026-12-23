# Cohere Transcribe 2.0

`cohere-transcribe-2.0` is configured in `llama-swap.yaml` for the 12 GB RTX 4070.
It serves `CohereLabs/cohere-transcribe-2.0` (2B parameters, bf16 on CUDA, ~4.1 GB
on disk) behind `maintenance/cohere-asr-server.py`, paired with `speech.cpp` on
the CPU (`silero-vad` + `nemotron-3-diarization`) for voice activity detection
and speaker diarization.

It sits in the default exclusive GPU group alongside `nemotron-3.5-transcribe`
and local LLMs, with `unlisted: true` and `ttl: 300`, so `llama-swap` starts it
on demand, unloads it after five minutes idle, and swaps it out automatically
when a chat or Nemotron request arrives.

## Install

Install the Cohere Python runtime and weights (~4.1 GB):

```bash
bash maintenance/install-cohere-transcribe.sh
```

This creates `/mnt/media/models/asr/cohere/.venv` and downloads the model to
`/mnt/media/models/asr/cohere/models/cohere-transcribe-2.0`.

Because local VAD and diarization run via `speech.cpp`, ensure the Nemotron
assets (`speech.cpp`, `silero-vad`, and `nemotron-3-diarization`) are also
installed:

```bash
bash maintenance/install-nemotron-transcribe.sh
```

## Server behavior

`maintenance/cohere-asr-server.py` exposes `/health` and an OpenAI-compatible
`/v1/audio/transcriptions` endpoint supporting `verbose_json` and
`diarized_json`:

- Normalizes uploaded audio to 16 kHz mono 16-bit PCM WAV with `ffmpeg`.
- Runs `speech.cpp` on CPU for `silero-vad` and `nemotron-3-diarization` segments.
- Caps speech slices at 28 s (`MAX_CHUNK_SECONDS = 28.0`) and runs
  `CohereLabs/cohere-transcribe-2.0` in bf16 on CUDA.

## Deploy and verify

Deploy the updated `llama-swap.yaml` into the live `llama-swap.service` config
and test with an actual WAV file:

```bash
/home/kchauhan/services/l3ms/deploy-from-repo.sh
curl --fail-with-body --max-time 900 \
  -H "Authorization: Bearer $LLAMA_SWAP_API_KEY" \
  -F model=cohere-transcribe-2.0 -F language=en \
  -F response_format=diarized_json -F file=@recording.wav \
  http://127.0.0.1:8080/v1/audio/transcriptions
```

## Language note

Cohere Transcribe 2.0 supports 14 languages (including English) and does not
support Hindi. Keep `nemotron-3.5-transcribe` configured in `llama-swap.yaml`
for Hindi/Hinglish code-switched audio and per-session comparison.
