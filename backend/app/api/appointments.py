"""Appointment booking API.

Patients:  /api/appointments/...         browse approved doctors, see open times, book, list and cancel their own appointments
Doctors:   /api/doctor/calendar, /api/doctor/availability, /api/doctor/slots/..., /api/doctor/appointments/...
           (approved doctors only; each doctor sees and changes only their own calendar)
"""
from datetime import date, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.deps import ensure_clinical_access, get_current_patient, get_current_user
from app.database import get_db
from app.models import Appointment, Patient, Role, User
from app.services import appointments as svc
from app.services.audit import audit

router = APIRouter(prefix="/appointments", tags=["appointments"])
doctor_router = APIRouter(prefix="/doctor", tags=["doctor calendar"])


def require_approved_doctor(user: User = Depends(get_current_user)) -> User:
    """Calendars belong to doctors whose credentials an administrator has approved."""
    if user.role != Role.doctor:
        raise HTTPException(403, "Only doctor accounts have a calendar")
    ensure_clinical_access(user)
    return user


class BookIn(BaseModel):
    slot_id: int
    reason: str | None = Field(default=None, max_length=2000)
    consultation_id: int | None = None
    share_records: bool = False


class CancelIn(BaseModel):
    reason: str | None = Field(default=None, max_length=1000)


class AvailabilityIn(BaseModel):
    start: datetime
    end: datetime
    duration_minutes: int = 30


class PeriodIn(BaseModel):
    start: datetime
    end: datetime


class SlotStatusIn(BaseModel):
    status: str


class NotesIn(BaseModel):
    clinical_observations: str | None = Field(default=None, max_length=5000)
    doctor_assessment: str | None = Field(default=None, max_length=5000)
    follow_up_instructions: str | None = Field(default=None, max_length=5000)
    follow_up_date: date | None = None


# ---------- patients ----------

@router.get("/doctors")
def bookable_doctors(specialty: str | None = None, patient: Patient = Depends(get_current_patient), db: Session = Depends(get_db)):
    return svc.list_bookable_doctors(db, specialty)


@router.get("/doctors/{doctor_id}")
def bookable_doctor(doctor_id: int, patient: Patient = Depends(get_current_patient), db: Session = Depends(get_db)):
    user, app = svc.get_bookable_doctor(db, doctor_id)
    return {**svc.doctor_card(db, user, app), "slots": svc.open_slots(db, doctor_id)}


@router.post("", status_code=201)
def book(data: BookIn, request: Request, patient: Patient = Depends(get_current_patient), db: Session = Depends(get_db)):
    appt = svc.book(db, patient, data.slot_id, data.reason, data.consultation_id, data.share_records)
    audit(db, "appointment.book", patient.user, "appointment", appt.id, request, {"doctor_id": appt.doctor_id, "share_records": appt.share_records})
    return svc.appointment_out(appt, "patient")


@router.get("")
def my_appointments(patient: Patient = Depends(get_current_patient), db: Session = Depends(get_db)):
    rows = db.scalars(select(Appointment).where(Appointment.patient_id == patient.id).order_by(Appointment.starts_at.desc())).all()
    return [svc.appointment_out(a, "patient") for a in rows]


@router.post("/{appointment_id}/cancel")
def cancel_mine(appointment_id: int, data: CancelIn, request: Request, patient: Patient = Depends(get_current_patient), db: Session = Depends(get_db)):
    a = db.get(Appointment, appointment_id)
    if a is None or a.patient_id != patient.id:
        raise HTTPException(404, "Appointment not found")
    svc.cancel(db, a, "patient", data.reason)
    audit(db, "appointment.cancel", patient.user, "appointment", a.id, request, {"by": "patient"})
    return svc.appointment_out(a, "patient")


# ---------- doctors ----------

@doctor_router.get("/calendar")
def my_calendar(start: datetime = Query(alias="from"), end: datetime = Query(alias="to"),
                doctor: User = Depends(require_approved_doctor), db: Session = Depends(get_db)):
    return svc.calendar(db, doctor, start, end)


