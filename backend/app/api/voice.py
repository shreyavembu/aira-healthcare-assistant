import logging
import os
import tempfile

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool

from app.auth.deps import get_current_user
from app.models import User
from app.services import speech

log = logging.getLogger("aira.voice")
router = APIRouter(prefix="/voice", tags=["voice"])

MAX_AUDIO_BYTES = 25 * 1024 * 1024


@router.post("/transcribe")
async def transcribe_audio(audio: UploadFile = File(...), language: str | None = Form(None), user: User = Depends(get_current_user)):
    """Microphone recording -> Whisper speech-to-text. Returns text + detected language."""
    data = await audio.read()
    if not data:
        raise HTTPException(400, "Empty audio")
    if len(data) > MAX_AUDIO_BYTES:
        raise HTTPException(413, "Audio too long")
    suffix = os.path.splitext(audio.filename or "")[1] or ".webm"
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as f:
        f.write(data)
        path = f.name
    try:
        result = await run_in_threadpool(speech.transcribe, path, language)
    except Exception as e:
        if "Invalid data" in str(e) or "could not" in str(e).lower():
            raise HTTPException(400, "This recording could not be read. Please record again or type your message.") from e
        log.exception("Transcription failed")
        raise HTTPException(500, "Transcription failed. Please try again or type your message.") from e
    finally:
        os.unlink(path)
    if not result["text"]:
        raise HTTPException(422, "No speech detected. Please try again, speaking clearly.")
    return result
