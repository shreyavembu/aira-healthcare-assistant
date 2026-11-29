"""Speech-to-text with a pretrained Whisper model (faster-whisper / CTranslate2, runs locally on CPU).

The model is downloaded once from Hugging Face on first use, then works offline.
Audio decoding is handled by PyAV (bundled), so no system ffmpeg install is needed.
"""
import logging
import threading
from functools import lru_cache

from app.config import get_settings

log = logging.getLogger("aira.speech")
_lock = threading.Lock()


@lru_cache
def _model():
    from faster_whisper import WhisperModel

    name = get_settings().whisper_model
    log.info("Loading Whisper model '%s' (first use may download it)…", name)
    return WhisperModel(name, device="cpu", compute_type="int8")


def transcribe(path: str, language: str | None = None) -> dict:
    with _lock:  # one transcription at a time keeps memory predictable
        segments, info = _model().transcribe(path, language=language or None, beam_size=5, vad_filter=True)
        text = " ".join(seg.text.strip() for seg in segments).strip()
    return {"text": text, "language": info.language, "language_probability": round(info.language_probability, 3),
            "duration": round(info.duration, 2), "model": f"whisper-{get_settings().whisper_model}"}


def is_loaded() -> bool:
    return _model.cache_info().currsize > 0
