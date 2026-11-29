"""Reliable, grounded extraction of medical history from what the PATIENT said.

Two sources are combined:
  1. The LLM's `extracted.conditions/allergies/medications` output.
  2. A conservative rule-based detector for explicit statements ("I was diagnosed with eczema",
     "I have asthma", "I'm allergic to penicillin").

Grounding rule (prevents invented history): an item is only saved if it is mentioned in the patient's
own messages, never because it appears in an AI assessment ("possible explanations" are NOT diagnoses).
Negated statements ("I don't have diabetes") are ignored.
"""
import re

# Common conditions (canonical name -> spellings/synonyms a patient might use)
CONDITIONS: dict[str, list[str]] = {
    "Asthma": ["asthma", "asthmatic"],
    "Eczema": ["eczema", "atopic dermatitis"],
    "Psoriasis": ["psoriasis"],
    "Allergic rhinitis": ["allergic rhinitis", "hay fever"],
    "Type 1 diabetes": ["type 1 diabetes", "type one diabetes"],
    "Type 2 diabetes": ["type 2 diabetes", "type two diabetes"],
    "Diabetes": ["diabetes", "diabetic", "sugar problem"],
    "Hypertension": ["hypertension", "high blood pressure", "high bp"],
    "High cholesterol": ["high cholesterol", "hypercholesterolemia", "hyperlipidemia"],
    "Coronary artery disease": ["coronary artery disease", "heart disease", "angina"],
    "Heart failure": ["heart failure"],
    "Atrial fibrillation": ["atrial fibrillation", "afib", "a-fib"],
    "Stroke (history)": ["had a stroke"],
    "COPD": ["copd", "chronic obstructive pulmonary disease", "emphysema", "chronic bronchitis"],
    "Tuberculosis": ["tuberculosis", " tb "],
    "Hypothyroidism": ["hypothyroidism", "underactive thyroid", "hypothyroid"],
    "Hyperthyroidism": ["hyperthyroidism", "overactive thyroid", "hyperthyroid"],
    "Thyroid disorder": ["thyroid problem", "thyroid disorder", "thyroid issue"],
    "Chronic kidney disease": ["chronic kidney disease", "kidney disease", "ckd"],
    "Liver disease": ["liver disease", "cirrhosis", "fatty liver", "hepatitis"],
    "GERD": ["gerd", "acid reflux", "reflux disease"],
    "Irritable bowel syndrome": ["irritable bowel syndrome", "ibs"],
    "Migraine": ["migraine", "migraines"],
    "Epilepsy": ["epilepsy", "seizure disorder"],
    "Depression": ["depression", "depressed"],
    "Anxiety disorder": ["anxiety disorder", "generalized anxiety", "panic disorder"],
    "Arthritis": ["arthritis", "osteoarthritis", "rheumatoid arthritis"],
    "Gout": ["gout"],
    "Anaemia": ["anemia", "anaemia"],
    "PCOS": ["pcos", "polycystic ovary", "polycystic ovarian"],
    "Sleep apnoea": ["sleep apnea", "sleep apnoea"],
    "Cancer": ["cancer"],
    "HIV": ["hiv"],
    "Obesity": ["obesity", "obese"],
    "Sinusitis (chronic)": ["chronic sinusitis"],
}

HISTORY_CUES = re.compile(
    r"\b(diagnosed with|diagnosis of|i have|i've got|i have got|i've had|i had|i suffer from|i am|i'm|history of|known case of|living with|i was told i have)\b"
)
ALLERGY_RE = re.compile(r"\b(?:i am|i'm|i'm|im)\s+allergic to\s+([a-z][a-z \-]{1,40}?)(?:[.,;!]|\band\b|$)|\ballergy to\s+([a-z][a-z \-]{1,40}?)(?:[.,;!]|\band\b|$)")
NEGATION = {"no", "not", "never", "don't", "dont", "doesn't", "without", "denies", "isn't", "haven't", "havent", "wasn't", "nor"}


def _norm(text: str) -> str:
    return " " + re.sub(r"\s+", " ", (text or "").lower().replace("’", "'")) + " "


def _negated(text: str, start: int) -> bool:
    words = text[max(0, start - 40): start].split()[-5:]
    return any(w.strip(",.;:!?") in NEGATION for w in words)


def detect_stated_conditions(patient_text: str) -> list[str]:
    """Conditions the patient explicitly states they have/had (rule-based, conservative)."""
    t = _norm(patient_text)
    found: list[str] = []
    for canonical, variants in CONDITIONS.items():
        for v in variants:
            for m in re.finditer(re.escape(v) if v.startswith(" ") else rf"\b{re.escape(v)}\b", t):
                window = t[max(0, m.start() - 60): m.start()]
                if HISTORY_CUES.search(window) and not _negated(t, m.start()):
                    found.append(canonical)
                    break
            if canonical in found:
                break
    # prefer the specific diabetes type over the generic entry
    if "Diabetes" in found and ({"Type 1 diabetes", "Type 2 diabetes"} & set(found)):
        found.remove("Diabetes")
    return found


def detect_stated_allergies(patient_text: str) -> list[str]:
    t = _norm(patient_text)
    out = []
    for m in ALLERGY_RE.finditer(t):
        name = (m.group(1) or m.group(2) or "").strip(" -")
        if name and not _negated(t, m.start()) and name not in ("anything", "nothing", "any medicine", "any medicines"):
            out.append(name)
    return out


