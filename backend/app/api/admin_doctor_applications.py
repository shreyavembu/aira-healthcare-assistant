"""Admin review of doctor applications: list, inspect, open documents, approve / reject / request information,
suspend / reinstate. Every action is audit-logged and recorded in the application's verification history,
and the doctor is emailed about each decision."""
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth.deps import require_roles
from app.database import get_db
from app.models import DoctorApplication, DoctorDocument, Role, User
from app.services.audit import audit
from app.services.doctor_onboarding import (
    APPLICATION_STATUSES_ORDER, DECISION_EMAIL, OnboardingError, application_out, decide, document_path, notify,
)

router = APIRouter(prefix="/admin/doctor-applications", tags=["admin: doctor applications"])
admin_only = require_roles(Role.admin)


class DecisionIn(BaseModel):
    reason: str | None = Field(default=None, max_length=2000)


def _get(db: Session, application_id: int) -> DoctorApplication:
    a = db.get(DoctorApplication, application_id)
    if a is None:
        raise HTTPException(404, "Application not found")
    return a


@router.get("")
def list_applications(status: str | None = Query(None, pattern="^(pending|approved|rejected|needs_info|suspended)$"),
                      user: User = Depends(admin_only), db: Session = Depends(get_db)):
    q = select(DoctorApplication).order_by(DoctorApplication.submitted_at.desc())
    if status:
        q = q.where(DoctorApplication.status == status)
    rows = []
    for a in db.scalars(q).all():
        rows.append({
            "id": a.id, "status": a.status, "full_name": a.user.full_name, "email": a.user.email,
            "email_verified": a.user.email_verified, "registration_number": a.registration_number,
            "medical_council": a.medical_council, "specialty": a.specialty.name if a.specialty else None,
            "years_experience": a.years_experience, "document_count": len(a.documents), "source": a.source,
            "submitted_at": a.submitted_at, "updated_at": a.updated_at,
        })
    rows.sort(key=lambda r: APPLICATION_STATUSES_ORDER.get(r["status"], 9))  # stable: newest first within each status
    return rows


@router.get("/summary")
def summary(user: User = Depends(admin_only), db: Session = Depends(get_db)):
    counts = dict(db.execute(select(DoctorApplication.status, func.count()).group_by(DoctorApplication.status)).all())
    return {s: counts.get(s, 0) for s in APPLICATION_STATUSES_ORDER}


@router.get("/{application_id}")
def get_application(application_id: int, request: Request, user: User = Depends(admin_only), db: Session = Depends(get_db)):
    a = _get(db, application_id)
    audit(db, "admin.view_doctor_application", user, "doctor_application", a.id, request)
    return application_out(a, for_admin=True)


@router.get("/{application_id}/documents/{document_id}")
def open_document(application_id: int, document_id: int, request: Request, user: User = Depends(admin_only), db: Session = Depends(get_db)):
    """Stream a credential document to an administrator. Files are never reachable through a public URL."""
    d = db.get(DoctorDocument, document_id)
    if d is None or d.application_id != application_id:
        raise HTTPException(404, "Document not found")
    path = document_path(d)
    if not path.is_file():
        raise HTTPException(404, "File missing from storage")
    audit(db, "admin.view_doctor_document", user, "doctor_document", d.id, request, {"application_id": application_id})
    return FileResponse(path, media_type=d.content_type, filename=d.original_filename, content_disposition_type="inline",
                        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})


def _decide(action: str):
    def endpoint(application_id: int, data: DecisionIn, request: Request, user: User = Depends(admin_only), db: Session = Depends(get_db)):
        a = _get(db, application_id)
        old = a.status
        try:
            decide(db, a, user, action, data.reason)
        except OnboardingError as e:
            raise HTTPException(e.status_code, str(e))
        sent = notify(a.user, DECISION_EMAIL[action], a.status_reason)
        audit(db, f"admin.doctor_application.{action}", user, "doctor_application", a.id, request,
              {"from": old, "to": a.status, "reason": a.status_reason, "email_sent": sent})
        out = application_out(a, for_admin=True)
        out["email_sent"] = sent
        return out

    endpoint.__name__ = f"{action}_application"
    return endpoint


for _action, _path in (("approve", "approve"), ("reject", "reject"), ("request_info", "request-info"),
                       ("suspend", "suspend"), ("reinstate", "reinstate")):
    router.add_api_route(f"/{{application_id}}/{_path}", _decide(_action), methods=["POST"], name=f"{_action}_application")
