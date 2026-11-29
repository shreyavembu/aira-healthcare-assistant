"""Deterministic check of lab values against the reference ranges PRINTED in a report.

Why: in live testing the language model misread ranges (urea 28 with range 15-40 called "elevated";
eGFR 84 with range "above 90" called "above normal"; "Occasional" RBC with reference "Nil" called normal).
Comparing a printed number with a printed range is arithmetic, so it is done here, and the model is told
to use this result. Nothing is inferred: rows whose result or range cannot be read are reported as such.

Supported row shapes (after PDF text extraction), for example:
    Haemoglobin  10.9  g/dL  12.0 - 15.0  LOW
    Total cholesterol  232  mg/dL  below 200  HIGH
    HDL cholesterol  44  mg/dL  above 50 (female)  LOW
    Protein  Trace  Nil
    Haemoglobin: 12.8 g/dL (12-15)
"""
import re
from dataclasses import asdict, dataclass

_NUM = r"\d+(?:\.\d+)?"
_RANGE = re.compile(rf"(?P<lo>{_NUM})\s*(?:-|–|to)\s*(?P<hi>{_NUM})")
_BELOW = re.compile(rf"(?:below|less than|under|<|upto|up to)\s*(?P<v>{_NUM})", re.I)
_ABOVE = re.compile(rf"(?:above|more than|over|greater than|>)\s*(?P<v>{_NUM})", re.I)
_NEGATIVE_REF = re.compile(r"\b(nil|negative|absent|not detected|none seen)\b", re.I)
_WORD_RESULT = re.compile(r"\b(trace|occasional|present|positive|detected|few|plenty|\+{1,4})", re.I)
_SKIP = re.compile(r"^(test|patient|collected|lab|comment|note|synthetic|not a real|impression)\b", re.I)


@dataclass
class LabValue:
    name: str
    result: str
    reference: str
    status: str  # "high" | "low" | "within range" | "outside reference" | "missing result" | "not checked"

    def to_dict(self) -> dict:
        return asdict(self)


_FLAG = re.compile(r"^(HIGH|LOW|H|L|ABNORMAL)$", re.I)
_COLON = re.compile(rf"^(?P<name>[A-Za-z][^:]{{1,60}}):\s*(?P<result>{_NUM}|[A-Za-z+]+(?: [A-Za-z]+)?)\s*(?P<unit>[^()]*?)\s*(?:\((?P<ref>[^)]*)\))?\s*$")


def _columns(line: str) -> tuple[str, str, str] | None:
    """name, result, reference from either 'name  result  [unit]  reference  [FLAG]' or 'name: result unit (reference)'."""
    if (m := _COLON.match(line)):
        return m.group("name").strip(), m.group("result").strip(), (m.group("ref") or "").strip()
    cols = [c.strip() for c in re.split(r"\s{2,}", line) if c.strip()]
    if cols and _FLAG.match(cols[-1]):
        cols = cols[:-1]
    if len(cols) < 3:
        return None
    name, result, ref = cols[0], cols[1], cols[-1]
    return name, result, ref


def _evaluate(result: str, ref: str) -> str:
    rng = re.match(rf"^({_NUM})\s*-\s*({_NUM})", result)          # result written as a range, e.g. "6-8 /hpf"
    num = re.match(rf"^({_NUM})\b", result)
    if rng or num:
        lo_res, hi_res = (float(rng.group(1)), float(rng.group(2))) if rng else (float(num.group(1)),) * 2
        if (m := _RANGE.search(ref)):
            lo, hi = float(m.group("lo")), float(m.group("hi"))
            return "low" if hi_res < lo else "high" if lo_res > hi else "within range" if lo <= lo_res and hi_res <= hi else "not checked"
        if (m := _BELOW.search(ref)):
            return "high" if hi_res >= float(m.group("v")) else "within range"
        if (m := _ABOVE.search(ref)):
            return "low" if lo_res <= float(m.group("v")) else "within range"
        return "not checked"
    if _NEGATIVE_REF.search(ref):
        if _WORD_RESULT.search(result):
            return "outside reference"
        if _NEGATIVE_REF.search(result):
            return "within range"
    return "not checked"


def check_line(line: str) -> LabValue | None:
    parts = _columns(line.strip())
    if not parts:
        return None
    name, result, ref = parts
    if len(name) < 2 or _SKIP.match(name) or not ref or ref == "-":
        return None
    ref = re.sub(r"^\S*/\S*\s+(?=(above|below|more|less|over|under|<|>))", "", ref, flags=re.I)  # "mL/min/1.73m2 above 90" -> "above 90"
    if not re.search(r"\d", result) and re.search(r"[/%^]|^(mg|g|ml|iu|u|mmol|mcg|pg|ng)\b", result, re.I):
        return LabValue(name, "", ref, "missing result")  # the column holds a unit: no result was printed
    status = _evaluate(result, ref)
    if status == "not checked" and not re.search(r"\d", result + ref) and not _NEGATIVE_REF.search(ref):
        return None  # e.g. "Colour  Pale yellow  Pale yellow": descriptive row, nothing to compare
    return LabValue(name, result, ref, status)


def check_report(text: str) -> list[LabValue]:
    """All rows that look like 'test  result  [unit]  reference'. Rows with a range but no result are 'missing result'."""
    out: list[LabValue] = []
    for raw in (text or "").splitlines():
        line = raw.replace("—", " ").strip()
        if not line or _SKIP.match(line):
            continue
        v = check_line(line)
        if v:
            out.append(v)
            continue
        # a test name followed directly by a unit and range, with no result (e.g. "Uric acid  mg/dL  2.6 - 6.0")
        m = re.match(rf"^([A-Za-z][A-Za-z ()/\-]+?)\s{{2,}}[A-Za-z/%µ^0-9.]+\s{{2,}}({_NUM}\s*-\s*{_NUM})\s*$", line)
        if m:
            out.append(LabValue(m.group(1).strip(), "", m.group(2), "missing result"))
    return out


def summary_for_model(values: list[LabValue]) -> str:
    if not values:
        return ""
    lines = ["AIRA's automatic check of the printed numbers against the printed reference ranges (exact arithmetic, use it and do not contradict it):"]
    for v in values:
        lines.append(f"- {v.name}: {v.result or 'no result printed'} | reference {v.reference} | {v.status.upper()}")
    return "\n".join(lines)
