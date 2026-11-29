"""Output safety constraints applied to every LLM response before it reaches the patient."""
import re

from app.config import get_settings
from app.safety.red_flags import RISK_ORDER, RedFlag, max_risk

DISCLAIMER = (
    "AIRA provides AI-assisted health information, not a medical diagnosis. "
    "Please consult a qualified healthcare professional for medical advice."
)

# Phrases that present a diagnosis as certain -> soften them.
_DEFINITIVE = [
    (re.compile(r"\byou (definitely|certainly|clearly) have\b", re.I), "you may have"),
    (re.compile(r"\bI (can )?diagnose you with\b", re.I), "your symptoms could be consistent with"),
    (re.compile(r"\byour diagnosis is\b", re.I), "one possible explanation is"),
    (re.compile(r"\bthis is definitely\b", re.I), "this may be"),
]

# Prescription-only drugs the assistant must not recommend starting on its own.
_PRESCRIPTION_HINTS = re.compile(r"\b(start|take|begin)\s+(a course of\s+)?(antibiotics?|amoxicillin|azithromycin|ciprofloxacin|steroids?|prednisolone|opioids?|tramadol|codeine)\b", re.I)


def soften(text: str) -> str:
    for pattern, repl in _DEFINITIVE:
        text = pattern.sub(repl, text)
    text = _PRESCRIPTION_HINTS.sub(lambda m: f"ask a doctor whether {m.group(3)} {'are' if m.group(3).endswith('s') else 'is'} appropriate", text)
    return text


def emergency_banner(flags: list[RedFlag]) -> str:
    num = get_settings().emergency_number
    top = [f for f in flags if f.level == "emergency"]
    reasons = "; ".join(f.title for f in top)
    if [f.code for f in top] == ["self_harm"]:
        return ("⚠️ URGENT: Thank you for telling me. You deserve support right now. If you might act on these thoughts or are in danger, "
                f"call {num} now. You can also call Tele-MANAS on 14416 (free, 24x7) and stay with someone you trust.")
    steps = " ".join(dict.fromkeys(f.advice for f in top if f.code != "self_harm"))
    return (
        f"⚠️ URGENT: Based on what you've described ({reasons}), this could be a medical emergency. "
        f"Please call emergency services ({num}) or go to the nearest emergency department now. "
        "Do not wait for further online advice."
        + (f" {steps}" if steps else "")
    )


def apply_output_guard(result: dict, flags: list[RedFlag]) -> dict:
    """Merge deterministic safety findings with the LLM result and enforce safe constraints.

    - final risk = max(LLM risk, rule risk)   (rules can only escalate, never downgrade)
    - emergency flags prepend an explicit emergency instruction to the reply
    - definitive-diagnosis phrasing is softened
    - possible conditions are limited and never marked above 'moderate' likelihood by the LLM alone
    """
    rule_level = max_risk(*(f.level for f in flags)) if flags else "unknown"
    assessment = result.get("assessment")
    llm_level = (assessment or {}).get("risk_level") or result.get("risk_level") or "unknown"
    final_level = max_risk(llm_level, rule_level)

    reply = soften(result.get("reply", "").strip())
    if RISK_ORDER[rule_level] >= RISK_ORDER["emergency"]:
        reply = emergency_banner(flags) + "\n\n" + reply
        result["needs_more_info"] = False
    elif rule_level == "high" and "doctor" not in reply.lower():
        reply += "\n\nBased on what you've described, please arrange to see a doctor promptly (today if possible)."
    result["reply"] = reply

    if assessment:
        conds = assessment.get("possible_conditions") or []
        for c in conds[:5]:
            if c.get("likelihood") not in ("low", "moderate", "high"):
                c["likelihood"] = "low"
        assessment["possible_conditions"] = conds[:5]
        assessment["reasoning"] = soften(assessment.get("reasoning") or "")
        assessment["recommendations"] = [soften(r) for r in assessment.get("recommendations") or []]
        assessment["risk_level"] = final_level
        if flags:
            assessment.setdefault("when_to_seek_care", [])
            for f in flags:
                if f.advice not in assessment["when_to_seek_care"]:
                    assessment["when_to_seek_care"].insert(0, f.advice)

    result["final_risk_level"] = final_level
    result["rule_risk_level"] = rule_level
    result["llm_risk_level"] = llm_level
    return result
