"""Doctor role: review consenting patients' records and consultations, add review notes."""
from fastapi import APIRouter, Depends, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.consultations import _get_consultation, detail_out, summary_out
from app.api.history import build_history
from app.api.patients import patient_out
from app.api.reports import report_out
from app.auth.deps import require_clinician, resolve_patient_access
from app.database import get_db
from app.models import Consultation, Patient, Role, User
from app.models._common import utcnow
from app.schemas import ConsultationDetail, ConsultationSummary, DoctorNoteIn
from app.services.audit import audit

router = APIRouter(prefix="/doctor", tags=["doctor"])
clinician = require_clinician  # admins + doctors whose credentials were approved (auth/deps.py)


@router.get("/patients")
def list_patients(user: User = Depends(clinician), db: Session = Depends(get_db)):
    q = select(Patient)
    if user.role == Role.doctor:
        q = q.where(Patient.consent_share_with_doctors.is_(True))
    out = []
    for p in db.scalars(q).all():
        last = db.scalar(select(Consultation).where(Consultation.patient_id == p.id).order_by(Consultation.started_at.desc()).limit(1))
        out.append({
            "id": p.id, "full_name": p.user.full_name, "email": p.user.email, "age": p.age, "gender": p.gender,
            "consultation_count": db.scalar(select(func.count(Consultation.id)).where(Consultation.patient_id == p.id)) or 0,
            "last_consultation_at": last.started_at if last else None,
            "last_risk_level": last.risk_level if last else None,
            "active_conditions": [c.name for c in p.conditions if c.status != "resolved"],
        })
    out.sort(key=lambda x: (x["last_consultation_at"] is None, -(x["last_consultation_at"].timestamp() if x["last_consultation_at"] else 0)))
    return out


@router.get("/patients/{patient_id}")
def patient_record(patient_id: int, request: Request, user: User = Depends(clinician), db: Session = Depends(get_db)):
    p = resolve_patient_access(patient_id, user, db)
    audit(db, "doctor.view_patient", user, "patient", p.id, request)
    consultations = db.scalars(select(Consultation).where(Consultation.patient_id == p.id).order_by(Consultation.started_at.desc())).all()
    return {
        "profile": patient_out(p),
        "history": build_history(p),
        "consultations": [summary_out(c, db) for c in consultations],
        "reports": [report_out(r) for r in p.reports],
    }


@router.get("/review-queue", response_model=list[ConsultationSummary])
def review_queue(user: User = Depends(clinician), db: Session = Depends(get_db)):
    """Consultations flagged moderate/high/emergency that have not been reviewed yet."""
    q = (select(Consultation).join(Patient)
         .where(Consultation.risk_level.in_(["moderate", "high", "emergency"]), Consultation.reviewed_at.is_(None))
         .order_by(Consultation.started_at.desc()))
    if user.role == Role.doctor:
        q = q.where(Patient.consent_share_with_doctors.is_(True))
    return [summary_out(c, db) for c in db.scalars(q).all()]


@router.post("/consultations/{consultation_id}/review", response_model=ConsultationDetail)
def review_consultation(consultation_id: int, data: DoctorNoteIn, request: Request, user: User = Depends(clinician), db: Session = Depends(get_db)):
    c = _get_consultation(db, consultation_id, user)
    c.doctor_note = data.note.strip()
    c.reviewed_by_id = user.id
    c.reviewed_at = utcnow()
    db.commit()
    audit(db, "doctor.review_consultation", user, "consultation", c.id, request)
    return detail_out(c, db)
