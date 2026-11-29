"""Builds the 'what AIRA already knows about this patient' context for each turn.

Everything here is scoped to ONE patient (patient.id). Information is labelled by how reliable it is:
  - history entered by the patient/doctor               -> "recorded"
  - history picked up from earlier conversations          -> "patient-reported in a previous conversation"
  - earlier AIRA assessments                              -> "AI-assisted, NOT a confirmed diagnosis"
"""
import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Consultation, MedicalReport, Patient
from app.rag.retriever import retrieve_patient_memory
from app.services.history_extraction import allergy_key, condition_key, drug_key
from app.services.report_values import check_report, summary_for_model

PAST_CUES = re.compile(r"\b(last time|previous(ly)?|before|again|earlier|back again|like last|recurr\w*|history)\b", re.I)
_STOP = set("""a an the and or of to in on for with my i me is are was have has had it this that be been at by from about what how why when do does
can could should would feel feeling very some any patient patients reported reports asked asks mentioned which may might also not no their they them
since days day week weeks today yesterday mild advised consultation symptoms symptom possible likely""".split())
MAX_RECENT = 3


def _unique(items: list, key) -> list:
    """Keep the first item per key (records entered by the patient/doctor are sorted first)."""
    seen, out = set(), []
    for x in items:
        k = key(x)
        if k in seen:
            continue
        seen.add(k)
        out.append(x)
    return out


def _terms(text: str) -> set[str]:
    return {w.rstrip("s") for w in re.findall(r"[a-z]{3,}", (text or "").lower()) if w not in _STOP}


REPORT_CUES = re.compile(r"\b(report|reports|result|results|blood test|lab|test|tests|scan|x-?ray|cbc|haemoglobin|hemoglobin|platelet|sugar level|hba1c|"
                         r"thyroid|tsh|lipid|cholesterol|liver|lft|kidney|kft|creatinine|glucose)\b", re.I)
SOURCE_LABEL = {"patient": "recorded by patient", "doctor": "recorded by doctor", "report": "from a report",
                "conversation": "patient-reported in a previous AIRA conversation"}


def build_patient_context(db: Session, patient: Patient, query: str, consultation_id: int) -> dict:
    conditions = _unique([
        {"name": c.name, "status": c.status, "since": c.onset_date.isoformat() if c.onset_date else None,
         "source": SOURCE_LABEL.get(c.source, c.source)}
        for c in sorted(patient.conditions, key=lambda c: (c.source == "conversation", c.id)) if c.status != "resolved"
    ], lambda c: condition_key(c["name"]))
    resolved = [c.name for c in patient.conditions if c.status == "resolved"]
    allergies = _unique([{"substance": a.substance, "reaction": a.reaction, "source": SOURCE_LABEL.get(a.source, a.source)}
                         for a in sorted(patient.allergies, key=lambda a: (a.source == "conversation", a.id))], lambda a: allergy_key(a["substance"]))
    meds = _unique([{"name": m.name, "dosage": m.dosage, "frequency": m.frequency}
                    for m in sorted(patient.medications, key=lambda m: (m.source == "conversation", m.id)) if m.active], lambda m: drug_key(m["name"]))
    past_meds = _unique([m.name for m in patient.medications if not m.active], drug_key)

    # Semantic memory (Qdrant, filtered by this patient's id): older consultations, patient statements, reports
    relevant = retrieve_patient_memory(patient.id, query, k=4, exclude_consultation=consultation_id)

    # Previous consultations: only those RELATED to today's complaint (shared medical terms or a strong semantic match),
    # so unrelated visits (e.g. a general question last month) do not leak into the answer. If the patient refers to
    # "last time" / "again", the most recent consultations are included as well.
    candidates = db.scalars(
        select(Consultation)
        .where(Consultation.patient_id == patient.id, Consultation.id != consultation_id, Consultation.summary.is_not(None))
        .order_by(Consultation.started_at.desc())
        .limit(12)
    ).all()
    q_terms = _terms(query)
    semantic_ids = {r.get("consultation_id") for r in relevant}
    wants_past = bool(PAST_CUES.search(query or ""))
    recent = [c for c in candidates
              if q_terms & _terms(f"{c.title} {c.summary}") or c.id in semantic_ids
              or (wants_past and c in candidates[:2])][:MAX_RECENT]
    recent_items = [
        {"date": c.started_at.date().isoformat(), "title": c.title, "summary": c.summary, "risk_level": c.risk_level,
         "consultation_id": c.id, "doctor_note": c.doctor_note}
        for c in recent
    ]

    recent_ids = {r["consultation_id"] for r in recent_items}
    relevant = [r for r in relevant if not (r.get("kind") == "consultation" and r.get("consultation_id") in recent_ids)]

    all_reports = db.scalars(select(MedicalReport).where(MedicalReport.patient_id == patient.id).order_by(MedicalReport.uploaded_at.desc()).limit(100)).all()
    reports = all_reports[:5]  # listed in the context; every report can still be selected below
    report_list = [{"title": r.title, "type": r.report_type, "date": (r.report_date or r.uploaded_at.date()).isoformat(), "has_text": bool(r.extracted_text)} for r in reports]
    # When the patient asks about a report/test, include the most recent report text directly (not only via similarity search)
    # When the patient asks about a report/test, include the text of the report that best matches the question
    # (by title/content terms, e.g. "thyroid"), falling back to the most recent one.
    report_text = None
    with_text = [r for r in all_reports if r.extracted_text]
    if with_text and REPORT_CUES.search(query or ""):
        def overlap(r: MedicalReport) -> int:
            named = 100 if r.title.strip().lower() in (query or "").lower() else 0  # the patient named this report (e.g. "ask aira")
            return named + len(q_terms & _terms(f"{r.title} {r.report_type} {r.extracted_text[:1500]}")) + 3 * len(q_terms & _terms(r.title))
        best = max(with_text, key=lambda r: (overlap(r), r.uploaded_at))
        report_text = {"title": best.title, "date": (best.report_date or best.uploaded_at.date()).isoformat(), "text": best.extracted_text[:2500],
                       "check": summary_for_model(check_report(best.extracted_text))}
        # the report being discussed is given in full; excerpts of OTHER reports would only get mixed into the answer
        relevant = [r for r in relevant if r.get("kind") != "report"]

    return {
        "profile": {
            "name": patient.user.full_name.split()[0] if patient.user.full_name else None,
            "age": patient.age,
            "gender": patient.gender,
            "city": getattr(patient, "city", None),
            "smoking": patient.smoking_status,
            "alcohol": patient.alcohol_use,
            "preferred_language": patient.preferred_language,
        },
        "conditions": conditions,
        "resolved_conditions": resolved,
        "allergies": allergies,
        "medications": meds,
        "past_medications": [m for m in past_meds if drug_key(m) not in {drug_key(x["name"]) for x in meds}],
        "recent_consultations": recent_items,
        "relevant_memory": [
            {"kind": r.get("kind"), "date": r.get("date"), "text": r["text"][:600], "score": r["score"], "consultation_id": r.get("consultation_id")}
            for r in relevant
        ],
        "reports": report_list,
        "report_text": report_text,
        "has_reports": bool(report_list),
        "is_new_patient": not (conditions or allergies or meds or recent_items or resolved),
    }