def _mentioned(term: str, t: str) -> bool:
    """term occurs in t at least once without a negation just before it."""
    return any(not _negated(t, m.start()) for m in re.finditer(rf"\b{re.escape(term.strip())}", t))


def is_grounded(name: str, patient_text: str) -> bool:
    """True if the item (or a known synonym, or a distinctive word of it) appears, un-negated, in the patient's own words."""
    t = _norm(patient_text)
    n = _norm(name).strip()
    if not n:
        return False
    if _mentioned(n, t):
        return True
    for canonical, variants in CONDITIONS.items():
        if canonical.lower() == n or n in variants:
            if any(_mentioned(v, t) for v in variants):
                return True
    words = [w for w in re.findall(r"[a-z]{4,}", n) if w not in {"chronic", "acute", "disease", "disorder", "syndrome", "type", "tablet", "tablets"}]
    return bool(words) and any(_mentioned(w, t) for w in words)


# ---------------------------------------------------------------------------------------------
# Medications: matching, cleaning and "does the patient actually take it?"
# ---------------------------------------------------------------------------------------------
_DOSE = re.compile(r"\b\d+(\.\d+)?\s*(mg|mcg|µg|g|ml|iu|units?|puffs?|%)\b.*$", re.I)
_MED_NOISE = {
    "inhaler", "inhalers", "tablet", "tablets", "tab", "tabs", "capsule", "capsules", "cap", "syrup", "spray", "nasal", "drops",
    "cream", "ointment", "gel", "injection", "puff", "puffs", "mg", "mcg", "ml", "daily", "once", "twice", "thrice", "a", "day",
    "as", "needed", "per", "every", "morning", "night", "evening", "times", "the", "my", "of", "and", "or", "sr", "er", "xr",
}
_TAKE_CUES = re.compile(r"\b(i take|i'm taking|im taking|i am taking|i've been taking|i have been taking|i use|i'm using|i am using|"
                        r"i've been using|i am on|i'm on|i've been on|i was prescribed|i got prescribed|prescribed me|i started|"
                        r"i already use|i already take|i still take|i still use|i rely on)\b")
_PAST_CUES = re.compile(r"\b(stopped|used to|no longer|not anymore|previously|i was on|finished|discontinued|quit)\b")


def drug_key(name: str) -> str:
    """Canonical key for matching the same medicine written differently:
    "Budesonide inhaler 200 mcg twice daily" -> "budesonide", "Salbutamol (Asthalin) inhaler" -> "salbutamol"."""
    n = re.sub(r"\(.*?\)", " ", (name or "").lower())
    n = re.sub(r"\d+(\.\d+)?", " ", n)
    words = [w for w in re.findall(r"[a-z][a-z\-]+", n) if w not in _MED_NOISE]
    return " ".join(words[:2])


def same_drug(a: str, b: str) -> bool:
    ka, kb = drug_key(a), drug_key(b)
    return bool(ka and kb) and (ka == kb or ka.split()[0] == kb.split()[0])


def clean_medication(name: str, dosage: str | None, frequency: str | None) -> tuple[str, str | None, str | None]:
    """Move dose text that the model put inside the name into the dosage field ("Cetirizine 10 mg" -> "Cetirizine", "10 mg")."""
    name = (name or "").strip()
    m = _DOSE.search(name)
    if m and m.start() > 0:
        extra = name[m.start():].strip()
        name = name[: m.start()].strip(" ,-")
        dosage = extra if not dosage or normalise_dose(dosage) in normalise_dose(extra) else dosage
    return name, (dosage or None), (frequency or None)


def medication_status(name: str, patient_text: str) -> str | None:
    """How the patient talks about this medicine in their own words.

    'current' - a statement that they take/use it ("I use a budesonide inhaler", "I'm on metformin")
    'past'    - they stopped / used to take it
    None      - only mentioned, asked about ("can I take cetirizine?") or negated ("I don't take ...")
    Questions never count as confirmation of use.
    """
    key = drug_key(name)
    if not key:
        return None
    first = key.split()[0]
    status = None
    for sentence in re.split(r"(?<=[.!?\n])\s+", (patient_text or "").lower().replace("’", "'")):
        if first not in sentence or sentence.strip().endswith("?"):
            continue
        pos = sentence.find(first)
        before = sentence[:pos]
        if _negated(" " + sentence, pos + 1):
            continue
        if _PAST_CUES.search(sentence):
            status = "past"
        elif _TAKE_CUES.search(before):
            status = status or "current"
    return status


def normalise_dose(text: str | None) -> str:
    return re.sub(r"\s+", "", (text or "").lower())


def condition_key(name: str) -> str:
    """Canonical condition name, so "asthma (chronic)", "Asthmatic" and "Asthma" are one condition."""
    n = re.sub(r"\(.*?\)", " ", (name or "").lower()).strip()
    n = re.sub(r"\s+", " ", n)
    for canonical, variants in CONDITIONS.items():
        if n == canonical.lower() or n in [v.strip() for v in variants]:
            return canonical.lower()
    return n


def allergy_key(name: str) -> str:
    n = re.sub(r"\(.*?\)", " ", (name or "").lower())
    n = re.sub(r"\b(allergy|allergic|to|an|a|the)\b", " ", n)
    n = re.sub(r"s\b", "", re.sub(r"\s+", " ", n).strip())  # penicillins -> penicillin
    return n
