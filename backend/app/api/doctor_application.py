"""Doctor self-service for the credential application ("My application").

Available to every doctor account whatever its review status, because pending doctors must be able to see their
status and answer information requests. Nothing here exposes patient data or clinical features.
Doctors can see the list of their documents but cannot download them; only administrators can open the files.
"""
from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.auth.deps import require_roles
from app.config import get_settings
from app.database import get_db
from app.models import DoctorApplication, Role, User
from app.services.audit import audit
from app.services.doctor_onboarding import (
    IncomingDocument, OnboardingError, add_documents, application_out, notify, registration_options, resubmit,
)

router = APIRouter(prefix="/doctor-application", tags=["doctor application"])
doctor_account = require_roles(Role.doctor)


class ResubmitIn(BaseModel):
    note: str | None = Field(default=None, max_length=2000)
    phone: str | None = Field(default=None, max_length=30)
    registration_number: str | None = Field(default=None, max_length=60)
    medical_council: str | None = Field(default=None, max_length=150)
    qualifications: str | None = Field(default=None, max_length=300)
    specialty_code: str | None = Field(default=None, max_length=50)
    years_experience: int | None = Field(default=None, ge=0, le=70)
    hospital: str | None = Field(default=None, max_length=300)
    city: str | None = Field(default=None, max_length=100)


def _own(user: User) -> DoctorApplication:
    if user.doctor_application is None:
        raise HTTPException(404, {"code": "no_application", "message": "No application is linked to this account. Please contact the AIRA administrator."})
    return user.doctor_application


@router.get("/options")
def options(db: Session = Depends(get_db)):
    """Public reference data for the doctor registration form (specialities, councils, document rules)."""
    return registration_options(db)


@router.get("")
def my_application(user: User = Depends(doctor_account)):
    if user.doctor_application is None:
        return {"status": "not_submitted", "status_label": "No application", "documents": [], "history": [],
                "can_edit": False, "can_resubmit": False}
    return application_out(user.doctor_application)


@router.post("/documents", status_code=201)
async def upload_documents(request: Request, document_types: list[str] = Form(...), documents: list[UploadFile] = File(...),
                           user: User = Depends(doctor_account), db: Session = Depends(get_db)):
    app = _own(user)
    if len(document_types) != len(documents):
        raise HTTPException(422, "Each uploaded document needs a document type.")
    limit = get_settings().doctor_document_max_mb * 1024 * 1024
    incoming = [IncomingDocument(doc_type=t, filename=f.filename or "document", data=await f.read(limit + 1))
                for t, f in zip(document_types, documents)]
    try:
        rows = add_documents(db, app, incoming, user)
    except OnboardingError as e:
        raise HTTPException(e.status_code, str(e))
    audit(db, "doctor_application.add_documents", user, "doctor_application", app.id, request, {"documents": [r.id for r in rows]})
    db.refresh(app)
    return application_out(app)


@router.post("/resubmit")
def resubmit_application(data: ResubmitIn, request: Request, user: User = Depends(doctor_account), db: Session = Depends(get_db)):
    app = _own(user)
    try:
        resubmit(db, app, user, **data.model_dump())
    except OnboardingError as e:
        raise HTTPException(e.status_code, str(e))
    audit(db, "doctor_application.resubmit", user, "doctor_application", app.id, request)
    notify(user, "resubmitted")
    return application_out(app)
