from datetime import datetime, timedelta, timezone

from fastapi import Request
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.models import AuditLog, User


def audit(
    db: Session,
    action: str,
    user: User | None = None,
    resource_type: str | None = None,
    resource_id: int | str | None = None,
    request: Request | None = None,
    details: dict | None = None,
    commit: bool = True,
) -> None:
    db.add(
        AuditLog(
            user_id=user.id if user else None,
            action=action,
            resource_type=resource_type,
            resource_id=str(resource_id) if resource_id is not None else None,
            ip_address=request.client.host if request and request.client else None,
            details=details,
        )
    )
    if commit:
        db.commit()


def purge_old_audit_logs(db: Session, retention_days: int) -> int:
    """Data retention policy: delete audit entries older than the retention window."""
    cutoff = datetime.now(timezone.utc) - timedelta(days=retention_days)
    result = db.execute(delete(AuditLog).where(AuditLog.created_at < cutoff))
    db.commit()
    return result.rowcount or 0
