#!/usr/bin/env python3
"""OpenAI-compatible ASR server for Cohere Transcribe 2.0 + speech.cpp VAD/diarization."""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import subprocess
import tempfile
import wave
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import numpy as np
import torch
import uvicorn
from fastapi import FastAPI, HTTPException, Request
from transformers import AutoModelForSpeechSeq2Seq, AutoProcessor

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("cohere-asr-server")

SAMPLE_RATE = 16000
MAX_CHUNK_SECONDS = 28.0
CHUNK_PAD_SECONDS = 0.05
MIN_SLICE_SECONDS = 0.25
MERGE_GAP_SECONDS = 0.4


def _speaker_label(raw: Any, mapping: dict[str, str]) -> str | None:
    if raw is None or raw == "":
        return None
    key = str(raw)
    if key not in mapping:
        idx = len(mapping)
        mapping[key] = chr(ord("A") + idx) if idx < 26 else f"S{idx + 1}"
    return mapping[key]


def _ensure_wav_16k_mono(src_path: str, work_dir: str) -> str:
    try:
        with wave.open(src_path, "rb") as w:
            if (
                w.getnchannels() == 1
                and w.getframerate() == SAMPLE_RATE
                and w.getsampwidth() == 2
            ):
                return src_path
    except Exception:
        pass

    out_path = os.path.join(work_dir, "prepared.wav")
    proc = subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-loglevel",
            "error",
            "-i",
            src_path,
            "-ar",
            str(SAMPLE_RATE),
            "-ac",
            "1",
            "-c:a",
            "pcm_s16le",
            out_path,
        ],
        capture_output=True,
        text=True,
        timeout=120,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg audio preparation failed: {proc.stderr.strip()}")
    return out_path


def _load_pcm16_samples(wav_path: str) -> np.ndarray:
    with wave.open(wav_path, "rb") as w:
        raw = w.readframes(w.getnframes())
    return np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0


def _parse_json_lines(stdout: str) -> dict[str, Any]:
    for line in stdout.splitlines():
        line = line.strip()
        if line.startswith("{"):
            return json.loads(line)
    return {}


def _run_silero_vad(speech_bin: str, wav_path: str, silence_ms: int) -> list[tuple[float, float]]:
    proc = subprocess.run(
        [
            speech_bin,
            "vad",
            "--format",
            "json",
            "--device",
            "cpu",
            "--min-silence-duration-ms",
            str(silence_ms),
            "--max-speech-duration-s",
            str(int(MAX_CHUNK_SECONDS)),
            "silero-vad",
            wav_path,
        ],
        capture_output=True,
        text=True,
        timeout=120,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"speech vad failed: {proc.stderr.strip()}")
    payload = _parse_json_lines(proc.stdout)
    regions = []
    for region in payload.get("regions") or []:
        start = float(region["start"])
        end = float(region["end"])
        if end > start:
            regions.append((start, end))
    return regions


def _run_diarization(speech_bin: str, wav_path: str) -> list[tuple[float, float, str | None]]:
    proc = subprocess.run(
        [
            speech_bin,
            "diarize",
            "--format",
            "json",
            "--device",
            "cpu",
            "nemotron-3-diarization",
            wav_path,
        ],
        capture_output=True,
        text=True,
        timeout=300,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"speech diarize failed: {proc.stderr.strip()}")
    payload = _parse_json_lines(proc.stdout)
    speaker_map: dict[str, str] = {}
    turns: list[tuple[float, float, str | None]] = []
    for seg in payload.get("segments") or []:
        start = float(seg["start"])
        end = float(seg["end"])
        if end > start:
            label = _speaker_label(seg.get("speaker"), speaker_map)
            turns.append((start, end, label))
    return turns


def _split_long_chunk(
    start: float, end: float, speaker: str | None
) -> list[tuple[float, float, str | None]]:
    if end - start <= MAX_CHUNK_SECONDS:
        return [(start, end, speaker)]
    pieces: list[tuple[float, float, str | None]] = []
    cursor = start
    while cursor < end:
        nxt = min(end, cursor + MAX_CHUNK_SECONDS)
        if nxt > cursor:
            pieces.append((cursor, nxt, speaker))
        cursor = nxt
    return pieces


