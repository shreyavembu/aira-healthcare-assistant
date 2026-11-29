"""The AIRA conversation pipeline.

    patient message (text / transcribed voice)
      -> store message
      -> deterministic safety pre-check (red flags)
      -> retrieve patient history (structured record + semantic memory)
      -> retrieve medical knowledge (RAG, Qdrant)
      -> pretrained LLM (structured JSON: intent, extraction, follow-ups, assessment)
      -> safety review (rules on extracted symptoms + output guard)
      -> persist symptoms / history updates / assessment / summary
      -> response to frontend

`run_turn` is a generator of progress events so the UI can show each stage live (SSE).
"""
import json
import logging
import re
from difflib import SequenceMatcher
import time
from collections.abc import Iterator

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.language import needs_translation, to_english
from app.ai.llm import LLMError, get_llm, parse_json
from app.ai.memory import RECENT_WINDOW, answered_questions, format_conversation_memory, latest_turn_message, split_conversation
from app.ai.prompts import RESPONSE_SCHEMA, SYSTEM_PROMPT, build_context_message
from app.models import Allergy, Assessment, Consultation, MedicalCondition, Medication, Message, Patient, Referral, Symptom
from app.models._common import utcnow
from app.rag.retriever import remember_consultation, remember_statement, retrieve_knowledge
from app.safety.guard import DISCLAIMER, apply_output_guard
from app.safety.red_flags import detect_red_flags, max_risk, rule_risk
from app.services.doctor_recommendation import decide, recommendation_view, save_referral
from app.services.history_extraction import (allergy_key, clean_medication, condition_key, detect_stated_allergies, detect_stated_conditions,
                                             drug_key, is_grounded, medication_status, normalise_dose, same_drug)
from app.services.patient_context import build_patient_context, format_patient_context

log = logging.getLogger("aira.pipeline")

HISTORY_WINDOW = RECENT_WINDOW  # recent messages passed verbatim; older ones are compressed (see ai/memory.py)

STAGES = {
    "received": "Message received",
    "translating": "Understanding your language",
    "safety_precheck": "Checking for warning signs",
    "patient_context": "Retrieving your health history",
    "knowledge": "Searching medical knowledge base",
    "reasoning": "AIRA is analysing",
    "safety_review": "Safety review",
    "saving": "Updating your records",
}

LIKELIHOOD_CONF = {"low": 0.3, "moderate": 0.6, "high": 0.8}


def _stage(name: str, **extra) -> dict:
    return {"type": "stage", "stage": name, "label": STAGES[name], **extra}


def _norm(s: str | None) -> str:
    return (s or "").strip().lower()


def _clean(v) -> str | None:
    v = (v or "").strip() if isinstance(v, str) else v
    return v or None


