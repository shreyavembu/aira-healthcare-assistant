"""Appointment booking: availability, booking rules, double-booking prevention and access control."""
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.database import SessionLocal
from app.models import Appointment, AppointmentSlot
from app.services.email import console_outbox
from tests.conftest import register
from tests.doctor_helpers import set_status, verified_doctor
from tests.test_doctors import _admin


def at(days: int, hour: int, minute: int = 0) -> str:
    """An ISO time `days` from today at hour:minute UTC."""
    d = (datetime.now(timezone.utc) + timedelta(days=days)).replace(hour=hour, minute=minute, second=0, microsecond=0)
    return d.isoformat()


@pytest.fixture()
def clinic(client):
    """An approved doctor with two open hours tomorrow, a pending doctor, and two patients."""
    doc, doc_app = verified_doctor(client, "dr.asha@example.com", full_name="Dr. Asha Rao", registration_number="KMC/2010/111")
    set_status(doc_app, "approved")
    pending, _ = verified_doctor(client, "dr.pending@example.com", full_name="Dr. Pending", registration_number="KMC/2010/222")
    r = client.post("/api/doctor/availability", json={"start": at(1, 9), "end": at(1, 11), "duration_minutes": 30}, headers=doc)
    assert r.status_code == 201, r.text
    assert r.json() == {"created": 4, "skipped": 0}
    p1 = register(client, "p1@example.com")
    p2 = register(client, "p2@example.com")
    doctors = client.get("/api/appointments/doctors", headers=p1).json()
    doctor_id = next(d["id"] for d in doctors if d["full_name"] == "Dr. Asha Rao")
    slots = client.get(f"/api/appointments/doctors/{doctor_id}", headers=p1).json()["slots"]
    return {"c": client, "doc": doc, "pending": pending, "p1": p1, "p2": p2, "doctor_id": doctor_id, "slots": slots}


def book(w, who="p1", slot=0, **extra):
    return w["c"].post("/api/appointments", json={"slot_id": w["slots"][slot]["id"], "reason": "Follow-up on cough", **extra}, headers=w[who])


def test_doctor_adds_availability_and_overlaps_are_skipped(clinic):
    c, doc = clinic["c"], clinic["doc"]
    assert len(clinic["slots"]) == 4
    r = c.post("/api/doctor/availability", json={"start": at(1, 10), "end": at(1, 12), "duration_minutes": 30}, headers=doc)
    assert r.json() == {"created": 2, "skipped": 2}  # 10:00 and 10:30 already exist
    for bad in [{"start": at(1, 12), "end": at(1, 11)}, {"start": at(1, 9), "end": at(1, 23)},
                {"start": at(-2, 9), "end": at(-2, 10)}, {"start": at(2, 9), "end": at(2, 10), "duration_minutes": 25}]:
        assert c.post("/api/doctor/availability", json={"duration_minutes": 30, **bad}, headers=doc).status_code == 422, bad
    naive = {"start": "2030-01-01T09:00:00", "end": "2030-01-01T10:00:00", "duration_minutes": 30}
    assert c.post("/api/doctor/availability", json=naive, headers=doc).status_code == 422  # time zone required


def test_only_approved_doctors_are_bookable(clinic):
    c, p1 = clinic["c"], clinic["p1"]
    names = [d["full_name"] for d in c.get("/api/appointments/doctors", headers=p1).json()]
    assert "Dr. Asha Rao" in names and "Dr. Pending" not in names
    with SessionLocal() as db:
        from app.models import User
        pending_id = db.scalar(select(User.id).where(User.email == "dr.pending@example.com"))
    assert c.get(f"/api/appointments/doctors/{pending_id}", headers=p1).status_code == 404
    # an unapproved doctor cannot declare availability at all
    r = c.post("/api/doctor/availability", json={"start": at(1, 9), "end": at(1, 10)}, headers=clinic["pending"])
    assert r.status_code == 403


def test_booking_and_calendar(clinic):
    c = clinic["c"]
    r = book(clinic, share_records=True)
    assert r.status_code == 201, r.text
    a = r.json()
    assert a["status"] == "booked" and a["upcoming"] and a["share_records"] and a["doctor"]["full_name"] == "Dr. Asha Rao"
    mine = c.get("/api/appointments", headers=clinic["p1"]).json()
    assert [x["id"] for x in mine] == [a["id"]]
    cal = c.get("/api/doctor/calendar", params={"from": at(0, 0), "to": at(3, 0)}, headers=clinic["doc"]).json()
    booked = [s for s in cal["slots"] if s["status"] == "booked"]
    assert len(booked) == 1 and booked[0]["patient_name"] == "Test Patient"
    assert cal["appointments"][0]["reason"] == "Follow-up on cough"
    # the booked time is no longer offered to anyone
    open_ids = [s["id"] for s in c.get(f"/api/appointments/doctors/{clinic['doctor_id']}", headers=clinic["p2"]).json()["slots"]]
    assert clinic["slots"][0]["id"] not in open_ids
    subjects = [(m.to, m.subject) for m in console_outbox]
    assert ("p1@example.com", "Your AIRA appointment is confirmed") in subjects
    assert ("dr.asha@example.com", "New appointment booked in AIRA") in subjects


