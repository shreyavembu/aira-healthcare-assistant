"""Test setup: isolated SQLite DB + temporary Qdrant + a fake LLM (no Ollama needed)."""
import json
import os
import tempfile

_tmp = tempfile.mkdtemp(prefix="aira-test-")
os.environ["AIRA_DATABASE_URL"] = f"sqlite:///{_tmp}/test.db"
os.environ["AIRA_QDRANT_PATH"] = f"{_tmp}/qdrant"
os.environ["AIRA_UPLOAD_DIR"] = f"{_tmp}/uploads"
os.environ["AIRA_DOCTOR_DOCUMENT_DIR"] = f"{_tmp}/doctor_documents"
os.environ["AIRA_SECRET_KEY"] = "test-secret-key-that-is-long-enough-for-hs256"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import app.ai.pipeline as pipeline  # noqa: E402
import app.main as main  # noqa: E402
from app.database import Base, engine  # noqa: E402


class FakeLLM:
    """Deterministic stand-in for the pretrained LLM. Scripted by the latest user message."""

    name = "fake"
    model = "fake-llm"

    def __init__(self):
        self.calls: list[list[dict]] = []

    def chat(self, messages, json_schema=None, temperature=None):
        self.calls.append(messages)
        last = next(m["content"] for m in reversed(messages) if m["role"] == "user").lower()
        out = {
            "intent": "symptom_report", "language": "en", "reply": "I'm sorry you're unwell.",
            "follow_up_questions": ["How long have you had it?", "Do you have a fever?"], "needs_more_info": True,
            "extracted": {"symptoms": [], "conditions": [], "medications": [], "allergies": []},
            "assessment": {"provided": False, "risk_level": "low"},
            "summary": "Patient reports symptoms.", "title": "Test consultation",
        }
        if "cough" in last:
            out["extracted"]["symptoms"].append({"name": "cough", "duration": "", "severity": "", "onset": "", "notes": ""})
        if "asthma" in last:
            out["extracted"]["conditions"].append({"name": "Asthma", "status": "chronic"})
        if "days" in last:
            out["needs_more_info"] = False
            out["assessment"] = {
                "provided": True, "risk_level": "low", "reasoning": "You definitely have a viral infection.",
                "possible_conditions": [{"name": "Viral upper respiratory infection", "likelihood": "moderate", "rationale": "Typical symptoms"}],
                "recommendations": ["Rest"], "self_care": ["Fluids"], "when_to_seek_care": ["If breathless"], "sources_used": [1],
            }
        return json.dumps(out)

    def embed(self, texts, model=None):
        # tiny deterministic bag-of-letters embedding
        vecs = []
        for t in texts:
            v = [0.0] * 26
            for ch in t.lower():
                if "a" <= ch <= "z":
                    v[ord(ch) - 97] += 1
            n = sum(x * x for x in v) ** 0.5 or 1
            vecs.append([x / n for x in v])
        return vecs

    def health(self):
        return {"provider": "fake", "online": True, "model": self.model, "model_available": True, "embedding_available": False}


@pytest.fixture()
def fake_llm(monkeypatch):
    llm = FakeLLM()
    monkeypatch.setattr(pipeline, "get_llm", lambda: llm)
    import app.rag.store as store

    monkeypatch.setattr(store, "get_llm", lambda: llm)
    monkeypatch.setattr(main, "_ingest_knowledge_background", lambda: None)
    return llm


@pytest.fixture()
def client(fake_llm):
    Base.metadata.drop_all(engine)
    with engine.begin() as conn:  # also reset Alembic's version table so migrations run from scratch
        conn.exec_driver_sql("DROP TABLE IF EXISTS alembic_version")
    import shutil

    shutil.rmtree(os.environ["AIRA_DOCTOR_DOCUMENT_DIR"], ignore_errors=True)  # private files belong to the dropped rows
    with TestClient(main.app) as c:
        yield c


def register(client, email="pat@example.com", **extra):
    body = {"email": email, "password": "password123", "full_name": "Test Patient", "consent_data_processing": True, **extra}
    r = client.post("/api/auth/register", json=body)
    assert r.status_code == 201, r.text
    # Registration no longer logs in: confirm the emailed 6-digit code first (console email backend in tests).
    r = client.post("/api/auth/verify-email", json={"email": email, "code": latest_code(email)})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def latest_code(email):
    """Read the newest verification code from the console email outbox."""
    import re

    from app.services.email import console_outbox

    for m in reversed(console_outbox):
        if m.to.lower() == email.lower():
            return re.search(r"code is: (\d{6})", m.body).group(1)
    raise AssertionError(f"no verification email for {email}")