def run_turn(db: Session, consultation: Consultation, patient: Patient, content: str, input_mode: str = "text",
             language: str | None = None) -> Iterator[dict]:
    t0 = time.perf_counter()
    timings: dict[str, float] = {}

    def mark(name: str, start: float):
        timings[name] = round(time.perf_counter() - start, 2)

    # 1. store the patient message
    user_msg = Message(consultation_id=consultation.id, patient_id=patient.id, role="user", content=content.strip(),
                       input_mode=input_mode, language=language or consultation.language or "en")
    consultation.messages.append(user_msg)
    if not consultation.presenting_complaint:
        consultation.presenting_complaint = content.strip()[:500]
    db.commit()
    yield _stage("received", message_id=user_msg.id)
    llm = get_llm()

    # 1b. multilingual: English rendering of non-English input (for retrieval + safety rules)
    english = content
    if needs_translation(content):
        s = time.perf_counter()
        yield _stage("translating")
        english = to_english(llm, content) or content
        user_msg.meta = {"english": english}
        db.commit()
        mark("translating", s)

    def en(m: Message) -> str:
        return (m.meta or {}).get("english") or m.content

    # 2. deterministic safety pre-check over all patient text in this consultation (original + English)
    s = time.perf_counter()
    yield _stage("safety_precheck")
    user_msgs = [m for m in consultation.messages if m.role == "user"]
    patient_text = " \n".join(m.content + (f" \n{en(m)}" if en(m) != m.content else "") for m in user_msgs)
    known_symptoms = [{"name": x.name, "duration": x.duration, "severity": x.severity, "onset": x.onset} for x in consultation.symptoms]
    flags = detect_red_flags(patient_text, [x["name"] for x in known_symptoms], patient.age)
    mark("safety_precheck", s)

    # 3. patient history (structured + semantic memory)
    s = time.perf_counter()
    yield _stage("patient_context")
    # retrieval query = latest message + the complaint it belongs to, so short answers ("no wheezing") still find related history
    first_en = en(user_msgs[0]) if user_msgs else english
    history_query = " ".join(dict.fromkeys([english, first_en, *(x["name"] for x in known_symptoms)]))[:1000]
    ctx = build_patient_context(db, patient, history_query, consultation.id)
    mark("patient_context", s)
    yield {"type": "context", "patient_context": {k: ctx[k] for k in ("conditions", "allergies", "medications", "recent_consultations", "relevant_memory", "is_new_patient")}}

    # 4. medical knowledge retrieval (RAG)
    s = time.perf_counter()
    yield _stage("knowledge")
    first = en(user_msgs[0]) if user_msgs else english
    rag_query = " ".join(filter(None, [
        english,
        first if first != english else None,
        " ".join(x["name"] for x in known_symptoms),
        " ".join(c["name"] for c in ctx["conditions"][:3]),
    ]))[:1000]
    knowledge = retrieve_knowledge(rag_query)
    mark("knowledge", s)
    yield {"type": "knowledge", "sources": [{k: v for k, v in kn.items() if k != "text"} for kn in knowledge]}

    # 5. LLM reasoning
    s = time.perf_counter()
    yield _stage("reasoning")
    turn_number = sum(1 for m in consultation.messages if m.role == "user")
    older, recent = split_conversation(consultation.messages, HISTORY_WINDOW)
    conversation_memory = format_conversation_memory(consultation, older, consultation.messages)
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "system", "content": build_context_message(format_patient_context(ctx), known_symptoms, knowledge, [f.to_dict() for f in flags],
                                                            turn_number, _history_hint(ctx), conversation_memory)},
        latest_turn_message(recent, user_msg, turn_number, ctx.get("report_text")),
    ]
    result: dict | None = None
    error: str | None = None
    previous_reply = next(((m.meta or {}).get("reply") or m.content for m in reversed(consultation.messages) if m.role == "assistant"), None)
    repetition_retried = False
    repetitions = 0
    for attempt in range(3):
        try:
            raw = llm.chat(messages, json_schema=RESPONSE_SCHEMA, temperature=0.7 if repetitions else None)
            result = parse_json(raw)
        except LLMError as e:
            error = str(e)
            break
        except (json.JSONDecodeError, KeyError, TypeError) as e:
            error = f"Could not parse model output: {e}"
            log.warning("Attempt %d: %s", attempt + 1, error)
            continue
        # Guard against a known small-LLM failure: copying its previous reply instead of answering the new message
        if previous_reply and _is_repetition(str(result.get("reply", "")), previous_reply):
            repetitions += 1
            repetition_retried = True
            if attempt < 2:
                log.info("Model repeated its previous reply (attempt %d); retrying with a corrective instruction", attempt + 1)
                messages = [*messages, {"role": "assistant", "content": raw},
                            {"role": "user", "content": (
                                "That draft repeats your previous reply. The patient has given NEW information: "
                                f"\"{english[:500]}\". Write a different reply that starts by acknowledging exactly what they just said, "
                                "updates your view using their answers, and asks only new questions. Respond with the JSON object only.")}]
                continue
            # still repeating after two corrections: keep the structured data but never show the copied text
            log.warning("Model kept repeating its previous reply; using a neutral acknowledgement instead")
            result["reply"] = _acknowledgement(result, language or consultation.language or "en")
        # Report questions: the model sometimes defers ("let me check the values first") instead of explaining
        if ctx.get("report_text") and attempt < 2 and _stalled(str(result.get("reply", ""))):
            log.info("Model deferred instead of explaining the report; retrying with a corrective instruction")
            messages = [*messages, {"role": "assistant", "content": raw},
                        {"role": "user", "content": "You have not explained the report yet. Explain it now in the reply: name each value "
                                                    "that is outside the reference printed on its row, what it can commonly mean, any missing "
                                                    "value or printed comment, and suggest discussing it with a doctor. Respond with the JSON object only."}]
            continue
        break
    mark("reasoning", s)

    # 6. safety review: rules again on LLM-extracted (English) symptoms, then output guard
    s = time.perf_counter()
    yield _stage("safety_review")
    ai_available = result is not None
    if result is None:
        result = _fallback_result(error or "unknown error", flags)
    extracted = result.get("extracted") or {}
    extracted_names = [x.get("name", "") for x in extracted.get("symptoms") or []]
    flags = detect_red_flags(patient_text, [x["name"] for x in known_symptoms] + extracted_names, patient.age)
    assessment_data = result.get("assessment") or {}
    if not assessment_data.get("provided"):
        assessment_data = None
    result["assessment"] = assessment_data
    # an emergency always produces an assessment record, even if the LLM was still asking questions
    if assessment_data is None and rule_risk(flags) in ("emergency", "high"):
        result["assessment"] = assessment_data = {
            "provided": True, "possible_conditions": [], "risk_level": rule_risk(flags),
            "reasoning": "AIRA's safety rules detected warning signs in your description that need prompt medical attention.",
            "recommendations": [], "self_care": [], "when_to_seek_care": [], "sources_used": [],
        }
    result = apply_output_guard(result, flags)
    _medicine_cautions(result, [c["name"] for c in ctx["conditions"]])
    result["reply"] = _drop_unrelated_allergy_claims(result.get("reply", ""), [a["substance"] for a in ctx["allergies"]]) or result.get("reply", "")
    mark("safety_review", s)

    # 7. persist
    yield _stage("saving")
    s = time.perf_counter()
    lang = _clean(result.get("language")) or user_msg.language
    user_msg.language = lang[:10]
    consultation.language = lang[:10]

    history_updates = _apply_extraction(db, consultation, patient, extracted, patient_text)

    sources = []
    used = set(assessment_data.get("sources_used") or []) if assessment_data else set()
    for i, kn in enumerate(knowledge, 1):
        sources.append({"n": i, "title": kn["title"], "section": kn["section"], "source_name": kn.get("source_name"),
                        "source_url": kn.get("source_url"), "score": kn["score"], "cited": i in used})

    already_asked = answered_questions(consultation.messages)
    reply, questions_in_reply = _split_reply(result["reply"])
    follow_ups: list[str] = []
    for q in result.get("follow_up_questions") or []:
        q = q.strip() if isinstance(q, str) else ""
        if q and not any(_same_question(q, a) for a in [*already_asked, *follow_ups]):
            follow_ups.append(q)
    # questions the model wrote inside its reply are kept only if they ask something new
    for q in questions_in_reply:
        if not any(_same_question(q, a) for a in [*already_asked, *follow_ups]) and not _covered(q, [*already_asked, *follow_ups]):
            follow_ups.append(q)
    follow_ups = follow_ups[:3]
    if result.get("final_risk_level") == "emergency":
        follow_ups = []  # urgent guidance first: no questioning in an emergency
        reply = _drop_questioning(reply)
    if not reply:
        reply = (" ".join(f.advice for f in flags if f.level == "emergency") if result.get("final_risk_level") == "emergency" else "") \
            or _acknowledgement(result, lang)
    content_out = reply + ("\n\n" + "\n".join(f"{i}. {q}" for i, q in enumerate(follow_ups, 1)) if follow_ups else "")

    assistant_msg = Message(
        consultation_id=consultation.id, patient_id=patient.id, role="assistant", content=content_out, language=lang[:10],
        meta={
            "reply": reply,
            "follow_up_questions": follow_ups,
            "intent": result.get("intent"),
            "needs_more_info": bool(result.get("needs_more_info")),
            "risk_level": result["final_risk_level"],
            "rule_risk_level": result["rule_risk_level"],
            "llm_risk_level": result["llm_risk_level"],
            "red_flags": [f.to_dict() for f in flags],
            "sources": sources,
            "patient_context_used": {
                "conditions": [c["name"] for c in ctx["conditions"]],
                "medications": [m["name"] for m in ctx["medications"]],
                "allergies": [a["substance"] for a in ctx["allergies"]],
                "previous_consultations": len(ctx["recent_consultations"]) + len(ctx["relevant_memory"]),
                "previous_consultation_list": [
                    {"id": c["consultation_id"], "date": c["date"], "title": c["title"]} for c in ctx["recent_consultations"]
                ],
                "memory_items": [{"kind": m["kind"], "date": m.get("date")} for m in ctx["relevant_memory"]],
                "reports_considered": [r["title"] for r in ctx["reports"]],
                "earlier_messages_compressed": len(older),
                "questions_already_answered": len(already_asked),
                "repetition_retried": repetition_retried,
                "is_new_patient": ctx["is_new_patient"],
            },
            "history_updates": history_updates,
            "ai_available": ai_available,
            "model": f"{llm.name}:{llm.model}",
            "disclaimer": DISCLAIMER,
            "timings": timings,
        },
    )
    consultation.messages.append(assistant_msg)
    db.flush()

    assessment = None
    if assessment_data:
        conds = assessment_data.get("possible_conditions") or []
        assessment = Assessment(
            consultation_id=consultation.id, patient_id=patient.id, message_id=assistant_msg.id,
            possible_conditions=conds, risk_level=result["final_risk_level"], red_flags=[f.to_dict() for f in flags],
            reasoning=assessment_data.get("reasoning"), recommendations=assessment_data.get("recommendations") or [],
            self_care=assessment_data.get("self_care") or [], when_to_seek_care=assessment_data.get("when_to_seek_care") or [],
            sources=[x for x in sources if x["cited"]] or sources, model_name=f"{llm.name}:{llm.model}",
            confidence=LIKELIHOOD_CONF.get(conds[0].get("likelihood")) if conds else None,
        )
        db.add(assessment)

    # Doctor recommendation (rules decide; emergency overrides routine referrals)
    if assessment is not None or result["final_risk_level"] in ("moderate", "high", "emergency"):
        db.flush()
        rec = decide(result["final_risk_level"], assessment_data, [x.name for x in consultation.symptoms], patient_text,
                     [c["name"] for c in ctx["conditions"]], patient.age, [f.title for f in flags])
        previous = db.scalars(select(Referral).where(Referral.consultation_id == consultation.id).order_by(Referral.id.desc()).limit(1)).first()
        changed = previous is None or previous.urgency != rec.urgency or (previous.specialty.code if previous.specialty else None) != rec.specialty_code
        if rec.needed and changed:
            save_referral(db, consultation.id, patient.id, assessment.id if assessment else None, rec)

    consultation.risk_level = max_risk(consultation.risk_level, result["final_risk_level"]) if result["final_risk_level"] != "unknown" else consultation.risk_level
    if ai_available:
        if _clean(result.get("summary")):
            consultation.summary = result["summary"].strip()
        if _clean(result.get("title")) and (consultation.title == "New consultation" or turn_number <= 2):
            consultation.title = result["title"].strip()[:200]
    db.commit()
    db.refresh(consultation)
    mark("saving", s)
    timings["total"] = round(time.perf_counter() - t0, 2)
    assistant_msg.meta = {**assistant_msg.meta, "timings": timings}
    db.commit()

    if consultation.summary:
        remember_consultation(patient.id, consultation.id, consultation.started_at.date().isoformat(), consultation.summary, consultation.risk_level)
    remember_statement(patient.id, consultation.id, user_msg.id, user_msg.created_at.date().isoformat(), english)

    latest_referral = db.scalars(select(Referral).where(Referral.consultation_id == consultation.id).order_by(Referral.id.desc()).limit(1)).first()
    yield {"type": "result", "user_message": user_msg, "assistant_message": assistant_msg, "assessment": assessment,
           "history_updates": history_updates, "recommendation": recommendation_view(db, latest_referral, patient)}


