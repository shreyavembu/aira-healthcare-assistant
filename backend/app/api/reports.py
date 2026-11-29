"""Medical reports / documents. Files are stored on the local filesystem (stand-in for S3/MinIO)."""
import re
import uuid
from datetime import date
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.deps import get_current_patient, get_current_user, resolve_patient_access
from app.config import get_settings
from app.database import get_db
from app.models import MedicalReport, Patient, User
from app.rag.retriever import forget_report, remember_report
from app.schemas import ReportOut
from app.services.audit import audit
from app.services.report_values import check_report

router = APIRouter(prefix="/reports", tags=["medical reports"])

# Kept deliberately simple: new uploads are PDF reports. Reports stored earlier in other formats
# (e.g. the demo patient's .txt report) can still be read, downloaded and discussed.
ALLOWED = {".pdf": "application/pdf"}
IMAGE_TYPES = {".png", ".jpg", ".jpeg", ".heic", ".webp", ".gif", ".bmp", ".tif", ".tiff"}


class UnreadableFile(ValueError):
    pass


def _tidy(text: str) -> str | None:
    """Collapse the long runs of spaces PDF extraction produces for table layouts, keep line structure."""
    lines = [re.sub(r"[ \t]{2,}", "  ", line).rstrip() for line in text.splitlines()]
    return "\n".join(line for line in lines if line.strip()).strip() or None


def extract_text(path: Path, suffix: str) -> str | None:
    """Text of a report, or None when the file has no text layer (scanned PDF, image). Raises UnreadableFile for corrupt files."""
    if suffix == ".pdf":
        from pypdf import PdfReader

        try:
            return _tidy("\n".join((p.extract_text() or "") for p in PdfReader(str(path)).pages))
        except Exception as e:  # corrupted / not really a PDF
            raise UnreadableFile("This PDF could not be read. It may be damaged or password-protected.") from e
    if suffix in (".txt", ".md", ".csv"):
        return _tidy(path.read_text(encoding="utf-8", errors="replace"))
    return None  # images: OCR not implemented in the prototype


def data_is_pdf(file: UploadFile) -> bool:
    """Check the file's first bytes, not just its name."""
    head = file.file.read(5)
    file.file.seek(0)
    return not head or head.startswith(b"%PDF")  # empty files are rejected separately with a clearer message


def report_out(r: MedicalReport) -> ReportOut:
    out = ReportOut.model_validate(r)
    out.has_text = bool(r.extracted_text)
    out.text_preview = (r.extracted_text or "")[:400] or None
    out.text = (r.extracted_text or "")[:20000] or None
    out.values = [v.to_dict() for v in check_report(r.extracted_text or "")]
    return out


@router.get("", response_model=list[ReportOut])
def list_reports(patient: Patient = Depends(get_current_patient), db: Session = Depends(get_db)):
    rows = db.scalars(select(MedicalReport).where(MedicalReport.patient_id == patient.id).order_by(MedicalReport.uploaded_at.desc())).all()
    return [report_out(r) for r in rows]


@router.post("", response_model=ReportOut, status_code=201)
async def upload_report(
    request: Request,
    file: UploadFile = File(...),
    title: str = Form(...),
    report_type: str = Form("other"),
    report_date: date | None = Form(None),
    notes: str | None = Form(None),
    patient: Patient = Depends(get_current_patient),
    db: Session = Depends(get_db),
):
    s = get_settings()
    suffix = Path(file.filename or "").suffix.lower()
    if suffix in IMAGE_TYPES:
        raise HTTPException(400, "Photos and image files can't be read by aira (there is no text recognition). Please upload the report as a PDF.")
    if suffix not in ALLOWED:
        raise HTTPException(400, "Only PDF reports can be uploaded.")
    if not data_is_pdf(file):
        raise HTTPException(400, "This file is not a PDF, although its name ends in .pdf.")
    data = await file.read()
    if not data:
        raise HTTPException(400, "The file is empty.")
    await file.seek(0)
    if len(data) > s.max_upload_mb * 1024 * 1024:
        raise HTTPException(413, f"File exceeds {s.max_upload_mb} MB")
    folder = Path(s.upload_dir) / f"patient_{patient.id}"
    folder.mkdir(parents=True, exist_ok=True)
    stored = f"{uuid.uuid4().hex}{suffix}"
    path = folder / stored
    path.write_bytes(data)
    try:
        text = extract_text(path, suffix)
    except UnreadableFile as e:
        path.unlink(missing_ok=True)
        raise HTTPException(400, str(e)) from e

    report = MedicalReport(
        patient_id=patient.id, title=title.strip()[:200] or file.filename, report_type=report_type, report_date=report_date,
        original_filename=(file.filename or stored)[:255], stored_filename=stored, content_type=ALLOWED[suffix],
        size_bytes=len(data), notes=notes, extracted_text=text,
    )
    db.add(report)
    db.commit()
    if report.extracted_text:
        remember_report(patient.id, report.id, report.title, (report_date or report.uploaded_at.date()).isoformat(), report.extracted_text)
    audit(db, "report.upload", patient.user, "report", report.id, request, {"size": len(data)})
    return report_out(report)


@router.get("/{report_id}/file")
def download_report(report_id: int, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    r = db.get(MedicalReport, report_id)
    if r is None:
        raise HTTPException(404, "Report not found")
    resolve_patient_access(r.patient_id, user, db)
    audit(db, "report.download", user, "report", r.id, request)
    path = Path(get_settings().upload_dir) / f"patient_{r.patient_id}" / r.stored_filename
    if not path.exists():
        raise HTTPException(404, "File missing from storage")
    return FileResponse(path, media_type=r.content_type, filename=r.original_filename)


@router.delete("/{report_id}", status_code=204)
def delete_report(report_id: int, request: Request, patient: Patient = Depends(get_current_patient), db: Session = Depends(get_db)):
    r = db.get(MedicalReport, report_id)
    if r is None or r.patient_id != patient.id:
        raise HTTPException(404, "Report not found")
    path = Path(get_settings().upload_dir) / f"patient_{r.patient_id}" / r.stored_filename
    path.unlink(missing_ok=True)
    forget_report(r.id)
    db.delete(r)
    db.commit()
    audit(db, "report.delete", patient.user, "report", report_id, request)
