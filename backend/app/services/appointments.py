"""Appointment booking rules: doctor availability, booking, cancellation.

Every time is stored in UTC. Inputs from the browser carry their own UTC offset and are converted here.
"""
import logging
from datetime import date, datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import and_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Appointment, AppointmentSlot, Consultation, DoctorApplication, Patient, Role, User
from app.models._common import utcnow
from app.services.email import send_email

log = logging.getLogger("aira.appointments")

DURATIONS = (15, 20, 30, 45, 60)       # minutes a doctor can choose for one consultation
MAX_RANGE_HOURS = 12                    # one availability entry covers at most one working day
MAX_DAYS_AHEAD = 90                     # availability can be declared up to three months ahead


def as_utc(dt: datetime) -> datetime:
    """Database values from SQLite come back without a time zone; they were stored in UTC."""
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def iso(dt: datetime | None) -> str | None:
    return as_utc(dt).isoformat().replace("+00:00", "Z") if dt else None


def _input_time(dt: datetime, field: str) -> datetime:
    if dt.tzinfo is None:
        raise HTTPException(422, f"{field} must include a time zone offset")
    return dt.astimezone(timezone.utc)


# ---------- doctors that can receive appointments ----------

def bookable_doctor_query():
    """Doctor accounts that are active and whose credential application an administrator has APPROVED."""
    return (select(User, DoctorApplication).join(DoctorApplication, DoctorApplication.user_id == User.id)
            .where(User.role == Role.doctor, User.is_active.is_(True), DoctorApplication.status == "approved"))


def get_bookable_doctor(db: Session, doctor_id: int) -> tuple[User, DoctorApplication]:
    row = db.execute(bookable_doctor_query().where(User.id == doctor_id)).first()
    if row is None:
        raise HTTPException(404, "This doctor is not available for appointments")
    return row[0], row[1]


def doctor_card(db: Session, user: User, app: DoctorApplication) -> dict:
    now = utcnow()
    nxt = db.scalar(select(AppointmentSlot.starts_at).where(AppointmentSlot.doctor_id == user.id, AppointmentSlot.status == "open",
                                                            AppointmentSlot.starts_at > now).order_by(AppointmentSlot.starts_at).limit(1))
    return {
        "id": user.id, "full_name": user.full_name,
        "specialty_code": app.specialty.code if app.specialty else None, "specialty": app.specialty.name if app.specialty else None,
        "qualifications": app.qualifications, "hospital": app.hospital, "city": app.city, "years_experience": app.years_experience,
        "next_available": iso(nxt),
    }


def list_bookable_doctors(db: Session, specialty_code: str | None = None) -> list[dict]:
    cards = [doctor_card(db, u, a) for u, a in db.execute(bookable_doctor_query()).all()]
    if specialty_code:
        cards = [c for c in cards if c["specialty_code"] == specialty_code]
    # doctors with free times first, then by name
    return sorted(cards, key=lambda c: (c["next_available"] is None, c["next_available"] or "", c["full_name"]))


def open_slots(db: Session, doctor_id: int, days: int = 14) -> list[dict]:
    now = utcnow()
    q = (select(AppointmentSlot).where(AppointmentSlot.doctor_id == doctor_id, AppointmentSlot.status == "open",
                                       AppointmentSlot.starts_at > now, AppointmentSlot.starts_at < now + timedelta(days=days))
         .order_by(AppointmentSlot.starts_at))
    return [{"id": s.id, "starts_at": iso(s.starts_at), "ends_at": iso(s.ends_at)} for s in db.scalars(q).all()]


# ---------- booking ----------

def _notify(to: str, subject: str, body: str) -> None:
    try:
        send_email(to, subject, body)
    except Exception as e:  # a failed notification must never undo a booking
        log.warning("Appointment email to %s failed: %s", to, e)


def _when(dt: datetime) -> str:
    return as_utc(dt).strftime("%d %b %Y, %H:%M UTC")


