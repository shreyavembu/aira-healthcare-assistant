"""Medical-history integrity: no duplicate medicines/conditions/allergies, questions are not treated as use,
past medicines stay distinguishable, conflicting doses are flagged (never merged), allergy reasoning guard."""
import json

import pytest

from app.ai.pipeline import _drop_unrelated_allergy_claims
from app.services.history_extraction import clean_medication, condition_key, drug_key, medication_status, same_drug
from tests.conftest import register


def _script(monkeypatch, fake_llm, medications=None, conditions=None, allergies=None):
    """Make the fake LLM 'extract' the given items on every turn."""
    def chat(messages, json_schema=None, temperature=None):
        fake_llm.calls.append(messages)
        return json.dumps({"intent": "symptom_report", "language": "en", "reply": "Thank you.", "follow_up_questions": [], "needs_more_info": True,
                           "extracted": {"symptoms": [], "conditions": conditions or [], "medications": medications or [], "allergies": allergies or []},
                           "assessment": {"provided": False, "risk_level": "low"}, "summary": "s", "title": "t"})
    monkeypatch.setattr(fake_llm, "chat", chat)


def _send(client, h, text):
    cid = client.post("/api/consultations", json={}, headers=h).json()["id"]
    r = client.post(f"/api/consultations/{cid}/messages", json={"content": text}, headers=h)
    assert r.status_code == 200, r.text
    return r.json()["assistant_message"]["meta"]["history_updates"]


def _meds(client, h):
    return client.get("/api/history", headers=h).json()["medications"]


# ---- pure functions -------------------------------------------------------------------------
def test_drug_matching_ignores_dose_form_and_frequency():
    assert drug_key("Budesonide inhaler 200 mcg twice daily") == "budesonide"
    assert same_drug("Budesonide inhaler 200 mcg twice daily", "Budesonide inhaler")
    assert same_drug("Salbutamol (Asthalin) inhaler", "salbutamol")
    assert not same_drug("Cetirizine", "Budesonide inhaler")
    assert clean_medication("Budesonide inhaler 200 mcg twice daily", "twice daily", None) == ("Budesonide inhaler", "200 mcg twice daily", None)


@pytest.mark.parametrize("text,drug,expected", [
    ("I already use budesonide and salbutamol inhalers.", "budesonide", "current"),
    ("I am on metformin 500 mg twice daily.", "metformin", "current"),
    ("Can I take cetirizine for my sneezing?", "cetirizine", None),          # a question is not use
    ("Should I start taking ibuprofen?", "ibuprofen", None),
    ("I don't take any metformin.", "metformin", None),                     # negated
    ("My doctor mentioned amlodipine.", "amlodipine", None),                # mentioned, not taken
    ("I stopped taking metformin last year.", "metformin", "past"),
    ("I used to use a salbutamol inhaler.", "salbutamol", "past"),
])
def test_medication_status_from_patient_words(text, drug, expected):
    assert medication_status(drug, text) == expected


def test_condition_key_merges_variants():
    assert condition_key("Asthma (chronic)") == condition_key("asthmatic") == condition_key("Asthma")
    assert condition_key("High blood pressure") == condition_key("Hypertension")


def test_unrelated_allergy_claim_removed_related_one_kept():
    bad = "An antihistamine could help. As you're allergic to penicillin, make sure the antihistamine isn't related to that allergy."
    assert _drop_unrelated_allergy_claims(bad, ["penicillin"]) == "An antihistamine could help."
    good = "Because of your penicillin allergy, avoid amoxicillin."
    assert _drop_unrelated_allergy_claims(good, ["penicillin"]) == good


