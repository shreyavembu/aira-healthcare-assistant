"""Medical reports (upload validation, extraction, choosing the right report), history relevance, voice errors, emergency turns."""
import json
from pathlib import Path

from tests.conftest import register

REPORT = "THYROID FUNCTION TEST\nTest      Result     Unit     Reference range\nTSH       7.8        mIU/L    0.4 - 4.0   HIGH\n"
CBC = "COMPLETE BLOOD COUNT\nHaemoglobin    10.9    g/dL    12.0 - 15.0   LOW\n"


def _upload(client, h, name, data, title):
    return client.post("/api/reports", headers=h, files={"file": (name, data, "text/plain")}, data={"title": title, "report_type": "lab"})


def _send(client, h, cid, text):
    r = client.post(f"/api/consultations/{cid}/messages", json={"content": text}, headers=h)
    assert r.status_code == 200, r.text
    return r.json()


SAMPLES = Path(__file__).resolve().parents[2] / "docs" / "sample_reports"


def _pdf(client, h, name, title):
    return _upload(client, h, name, (SAMPLES / name).read_bytes(), title)


def test_report_upload_validation(client):
    h = register(client, "rep@example.com")
    assert _upload(client, h, "empty.pdf", b"", "Empty").status_code == 400
    assert _upload(client, h, "bad.pdf", b"%PDF-garbage" * 50, "Corrupt").status_code == 400
    r = _upload(client, h, "notes.pdf", b"just some text, not a pdf", "Renamed")
    assert r.status_code == 400 and "not a PDF" in r.json()["detail"]
    r = _upload(client, h, "photo.jpg", b"\xff\xd8\xff" + b"0" * 100, "Photo")
    assert r.status_code == 400 and "image" in r.json()["detail"].lower()
    assert _upload(client, h, "x.exe", b"MZ", "Exe").status_code == 400
    assert _upload(client, h, "report.txt", REPORT.encode(), "Text").status_code == 400  # new uploads are PDF only


def test_pdf_text_is_extracted_and_shown(client):
    h = register(client, "rep1@example.com")
    r = _pdf(client, h, "thyroid.pdf", "Thyroid function test")
    assert r.status_code == 201 and r.json()["has_text"]
    text = r.json()["text"]
    assert "TSH  7.8" in text and "0.4 - 4.0" in text and "          " not in text  # PDF space runs collapsed
    scanned = _pdf(client, h, "scanned_cbc.pdf", "Scanned")
    assert scanned.status_code == 201 and not scanned.json()["has_text"] and scanned.json()["text"] is None


def test_question_about_a_report_gets_the_matching_report(client, fake_llm):
    h = register(client, "rep2@example.com")
    _pdf(client, h, "thyroid.pdf", "Thyroid function test")
    _pdf(client, h, "cbc.pdf", "Complete blood count")  # most recent upload
    cid = client.post("/api/consultations", json={}, headers=h).json()["id"]
    _send(client, h, cid, "Can you explain my thyroid report?")
    final = fake_llm.calls[-1][-1]["content"]  # the report is placed next to the patient's question
    assert "TSH  7.8" in final and "Haemoglobin  10.9" not in final  # the thyroid report, not simply the latest one
    assert final.index("TSH  7.8") < final.index("THE PATIENT'S LATEST MESSAGE")
    assert "Haemoglobin" not in fake_llm.calls[-1][1]["content"]  # no excerpts of the other report in the background record
    assert "TSH: 7.8 | reference 0.4 - 4.0 | HIGH" in final  # deterministic value check is included
    assert "never ask the patient for them" in final


def test_missing_value_is_passed_through_unchanged(client, fake_llm):
    """The kidney report has no uric acid result; the text aira gives the model must show that, not a guessed value."""
    h = register(client, "rep3@example.com")
    _pdf(client, h, "kidney.pdf", "Kidney function test")
    cid = client.post("/api/consultations", json={}, headers=h).json()["id"]
    _send(client, h, cid, "What does my kidney report show?")
    final = fake_llm.calls[-1][-1]["content"]
    assert "uric acid result not reported" in final.lower()
    assert "Mention any value or range that is missing" in final