def book(db: Session, patient: Patient, slot_id: int, reason: str | None, consultation_id: int | None, share_records: bool) -> Appointment:
    slot = db.get(AppointmentSlot, slot_id)
    if slot is None:
        raise HTTPException(404, "This time slot does not exist")
    doctor, _ = get_bookable_doctor(db, slot.doctor_id)
    if consultation_id is not None:
        c = db.get(Consultation, consultation_id)
        if c is None or c.patient_id != patient.id:
            raise HTTPException(404, "Consultation not found")
        if c.risk_level == "emergency":
            raise HTTPException(409, "This consultation found possible emergency warning signs. Do not wait for an appointment: "
                                     "call emergency services (112) or go to the nearest emergency department now.")
    now = utcnow()
    # claim the slot atomically: succeeds for exactly one request, even if two patients press "confirm" together
    claimed = db.execute(update(AppointmentSlot)
                         .where(AppointmentSlot.id == slot_id, AppointmentSlot.status == "open", AppointmentSlot.starts_at > now)
                         .values(status="booked").execution_options(synchronize_session=False)).rowcount
    if claimed != 1:
        db.rollback()
        raise HTTPException(409, "This time is no longer available. Please choose another time.")
    db.refresh(slot)
    appt = Appointment(slot_id=slot.id, patient_id=patient.id, doctor_id=doctor.id, consultation_id=consultation_id,
                       starts_at=slot.starts_at, ends_at=slot.ends_at, reason=(reason or "").strip()[:2000] or None,
                       share_records=bool(share_records), status="booked")
    db.add(appt)
    try:
        db.commit()
    except IntegrityError:  # second safety net: the UNIQUE slot_id constraint
        db.rollback()
        raise HTTPException(409, "This time is no longer available. Please choose another time.")
    db.refresh(appt)
    when = _when(appt.starts_at)
    _notify(patient.user.email, "Your AIRA appointment is confirmed",
            f"Hello {patient.user.full_name},\n\nYour appointment with {doctor_display(doctor)} is confirmed for {when}.\n\n"
            "You can view or cancel it under My Appointments in AIRA.\n\nIn an emergency, call 112.")
    _notify(doctor.email, "New appointment booked in AIRA",
            f"Hello {doctor_display(doctor)},\n\n{patient.user.full_name} booked an appointment with you for {when}.\n"
            f"Reason given: {appt.reason or '(none)'}\n\nOpen My Calendar in AIRA to see the details.")
    return appt


def doctor_display(user: User) -> str:
    name = (user.full_name or "").strip()
    low = name.lower()
    for prefix in ("dr. ", "dr "):
        if low.startswith(prefix):
            name = name[len(prefix):]
            break
    return f"Dr. {name}"


def cancel(db: Session, appt: Appointment, by: str, reason: str | None) -> Appointment:
    if appt.status != "booked":
        raise HTTPException(409, "Only booked appointments can be cancelled")
    if by == "patient" and as_utc(appt.starts_at) <= utcnow():
        raise HTTPException(409, "This appointment has already started and can no longer be cancelled online")
    slot = appt.slot
    appt.status, appt.cancelled_by, appt.cancelled_at = "cancelled", by, utcnow()
    appt.cancel_reason = (reason or "").strip()[:1000] or None
    appt.slot_id = None  # release the slot (keeps this appointment's own times as history)
    if slot is not None:
        # a patient's cancellation frees the time for others; a doctor's means they are unavailable then
        # (the doctor can reopen it in My Calendar). Past times are never reopened.
        slot.status = "open" if by == "patient" and as_utc(slot.starts_at) > utcnow() else "blocked"
    db.commit()
    when = _when(appt.starts_at)
    doctor = appt.doctor
    if by == "patient":
        _notify(doctor.email, "An AIRA appointment was cancelled",
                f"Hello {doctor_display(doctor)},\n\n{appt.patient.user.full_name} cancelled the appointment on {when}."
                f"{' Reason: ' + appt.cancel_reason if appt.cancel_reason else ''}\n\nThe time is open for booking again.")
    else:
        _notify(appt.patient.user.email, "Your AIRA appointment was cancelled",
                f"Hello {appt.patient.user.full_name},\n\n{doctor_display(doctor)} cancelled your appointment on {when}."
                f"{' Reason: ' + appt.cancel_reason if appt.cancel_reason else ''}\n\nYou can book another time under Book Appointment in AIRA.")
    return appt


# ---------- doctor availability ----------