ASTHMA_IBUPROFEN = "Ibuprofen and other anti-inflammatory painkillers may not be suitable for some people with asthma; check with a pharmacist or doctor first."


# Allergy -> words that ARE related to it (same drug family or a known cross-reaction)
ALLERGY_FAMILIES = {
    "penicillin": ["penicillin", "amoxicillin", "amoxycillin", "ampicillin", "augmentin", "cloxacillin", "cephal", "cefa", "cef", "antibiotic"],
    "sulfa": ["sulfa", "sulpha", "sulfonamide", "sulfamethoxazole", "co-trimoxazole", "cotrimoxazole", "antibiotic"],
    "aspirin": ["aspirin", "ibuprofen", "nsaid", "naproxen", "diclofenac", "anti-inflammatory", "painkiller"],
    "ibuprofen": ["ibuprofen", "aspirin", "nsaid", "naproxen", "diclofenac", "anti-inflammatory", "painkiller"],
}
UNRELATED_MEDICINES = re.compile(r"\b(antihistamines?|cetirizine|loratadine|fexofenadine|levocetirizine|paracetamol|acetaminophen|inhalers?|"
                                 r"salbutamol|budesonide|nasal spray|steroid spray|ors|saline)\b", re.I)


def _drop_unrelated_allergy_claims(reply: str, allergies: list[str]) -> str:
    """Remove sentences that tie a recorded allergy to an unrelated medicine (seen in testing:
    "As you're allergic to penicillin, make sure the antihistamine isn't related to that allergy")."""
    keys = [k for a in allergies for k in ALLERGY_FAMILIES if k in a.lower()]
    if not keys:
        return reply
    out = []
    for para in reply.split("\n"):
        kept = []
        for sentence in re.split(r"(?<=[.!?])\s+", para):
            low = sentence.lower()
            mentions_allergy = any(k in low for k in keys) and "allerg" in low
            related = any(w in low for k in keys for w in ALLERGY_FAMILIES[k] if w != k)
            if mentions_allergy and not related and UNRELATED_MEDICINES.search(sentence):
                continue
            kept.append(sentence)
        out.append(" ".join(kept).strip())
    return "\n".join(out).strip()