def _plan_chunks(
    vad_regions: list[tuple[float, float]],
    turns: list[tuple[float, float, str | None]] | None,
) -> list[tuple[float, float, str | None]]:
    if not turns:
        planned: list[tuple[float, float, str | None]] = []
        for start, end in vad_regions:
            planned.extend(_split_long_chunk(start, end, None))
        return planned

    planned = []
    for v_start, v_end in vad_regions:
        overlaps: list[tuple[float, float, str | None]] = []
        for t_start, t_end, speaker in turns:
            o_start = max(v_start, t_start)
            o_end = min(v_end, t_end)
            if o_end > o_start:
                overlaps.append((o_start, o_end, speaker))

        if not overlaps:
            planned.extend(_split_long_chunk(v_start, v_end, None))
            continue

        overlaps.sort(key=lambda item: item[0])
        merged: list[list[Any]] = []
        for o_start, o_end, speaker in overlaps:
            if (
                merged
                and merged[-1][2] == speaker
                and o_start - merged[-1][1] <= MERGE_GAP_SECONDS
            ):
                merged[-1][1] = max(merged[-1][1], o_end)
            else:
                merged.append([o_start, o_end, speaker])

        long_enough = [m for m in merged if (m[1] - m[0]) >= MIN_SLICE_SECONDS]
        selected = long_enough if long_enough else merged
        for s_start, s_end, speaker in selected:
            planned.extend(_split_long_chunk(float(s_start), float(s_end), speaker))
    return planned


class CohereASRRuntime:
    def __init__(
        self,
        *,
        model_dir: str,
        speech_bin: str,
        batch_size: int,
        default_language: str,
    ) -> None:
        self.model_dir = model_dir
        self.speech_bin = speech_bin
        self.batch_size = batch_size
        self.default_language = default_language
        self.processor = None
        self.model = None
        self.lock = asyncio.Lock()

    def load(self) -> None:
        logger.info("Loading Cohere Transcribe 2.0 from %s", self.model_dir)
        self.processor = AutoProcessor.from_pretrained(self.model_dir)
        self.model = AutoModelForSpeechSeq2Seq.from_pretrained(
            self.model_dir,
            device_map="cuda",
            dtype=torch.bfloat16,
            # Serve from local files only: Hub kernels would be fetched at
            # startup, which needs the network and trust in remote code.
            use_kernels=False,
        )
        self.model.eval()
        logger.info("Cohere Transcribe 2.0 ready on %s (%s)", self.model.device, self.model.dtype)

    def unload(self) -> None:
        self.model = None
        self.processor = None
        if torch.cuda.is_available():
            torch.cuda.empty_cache()

    def transcribe_sync(
        self,
        src_path: str,
        work_dir: str,
        *,
        language: str | None,
        diarize: bool,
        silence_ms: int,
    ) -> dict[str, Any]:
        if self.model is None or self.processor is None:
            raise RuntimeError("Cohere model is not loaded")

        wav_path = _ensure_wav_16k_mono(src_path, work_dir)
        samples = _load_pcm16_samples(wav_path)
        total_samples = len(samples)
        if total_samples == 0:
            return {"text": "", "segments": []}

        vad_regions = _run_silero_vad(self.speech_bin, wav_path, silence_ms)
        if not vad_regions:
            return {"text": "", "segments": []}

        turns = _run_diarization(self.speech_bin, wav_path) if diarize else None
        planned = _plan_chunks(vad_regions, turns)

        chunk_meta: list[tuple[float, float, str | None]] = []
        chunk_arrays: list[np.ndarray] = []
        for c_start, c_end, speaker in planned:
            s_idx = max(0, int((c_start - CHUNK_PAD_SECONDS) * SAMPLE_RATE))
            e_idx = min(total_samples, int((c_end + CHUNK_PAD_SECONDS) * SAMPLE_RATE))
            if e_idx - s_idx < int(0.1 * SAMPLE_RATE):
                continue
            chunk_meta.append((c_start, c_end, speaker))
            chunk_arrays.append(samples[s_idx:e_idx])

        if not chunk_arrays:
            return {"text": "", "segments": []}

        eff_lang: str | None
        if language is not None and language.strip():
            req = language.strip().lower()
            eff_lang = None if req == "auto" else req
        else:
            eff_lang = None if self.default_language == "auto" else self.default_language

        segments: list[dict[str, Any]] = []
        for start_i in range(0, len(chunk_arrays), self.batch_size):
            batch_audio = chunk_arrays[start_i : start_i + self.batch_size]
            batch_meta = chunk_meta[start_i : start_i + self.batch_size]
            inputs = self.processor.apply_transcription_request(
                batch_audio,
                language=eff_lang,
            )
            chunk_index = inputs.pop("audio_chunk_index", None)
            moved = {
                k: (
                    v.to(self.model.device, dtype=self.model.dtype)
                    if torch.is_tensor(v) and v.is_floating_point()
                    else (v.to(self.model.device) if torch.is_tensor(v) else v)
                )
                for k, v in inputs.items()
            }
            with torch.inference_mode():
                seq = self.model.generate(**moved)
            decoded = self.processor.decode(
                seq,
                skip_special_tokens=True,
                audio_chunk_index=chunk_index,
            )
            if isinstance(decoded, str):
                decoded = [decoded]
            for (c_start, c_end, speaker), raw_text in zip(batch_meta, decoded):
                text = str(raw_text or "").strip()
                if not text:
                    continue
                seg: dict[str, Any] = {
                    "start": round(c_start, 3),
                    "end": round(c_end, 3),
                    "text": text,
                }
                if speaker is not None:
                    seg["speaker"] = speaker
                segments.append(seg)

        return {
            "text": " ".join(seg["text"] for seg in segments),
            "segments": segments,
        }