def format_patient_context(ctx: dict) -> str:
    p = ctx["profile"]
    lines = ["--- Profile ---",
             f"Age: {p['age'] if p['age'] is not None else 'unknown'}; Gender: {p['gender'] or 'unknown'}; "
             f"Smoking: {p['smoking'] or 'unknown'}; Alcohol: {p['alcohol'] or 'unknown'}"]
    lines.append("--- Medical history (stored record) ---")
    lines.append("Known conditions: " + ("; ".join(f"{c['name']} ({c['status']}, {c['source']})" for c in ctx["conditions"]) or "none recorded"))
    if ctx["resolved_conditions"]:
        lines.append("Past/resolved conditions: " + ", ".join(ctx["resolved_conditions"]))
    lines.append("Allergies: " + ("; ".join(a["substance"] + (f" ({a['reaction']})" if a["reaction"] else "") for a in ctx["allergies"]) or "none recorded (ask if relevant)"))
    # name first, dose in brackets: the model must not copy "name dose frequency" back as a new medicine name
    lines.append("Current medications: " + ("; ".join(m["name"] + (f" ({', '.join(filter(None, [m['dosage'], m['frequency']]))})" if m["dosage"] or m["frequency"] else "")
                                                    for m in ctx["medications"]) or "none recorded (ask if relevant)"))
    if ctx.get("past_medications"):
        lines.append("Past medications (no longer taken): " + ", ".join(ctx["past_medications"]))

    if ctx["recent_consultations"]:
        lines.append("--- Previous consultations (AI-assisted summaries; possible explanations in them are NOT confirmed diagnoses) ---")
        for c in ctx["recent_consultations"]:
            line = f"  - {c['date']} \"{c['title']}\": {c['summary']} (risk then: {c['risk_level']})"
            if c.get("doctor_note"):
                line += f" | Doctor's review note: {c['doctor_note']}"
            lines.append(line)
    if ctx["relevant_memory"]:
        lines.append("--- Older records relevant to today's message (retrieved by similarity) ---")
        labels = {"statement": "patient said", "consultation": "earlier consultation", "report": "report excerpt"}
        for m in ctx["relevant_memory"]:
            lines.append(f"  - [{labels.get(m['kind'], m['kind'])}, {m.get('date') or 'date unknown'}] {m['text']}")
    if ctx["reports"]:
        lines.append("--- Uploaded reports ---")
        lines += [f"  - {r['date']}: {r['title']} ({r['type']}{'' if r['has_text'] else ', no readable text'})" for r in ctx["reports"]]
    if ctx.get("report_text"):
        rt = ctx["report_text"]
        lines.append(f"(The full text of the report \"{rt['title']}\" is given with the patient's latest message.)")
    if ctx["is_new_patient"]:
        lines.append("NOTE: This is a new patient with no stored history.")
    return "\n".join(lines)