def _medicine_cautions(result: dict, conditions: list[str]) -> None:
    """Deterministic caution for a well-known interaction the model sometimes forgets (asthma + ibuprofen/NSAIDs)."""
    if not any("asthma" in c.lower() for c in conditions):
        return
    a = result.get("assessment") or {}
    text = " ".join([result.get("reply", ""), *(a.get("recommendations") or []), *(a.get("self_care") or [])]).lower()
    if re.search(r"\b(ibuprofen|nsaids?|naproxen|diclofenac|aspirin)\b", text) and "asthma" not in text.split("ibuprofen")[-1][:200]:
        result["reply"] = result.get("reply", "").rstrip() + " " + ASTHMA_IBUPROFEN
        if a:
            a.setdefault("recommendations", []).append(ASTHMA_IBUPROFEN)


def _fallback_result(error: str, flags) -> dict:
    """Used when the LLM is unavailable: the deterministic safety layer still protects the patient."""
    log.error("LLM unavailable: %s", error)
    if flags and rule_risk(flags) == "emergency":
        reply = "The AI reasoning engine is currently unavailable, but AIRA's safety rules detected warning signs."
    elif flags:
        reply = ("The AI reasoning engine is currently unavailable. AIRA's safety rules noticed: "
                 + "; ".join(f.advice for f in flags))
    else:
        reply = ("I'm sorry, AIRA's AI reasoning engine (local LLM) is currently unavailable, so I can't analyse your message right now. "
                 "Your message has been saved. Please make sure Ollama is running and try again. If you feel unwell or are worried, contact a doctor.")
    return {"intent": "other", "language": "", "reply": reply, "follow_up_questions": [], "needs_more_info": False,
            "extracted": {"symptoms": [], "conditions": [], "medications": [], "allergies": []},
            "assessment": {"provided": False, "risk_level": "low"}, "summary": "", "title": "", "error": error}


