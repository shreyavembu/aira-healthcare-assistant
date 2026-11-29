"""Doctor recommendation: specialty matching, emergency override, verified-directory lookup."""
from datetime import datetime, timezone

from app.services.doctor_recommendation import choose_specialty, decide
from tests.conftest import register


def spec(symptoms, said="", conditions=(), age=30, llm=None):
    return choose_specialty(list(symptoms), said, list(conditions), age, llm)[0]


def test_specialty_matching():
    assert spec(["cough", "wheezing"], "I have asthma", ["Asthma"]) == "pulmonology"
    assert spec(["rash", "itching"], "itchy red skin on my arms") == "dermatology"
    assert spec(["sore throat"], "my throat hurts when swallowing") == "ent"
    assert spec(["abdominal pain", "diarrhoea"]) == "gastroenterology"
    assert spec(["headache"], "migraine again") == "neurology"
    assert spec(["burning urination"], "it burns when I urinate") == "urology_nephrology"
    assert spec(["fever"], "fever for three days") == "general_medicine"
    assert spec(["something unusual"], "I feel strange") == "general_medicine"   # no match -> general physician
    assert spec(["cough"], age=6) == "paediatrics"                              # children -> paediatrics
    assert spec([], "", llm="ophthalmology") == "ophthalmology"                 # LLM vote used only as a tie-breaker/extra vote


def test_decide_urgency_and_emergency_override():
    rec = decide("emergency", {"doctor_visit_advised": True, "suggested_specialty": "cardiology"}, ["chest pain"], "crushing chest pain", [], 50, ["Possible heart-related emergency"])
    assert rec.urgency == "emergency" and rec.specialty_code == "emergency_medicine"
    assert decide("high", {}, ["chest pain"], "chest pain", [], 50, []).urgency == "urgent"
    assert decide("moderate", None, ["fever"], "fever for 3 days", [], 30, []).urgency == "soon"
    assert decide("low", {"doctor_visit_advised": False}, ["cold"], "I have a cold", [], 30, []).needed is False
    assert decide("low", {"doctor_visit_advised": True}, ["rash"], "rash", [], 30, []).urgency == "routine"


def _admin(client):
    from app.auth.security import hash_password
    from app.database import SessionLocal
    from app.models import Role, User

    db = SessionLocal()
    db.add(User(email="admin@example.com", password_hash=hash_password("password123"), full_name="Admin", role=Role.admin,
                email_verified_at=datetime.now(timezone.utc)))
    db.commit()
    db.close()
    tok = client.post("/api/auth/login", json={"email": "admin@example.com", "password": "password123"}).json()["access_token"]
    return {"Authorization": f"Bearer {tok}"}


def _doctor(**kw):
    base = {"full_name": "Dr. Demo Example (fictional)", "specialty_code": "general_medicine", "hospital": "AIRA Demo Clinic (fictional)",
            "city": "Chennai", "verification_status": "demo"}
    return {**base, **kw}


def test_no_fabricated_doctors_when_directory_empty(client):
    h = register(client)
    cid = client.post("/api/consultations", json={}, headers=h).json()["id"]
    turn = client.post(f"/api/consultations/{cid}/messages", json={"content": "I've had a fever for three days"}, headers=h).json()
    rec = turn["recommendation"]
    assert rec["needed"] and rec["urgency"] == "soon" and rec["specialty"]["code"] == "general_medicine"
    assert rec["doctors"] == [] and "no verified" in rec["directory_note"].lower()
    assert "not a diagnosis" in rec["disclaimer"]


def test_directory_lookup_verified_first_and_unverified_hidden(client):
    ah = _admin(client)
    demo = client.post("/api/admin/doctors", json=_doctor(), headers=ah).json()
    unverified = client.post("/api/admin/doctors", json=_doctor(full_name="Dr. Pending Check", verification_status="unverified"), headers=ah).json()
    real = client.post("/api/admin/doctors", json=_doctor(full_name="Dr. Registered Physician", verification_status="unverified",
                                                          registration_number="TEST-REG-001"), headers=ah).json()
    # verification needs a registration number and a stated source; demo records can never be verified
    assert client.post(f"/api/admin/doctors/{unverified['id']}/verify", json={"verification_source": "checked register"}, headers=ah).status_code == 400
    assert client.post(f"/api/admin/doctors/{demo['id']}/verify", json={"verification_source": "checked register"}, headers=ah).status_code == 400
    ok = client.post(f"/api/admin/doctors/{real['id']}/verify", json={"verification_source": "State medical council register (test)"}, headers=ah)
    assert ok.status_code == 200 and ok.json()["verification_status"] == "verified"

    h = register(client)
    client.patch("/api/patients/me", json={"city": "Chennai"}, headers=h)
    cid = client.post("/api/consultations", json={}, headers=h).json()["id"]
    rec = client.post(f"/api/consultations/{cid}/messages", json={"content": "I've had a fever for three days"}, headers=h).json()["recommendation"]
    names = [d["full_name"] for d in rec["doctors"]]
    assert names[0] == "Dr. Registered Physician"            # verified first
    assert "Dr. Demo Example (fictional)" in names            # demo shown, labelled by status
    assert "Dr. Pending Check" not in names                   # unverified never shown to patients
    assert {d["verification_status"] for d in rec["doctors"]} == {"verified", "demo"}
    # patients cannot manage the directory
    assert client.post("/api/admin/doctors", json=_doctor(), headers=h).status_code == 403


def test_emergency_gets_no_routine_doctor_list(client):
    ah = _admin(client)
    client.post("/api/admin/doctors", json=_doctor(specialty_code="cardiology"), headers=ah)
    h = register(client)
    cid = client.post("/api/consultations", json={}, headers=h).json()["id"]
    turn = client.post(f"/api/consultations/{cid}/messages", json={"content": "Crushing chest pain spreading to my arm and sweating"}, headers=h).json()
    rec = turn["recommendation"]
    assert rec["urgency"] == "emergency" and rec["doctors"] == []
    assert "emergency" in rec["directory_note"].lower()
    assert turn["assistant_message"]["content"].startswith("⚠️ URGENT")
    # also available afterwards on the consultation record
    assert client.get(f"/api/consultations/{cid}/recommendation", headers=h).json()["urgency"] == "emergency"


def test_low_risk_cold_no_recommendation(client):
    h = register(client)
    cid = client.post("/api/consultations", json={}, headers=h).json()["id"]
    turn = client.post(f"/api/consultations/{cid}/messages", json={"content": "I have a cold"}, headers=h).json()
    assert turn["recommendation"] == {"needed": False}
