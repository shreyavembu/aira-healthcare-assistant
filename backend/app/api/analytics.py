"""Lightweight analytics. Patients see their own trends; doctors/admins see system-wide aggregates."""
from collections import Counter
from datetime import timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth.deps import ensure_clinical_access, get_current_user
from app.database import get_db
from app.models import Appointment, Consultation, Patient, Role, Symptom, User
from app.models._common import utcnow

router = APIRouter(prefix="/analytics", tags=["analytics"])


def _aggregate(db: Session, patient_id: int | None) -> dict:
    cq = select(Consultation)
    sq = select(Symptom.name)
    if patient_id is not None:
        cq = cq.where(Consultation.patient_id == patient_id)
        sq = sq.where(Symptom.patient_id == patient_id)
    consultations = db.scalars(cq).all()
    symptoms = Counter(n.strip().lower() for n in db.scalars(sq).all())

    today = utcnow().date()
    days = 30
    per_day = Counter(c.started_at.date() for c in consultations if c.started_at.date() > today - timedelta(days=days))
    timeline = [{"date": (today - timedelta(days=i)).isoformat(), "count": per_day.get(today - timedelta(days=i), 0)} for i in range(days - 1, -1, -1)]

    months = Counter(c.started_at.strftime("%Y-%m") for c in consultations)
    risk = Counter(c.risk_level for c in consultations)
    return {
        "total_consultations": len(consultations),
        "active_consultations": sum(1 for c in consultations if c.status == "active"),
        "completed_consultations": sum(1 for c in consultations if c.status == "completed"),
        "high_risk_consultations": risk.get("high", 0) + risk.get("emergency", 0),
        "risk_distribution": [{"level": k, "count": risk.get(k, 0)} for k in ("low", "moderate", "high", "emergency", "unknown")],
        "top_symptoms": [{"name": n, "count": c} for n, c in symptoms.most_common(8)],
        "daily": timeline,
        "monthly": [{"month": m, "count": months[m]} for m in sorted(months)],
    }


@router.get("/me")
def my_analytics(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.role == Role.patient:
        return _aggregate(db, user.patient.id)
    return system_analytics(user, db)


@router.get("/system")
def system_analytics(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.role == Role.patient:
        return _aggregate(db, user.patient.id)
    ensure_clinical_access(user)  # system-wide statistics: admins and approved doctors only
    data = _aggregate(db, None)
    data["total_patients"] = db.scalar(select(func.count(Patient.id))) or 0
    data["total_users"] = db.scalar(select(func.count(User.id))) or 0
    # appointment counts by status (no patient details): booked, completed, cancelled
    data["appointments"] = {status: n for status, n in db.execute(select(Appointment.status, func.count(Appointment.id)).group_by(Appointment.status))}
    return data