def _apply_extraction(db: Session, consultation: Consultation, patient: Patient, extracted: dict, patient_text: str = "") -> list[dict]:
    """Persist structured information: consultation symptoms + patient-reported history.

    History items (conditions/medications/allergies) are saved only if they are GROUNDED in the
    patient's own words (services/history_extraction.py). The LLM's suggestions are combined with a
    rule-based detector so explicit statements like "I was diagnosed with eczema" are not missed,
    while AI-generated possibilities are never stored as the patient's history.
    """
    updates: list[dict] = []
    llm_conditions = [c for c in (extracted.get("conditions") or []) if is_grounded(c.get("name", ""), patient_text)]
    rule_conditions = [{"name": n, "status": "active"} for n in detect_stated_conditions(patient_text)]
    llm_allergies = [a for a in (extracted.get("allergies") or []) if is_grounded(a.get("substance", ""), patient_text)]
    rule_allergies = [{"substance": n} for n in detect_stated_allergies(patient_text)]
    extracted = {
        **extracted,
        "conditions": llm_conditions + [c for c in rule_conditions if _norm(c["name"]) not in {_norm(x.get("name")) for x in llm_conditions}],
        "allergies": llm_allergies + [a for a in rule_allergies if _norm(a["substance"]) not in {_norm(x.get("substance")) for x in llm_allergies}],
        "medications": extracted.get("medications") or [],  # checked below: the patient must say they take it
    }

    existing = {_norm(x.name): x for x in consultation.symptoms}
    for item in extracted.get("symptoms") or []:
        name = _clean(item.get("name"))
        if not name:
            continue
        sym = existing.get(_norm(name))
        if sym is None:
            sym = Symptom(consultation_id=consultation.id, patient_id=patient.id, name=name[:200].lower())
            db.add(sym)
            consultation.symptoms.append(sym)
            existing[_norm(name)] = sym
        for field in ("duration", "severity", "onset", "notes"):
            val = _clean(item.get(field))
            if val and _norm(val) not in ("unknown", "n/a", "none"):
                setattr(sym, field, str(val)[:100] if field != "notes" else val)

    known_conditions = {condition_key(c.name) for c in patient.conditions}
    for item in extracted.get("conditions") or []:
        name = _clean(item.get("name"))
        if name and condition_key(name) not in known_conditions:
            status = _norm(item.get("status"))
            db.add(MedicalCondition(patient_id=patient.id, name=name[:200], status=status if status in ("active", "resolved", "chronic") else "active",
                                    source="conversation", source_consultation_id=consultation.id,
                                    notes=f"Reported during consultation on {utcnow().date().isoformat()}"))
            known_conditions.add(condition_key(name))
            updates.append({"type": "condition", "name": name})

    # Medications: saved only when the patient states they take (or took) it, matched by drug name so
    # "Budesonide inhaler 200 mcg twice daily" is recognised as the recorded "Budesonide inhaler".
    # Existing records are never changed automatically; differences are reported for the patient to review.
    for item in extracted.get("medications") or []:
        name, dosage, frequency = clean_medication(_clean(item.get("name")) or "", _clean(item.get("dosage")), _clean(item.get("frequency")))
        if not name or not drug_key(name):
            continue
        status = medication_status(name, patient_text)
        if status is None:  # only mentioned or asked about: not evidence that the patient takes it
            continue
        existing = next((m for m in patient.medications if same_drug(m.name, name)), None)
        if existing is None:
            med = Medication(patient_id=patient.id, name=name[:200], dosage=dosage, frequency=frequency, active=status == "current",
                             source="conversation", source_consultation_id=consultation.id,
                             notes=None if status == "current" else "Patient said they no longer take this.")
            db.add(med)
            patient.medications.append(med)
            updates.append({"type": "medication" if status == "current" else "past_medication", "name": name})
            continue
        if status == "past" and existing.active:
            updates.append({"type": "review", "name": existing.name,
                            "note": f"you mentioned you no longer take {existing.name}. please update your health record if that is right."})
        elif dosage and existing.dosage and normalise_dose(dosage) not in normalise_dose(f"{existing.dosage} {existing.frequency or ''}"):
            updates.append({"type": "review", "name": existing.name,
                            "note": f"you mentioned {existing.name} {dosage}, but your record says {existing.dosage}. please check your health record."})

    known_allergies = {allergy_key(a.substance) for a in patient.allergies}
    for item in extracted.get("allergies") or []:
        name = _clean(item.get("substance"))
        if name and allergy_key(name) not in known_allergies and _norm(name) not in ("none", "no known allergies", "nkda"):
            db.add(Allergy(patient_id=patient.id, substance=name[:200], reaction=_clean(item.get("reaction")),
                           source="conversation", source_consultation_id=consultation.id))
            known_allergies.add(allergy_key(name))
            updates.append({"type": "allergy", "name": name})
    return updates