@doctor_router.post("/availability", status_code=201)
def add_availability(data: AvailabilityIn, request: Request, doctor: User = Depends(require_approved_doctor), db: Session = Depends(get_db)):
    out = svc.add_availability(db, doctor, data.start, data.end, data.duration_minutes)
    audit(db, "calendar.add_availability", doctor, "doctor", doctor.id, request, out)
    return out


@doctor_router.post("/availability/block")
def block(data: PeriodIn, request: Request, doctor: User = Depends(require_approved_doctor), db: Session = Depends(get_db)):
    out = svc.block_period(db, doctor, data.start, data.end)
    audit(db, "calendar.block", doctor, "doctor", doctor.id, request, out)
    return out


@doctor_router.patch("/slots/{slot_id}")
def set_slot(slot_id: int, data: SlotStatusIn, doctor: User = Depends(require_approved_doctor), db: Session = Depends(get_db)):
    s = svc.set_slot_status(db, doctor, slot_id, data.status)
    return {"id": s.id, "status": s.status}


@doctor_router.delete("/slots/{slot_id}", status_code=204)
def remove_slot(slot_id: int, doctor: User = Depends(require_approved_doctor), db: Session = Depends(get_db)):
    svc.delete_slot(db, doctor, slot_id)


def _doctor_appointment(db: Session, doctor: User, appointment_id: int) -> Appointment:
    a = db.get(Appointment, appointment_id)
    if a is None or a.doctor_id != doctor.id:  # doctors only ever see appointments made with them
        raise HTTPException(404, "Appointment not found")
    return a


@doctor_router.get("/appointments")
def doctor_appointments(doctor: User = Depends(require_approved_doctor), db: Session = Depends(get_db)):
    rows = db.scalars(select(Appointment).where(Appointment.doctor_id == doctor.id).order_by(Appointment.starts_at)).all()
    return [svc.appointment_out(a, "doctor") for a in rows]


@doctor_router.get("/appointments/{appointment_id}")
def doctor_appointment(appointment_id: int, doctor: User = Depends(require_approved_doctor), db: Session = Depends(get_db)):
    return svc.appointment_out(_doctor_appointment(db, doctor, appointment_id), "doctor")


@doctor_router.post("/appointments/{appointment_id}/cancel")
def cancel_as_doctor(appointment_id: int, data: CancelIn, request: Request, doctor: User = Depends(require_approved_doctor), db: Session = Depends(get_db)):
    a = _doctor_appointment(db, doctor, appointment_id)
    svc.cancel(db, a, "doctor", data.reason)
    audit(db, "appointment.cancel", doctor, "appointment", a.id, request, {"by": "doctor"})
    return svc.appointment_out(a, "doctor")


@doctor_router.get("/appointments/{appointment_id}/workspace")
def appointment_workspace(appointment_id: int, request: Request, doctor: User = Depends(require_approved_doctor), db: Session = Depends(get_db)):
    a = _doctor_appointment(db, doctor, appointment_id)
    out = svc.workspace(db, a)
    audit(db, "doctor.view_appointment", doctor, "appointment", a.id, request, {"records_access": out["records_access"]})
    return out


@doctor_router.put("/appointments/{appointment_id}/notes")
def save_notes(appointment_id: int, data: NotesIn, request: Request, doctor: User = Depends(require_approved_doctor), db: Session = Depends(get_db)):
    a = _doctor_appointment(db, doctor, appointment_id)
    svc.save_notes(db, a, data.clinical_observations, data.doctor_assessment, data.follow_up_instructions, data.follow_up_date)
    audit(db, "appointment.notes", doctor, "appointment", a.id, request)
    return svc.appointment_out(a, "doctor")


@doctor_router.post("/appointments/{appointment_id}/complete")
def complete_appointment(appointment_id: int, request: Request, doctor: User = Depends(require_approved_doctor), db: Session = Depends(get_db)):
    a = _doctor_appointment(db, doctor, appointment_id)
    svc.complete(db, a)
    audit(db, "appointment.complete", doctor, "appointment", a.id, request)
    return svc.appointment_out(a, "doctor")
