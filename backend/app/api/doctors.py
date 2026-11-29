"""Doctor directory: browse (any logged-in user) and manage/verify (admin)."""
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.deps import get_current_user, require_roles
from app.database import get_db
from app.models import Doctor, Role, Specialty, User
from app.models._common import utcnow
from app.services.audit import audit
from app.services.doctor_recommendation import doctor_out

router = APIRouter(tags=["doctor directory"])
admin_only = require_roles(Role.admin)


class DoctorIn(BaseModel):
    full_name: str = Field(min_length=3, max_length=200)
    specialty_code: str
    qualifications: str | None = Field(default=None, max_length=300)
    registration_number: str | None = Field(default=None, max_length=100)
    hospital: str | None = Field(default=None, max_length=300)
    address: str | None = Field(default=None, max_length=400)
    city: str | None = Field(default=None, max_length=100)
    state: str | None = Field(default=None, max_length=100)
    phone: str | None = Field(default=None, max_length=50)
    email: EmailStr | None = None
    consultation_info: str | None = Field(default=None, max_length=2000)
    languages: str | None = Field(default=None, max_length=200)
    verification_status: str = Field(default="unverified", pattern="^(unverified|demo)$")  # 'verified' only via /verify


class VerifyIn(BaseModel):
    verification_source: str = Field(min_length=5, max_length=500, description="How the details were checked, e.g. 'NMC register, reg. no. …, checked 2026-11-02'")


@router.get("/api/specialties")
def list_specialties(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return [{"code": s.code, "name": s.name, "description": s.description} for s in db.scalars(select(Specialty).order_by(Specialty.name))]


@router.get("/api/doctors")
def list_doctors(specialty: str | None = None, city: str | None = None, include_demo: bool = True,
                 user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    statuses = ["verified", "demo"] if include_demo else ["verified"]
    q = select(Doctor).join(Specialty).where(Doctor.is_active.is_(True), Doctor.verification_status.in_(statuses))
    if specialty:
        q = q.where(Specialty.code == specialty)
    if city:
        q = q.where(Doctor.city.ilike(f"%{city.strip()}%"))
    rows = db.scalars(q.order_by(Doctor.verification_status.desc(), Specialty.name, Doctor.full_name)).all()
    return [doctor_out(d) for d in rows]


# ---------------- admin management ----------------
def _get(db: Session, doctor_id: int) -> Doctor:
    d = db.get(Doctor, doctor_id)
    if d is None:
        raise HTTPException(404, "Doctor not found")
    return d


def _specialty(db: Session, code: str) -> Specialty:
    s = db.scalar(select(Specialty).where(Specialty.code == code))
    if s is None:
        raise HTTPException(400, f"Unknown specialty '{code}'")
    return s


@router.get("/api/admin/doctors")
def admin_list_doctors(user: User = Depends(admin_only), db: Session = Depends(get_db)):
    rows = db.scalars(select(Doctor).order_by(Doctor.is_active.desc(), Doctor.full_name)).all()
    return [{**doctor_out(d), "is_active": d.is_active, "registration_number": d.registration_number, "user_id": d.user_id} for d in rows]


@router.post("/api/admin/doctors", status_code=201)
def admin_create_doctor(data: DoctorIn, request: Request, user: User = Depends(admin_only), db: Session = Depends(get_db)):
    fields = data.model_dump(exclude={"specialty_code"})
    d = Doctor(**fields, specialty_id=_specialty(db, data.specialty_code).id)
    db.add(d)
    db.commit()
    audit(db, "doctor_directory.create", user, "doctor", d.id, request, {"status": d.verification_status})
    return doctor_out(d)


@router.put("/api/admin/doctors/{doctor_id}")
def admin_update_doctor(doctor_id: int, data: DoctorIn, request: Request, user: User = Depends(admin_only), db: Session = Depends(get_db)):
    d = _get(db, doctor_id)
    for k, v in data.model_dump(exclude={"specialty_code", "verification_status"}).items():
        setattr(d, k, v)
    d.specialty_id = _specialty(db, data.specialty_code).id
    if d.verification_status == "verified":  # any edit invalidates a previous verification
        d.verification_status, d.verified_at, d.verified_by_id = "unverified", None, None
    elif data.verification_status in ("unverified", "demo"):
        d.verification_status = data.verification_status
    db.commit()
    audit(db, "doctor_directory.update", user, "doctor", d.id, request)
    return doctor_out(d)


@router.post("/api/admin/doctors/{doctor_id}/verify")
def admin_verify_doctor(doctor_id: int, data: VerifyIn, request: Request, user: User = Depends(admin_only), db: Session = Depends(get_db)):
    d = _get(db, doctor_id)
    if d.verification_status == "demo":
        raise HTTPException(400, "Demo (fictional) records cannot be marked as verified")
    if not d.registration_number:
        raise HTTPException(400, "Add the doctor's medical registration number before verifying")
    if d.user_id is not None:
        linked = db.get(User, d.user_id)
        if linked is not None and not linked.is_approved_doctor:
            raise HTTPException(409, "This entry belongs to a doctor account whose credential application is not approved. "
                                     "Review it under Doctor applications instead.")
    d.verification_status, d.verification_source, d.verified_at, d.verified_by_id = "verified", data.verification_source, utcnow(), user.id
    db.commit()
    audit(db, "doctor_directory.verify", user, "doctor", d.id, request, {"source": data.verification_source})
    return doctor_out(d)


@router.delete("/api/admin/doctors/{doctor_id}", status_code=204)
def admin_deactivate_doctor(doctor_id: int, request: Request, user: User = Depends(admin_only), db: Session = Depends(get_db)):
    d = _get(db, doctor_id)
    d.is_active = False
    db.commit()
    audit(db, "doctor_directory.deactivate", user, "doctor", d.id, request)
