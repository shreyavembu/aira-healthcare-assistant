from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.ai.llm import get_llm
from app.auth.deps import get_current_user
from app.config import get_settings
from app.database import get_db
from app.models import User
from app.rag.store import KNOWLEDGE, MEMORY, get_store
from app.safety.guard import DISCLAIMER
from app.safety.red_flags import detect_red_flags, rule_risk
from app.services import speech

router = APIRouter(tags=["system"])


@router.get("/health")
def health(db: Session = Depends(get_db)):
    """Status of every AIRA component (used by the dashboard and the startup script)."""
    s = get_settings()
    try:
        db.execute(text("select 1"))
        database = {"online": True, "engine": db.bind.dialect.name}
    except Exception as e:
        database = {"online": False, "error": str(e)}
    try:
        store = get_store()
        vector = {"online": True, "engine": "qdrant (embedded)", "knowledge_chunks": store.count(KNOWLEDGE), "memory_items": store.count(MEMORY)}
    except Exception as e:
        vector = {"online": False, "error": str(e)}
    return {
        "status": "ok",
        "database": database,
        "llm": get_llm().health(),
        "vector_db": vector,
        "speech": {"engine": "faster-whisper", "model": s.whisper_model, "loaded": speech.is_loaded()},
        "disclaimer": DISCLAIMER,
    }


class SafetyCheckIn(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    age: int | None = None


@router.post("/safety/check")
def safety_check(data: SafetyCheckIn, user: User = Depends(get_current_user)):
    """Stand-alone deterministic risk assessment (no LLM)."""
    flags = detect_red_flags(data.text, None, data.age)
    return {"risk_level": rule_risk(flags) if flags else "low", "red_flags": [f.to_dict() for f in flags]}
