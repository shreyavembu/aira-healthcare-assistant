"""Conversation memory: how AIRA fits a long conversation into the LLM's limited context window.

Instead of sending the whole conversation every turn (slow, and eventually too long) or only the
last N messages (forgets earlier answers), AIRA builds a layered context:

  1. RECENT TURNS      - the last RECENT_WINDOW messages, word for word (normal chat history)
  2. EARLIER TURNS     - older messages compressed into a ledger of
                         "AIRA asked -> patient answered" pairs plus earlier patient statements,
                         so AIRA does not re-ask questions that were already answered
  3. RUNNING SUMMARY   - the consultation summary updated by the LLM every turn
  4. PATIENT RECORD    - structured history + labelled past consultations (built in services/patient_context.py)
"""
from app.models import Consultation, Message

RECENT_WINDOW = 10        # messages passed verbatim
MAX_LEDGER_ITEMS = 25     # older Q&A pairs kept in compressed form
MAX_ANSWER_CHARS = 220


def _short(text: str, limit: int = MAX_ANSWER_CHARS) -> str:
    text = " ".join((text or "").split())
    return text if len(text) <= limit else text[: limit - 1].rsplit(" ", 1)[0] + "…"


def english_text(m: Message) -> str:
    """English rendering stored for non-English messages (see ai/language.py), else the original text."""
    return (m.meta or {}).get("english") or m.content


def split_conversation(messages: list[Message], window: int = RECENT_WINDOW) -> tuple[list[Message], list[Message]]:
    chat = [m for m in messages if m.role in ("user", "assistant")]
    return chat[:-window] if len(chat) > window else [], chat[-window:]


def earlier_turns_ledger(older: list[Message]) -> list[str]:
    """Compress messages that fall outside the recent window into 'asked -> answered' pairs."""
    lines: list[str] = []
    pending_questions: list[str] = []
    for m in older:
        if m.role == "assistant":
            pending_questions = list((m.meta or {}).get("follow_up_questions") or [])
        else:
            answer = _short(english_text(m))
            if pending_questions:
                asked = " / ".join(_short(q, 120) for q in pending_questions)
                lines.append(f'AIRA asked: "{asked}" -> patient answered: "{answer}"')
            else:
                lines.append(f'Patient said: "{answer}"')
            pending_questions = []
    return lines[-MAX_LEDGER_ITEMS:]


def answered_questions(messages: list[Message]) -> list[str]:
    """Every follow-up question AIRA has asked in this consultation that the patient has since replied to."""
    asked: list[str] = []
    pending: list[str] = []
    for m in messages:
        if m.role == "assistant":
            pending = list((m.meta or {}).get("follow_up_questions") or [])
        elif pending:
            asked.extend(pending)
            pending = []
    return asked


def recent_chat_messages(recent: list[Message]) -> list[dict]:
    return [{"role": m.role, "content": m.content} for m in recent]


def qa_pairs(messages: list[Message]) -> list[tuple[list[str], str]]:
    """Every (questions AIRA asked, what the patient said next) pair in this consultation, oldest first."""
    pairs: list[tuple[list[str], str]] = []
    pending: list[str] = []
    for m in messages:
        if m.role == "assistant":
            pending = list((m.meta or {}).get("follow_up_questions") or [])
        elif m.role == "user" and pending:
            pairs.append((pending, english_text(m)))
            pending = []
    return pairs


def latest_turn_message(recent: list[Message], latest: Message, turn_number: int, report: dict | None = None) -> dict:
    """The final user message sent to the LLM.

    Small local models tend to copy their previous assistant turn when the chat history is replayed as
    alternating messages. Instead, the recent conversation is given as a transcript, followed by the
    patient's latest message and the answers they have already given, so the model's job is explicit:
    respond to the NEW message.
    """
    lines = ["=== CONVERSATION SO FAR (oldest first) ==="]
    earlier = [m for m in recent if m.id != latest.id and m.role in ("user", "assistant")]
    if not earlier:
        lines.append("(this is the first message of the consultation)")
    for m in earlier:
        if m.role == "user":
            lines.append(f"PATIENT: {_short(m.content, 600)}")
        else:
            meta = m.meta or {}
            lines.append(f"AIRA: {_short(meta.get('reply') or m.content, 600)}")
            if meta.get("follow_up_questions"):
                lines.append("AIRA asked: " + " | ".join(meta["follow_up_questions"]))
    pairs = qa_pairs([*earlier, latest])
    if pairs:
        lines.append("\n=== ANSWERS THE PATIENT HAS ALREADY GIVEN (use them; never ask these again) ===")
        for qs, answer in pairs[-8:]:
            lines.append(f'- You asked: "{" | ".join(_short(q, 120) for q in qs)}" -> patient said: "{_short(answer, 300)}"')
    if report:
        # placed right next to the question: small models ignore report text buried in the background record
        lines.append(f"\n=== THE PATIENT'S REPORT \"{report['title']}\" ({report['date']}): all values are below ===")
        lines.append(report["text"])
        if report.get("check"):
            lines.append(report["check"])
        lines.append("If the patient asks about this report, explain it in your reply NOW (up to 8 sentences; never say 'let me check'). "
                     "Use AIRA's automatic check (when given) for which values are high, low or outside the reference; for rows it does not cover, "
                     "compare the result with the reference on the same row. Name the values outside their range and what they can commonly mean, as "
                     "possibilities. Mention any value or range that is missing and any comment printed in the report. Suggest discussing "
                     "abnormal results with a doctor. Use only values in this report and never ask the patient for them.")
    lines.append("\n=== THE PATIENT'S LATEST MESSAGE (respond to THIS) ===")
    lines.append(latest.content.strip())
    task = ("\n=== YOUR TASK ===\nWrite AIRA's next turn as JSON. Your reply must respond specifically to the latest message: "
            "acknowledge what the patient just told you and use it. Do not repeat or paraphrase your previous reply. "
            "Do not ask anything the patient has already answered or anything already asked above; ask only NEW questions that would change the advice.")
    if turn_number >= 3:
        task += " You have enough information: give the assessment now (assessment.provided = true)."
    lines.append(task)
    return {"role": "user", "content": "\n".join(lines)}


def format_conversation_memory(consultation: Consultation, older: list[Message], all_messages: list[Message]) -> str:
    parts = ["=== THIS CONSULTATION (current complaint) ==="]
    parts.append(f"Started: {consultation.started_at.date().isoformat()}. Presenting complaint: {consultation.presenting_complaint or 'not yet stated'}")
    if consultation.summary:
        parts.append(f"Running summary so far: {consultation.summary}")
    if consultation.reopened_at:
        parts.append("Note: the patient has REOPENED this earlier consultation to continue it; time may have passed since the last message.")
    ledger = earlier_turns_ledger(older)
    if ledger:
        parts.append("Earlier in this consultation (older messages, compressed):")
        parts += [f"  - {line}" for line in ledger]
    asked = answered_questions(all_messages)
    if asked:
        parts.append("Questions you have ALREADY asked and the patient has answered (do NOT ask them again; use the answers):")
        parts += [f"  - {_short(q, 140)}" for q in asked[-15:]]
    return "\n".join(parts)
