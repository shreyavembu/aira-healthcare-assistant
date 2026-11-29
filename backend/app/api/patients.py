from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.auth.deps import get_current_patient
from app.database import get_db
from app.models import Patient
from app.models._common import utcnow
from app.schemas import PatientOut, PatientUpdate
from app.services.accounts import record_consent_change
from app.services.audit import audit

router = APIRouter(prefix="/patients", tags=["patients"])


def patient_out(p: Patient) -> PatientOut:
    return PatientOut.model_validate(
        {**{c.name: getattr(p, c.name) for c in Patient.__table__.columns}, "full_name": p.user.full_name, "email": p.user.email, "age": p.age}
    )


@router.get("/me", response_model=PatientOut)
def get_my_profile(patient: Patient = Depends(get_current_patient)):
    return patient_out(patient)


@router.patch("/me", response_model=PatientOut)
def update_my_profile(
    data: PatientUpdate, request: Request, patient: Patient = Depends(get_current_patient), db: Session = Depends(get_db)
):
    changes = data.model_dump(exclude_unset=True)
    if "full_name" in changes:
        name = (changes.pop("full_name") or "").strip()
        if name:
            patient.user.full_name = name
    if "consent_share_with_doctors" in changes:
        granted = bool(changes.pop("consent_share_with_doctors"))
        if granted != patient.consent_share_with_doctors:
            record_consent_change(db, patient, "share_with_doctors", granted)
        patient.consent_share_with_doctors = granted
        patient.consent_updated_at = utcnow()
    for key, value in changes.items():
        setattr(patient, key, value)
    db.commit()
    audit(db, "patient.update_profile", patient.user, "patient", patient.id, request, {"fields": sorted(data.model_dump(exclude_unset=True))})
    return patient_out(patient)
