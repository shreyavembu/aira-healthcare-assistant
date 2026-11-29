from datetime import datetime, timezone

from tests.conftest import register


def test_register_requires_consent(client):
    r = client.post("/api/auth/register", json={"email": "a@b.com", "password": "password123", "full_name": "A", "consent_data_processing": False})
    assert r.status_code == 400


def test_login_and_profile(client):
    register(client)
    r = client.post("/api/auth/login", json={"email": "pat@example.com", "password": "password123"})
    assert r.status_code == 200
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert client.patch("/api/patients/me", json={"gender": "female", "date_of_birth": "1990-05-01"}, headers=h).json()["age"] >= 35
    assert client.post("/api/auth/login", json={"email": "pat@example.com", "password": "wrong-pass"}).status_code == 401
    assert client.get("/api/patients/me").status_code == 401


def test_history_crud_and_isolation(client):
    h1 = register(client, "one@example.com")
    h2 = register(client, "two@example.com")
    c = client.post("/api/history/conditions", json={"name": "Asthma", "status": "chronic"}, headers=h1).json()
    assert client.get("/api/history", headers=h1).json()["conditions"][0]["name"] == "Asthma"
    assert client.get("/api/history", headers=h2).json()["conditions"] == []
    assert client.delete(f"/api/history/conditions/{c['id']}", headers=h2).status_code == 404  # cannot touch others' data
    assert client.delete(f"/api/history/conditions/{c['id']}", headers=h1).status_code == 204


def test_consultation_flow_new_patient(client, fake_llm):
    h = register(client)
    cid = client.post("/api/consultations", json={}, headers=h).json()["id"]
    r = client.post(f"/api/consultations/{cid}/messages", json={"content": "I have a cold"}, headers=h)
    assert r.status_code == 200, r.text
    turn = r.json()
    assert turn["assistant_message"]["meta"]["follow_up_questions"]
    assert turn["assistant_message"]["meta"]["patient_context_used"]["is_new_patient"] is True
    assert turn["assessment"] is None

    r = client.post(f"/api/consultations/{cid}/messages", json={"content": "For 2 days, with a cough"}, headers=h).json()
    assert r["assessment"]["possible_conditions"][0]["name"]
    assert "definitely" not in r["assessment"]["reasoning"]  # output guard applied
    assert [s["name"] for s in r["symptoms"]] == ["cough"]

    detail = client.get(f"/api/consultations/{cid}", headers=h).json()
    assert len(detail["messages"]) == 4 and len(detail["assessments"]) == 1


def test_history_extracted_and_reused(client, fake_llm):
    h = register(client)
    cid = client.post("/api/consultations", json={}, headers=h).json()["id"]
    turn = client.post(f"/api/consultations/{cid}/messages", json={"content": "I have asthma and now I have a cough"}, headers=h).json()
    assert {"type": "condition", "name": "Asthma"} in turn["history_updates"]
    assert client.get("/api/history", headers=h).json()["conditions"][0]["source"] == "conversation"
    client.post(f"/api/consultations/{cid}/complete", headers=h)

    # returning patient: new consultation receives the stored asthma history in the LLM context
    cid2 = client.post("/api/consultations", json={}, headers=h).json()["id"]
    turn2 = client.post(f"/api/consultations/{cid2}/messages", json={"content": "My cough is back"}, headers=h).json()
    assert "Asthma" in turn2["assistant_message"]["meta"]["patient_context_used"]["conditions"]
    context_msg = fake_llm.calls[-1][1]["content"]
    assert "Asthma" in context_msg and "Previous consultations" in context_msg and "NOT confirmed diagnoses" in context_msg


def test_emergency_turn(client):
    h = register(client)
    cid = client.post("/api/consultations", json={}, headers=h).json()["id"]
    turn = client.post(f"/api/consultations/{cid}/messages", json={"content": "Crushing chest pain and I can't breathe"}, headers=h).json()
    assert turn["consultation"]["risk_level"] == "emergency"
    assert turn["assistant_message"]["content"].startswith("⚠️ URGENT")
    assert turn["assessment"]["risk_level"] == "emergency"
    assert turn["assistant_message"]["meta"]["follow_up_questions"] == []


def test_llm_offline_fallback(client, fake_llm, monkeypatch):
    from app.ai.llm import LLMError

    def boom(*a, **k):
        raise LLMError("offline")

    monkeypatch.setattr(fake_llm, "chat", boom)
    h = register(client)
    cid = client.post("/api/consultations", json={}, headers=h).json()["id"]
    turn = client.post(f"/api/consultations/{cid}/messages", json={"content": "I have a headache"}, headers=h).json()
    assert turn["assistant_message"]["meta"]["ai_available"] is False
    turn = client.post(f"/api/consultations/{cid}/messages", json={"content": "now my face is drooping"}, headers=h).json()
    assert turn["consultation"]["risk_level"] == "emergency"  # safety layer still works without the LLM


def test_consultation_isolation_and_roles(client):
    h1 = register(client, "one@example.com")
    h2 = register(client, "two@example.com")
    cid = client.post("/api/consultations", json={}, headers=h1).json()["id"]
    assert client.get(f"/api/consultations/{cid}", headers=h2).status_code == 404
    assert client.get("/api/admin/users", headers=h1).status_code == 403
    assert client.get("/api/doctor/patients", headers=h1).status_code == 403


def test_doctor_access_requires_consent(client):
    from app.auth.security import hash_password
    from app.database import SessionLocal
    from app.models import DoctorApplication, Role, User

    db = SessionLocal()
    doc = User(email="doc@example.com", password_hash=hash_password("password123"), full_name="Dr Test", role=Role.doctor,
               email_verified_at=datetime.now(timezone.utc))
    doc.doctor_application = DoctorApplication(status="approved", source="migration")  # credentials approved by an admin
    db.add(doc)
    db.commit()
    db.close()
    register(client, "private@example.com")
    register(client, "shared@example.com", consent_share_with_doctors=True)
    tok = client.post("/api/auth/login", json={"email": "doc@example.com", "password": "password123"}).json()["access_token"]
    dh = {"Authorization": f"Bearer {tok}"}
    emails = [p["email"] for p in client.get("/api/doctor/patients", headers=dh).json()]
    assert emails == ["shared@example.com"]


def test_report_upload_text_extraction(client):
    h = register(client)
    from pathlib import Path

    pdf = (Path(__file__).resolve().parents[2] / "docs" / "sample_reports" / "cbc.pdf").read_bytes()
    r = client.post("/api/reports", headers=h, data={"title": "Blood test", "report_type": "lab"},
                    files={"file": ("cbc.pdf", pdf, "application/pdf")})
    assert r.status_code == 201, r.text
    assert r.json()["has_text"] is True and "Haemoglobin" in r.json()["text"]
    rid = r.json()["id"]
    assert client.get(f"/api/reports/{rid}/file", headers=h).status_code == 200
    assert client.post("/api/reports", headers=h, data={"title": "x"}, files={"file": ("a.exe", b"x", "application/octet-stream")}).status_code == 400
