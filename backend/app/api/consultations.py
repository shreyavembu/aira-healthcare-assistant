import json
import logging
import queue
import threading

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai.pipeline import run_turn
from app.auth.deps import get_current_patient, get_current_user, resolve_patient_access
from app.database import SessionLocal, get_db
from app.models import Consultation, Message, Patient, Referral, Role, User
from app.models._common import utcnow
from app.rag.retriever import remember_consultation
from app.schemas import (
    AssessmentOut, ConsultationCreate, ConsultationDetail, ConsultationSummary, MessageIn, MessageOut, SymptomOut, TurnOut,
)
from app.services.audit import audit
from app.services.doctor_recommendation import recommendation_view

log = logging.getLogger("aira.api")
KEEPALIVE_SECONDS = 10

router = APIRouter(prefix="/consultations", tags=["consultations"])


def summary_out(c: Consultation, db: Session) -> ConsultationSummary:
    out = ConsultationSummary.model_validate(c)
    out.message_count = db.scalar(select(func.count(Message.id)).where(Message.consultation_id == c.id)) or 0
    last = db.scalars(select(Message).where(Message.consultation_id == c.id).order_by(Message.id.desc()).limit(1)).first()
    if last:
        out.last_message_at = last.created_at
        out.last_message_preview = " ".join(((last.meta or {}).get("reply") or last.content).split())[:140]
    return out


def latest_recommendation(c: Consultation, db: Session) -> dict:
    ref = db.scalars(select(Referral).where(Referral.consultation_id == c.id).order_by(Referral.id.desc()).limit(1)).first()
    return recommendation_view(db, ref, c.patient)


def detail_out(c: Consultation, db: Session) -> ConsultationDetail:
    base = summary_out(c, db).model_dump()
    return ConsultationDetail(
        recommendation=latest_recommendation(c, db),
        **base,
        messages=[MessageOut.model_validate(m) for m in c.messages],
        symptoms=[SymptomOut.model_validate(s) for s in c.symptoms],
        assessments=[AssessmentOut.model_validate(a) for a in c.assessments],
        doctor_note=c.doctor_note,
        patient_name=c.patient.user.full_name,
    )


def _get_consultation(db: Session, consultation_id: int, user: User) -> Consultation:
    c = db.get(Consultation, consultation_id)
    if c is None:
        raise HTTPException(404, "Consultation not found")
    resolve_patient_access(c.patient_id, user, db)
    return c


def _own_active(db: Session, consultation_id: int, patient: Patient) -> Consultation:
    c = db.get(Consultation, consultation_id)
    if c is None or c.patient_id != patient.id:
        raise HTTPException(404, "Consultation not found")
    if c.status != "active":
        raise HTTPException(409, "This consultation has been completed. Reopen it to continue the conversation.")
    return c


@router.post("", response_model=ConsultationDetail, status_code=201)
def start_consultation(data: ConsultationCreate, request: Request, patient: Patient = Depends(get_current_patient), db: Session = Depends(get_db)):
    c = Consultation(patient_id=patient.id, language=data.language or patient.preferred_language or "en")
    db.add(c)
    db.commit()
    audit(db, "consultation.start", patient.user, "consultation", c.id, request)
    return detail_out(c, db)


@router.get("", response_model=list[ConsultationSummary])
def list_my_consultations(patient: Patient = Depends(get_current_patient), db: Session = Depends(get_db)):
    rows = db.scalars(select(Consultation).where(Consultation.patient_id == patient.id)).all()
    out = [summary_out(c, db) for c in rows]
    return sorted(out, key=lambda c: c.last_message_at or c.started_at, reverse=True)  # most recently active first