def create_app(runtime: CohereASRRuntime) -> FastAPI:
    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        runtime.load()
        try:
            yield
        finally:
            runtime.unload()

    app = FastAPI(title="Cohere Transcribe 2.0 Local Server", lifespan=lifespan)

    @app.get("/health")
    async def health():
        return {
            "status": "ok" if runtime.model is not None else "loading",
            "model": "cohere-transcribe-2.0",
            "device": "cuda",
            "diarization": "nemotron-3-diarization",
        }

    @app.post("/v1/audio/transcriptions")
    async def transcriptions(request: Request):
        form = await request.form()
        upload = form.get("file")
        if upload is None or not hasattr(upload, "read"):
            raise HTTPException(status_code=400, detail="Missing audio file")

        language = form.get("language")
        language_str = str(language) if isinstance(language, str) else None
        response_format = str(form.get("response_format") or "json").strip().lower()
        diarize_field = str(form.get("diarize") or "").strip().lower()
        diarize = response_format == "diarized_json" or diarize_field in {"1", "true", "yes"}
        raw_silence = form.get("chunking_strategy[silence_duration_ms]")
        try:
            silence_ms = int(raw_silence) if raw_silence else 1000
        except ValueError:
            silence_ms = 1000

        filename = getattr(upload, "filename", None) or "audio.wav"
        suffix = Path(filename).suffix or ".wav"

        with tempfile.TemporaryDirectory(prefix="cohere-asr-") as work_dir:
            src_path = os.path.join(work_dir, f"upload{suffix}")
            data = await upload.read()
            with open(src_path, "wb") as handle:
                handle.write(data)

            async with runtime.lock:
                result = await asyncio.to_thread(
                    runtime.transcribe_sync,
                    src_path,
                    work_dir,
                    language=language_str,
                    diarize=diarize,
                    silence_ms=silence_ms,
                )
            return result

    return app


def main() -> None:
    parser = argparse.ArgumentParser(description="Cohere Transcribe 2.0 OpenAI-compat ASR server")
    parser.add_argument(
        "--model-dir",
        default="/mnt/media/models/asr/cohere/models/cohere-transcribe-2.0",
    )
    parser.add_argument(
        "--speech-bin",
        default="/mnt/media/models/asr/nemotron/runtime/speech",
    )
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8089)
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--default-language", default="en")
    args = parser.parse_args()

    runtime = CohereASRRuntime(
        model_dir=args.model_dir,
        speech_bin=args.speech_bin,
        batch_size=args.batch_size,
        default_language=args.default_language,
    )
    app = create_app(runtime)
    uvicorn.run(app, host=args.host, port=args.port, log_level="info")


if __name__ == "__main__":
    main()