def test_second_patient_cannot_book_the_same_slot(clinic):
    assert book(clinic).status_code == 201
    r = book(clinic, who="p2")
    assert r.status_code == 409 and "no longer available" in r.json()["detail"]
    with SessionLocal() as db:
        assert db.query(Appointment).count() == 1


def test_database_rejects_two_bookings_for_one_slot(clinic):
    """Second safety net: even code that skipped the booking rules could not attach two appointments to one slot."""
    assert book(clinic).status_code == 201
    with SessionLocal() as db:
        first = db.scalars(select(Appointment)).one()
        db.add(Appointment(slot_id=first.slot_id, patient_id=first.patient_id, doctor_id=first.doctor_id,
                           starts_at=first.starts_at, ends_at=first.ends_at, status="booked", share_records=False))
        with pytest.raises(IntegrityError):
            db.commit()


def test_cannot_book_outside_declared_availability(clinic):
    c, doc, p1 = clinic["c"], clinic["doc"], clinic["p1"]
    assert c.post("/api/appointments", json={"slot_id": 99999}, headers=p1).status_code == 404
    slot = clinic["slots"][1]["id"]
    assert c.patch(f"/api/doctor/slots/{slot}", json={"status": "blocked"}, headers=doc).status_code == 200
    assert book(clinic, slot=1).status_code == 409  # blocked by the doctor
    with SessionLocal() as db:  # a slot whose time has passed
        s = db.get(AppointmentSlot, clinic["slots"][2]["id"])
        s.starts_at = datetime.now(timezone.utc) - timedelta(hours=1)
        db.commit()
    assert book(clinic, slot=2).status_code == 409


def test_patients_and_doctors_see_only_their_own_appointments(clinic):
    c = clinic["c"]
    aid = book(clinic).json()["id"]
    assert c.post(f"/api/appointments/{aid}/cancel", json={}, headers=clinic["p2"]).status_code == 404
    assert c.get("/api/appointments", headers=clinic["p2"]).json() == []
    other, other_app = verified_doctor(c, "dr.other@example.com", full_name="Dr. Other", registration_number="KMC/2010/333")
    set_status(other_app, "approved")
    assert c.get(f"/api/doctor/appointments/{aid}", headers=other).status_code == 404
    assert c.post(f"/api/doctor/appointments/{aid}/cancel", json={}, headers=other).status_code == 404
    assert c.get("/api/doctor/appointments", headers=other).json() == []
    assert c.get(f"/api/doctor/appointments/{aid}", headers=clinic["doc"]).status_code == 200
    # patients and admins have no calendar; doctors cannot book as patients
    assert c.get("/api/doctor/calendar", params={"from": at(0, 0), "to": at(2, 0)}, headers=clinic["p1"]).status_code == 403
    assert c.get("/api/doctor/calendar", params={"from": at(0, 0), "to": at(2, 0)}, headers=_admin(c)).status_code == 403
    assert c.post("/api/appointments", json={"slot_id": clinic["slots"][1]["id"]}, headers=clinic["doc"]).status_code == 403


def test_patient_cancellation_reopens_the_slot(clinic):
    c = clinic["c"]
    aid = book(clinic).json()["id"]
    r = c.post(f"/api/appointments/{aid}/cancel", json={"reason": "Feeling better"}, headers=clinic["p1"])
    assert r.status_code == 200 and r.json()["status"] == "cancelled" and r.json()["cancelled_by"] == "patient"
    assert c.post(f"/api/appointments/{aid}/cancel", json={}, headers=clinic["p1"]).status_code == 409
    assert book(clinic, who="p2").status_code == 201  # the same time can now be booked by someone else
    statuses = {a["status"] for a in c.get("/api/doctor/appointments", headers=clinic["doc"]).json()}
    assert statuses == {"cancelled", "booked"}