@router.get("/{consultation_id}", response_model=ConsultationDetail)
def get_consultation(consultation_id: int, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = _get_consultation(db, consultation_id, user)
    if user.role != Role.patient:
        audit(db, "consultation.view", user, "consultation", c.id, request)
    return detail_out(c, db)


def _turn_out(db: Session, c: Consultation, event: dict) -> TurnOut:
    return TurnOut(
        user_message=MessageOut.model_validate(event["user_message"]),
        assistant_message=MessageOut.model_validate(event["assistant_message"]),
        consultation=summary_out(c, db),
        symptoms=[SymptomOut.model_validate(s) for s in c.symptoms],
        assessment=AssessmentOut.model_validate(event["assessment"]) if event["assessment"] else None,
        history_updates=event["history_updates"],
        recommendation=event.get("recommendation") or {},
    )


@router.post("/{consultation_id}/messages", response_model=TurnOut)
def send_message(consultation_id: int, data: MessageIn, patient: Patient = Depends(get_current_patient), db: Session = Depends(get_db)):
    """Run one AIRA pipeline turn and return the complete result."""
    c = _own_active(db, consultation_id, patient)
    result = None
    for event in run_turn(db, c, patient, data.content, data.input_mode, data.language):
        if event["type"] == "result":
            result = event
    return _turn_out(db, c, result)


@router.post("/{consultation_id}/messages/stream")
def send_message_stream(consultation_id: int, data: MessageIn, patient: Patient = Depends(get_current_patient), db: Session = Depends(get_db)):
    """Same pipeline, streamed as Server-Sent Events so the UI can show each stage live."""
    _own_active(db, consultation_id, patient)
    patient_id = patient.id

    def work(q: queue.Queue):
        session = SessionLocal()  # own session: lives for the duration of the turn
        try:
            c = session.get(Consultation, consultation_id)
            p = session.get(Patient, patient_id)
            for event in run_turn(session, c, p, data.content, data.input_mode, data.language):
                if event["type"] == "result":
                    payload = {"type": "result", "data": _turn_out(session, c, event).model_dump(mode="json")}
                else:
                    payload = event
                q.put(f"data: {json.dumps(payload, default=str)}\n\n")
        except Exception as e:  # surface failures to the client instead of silently dropping the stream
            log.exception("Pipeline failure")
            q.put(f"data: {json.dumps({'type': 'error', 'detail': str(e)})}\n\n")
        finally:
            session.close()
            q.put(None)

    def events():
        # The pipeline runs in its own thread so that, while the local LLM is thinking (often 30-60 s with no
        # output), the stream can send SSE comment lines as keep-alives. Without them some browsers and
        # proxies close the idle connection and the patient sees "network error". If the client does go
        # away, the turn still completes and is saved.
        q: queue.Queue = queue.Queue()
        threading.Thread(target=work, args=(q,), daemon=True).start()
        while True:
            try:
                item = q.get(timeout=KEEPALIVE_SECONDS)
            except queue.Empty:
                yield ": keep-alive\n\n"
                continue
            if item is None:
                return
            yield item

    return StreamingResponse(events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.get("/{consultation_id}/recommendation")
def get_recommendation(consultation_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Latest doctor recommendation for a consultation: suggested specialty + matching directory entries."""
    return latest_recommendation(_get_consultation(db, consultation_id, user), db)


@router.post("/{consultation_id}/reopen", response_model=ConsultationDetail)
def reopen_consultation(consultation_id: int, request: Request, patient: Patient = Depends(get_current_patient), db: Session = Depends(get_db)):
    """Continue an earlier (completed) conversation. All previous messages are kept and used as context."""
    c = db.get(Consultation, consultation_id)
    if c is None or c.patient_id != patient.id:
        raise HTTPException(404, "Consultation not found")
    if c.status != "active":
        c.status = "active"
        c.ended_at = None
        c.reopened_at = utcnow()
        db.commit()
        audit(db, "consultation.reopen", patient.user, "consultation", c.id, request)
    return detail_out(c, db)


@router.post("/{consultation_id}/complete", response_model=ConsultationDetail)
def complete_consultation(consultation_id: int, request: Request, patient: Patient = Depends(get_current_patient), db: Session = Depends(get_db)):
    c = _own_active(db, consultation_id, patient)
    c.status = "completed"
    c.ended_at = utcnow()
    if not c.summary and c.presenting_complaint:
        c.summary = f"Patient reported: {c.presenting_complaint}"
    db.commit()
    if c.summary:
        remember_consultation(patient.id, c.id, c.started_at.date().isoformat(), c.summary, c.risk_level)
    audit(db, "consultation.complete", patient.user, "consultation", c.id, request)
    return detail_out(c, db)


@router.delete("/{consultation_id}", status_code=204)
def delete_consultation(consultation_id: int, request: Request, patient: Patient = Depends(get_current_patient), db: Session = Depends(get_db)):
    """Patients can delete their own consultations (right to erasure)."""
    c = db.get(Consultation, consultation_id)
    if c is None or c.patient_id != patient.id:
        raise HTTPException(404, "Consultation not found")
    from app.rag.store import MEMORY, get_store

    try:
        get_store().delete_by(MEMORY, "consultation_id", c.id)
    except Exception:
        pass
    db.delete(c)
    db.commit()
    audit(db, "consultation.delete", patient.user, "consultation", consultation_id, request)
