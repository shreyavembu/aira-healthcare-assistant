"""Retrieval helpers used by the AIRA pipeline."""
import logging
import re

from app.config import get_settings
from app.rag.store import KNOWLEDGE, MEMORY, get_store

log = logging.getLogger("aira.rag")


_STOP = set("a an the and or of to in on for with my i me is are was have has had it this that be been at by from about what how why when do does can could should would feel feeling very some any".split())


def _terms(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z]{3,}", text.lower()) if w not in _STOP}


def _hybrid_rerank(query: str, hits: list[dict]) -> list[dict]:
    """Vector similarity + a small lexical-overlap bonus (helps with specific terms like 'dengue', 'gums')."""
    q = _terms(query)
    if not q:
        return hits
    for h in hits:
        body = _terms(h["text"])
        overlap = len(q & body) / len(q)
        title_bonus = 0.05 if q & _terms(h.get("title") or "") else 0.0
        h["vector_score"] = h["score"]
        h["score"] = round(h["score"] + 0.15 * overlap + title_bonus, 3)
    return sorted(hits, key=lambda h: h["score"], reverse=True)


def retrieve_knowledge(query: str, k: int | None = None) -> list[dict]:
    s = get_settings()
    k = k or s.rag_top_k
    try:
        hits = get_store().search(KNOWLEDGE, query, limit=max(12, k * 3), min_score=s.rag_min_score)
    except Exception as e:  # vector DB / embedding model unavailable -> degrade gracefully
        log.warning("Knowledge retrieval unavailable: %s", e)
        return []
    hits = _hybrid_rerank(query, hits)[:k]
    return [
        {
            "title": h.get("title"), "section": h.get("section"), "source_name": h.get("source_name"),
            "source_url": h.get("source_url"), "score": h["score"], "text": h["text"],
        }
        for h in hits
    ]


MEMORY_MIN_SCORE = 0.58
MEMORY_MARGIN = 0.08


def retrieve_patient_memory(patient_id: int, query: str, k: int = 3, exclude_consultation: int | None = None) -> list[dict]:
    try:
        hits = get_store().search(MEMORY, query, limit=k * 3 + 2, patient_id=patient_id, min_score=MEMORY_MIN_SCORE)
    except Exception as e:
        log.warning("Patient memory retrieval unavailable: %s", e)
        return []
    # keep only the clearly related items: close to the best match (measured on demo data: unrelated
    # complaints score about 0.45-0.51 against a patient's memory, related history 0.58-0.85)
    if hits:
        best = max(h["score"] for h in hits)
        hits = [h for h in hits if h["score"] >= best - MEMORY_MARGIN]
    # defence in depth: the vector query is already filtered by patient_id; re-check before use
    hits = [h for h in hits if h.get("patient_id") == patient_id]
    return [h for h in hits if h.get("consultation_id") != exclude_consultation][:k]


def remember_consultation(patient_id: int, consultation_id: int, date: str, summary: str, risk: str) -> None:
    """Index a consultation summary into the patient's semantic memory."""
    if not summary:
        return
    try:
        get_store().upsert(MEMORY, [{
            "id": f"consultation:{consultation_id}",
            "text": f"Consultation on {date}: {summary}",
            "payload": {"patient_id": patient_id, "kind": "consultation", "consultation_id": consultation_id, "date": date, "risk_level": risk},
        }])
    except Exception as e:
        log.warning("Could not index consultation memory: %s", e)


def remember_statement(patient_id: int, consultation_id: int, message_id: int, date: str, text: str) -> None:
    """Index what the patient said (English rendering) so later consultations can recall it. Always tagged with patient_id."""
    text = " ".join((text or "").split())
    if len(text) < 12:
        return
    try:
        get_store().upsert(MEMORY, [{
            "id": f"statement:{message_id}",
            "text": f"Patient said on {date}: {text[:800]}",
            "payload": {"patient_id": patient_id, "kind": "statement", "consultation_id": consultation_id, "message_id": message_id, "date": date},
        }])
    except Exception as e:
        log.warning("Could not index patient statement: %s", e)


def remember_report(patient_id: int, report_id: int, title: str, date: str, text: str) -> None:
    from app.rag.ingest import chunk_markdown

    if not text.strip():
        return
    try:
        get_store().upsert(MEMORY, [
            {
                "id": f"report:{report_id}:{i}",
                "text": c["text"],
                "payload": {"patient_id": patient_id, "kind": "report", "report_id": report_id, "title": title, "date": date},
            }
            for i, c in enumerate(chunk_markdown(text, f"Medical report: {title} ({date})", max_chars=800))
        ])
    except Exception as e:
        log.warning("Could not index report: %s", e)


def forget_report(report_id: int) -> None:
    try:
        get_store().delete_by(MEMORY, "report_id", report_id)
    except Exception as e:
        log.warning("Could not remove report from memory: %s", e)