def test_doctor_cancellation_blocks_the_slot_and_notifies_the_patient(clinic):
    c = clinic["c"]
    aid = book(clinic).json()["id"]
    r = c.post(f"/api/doctor/appointments/{aid}/cancel", json={"reason": "Called away to theatre"}, headers=clinic["doc"])
    assert r.status_code == 200 and r.json()["cancelled_by"] == "doctor"
    assert ("p1@example.com", "Your AIRA appointment was cancelled") in [(m.to, m.subject) for m in console_outbox]
    cal = c.get("/api/doctor/calendar", params={"from": at(0, 0), "to": at(3, 0)}, headers=clinic["doc"]).json()
    assert next(s for s in cal["slots"] if s["id"] == clinic["slots"][0]["id"])["status"] == "blocked"
    assert c.patch(f"/api/doctor/slots/{clinic['slots'][0]['id']}", json={"status": "open"}, headers=clinic["doc"]).status_code == 200


def test_block_period_and_slot_management(clinic):
    c, doc = clinic["c"], clinic["doc"]
    assert book(clinic).status_code == 201
    r = c.post("/api/doctor/availability/block", json={"start": at(1, 9), "end": at(1, 10)}, headers=doc)
    assert r.json() == {"blocked": 1, "booked_in_period": True}  # 9:30 blocked; the booked 9:00 is untouched
    booked_slot = clinic["slots"][0]["id"]
    assert c.delete(f"/api/doctor/slots/{booked_slot}", headers=doc).status_code == 409
    assert c.patch(f"/api/doctor/slots/{booked_slot}", json={"status": "blocked"}, headers=doc).status_code == 409
    assert c.delete(f"/api/doctor/slots/{clinic['slots'][3]['id']}", headers=doc).status_code == 204
    assert c.delete(f"/api/doctor/slots/{clinic['slots'][3]['id']}", headers=doc).status_code == 404


def test_emergency_consultation_cannot_be_turned_into_a_routine_booking(clinic):
    c, p1 = clinic["c"], clinic["p1"]
    cid = c.post("/api/consultations", json={}, headers=p1).json()["id"]
    r = c.post(f"/api/consultations/{cid}/messages", json={"content": "I have crushing chest pain spreading to my left arm and I'm sweating"}, headers=p1)
    assert r.status_code == 200
    r = book(clinic, consultation_id=cid)
    assert r.status_code == 409 and "112" in r.json()["detail"]
    other_cid = c.post("/api/consultations", json={}, headers=clinic["p2"]).json()["id"]
    assert book(clinic, consultation_id=other_cid).status_code == 404  # someone else's consultation


def test_suspended_doctor_stops_receiving_appointments(clinic):
    with SessionLocal() as db:
        from app.models import DoctorApplication, User
        app_id = db.scalar(select(DoctorApplication.id).join(User, User.id == DoctorApplication.user_id).where(User.email == "dr.asha@example.com"))
    set_status(app_id, "suspended")
    assert book(clinic).status_code == 404
    assert clinic["c"].get("/api/appointments/doctors", headers=clinic["p1"]).json() == []


# ---------- doctor workspace, clinical notes and completion ----------

NOTES = {"clinical_observations": "Mild pharyngeal erythema; chest clear. PRIVATE.", "doctor_assessment": "Likely viral sore throat.",
         "follow_up_instructions": "Warm fluids and rest. Return if fever lasts beyond 3 days.", "follow_up_date": None}


def _consultation(c, headers, text="I have a cough for 3 days"):
    cid = c.post("/api/consultations", json={}, headers=headers).json()["id"]
    assert c.post(f"/api/consultations/{cid}/messages", json={"content": text}, headers=headers).status_code == 200
    return cid


def test_workspace_shows_records_only_with_consent(clinic):
    c, doc = clinic["c"], clinic["doc"]
    cid = _consultation(c, clinic["p1"])
    shared = book(clinic, slot=0, consultation_id=cid, share_records=True).json()["id"]
    private = book(clinic, who="p2", slot=1).json()["id"]

    w = c.get(f"/api/doctor/appointments/{shared}/workspace", headers=doc).json()
    assert w["records_access"] == "appointment"
    assert w["consultation"]["id"] == cid and w["consultation"]["assessments"]  # the AI-generated consultation, labelled separately
    assert w["profile"] is not None and w["history"] is not None
    # appointment-specific consent also opens the patient's record through the normal record endpoint
    pid = w["appointment"]["patient"]["id"]
    assert c.get(f"/api/doctor/patients/{pid}", headers=doc).status_code == 200

    w = c.get(f"/api/doctor/appointments/{private}/workspace", headers=doc).json()
    assert w["records_access"] is None
    assert w["consultation"] is None and w["profile"] is None and w["reports"] == [] and w["previous_consultations"] == []
    assert w["appointment"]["reason"] == "Follow-up on cough"
    assert c.get(f"/api/doctor/patients/{w['appointment']['patient']['id']}", headers=doc).status_code == 403