_NUMBERED = re.compile(r"^\s*(\d+[.)]|[-*•])\s+")


_DEFERRING = re.compile(r"\b(let me (check|review|look|start|go through)|i('ll| will) (check|review|look|go through|start by))\b", re.I)


def _stalled(reply: str) -> bool:
    """A reply that only announces it will look at the report, without any value in it."""
    return bool(_DEFERRING.search(reply)) and not re.search(r"\d", reply)


def _split_reply(reply: str) -> tuple[str, list[str]]:
    """Separate the explanatory reply from any questions embedded in it.

    The prompt asks for questions only in follow_up_questions, but models sometimes put them (or a
    numbered list copied from an earlier turn) inside the reply. Those questions are returned so they
    can be de-duplicated against questions the patient has already answered.
    """
    kept_lines, questions = [], []
    for para in (reply or "").split("\n"):
        if _NUMBERED.match(para) and para.rstrip().endswith(("?", "？")):
            questions.append(_NUMBERED.sub("", para).strip())
            continue
        sentences = re.split(r"(?<=[.!?।。？])\s+", para)
        kept = []
        for x in sentences:
            if x.rstrip().endswith(("?", "？")) and not x.startswith("⚠️"):
                questions.append(_NUMBERED.sub("", x).strip())
            else:
                kept.append(x)
        kept_lines.append(" ".join(kept).strip())
    text = "\n".join(kept_lines)
    return re.sub(r"\n{3,}", "\n\n", text).strip(), [q for q in questions if len(q) > 3]


