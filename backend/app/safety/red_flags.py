"""Deterministic red-flag detection.

This layer runs independently of the LLM, both on the raw patient text and on the English
symptom names the LLM extracts (which gives basic coverage for non-English conversations).
If it fires, AIRA surfaces urgent-care guidance regardless of what the LLM says.

Rules are intentionally conservative (they may over-trigger). They are NOT a validated
clinical triage tool.
"""
import re
from dataclasses import asdict, dataclass, field

RISK_ORDER = {"unknown": 0, "low": 1, "moderate": 2, "high": 3, "emergency": 4}

NEGATIONS = {"no", "not", "never", "without", "denies", "deny", "don't", "dont", "didn't", "didnt", "isn't", "haven't", "havent", "none", "nor"}


@dataclass
class RedFlag:
    code: str
    title: str
    level: str  # moderate | high | emergency
    advice: str
    matched: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def max_risk(*levels: str | None) -> str:
    valid = [lvl for lvl in levels if lvl in RISK_ORDER]
    return max(valid, key=lambda lvl: RISK_ORDER[lvl]) if valid else "unknown"


def _normalise(text: str) -> str:
    text = text.lower().replace("’", "'")
    return re.sub(r"\s+", " ", text)


def _find(text: str, patterns: list[str]) -> list[str]:
    """Return patterns found in text that are not immediately preceded by a negation."""
    hits = []
    for pat in patterns:
        for m in re.finditer(pat, text):
            window = text[max(0, m.start() - 30): m.start()].split()[-4:]
            if any(w.strip(",.;:!?") in NEGATIONS for w in window):
                continue
            hits.append(m.group(0))
            break
    return hits


