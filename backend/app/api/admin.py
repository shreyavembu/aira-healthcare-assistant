"""Admin role: basic system management (users, audit log, retention, system status)."""
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.auth import user_out
from app.config import get_settings
from app.database import get_db
from app.auth.deps import require_roles
from app.models import AuditLog, Role, User
from app.schemas import AdminUserCreate, AdminUserUpdate, AuditOut, UserOut
from app.services.accounts import AccountError, create_staff_account
from app.services.audit import audit, purge_old_audit_logs

router = APIRouter(prefix="/admin", tags=["admin"])
admin_only = require_roles(Role.admin)


@router.get("/users", response_model=list[UserOut])
def list_users(user: User = Depends(admin_only), db: Session = Depends(get_db)):
    return [user_out(u) for u in db.scalars(select(User).order_by(User.created_at.desc())).all()]


@router.post("/users", response_model=UserOut, status_code=201)
def create_user(data: AdminUserCreate, request: Request, user: User = Depends(admin_only), db: Session = Depends(get_db)):
    try:  # users (+ doctors directory profile for doctors) in ONE transaction (services/accounts.py)
        new = create_staff_account(db, email=data.email, password=data.password, full_name=data.full_name, role=data.role,
                                   specialty_code=data.specialty_code, qualifications=data.qualifications,
                                   registration_number=data.registration_number, hospital=data.hospital, city=data.city,
                                   created_by=user)
    except AccountError as e:
        raise HTTPException(e.status_code, str(e))
    audit(db, "admin.create_user", user, "user", new.id, request, {"role": data.role})
    return user_out(new)


@router.patch("/users/{user_id}", response_model=UserOut)
def update_user(user_id: int, data: AdminUserUpdate, request: Request, user: User = Depends(admin_only), db: Session = Depends(get_db)):
    target = db.get(User, user_id)
    if target is None:
        raise HTTPException(404, "User not found")
    if target.id == user.id and data.is_active is False:
        raise HTTPException(400, "You cannot deactivate your own account")
    if data.is_active is not None:
        target.is_active = data.is_active
    if data.role is not None:
        if data.role not in ("doctor", "admin") or target.role == Role.patient:
            raise HTTPException(400, "Role changes are only supported between doctor and admin")
        target.role = Role(data.role)
        if target.role == Role.doctor and target.doctor_application is None:
            # A doctor account always needs credential review before clinical access.
            from app.services.doctor_onboarding import create_pending_application

            create_pending_application(db, target, source="admin_created", actor=user,
                                       note="Role changed to doctor by an administrator; documents still to be provided.")
    db.commit()
    audit(db, "admin.update_user", user, "user", target.id, request, data.model_dump(exclude_unset=True))
    return user_out(target)


@router.get("/audit", response_model=list[AuditOut])
def audit_log(limit: int = Query(100, le=500), action: str | None = None, user: User = Depends(admin_only), db: Session = Depends(get_db)):
    q = select(AuditLog).order_by(AuditLog.id.desc()).limit(limit)
    if action:
        q = q.where(AuditLog.action.like(f"{action}%"))
    return db.scalars(q).all()


@router.post("/retention/purge")
def purge(request: Request, user: User = Depends(admin_only), db: Session = Depends(get_db)):
    days = get_settings().audit_retention_days
    n = purge_old_audit_logs(db, days)
    audit(db, "admin.retention_purge", user, None, None, request, {"deleted": n, "retention_days": days})
    return {"deleted": n, "retention_days": days}