def test_sharing_ends_when_the_appointment_is_cancelled(clinic):
    c, doc = clinic["c"], clinic["doc"]
    aid = book(clinic, share_records=True).json()["id"]
    pid = c.get(f"/api/doctor/appointments/{aid}", headers=doc).json()["patient"]["id"]
    assert c.get(f"/api/doctor/patients/{pid}", headers=doc).status_code == 200
    c.post(f"/api/appointments/{aid}/cancel", json={}, headers=clinic["p1"])
    assert c.get(f"/api/doctor/patients/{pid}", headers=doc).status_code == 403
    assert c.get(f"/api/doctor/appointments/{aid}/workspace", headers=doc).json()["records_access"] is None


def test_general_consent_also_opens_the_workspace(clinic):
    c = clinic["c"]
    p3 = register(c, "p3@example.com", consent_share_with_doctors=True)
    r = c.post("/api/appointments", json={"slot_id": clinic["slots"][2]["id"]}, headers=p3)
    w = c.get(f"/api/doctor/appointments/{r.json()['id']}/workspace", headers=clinic["doc"]).json()
    assert w["records_access"] == "general" and w["profile"] is not None


def test_notes_completion_and_what_the_patient_sees(clinic):
    c, doc, p1 = clinic["c"], clinic["doc"], clinic["p1"]
    aid = book(clinic, share_records=True).json()["id"]
    follow_up = (datetime.now(timezone.utc) + timedelta(days=10)).date().isoformat()
    r = c.put(f"/api/doctor/appointments/{aid}/notes", json={**NOTES, "follow_up_date": follow_up}, headers=doc)
    assert r.status_code == 200 and r.json()["clinical_observations"].endswith("PRIVATE.")

    # drafts are not shown to the patient before the appointment is completed
    mine = c.get("/api/appointments", headers=p1).json()[0]
    assert mine["doctor_assessment"] is None and mine["follow_up_instructions"] is None

    r = c.post(f"/api/doctor/appointments/{aid}/complete", headers=doc)
    assert r.status_code == 200 and r.json()["status"] == "completed" and r.json()["completed_at"]
    assert c.post(f"/api/doctor/appointments/{aid}/complete", headers=doc).status_code == 409
    assert c.post(f"/api/doctor/appointments/{aid}/cancel", json={}, headers=doc).status_code == 409

    mine = c.get("/api/appointments", headers=p1).json()[0]
    assert mine["status"] == "completed" and not mine["upcoming"]
    assert mine["doctor_assessment"] == NOTES["doctor_assessment"]
    assert mine["follow_up_instructions"] == NOTES["follow_up_instructions"] and mine["follow_up_date"] == follow_up
    # the private clinical observations never reach the patient, in any field
    assert "clinical_observations" not in mine and "PRIVATE" not in str(c.get("/api/appointments", headers=p1).json())
    assert ("p1@example.com", "Your appointment notes are available in AIRA") in [(m.to, m.subject) for m in console_outbox]

    # the doctor can still amend notes after completion
    r = c.put(f"/api/doctor/appointments/{aid}/notes", json={**NOTES, "doctor_assessment": "Viral pharyngitis."}, headers=doc)
    assert r.status_code == 200
    assert c.get("/api/appointments", headers=p1).json()[0]["doctor_assessment"] == "Viral pharyngitis."


def test_notes_rules_and_ownership(clinic):
    c, doc = clinic["c"], clinic["doc"]
    aid = book(clinic).json()["id"]
    other, other_app = verified_doctor(c, "dr.other2@example.com", full_name="Dr. Other", registration_number="KMC/2010/444")
    set_status(other_app, "approved")
    assert c.put(f"/api/doctor/appointments/{aid}/notes", json=NOTES, headers=other).status_code == 404
    assert c.post(f"/api/doctor/appointments/{aid}/complete", headers=other).status_code == 404
    assert c.get(f"/api/doctor/appointments/{aid}/workspace", headers=other).status_code == 404
    assert c.put(f"/api/doctor/appointments/{aid}/notes", json=NOTES, headers=clinic["p1"]).status_code == 403
    c.post(f"/api/appointments/{aid}/cancel", json={}, headers=clinic["p1"])
    assert c.put(f"/api/doctor/appointments/{aid}/notes", json=NOTES, headers=doc).status_code == 409
    assert c.post(f"/api/doctor/appointments/{aid}/complete", headers=doc).status_code == 409


def test_admin_sees_appointment_counts(clinic):
    c = clinic["c"]
    book(clinic)
    counts = c.get("/api/analytics/system", headers=_admin(c)).json()["appointments"]
    assert counts == {"booked": 1}