def add_availability(db: Session, doctor: User, start: datetime, end: datetime, duration: int) -> dict:
    start, end = _input_time(start, "start"), _input_time(end, "end")
    if duration not in DURATIONS:
        raise HTTPException(422, f"Consultation length must be one of {', '.join(map(str, DURATIONS))} minutes")
    if end <= start:
        raise HTTPException(422, "The end time must be after the start time")
    if end - start > timedelta(hours=MAX_RANGE_HOURS):
        raise HTTPException(422, f"Add at most {MAX_RANGE_HOURS} hours at a time")
    now = utcnow()
    if end <= now:
        raise HTTPException(422, "This time is in the past")
    if start > now + timedelta(days=MAX_DAYS_AHEAD):
        raise HTTPException(422, f"Availability can be added up to {MAX_DAYS_AHEAD} days ahead")
    existing = db.scalars(select(AppointmentSlot).where(AppointmentSlot.doctor_id == doctor.id, AppointmentSlot.starts_at < end,
                                                        AppointmentSlot.ends_at > start)).all()
    taken = [(as_utc(s.starts_at), as_utc(s.ends_at)) for s in existing]
    created = skipped = 0
    t, step = start, timedelta(minutes=duration)
    while t + step <= end:
        if t <= now or any(a < t + step and b > t for a, b in taken):  # past, or overlaps a slot that already exists
            skipped += 1
        else:
            db.add(AppointmentSlot(doctor_id=doctor.id, starts_at=t, ends_at=t + step, status="open"))
            taken.append((t, t + step))
            created += 1
        t += step
    if created == 0 and skipped == 0:
        raise HTTPException(422, f"The period is shorter than one {duration}-minute consultation")
    db.commit()
    return {"created": created, "skipped": skipped}


def block_period(db: Session, doctor: User, start: datetime, end: datetime) -> dict:
    start, end = _input_time(start, "start"), _input_time(end, "end")
    if end <= start:
        raise HTTPException(422, "The end time must be after the start time")
    n = db.execute(update(AppointmentSlot).where(and_(AppointmentSlot.doctor_id == doctor.id, AppointmentSlot.status == "open",
                                                      AppointmentSlot.starts_at < end, AppointmentSlot.ends_at > start))
                   .values(status="blocked").execution_options(synchronize_session=False)).rowcount
    booked = db.scalar(select(AppointmentSlot.id).where(AppointmentSlot.doctor_id == doctor.id, AppointmentSlot.status == "booked",
                                                        AppointmentSlot.starts_at < end, AppointmentSlot.ends_at > start).limit(1))
    db.commit()
    return {"blocked": n, "booked_in_period": booked is not None}


def own_slot(db: Session, doctor: User, slot_id: int) -> AppointmentSlot:
    s = db.get(AppointmentSlot, slot_id)
    if s is None or s.doctor_id != doctor.id:
        raise HTTPException(404, "Slot not found")
    return s


def set_slot_status(db: Session, doctor: User, slot_id: int, status: str) -> AppointmentSlot:
    s = own_slot(db, doctor, slot_id)
    if status not in ("open", "blocked"):
        raise HTTPException(422, "Status must be open or blocked")
    if s.status == "booked":
        raise HTTPException(409, "This time is booked. Cancel the appointment first.")
    if status == "open" and as_utc(s.starts_at) <= utcnow():
        raise HTTPException(409, "This time is in the past")
    s.status = status
    db.commit()
    return s


def delete_slot(db: Session, doctor: User, slot_id: int) -> None:
    s = own_slot(db, doctor, slot_id)
    if s.status == "booked":
        raise HTTPException(409, "This time is booked. Cancel the appointment first.")
    db.delete(s)
    db.commit()


# ---------- views ----------

def appointment_out(a: Appointment, viewer: str) -> dict:
    now = utcnow()
    app = a.doctor.doctor_application
    out = {
        "id": a.id, "status": a.status, "starts_at": iso(a.starts_at), "ends_at": iso(a.ends_at),
        "upcoming": a.status == "booked" and as_utc(a.starts_at) > now,
        "reason": a.reason, "share_records": a.share_records, "consultation_id": a.consultation_id,
        "consultation_title": a.consultation.title if a.consultation else None,
        "cancelled_by": a.cancelled_by, "cancel_reason": a.cancel_reason, "cancelled_at": iso(a.cancelled_at),
        "created_at": iso(a.created_at),
        "doctor": {"id": a.doctor.id, "full_name": a.doctor.full_name,
                   "specialty": app.specialty.name if app and app.specialty else None,
                   "hospital": app.hospital if app else None, "city": app.city if app else None},
    }
    # Doctor-authored notes. The patient sees the assessment and follow-up only once the doctor has completed the
    # appointment (before that they may be drafts); private clinical observations are never sent to the patient.
    shared_notes = viewer == "doctor" or a.status == "completed"
    out.update({
        "doctor_assessment": a.doctor_assessment if shared_notes else None,
        "follow_up_instructions": a.follow_up_instructions if shared_notes else None,
        "follow_up_date": a.follow_up_date.isoformat() if shared_notes and a.follow_up_date else None,
        "completed_at": iso(a.completed_at),
    })
    if viewer == "doctor":
        p = a.patient
        out["patient"] = {"id": p.id, "full_name": p.user.full_name, "age": p.age, "gender": p.gender}
        out["clinical_observations"] = a.clinical_observations
        out["notes_updated_at"] = iso(a.notes_updated_at)
    return out