# ---- through the pipeline -------------------------------------------------------------------
def test_recorded_medicine_is_not_inserted_again(client, fake_llm, monkeypatch):
    """Regression: 'Budesonide inhaler 200 mcg twice daily' was saved next to the recorded 'Budesonide inhaler'."""
    h = register(client, "dup1@example.com")
    client.post("/api/history/medications", headers=h, json={"name": "Budesonide inhaler", "dosage": "200 mcg", "frequency": "twice daily"})
    _script(monkeypatch, fake_llm, medications=[{"name": "Budesonide inhaler 200 mcg twice daily", "dosage": "twice daily"}])
    updates = _send(client, h, "I already use budesonide and salbutamol inhalers. Can I take an antihistamine with them?")
    assert [m["name"] for m in _meds(client, h)] == ["Budesonide inhaler"]
    assert not [u for u in updates if u["type"] == "medication"]


def test_question_about_a_medicine_is_not_saved(client, fake_llm, monkeypatch):
    h = register(client, "dup2@example.com")
    _script(monkeypatch, fake_llm, medications=[{"name": "Cetirizine"}])
    _send(client, h, "Can I take cetirizine for my sneezing?")
    assert _meds(client, h) == []


def test_new_current_and_past_medicines_are_distinguished(client, fake_llm, monkeypatch):
    h = register(client, "dup3@example.com")
    _script(monkeypatch, fake_llm, medications=[{"name": "Metformin 500 mg"}, {"name": "Amlodipine"}])
    _send(client, h, "I am on metformin 500 mg. I stopped taking amlodipine last year.")
    meds = {m["name"]: m for m in _meds(client, h)}
    assert meds["Metformin"]["active"] is True and meds["Metformin"]["dosage"] == "500 mg" and meds["Metformin"]["source"] == "conversation"
    assert meds["Amlodipine"]["active"] is False


def test_conflicting_dose_and_stopped_medicine_are_flagged_not_changed(client, fake_llm, monkeypatch):
    h = register(client, "dup4@example.com")
    client.post("/api/history/medications", headers=h, json={"name": "Metformin", "dosage": "500 mg", "frequency": "twice daily"})
    _script(monkeypatch, fake_llm, medications=[{"name": "Metformin", "dosage": "1000 mg"}])
    updates = _send(client, h, "I take metformin 1000 mg now.")
    assert [u["type"] for u in updates] == ["review"] and "500 mg" in updates[0]["note"]
    _script(monkeypatch, fake_llm, medications=[{"name": "Metformin"}])
    updates = _send(client, h, "I stopped taking metformin.")
    assert [u["type"] for u in updates] == ["review"]
    meds = _meds(client, h)
    assert len(meds) == 1 and meds[0]["dosage"] == "500 mg" and meds[0]["active"] is True  # record unchanged


def test_condition_and_allergy_variants_not_duplicated(client, fake_llm, monkeypatch):
    h = register(client, "dup5@example.com")
    client.post("/api/history/conditions", headers=h, json={"name": "Asthma", "status": "chronic"})
    client.post("/api/history/allergies", headers=h, json={"substance": "Penicillin"})
    _script(monkeypatch, fake_llm, conditions=[{"name": "asthma (chronic)"}], allergies=[{"substance": "penicillins"}])
    _send(client, h, "I have asthma and I am allergic to penicillin.")
    hist = client.get("/api/history", headers=h).json()
    assert len(hist["conditions"]) == 1 and len(hist["allergies"]) == 1


def test_existing_duplicates_are_marked_not_deleted(client, fake_llm):
    """Rows created before the fix stay in the database; the API marks the repeat so the UI can collapse it."""
    from app.database import SessionLocal
    from app.models import Medication, Patient, User

    h = register(client, "dup6@example.com")
    client.post("/api/history/medications", headers=h, json={"name": "Salbutamol inhaler", "dosage": "100 mcg"})
    with SessionLocal() as db:
        pid = db.query(Patient).join(User).filter(User.email == "dup6@example.com").one().id
        db.add(Medication(patient_id=pid, name="Salbutamol inhaler 100 mcg 2 puffs as needed", dosage="2 puffs as needed", source="conversation", active=True))
        db.commit()
    meds = _meds(client, h)
    assert len(meds) == 2
    manual = next(m for m in meds if m["source"] == "patient")
    dup = next(m for m in meds if m["source"] == "conversation")
    assert manual["duplicate_of"] is None and dup["duplicate_of"] == manual["id"]