# Symptom vocabularies (regex fragments)
CHEST_PAIN = [r"chest (pain|tightness|pressure|discomfort)", r"pain in (my|the) chest", r"crushing chest", r"heart attack"]
BREATHLESS = [r"short(ness)? of breath", r"can'?t breathe", r"cannot breathe", r"difficulty breathing", r"trouble breathing", r"struggling to breathe", r"breathless", r"gasping", r"hard to breathe", r"breathing (problem|difficult)"]
SEVERE_BREATHING = [r"can'?t catch (my|a) breath", r"severe(ly)? (short(ness)? of breath|breathless\w*|difficulty breathing)", r"(short(ness)? of breath|breathless) (at|while) rest", r"can'?t breathe", r"cannot breathe", r"gasping", r"blue lips", r"lips (are|turning) blue", r"struggling to breathe", r"unable to speak", r"can'?t (speak|talk) in full sentences"]
CARDIAC_ASSOC = [r"sweat(ing|y)", r"radiat\w*", r"(spread\w*|going|moving) (to|into|down) (my |the )?(left )?(arm|jaw|neck|back|shoulder)", r"(left )?arm pain", r"pain (in|down|to) (my |the )?(left )?(arm|jaw|neck|back)", r"jaw pain", r"nause\w*", r"faint\w*", r"light-?headed"]
STROKE = [r"face (is )?(droop|drooping|numb)", r"drooping face", r"slurred speech", r"speech (is )?slurred", r"can'?t (lift|move) (my )?(arm|leg)", r"weakness (on|in) one side", r"one side of (my|the) (body|face)", r"sudden (numbness|weakness|confusion)", r"sudden (loss of )?vision", r"sudden(ly)? (can'?t|cannot) see", r"stroke"]
ANAPHYLAXIS = [r"(throat|tongue|lips?|face) (is |are )?(swelling|swollen|closing)", r"swelling of (the |my )?(throat|tongue|lips|face)", r"anaphyla\w*", r"throat closing"]
SUICIDE = [r"suicid\w*", r"\bkill(ing)? (myself|me)\b", r"\bend(ing)? (it all|my (own )?life)", r"\btak(e|ing) my (own )?life", r"(don'?t|do not) want to (live|be alive|wake up)", r"wish (i|I) (was|were) dead", r"no (reason|point) (to|in) (live|living)", r"want to die", r"self[- ]harm", r"hurt(ing)? myself", r"no reason to live", r"better off dead"]
UNCONSCIOUS = [r"(isn'?t|is not|not|won'?t) (waking|wake) up", r"unconscious", r"passed out", r"not responding", r"unresponsive", r"seizure", r"convulsion", r"fitting", r"collapsed"]
BLEEDING = [r"(vomit\w*|throw\w* up|threw up|puk\w*)( up)? (some |fresh |bright red |a lot of )?blood", r"blood(y)? vomit", r"ha?ematemesis", r"vomit(ing|ed)? blood", r"coughing (up )?blood", r"blood in (my )?vomit", r"black,? tarry stool", r"heavy bleeding", r"bleeding (heavily|a lot|won'?t stop|that won'?t stop)", r"severe bleeding"]
HEADACHE_SEVERE = [r"worst headache", r"thunderclap", r"sudden severe headache", r"headache.{0,40}(stiff neck|neck stiffness)", r"(stiff neck|neck stiffness).{0,40}(headache|fever)"]
FEVER = [r"fever", r"temperature", r"febrile", r"pyrexia", r"chills"]
HIGH_FEVER = [r"10[3-6](\.\d)? ?(°|deg|degrees)? ?f", r"\b(39\.[5-9]|4[0-2](\.\d)?) ?(°|deg|degrees)? ?c", r"very high fever", r"high fever"]
MENINGITIS_ASSOC = [r"stiff neck", r"neck stiffness", r"rash (that )?(doesn'?t|does not) fade", r"non-?blanching rash", r"confus\w*", r"light hurts (my )?eyes", r"photophobia"]
POISONING = [r"overdose", r"poison\w*", r"swallowed (bleach|chemicals?|pills)", r"(took|taken|swallowed) (too many|a lot of|a whole (bottle|strip) of)( \w+)? (pills|tablets|medicines?)"]
PREGNANCY = [r"pregnan\w*"]
PREGNANCY_DANGER = [r"bleeding", r"severe (abdominal|stomach|belly) pain", r"severe headache", r"blurred vision", r"reduced (baby|fetal) movement"]
ABDOMINAL_SEVERE = [r"severe (abdominal|stomach|belly) pain", r"(abdomen|belly|stomach) (is )?(rigid|hard)", r"worst (abdominal|stomach) pain"]
DENGUE_WARNING = [r"bleeding gums", r"nose ?bleed", r"blood in (urine|stool)", r"persistent vomiting", r"red spots"]
INFANT = [r"\b(my )?(baby|infant|newborn)\b", r"\b\d{1,2} ?(month|week)s? old\b"]
DEHYDRATION = [r"not (passed|passing) urine", r"no urine", r"very (dry|little) urine", r"can'?t keep (any )?(fluids|water|anything) down"]
LONG_DURATION = [r"(three|four|five|six|seven|3|4|5|6|7|8|9|10|several) days", r"(a|one|two|2|3) weeks?", r"(a|one|two) months?", r"since last week"]


