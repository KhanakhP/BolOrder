"""Audio conversions with ffmpeg: Telegram voice notes are OGG/Opus, STT wants 16 kHz mono WAV."""

from __future__ import annotations

import subprocess
import tempfile
import wave
from pathlib import Path

import numpy as np


def _ffmpeg(args: list[str]) -> None:
    result = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *args],
                            capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {result.stderr.strip()[:300]}")


def to_wav16k(src: str | Path, dst: str | Path | None = None) -> str:
    dst = dst or tempfile.NamedTemporaryFile(suffix=".wav", delete=False).name
    _ffmpeg(["-i", str(src), "-ac", "1", "-ar", "16000", "-sample_fmt", "s16", str(dst)])
    return str(dst)


def to_ogg_opus(src: str | Path, dst: str | Path | None = None) -> str:
    dst = dst or tempfile.NamedTemporaryFile(suffix=".ogg", delete=False).name
    _ffmpeg(["-i", str(src), "-ac", "1", "-c:a", "libopus", "-b:a", "32k", str(dst)])
    return str(dst)


def write_wav(samples: np.ndarray, sample_rate: int, dst: str | Path) -> str:
    pcm = np.clip(np.asarray(samples, dtype=np.float32), -1, 1)
    with wave.open(str(dst), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sample_rate)
        w.writeframes((pcm * 32767).astype(np.int16).tobytes())
    return str(dst)


def duration_s(path: str | Path) -> float:
    with wave.open(str(path), "rb") as w:
        return w.getnframes() / float(w.getframerate())