# ---------- doctor workspace ----------

def records_access(a: Appointment) -> str | None:
    """Why this doctor may see the patient's AIRA records: 'appointment' (ticked when booking), 'general' (profile consent) or None."""
    if a.share_records and a.status != "cancelled":
        return "appointment"
    if a.patient.consent_share_with_doctors:
        return "general"
    return None


def workspace(db: Session, a: Appointment) -> dict:
    """Everything a doctor needs for one appointment. Records are included only where the patient's consent allows."""
    from app.api.consultations import detail_out, summary_out
    from app.api.history import build_history
    from app.api.patients import patient_out
    from app.api.reports import report_out

    basis = records_access(a)
    out = {"appointment": appointment_out(a, "doctor"), "records_access": basis,
           "profile": None, "history": None, "consultation": None, "previous_consultations": [], "reports": []}
    if basis is None:
        return out
    p = a.patient
    out["profile"] = patient_out(p).model_dump(mode="json")
    out["history"] = build_history(p).model_dump(mode="json")
    if a.consultation is not None:
        out["consultation"] = detail_out(a.consultation, db).model_dump(mode="json")
    others = db.scalars(select(Consultation).where(Consultation.patient_id == p.id, Consultation.id != (a.consultation_id or 0))
                        .order_by(Consultation.started_at.desc()).limit(5)).all()
    out["previous_consultations"] = [summary_out(c, db).model_dump(mode="json") for c in others]
    out["reports"] = [report_out(r).model_dump(mode="json") for r in p.reports]
    return out


def _clean(v: str | None, limit: int = 5000) -> str | None:
    return (v or "").strip()[:limit] or None


def save_notes(db: Session, a: Appointment, observations: str | None, assessment: str | None, instructions: str | None,
               follow_up: date | None) -> Appointment:
    if a.status == "cancelled":
        raise HTTPException(409, "Notes cannot be added to a cancelled appointment")
    a.clinical_observations, a.doctor_assessment = _clean(observations), _clean(assessment)
    a.follow_up_instructions, a.follow_up_date = _clean(instructions), follow_up
    a.notes_updated_at = utcnow()
    db.commit()
    return a


def complete(db: Session, a: Appointment) -> Appointment:
    if a.status != "booked":
        raise HTTPException(409, "Only booked appointments can be completed")
    a.status, a.completed_at = "completed", utcnow()
    db.commit()
    _notify(a.patient.user.email, "Your appointment notes are available in AIRA",
            f"Hello {a.patient.user.full_name},\n\n{doctor_display(a.doctor)} has completed your appointment of {_when(a.starts_at)}.\n"
            "Their assessment and any follow-up instructions are under My Appointments in AIRA.")
    return a


def calendar(db: Session, doctor: User, start: datetime, end: datetime) -> dict:
    start, end = _input_time(start, "from"), _input_time(end, "to")
    if end <= start or end - start > timedelta(days=42):
        raise HTTPException(422, "Choose a period of up to six weeks")
    slots = db.scalars(select(AppointmentSlot).where(AppointmentSlot.doctor_id == doctor.id, AppointmentSlot.starts_at >= start,
                                                     AppointmentSlot.starts_at < end).order_by(AppointmentSlot.starts_at)).all()
    appts = db.scalars(select(Appointment).where(Appointment.doctor_id == doctor.id, Appointment.starts_at >= start,
                                                 Appointment.starts_at < end).order_by(Appointment.starts_at)).all()
    by_slot = {a.slot_id: a for a in appts if a.slot_id is not None}
    return {
        "slots": [{"id": s.id, "starts_at": iso(s.starts_at), "ends_at": iso(s.ends_at), "status": s.status,
                   "appointment_id": by_slot[s.id].id if s.id in by_slot else None,
                   "patient_name": by_slot[s.id].patient.user.full_name if s.id in by_slot else None} for s in slots],
        "appointments": [appointment_out(a, "doctor") for a in appts],
    }
