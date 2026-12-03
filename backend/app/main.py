"""AIRA backend entry point.  Run: uvicorn app.main:app --port 8000"""
import logging
import threading
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api import (
    appointments,
    admin, admin_doctor_applications, analytics, auth, consultations, doctor, doctor_application, doctors, history, knowledge,
    patients, reports, system, voice,
)
from app.config import get_settings
from app.database import SessionLocal, init_db

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("aira")

FRONTEND_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"


def _ingest_knowledge_background() -> None:
    """Embed any new/changed knowledge documents into the vector DB (skips unchanged files)."""
    from app.ai.llm import get_llm
    from app.rag.ingest import ingest_directory

    if not get_llm().health().get("embedding_available"):
        log.warning("Embedding model not available in Ollama yet — knowledge ingestion skipped (run it later from Admin > Knowledge).")
        return
    db = SessionLocal()
    try:
        log.info("Knowledge ingestion: %s", ingest_directory(db))
    except Exception:
        log.exception("Knowledge ingestion failed")
    finally:
        db.close()


def _preload_speech() -> None:
    """Load Whisper in the background so the first voice message is fast (downloads once if needed)."""
    from app.services import speech

    try:
        speech._model()
        log.info("Speech recognition model ready")
    except Exception as e:
        log.warning("Speech model not loaded yet (%s) — it will load on first use", e)


@asynccontextmanager
async def lifespan(app: FastAPI):
    s = get_settings()
    if s.secret_key == "change-me-in-backend-env":
        log.warning("AIRA_SECRET_KEY is not set — using an insecure development key.")
    init_db()
    Path(s.upload_dir).mkdir(parents=True, exist_ok=True)
    Path(s.doctor_document_dir).mkdir(parents=True, exist_ok=True, mode=0o700)
    threading.Thread(target=_ingest_knowledge_background, daemon=True).start()
    threading.Thread(target=_preload_speech, daemon=True).start()
    yield


app = FastAPI(
    title="AIRA API",
    description="AI Interactive Medical Assistant, an academic prototype. Not a medical device.",
    version="1.0.0",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in get_settings().cors_origins.split(",") if o.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

for r in (auth, patients, history, consultations, voice, reports, knowledge, analytics, doctor, doctor_application, admin,
          admin_doctor_applications, system):
    app.include_router(r.router, prefix="/api")
app.include_router(doctors.router)  # paths already start with /api
app.include_router(appointments.router, prefix="/api")
app.include_router(appointments.doctor_router, prefix="/api")


# Serve the built React app (single URL for the whole application)
if FRONTEND_DIST.exists():
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith("api/"):
            raise HTTPException(404, "Not found")
        candidate = FRONTEND_DIST / path
        if path and candidate.is_file() and FRONTEND_DIST in candidate.resolve().parents:
            return FileResponse(candidate)
        return FileResponse(FRONTEND_DIST / "index.html")