def detect_red_flags(text: str, symptom_names: list[str] | None = None, age: int | None = None) -> list[RedFlag]:
    """Run all rules over the combined conversation text and extracted symptom names."""
    t = _normalise(" ".join([text, *(symptom_names or [])]))
    flags: list[RedFlag] = []

    def add(code, title, level, advice, matched):
        if matched:
            flags.append(RedFlag(code, title, level, advice, matched))

    chest = _find(t, CHEST_PAIN)
    breath = _find(t, BREATHLESS)
    cardiac = _find(t, CARDIAC_ASSOC)
    if chest and (breath or cardiac):
        add("cardiac", "Possible heart-related emergency", "emergency",
            "Chest pain together with breathlessness, sweating, nausea or pain spreading to the arm/jaw can be a heart attack. Call emergency services now.",
            chest + breath + cardiac)
    elif chest:
        add("chest_pain", "Chest pain", "high",
            "Chest pain should be assessed by a doctor promptly. If it is severe, crushing, or comes with breathlessness or sweating, call emergency services.", chest)

    severe_breath = _find(t, SEVERE_BREATHING)
    if severe_breath:
        add("breathing", "Severe breathing difficulty", "emergency",
            "Severe difficulty breathing is an emergency. Call emergency services or go to the nearest emergency department.", severe_breath)
    elif breath and not chest:
        add("breathless", "Shortness of breath", "high",
            "New or worsening shortness of breath needs prompt medical assessment, especially if you have asthma, heart or lung disease.", breath)

    add("stroke", "Possible stroke signs (FAST)", "emergency",
        "Face drooping, arm weakness or speech difficulty can be signs of a stroke. Note the time symptoms started and call emergency services immediately.",
        _find(t, STROKE))
    add("anaphylaxis", "Possible severe allergic reaction", "emergency",
        "Swelling of the throat, tongue or face can be anaphylaxis. Use an adrenaline auto-injector if prescribed and call emergency services.",
        _find(t, ANAPHYLAXIS))
    add("self_harm", "Thoughts of suicide or self-harm", "emergency",
        "You deserve support right now, and you are not alone. If you might act on these thoughts or are in danger, call 112 now. You can also call Tele-MANAS on 14416 (free, 24x7, India) or reach out to someone you trust and stay with them.",
        _find(t, SUICIDE))
    add("unconscious", "Loss of consciousness or seizure", "emergency",
        "Collapse, unresponsiveness or a seizure requires emergency care. Call emergency services.", _find(t, UNCONSCIOUS))
    add("bleeding", "Serious bleeding", "emergency",
        "Vomiting or coughing up blood, black tarry stools or uncontrolled bleeding need emergency assessment. For a bleeding wound, press firmly on it with a clean cloth and keep pressing until help arrives.", _find(t, BLEEDING))
    add("headache_severe", "Severe or unusual headache", "emergency",
        "A sudden 'worst ever' headache, or headache with a stiff neck, needs emergency assessment.", _find(t, HEADACHE_SEVERE))
    add("poisoning", "Possible poisoning or overdose", "emergency",
        "Call emergency services or a poison control centre immediately. Do not induce vomiting unless told to.", _find(t, POISONING))

    fever = _find(t, FEVER)
    if fever:
        meningitis = _find(t, MENINGITIS_ASSOC)
        if meningitis:
            add("fever_meningitis", "Fever with warning signs", "emergency",
                "Fever with a stiff neck, confusion, light sensitivity or a rash that does not fade can indicate a serious infection such as meningitis. Seek emergency care.",
                fever + meningitis)
        high = _find(t, HIGH_FEVER)
        if high:
            add("high_fever", "High fever", "high", "A very high temperature should be assessed by a doctor, especially if it does not come down with fever-reducing medicine.", high)
        dengue = _find(t, DENGUE_WARNING)
        if dengue:
            add("dengue_warning", "Fever with bleeding/warning signs", "high",
                "Fever with bleeding gums, nosebleeds, persistent vomiting or red spots can be a dengue warning sign. See a doctor urgently today.", fever + dengue)
        long = _find(t, LONG_DURATION)
        if long:
            add("fever_duration", "Fever lasting several days", "moderate",
                "A fever lasting three days or more should be checked by a doctor to find the cause.", fever + long)
        infant = _find(t, INFANT)
        if infant or (age is not None and age < 1):
            add("infant_fever", "Fever in an infant", "high", "Fever in a baby under 3 months is always urgent — contact a doctor immediately.", fever + infant)

    if _find(t, PREGNANCY):
        danger = _find(t, PREGNANCY_DANGER)
        add("pregnancy", "Pregnancy with warning symptoms", "high",
            "Bleeding, severe abdominal pain, severe headache or reduced baby movements in pregnancy need urgent assessment by your maternity team.", danger)
    add("abdominal", "Severe abdominal pain", "high",
        "Severe or rigid abdominal pain should be assessed urgently.", _find(t, ABDOMINAL_SEVERE))
    add("dehydration", "Possible dehydration", "high",
        "Being unable to keep fluids down or not passing urine can mean significant dehydration. Seek medical care today.", _find(t, DEHYDRATION))

    # de-duplicate by code, keep first
    seen, unique = set(), []
    for f in flags:
        if f.code not in seen:
            seen.add(f.code)
            f.matched = sorted(set(f.matched))
            unique.append(f)
    return unique


def rule_risk(flags: list[RedFlag]) -> str:
    return max_risk(*(f.level for f in flags)) if flags else "unknown"