def test_unrelated_previous_consultation_is_not_used(client, fake_llm, monkeypatch):
    # the test suite's fake embedding finds every English sentence "similar", so switch the semantic
    # search off here and test the term-based relevance filter for previous consultations on its own
    import app.services.patient_context as pc

    monkeypatch.setattr(pc, "retrieve_patient_memory", lambda *a, **k: [])
    h = register(client, "rel@example.com")
    old = client.post("/api/consultations", json={}, headers=h).json()["id"]
    _send(client, h, old, "Where is the Taj Mahal?")
    from app.models import Consultation
    from app.database import SessionLocal

    with SessionLocal() as db:
        db.get(Consultation, old).summary = "The user asked about the location of the Taj Mahal."
        db.commit()
    cid = client.post("/api/consultations", json={}, headers=h).json()["id"]
    _send(client, h, cid, "I have a sore throat and a mild fever")
    assert "Taj Mahal" not in fake_llm.calls[-1][1]["content"]
    # ...but a related one is used, and "last time" brings back the most recent ones
    cid2 = client.post("/api/consultations", json={}, headers=h).json()["id"]
    _send(client, h, cid2, "My sore throat is back, like last time")
    assert "--- Previous consultations" in fake_llm.calls[-1][1]["content"]


def test_emergency_turn_gives_urgent_advice_and_no_questions(client, fake_llm, monkeypatch):
    """Even if the model asks a question (the fine-tuned model's failure mode), AIRA shows urgent advice and no questions."""
    def chat(messages, json_schema=None, temperature=None):
        fake_llm.calls.append(messages)
        return json.dumps({"intent": "symptom_report", "language": "en", "reply": "How long has this been going on?",
                           "follow_up_questions": ["How much blood?"], "needs_more_info": True,
                           "extracted": {"symptoms": [], "conditions": [], "medications": [], "allergies": []},
                           "assessment": {"provided": False, "risk_level": "low"}, "summary": "", "title": ""})
    monkeypatch.setattr(fake_llm, "chat", chat)
    h = register(client, "emerg@example.com")
    cid = client.post("/api/consultations", json={}, headers=h).json()["id"]
    meta = _send(client, h, cid, "I threw up blood twice this morning")["assistant_message"]["meta"]
    assert meta["risk_level"] == "emergency"
    assert meta["follow_up_questions"] == []
    assert "112" in meta["reply"] and "?" not in meta["reply"]


def test_unreadable_audio_is_a_clean_400(client):
    h = register(client, "voice@example.com")
    r = client.post("/api/voice/transcribe", headers=h, files={"audio": ("junk.webm", b"not audio" * 200)})
    assert r.status_code == 400 and "/" not in r.json()["detail"]  # no server paths leaked


def test_deferring_report_reply_is_retried(client, fake_llm, monkeypatch):
    """Live testing showed replies like "Let me check the values first." with no explanation; AIRA retries once."""
    replies = iter(["I'll explain your report. Let me check the values first.", "TSH is 7.8, above the printed range 0.4 - 4.0."])

    def chat(messages, json_schema=None, temperature=None):
        fake_llm.calls.append(messages)
        return json.dumps({"intent": "general_question", "language": "en", "reply": next(replies), "follow_up_questions": [],
                           "needs_more_info": False, "extracted": {"symptoms": [], "conditions": [], "medications": [], "allergies": []},
                           "assessment": {"provided": False, "risk_level": "low"}, "summary": "s", "title": "t"})
    h = register(client, "rep4@example.com")
    _pdf(client, h, "thyroid.pdf", "Thyroid function test")
    monkeypatch.setattr(fake_llm, "chat", chat)
    cid = client.post("/api/consultations", json={}, headers=h).json()["id"]
    meta = _send(client, h, cid, "Please explain my thyroid report")["assistant_message"]["meta"]
    assert meta["reply"].startswith("TSH is 7.8")


def test_named_report_is_found_even_among_many(client, fake_llm):
    """Regression: only the 5 newest reports were considered, so an older named report was replaced by another one."""
    h = register(client, "rep5@example.com")
    _pdf(client, h, "cbc.pdf", "Complete blood count")
    for name in ["glucose", "lipid", "thyroid", "liver", "kidney", "ambiguous"]:
        _pdf(client, h, f"{name}.pdf", name.title())
    cid = client.post("/api/consultations", json={}, headers=h).json()["id"]
    _send(client, h, cid, 'Please explain my report "Complete blood count" in simple words.')
    final = fake_llm.calls[-1][-1]["content"]
    assert 'REPORT "Complete blood count"' in final and "Haemoglobin  10.9" in final