_QUESTIONING = re.compile(r"\b(questions?|let me ask|tell me|could you|can you|let me help (you )?figure|better understand|let me (check|understand|know)|let's (talk|check|look|go through|understand)|i will check|details you can share|key points|more about (your|this|what))\b", re.I)


def _drop_questioning(reply: str) -> str:
    """In an emergency, remove sentences that announce more questioning ("let me ask a few questions…").

    Measured on 17 Nov 2026: both the original and the fine-tuned model often keep asking questions in
    emergencies even when the safety alerts are in their context, so this is enforced here, not in the prompt.
    """
    kept = []
    for para in reply.split("\n"):
        sentences = re.split(r"(?<=[.!?])\s+", para)
        kept.append(" ".join(x for x in sentences if x.startswith("⚠️") or not _QUESTIONING.search(x)).strip())
    return re.sub(r"\n{3,}", "\n\n", "\n".join(kept)).strip()


def _acknowledgement(result: dict, lang: str = "en") -> str:
    """Neutral reply used when the model's own text cannot be shown (e.g. it repeated itself)."""
    reasoning = ((result.get("assessment") or {}).get("reasoning") or "").strip()
    if reasoning:
        return reasoning
    return "Thank you, I've noted your answers." if lang.startswith("en") else (result.get("reply") or "")


def _history_hint(ctx: dict) -> str | None:
    """Explicit nudge so the LLM visibly uses stored history instead of asking generic questions."""
    parts = []
    if ctx["conditions"]:
        names = ", ".join(c["name"] for c in ctx["conditions"])
        parts.append(f"This patient has known conditions ({names}). In your reply, say how the complaint may relate to them, "
                     "and tailor the follow-up questions to them (e.g. for asthma: wheeze, breathlessness, reliever-inhaler use).")
    if ctx["medications"]:
        parts.append("Consider the current medications when advising; do not ask whether they take medicines — you already know.")
    if ctx["recent_consultations"] or ctx["relevant_memory"]:
        parts.append("If the complaint resembles a previous consultation, or the patient refers to 'last time', mention what happened then (date and outcome).")
    return " ".join(parts) or None


def _similar(a: str, b: str, threshold: float = 0.8) -> bool:
    a, b = " ".join(a.lower().split()), " ".join(b.lower().split())
    return a == b or SequenceMatcher(None, a, b).ratio() >= threshold


_QWORDS = set("have has had you your any did do does is are was were been the a an of to in on for or and with how what when where which since this that there it be feel feeling noticed experienced experiencing could would can let know tell please me also any".split())


def _same_question(a: str, b: str) -> bool:
    """Same question asked again, allowing rewording ("wheezing or difficulty breathing" ~ "difficulty breathing or wheezing")."""
    if _similar(a, b):
        return True
    wa = {w.rstrip("s") for w in re.findall(r"[a-z]+", a.lower()) if w not in _QWORDS and len(w) > 2}
    wb = {w.rstrip("s") for w in re.findall(r"[a-z]+", b.lower()) if w not in _QWORDS and len(w) > 2}
    return bool(wa and wb) and len(wa & wb) / len(wa | wb) >= 0.6


def _covered(q: str, others: list[str]) -> bool:
    """Most of the question's content words already appear in other questions (a merged re-ask of them)."""
    words = {w.rstrip("s") for w in re.findall(r"[a-z]+", q.lower()) if w not in _QWORDS and len(w) > 2}
    pool = {w.rstrip("s") for o in others for w in re.findall(r"[a-z]+", o.lower()) if w not in _QWORDS and len(w) > 2}
    return bool(words) and len(words & pool) / len(words) >= 0.5


def _is_repetition(new_reply: str, previous_reply: str) -> bool:
    """True when the model has essentially copied its previous reply."""
    return bool(new_reply.strip()) and (new_reply.strip()[:120] == previous_reply.strip()[:120] or _similar(new_reply, previous_reply, 0.9))
