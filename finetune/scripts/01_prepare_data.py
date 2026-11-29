"""Build AIRA's medical fine-tuning dataset (chat-format JSONL for MLX-LM).

Sources (all licence-checked, no real identifiable patient data):
  * MedQuAD        (CC BY 4.0, US NIH/NLM)      -> consumer-health question answering
  * MTS-Dialog     (CC BY 4.0, Ben Abacha et al.) -> clinician history-taking: "what to ask next"
  * MedText        (CC BY 4.0, BI55)             -> symptom presentation -> assessment (prescription-dose items removed)
  * symptom_to_diagnosis (Apache-2.0, Gretel, synthetic) -> EVALUATION ONLY

Outputs (finetune/data/processed/):  train.jsonl, valid.jsonl, test.jsonl  (MLX-LM chat format)
and finetune/data/eval/*.jsonl held-out evaluation sets that never appear in training.

Run:  finetune/.venv/bin/python finetune/scripts/01_prepare_data.py
"""
import csv
import json
import random
import re
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "processed"
EVAL = ROOT / "data" / "eval"
SEED = 42

# Short system prompt used for every training example (AIRA's persona, without the JSON instructions,
# so the adapter learns medical content/style; AIRA's full prompt + JSON schema still apply at runtime).
SYSTEM = (
    "You are AIRA, a careful and kind health-information assistant. You are not a doctor and you do not diagnose. "
    "Give accurate, plain-language medical information, ask relevant follow-up questions when information is missing, "
    "and advise professional or emergency care when appropriate."
)

# MedQuAD subsets: common-condition sources weighted higher than rare genetic-disease sources.
MEDQUAD_SUBSETS = {
    "4_MPlus_Health_Topics_QA": 1.0, "5_NIDDK_QA": 1.0, "6_NINDS_QA": 1.0, "7_SeniorHealth_QA": 1.0,
    "8_NHLBI_QA_XML": 1.0, "9_CDC_QA": 1.0, "1_CancerGov_QA": 1.0, "2_GARD_QA": 0.08, "3_GHR_QA": 0.08,
}
TARGET = {"medquad": 1100, "mts": 750, "medtext": 300}
MAX_ANSWER_CHARS = 1400
DOSE_RE = re.compile(r"\b\d+(\.\d+)?\s?(mg|mcg|µg|g|ml|mL|units?|IU)\b|\bprescrib", re.I)


def clean(text: str) -> str:
    text = re.sub(r"\s+", " ", text or "").strip()
    return text


def trim(text: str, limit: int = MAX_ANSWER_CHARS) -> str:
    """Trim long answers at a sentence boundary so examples fit the 1024-token training window."""
    if len(text) <= limit:
        return text
    cut = text[:limit]
    end = max(cut.rfind(". "), cut.rfind(".\n"))
    return cut[: end + 1] if end > limit // 2 else cut.rsplit(" ", 1)[0] + "…"


def chat(user: str, assistant: str, history: list[dict] | None = None, source: str = "") -> dict:
    msgs = [{"role": "system", "content": SYSTEM}, *(history or []), {"role": "user", "content": user},
            {"role": "assistant", "content": assistant}]
    return {"messages": msgs, "source": source}


# ---------------------------------------------------------------- MedQuAD
def load_medquad(rng: random.Random) -> list[dict]:
    """Group QA pairs by document (focus) so train and evaluation never share a disease topic."""
    docs: dict[str, list[tuple[str, str]]] = {}
    for subset, weight in MEDQUAD_SUBSETS.items():
        for path in sorted((RAW / "MedQuAD-master" / subset).glob("*.xml")):
            if rng.random() > weight:
                continue
            root = ET.parse(path).getroot()
            focus = clean(root.findtext("Focus") or path.stem)
            pairs = []
            for qa in root.iter("QAPair"):
                q, a = clean(qa.findtext("Question")), clean(qa.findtext("Answer"))
                a = re.sub(r"^(Summary|What causes|What are the symptoms)\s*:\s*", "", a)
                if q and a and len(a) > 80:
                    pairs.append((q, trim(a)))
            if pairs:
                docs[f"{subset}/{focus}"] = pairs
    return [{"topic": k, "pairs": v} for k, v in docs.items()]


# ---------------------------------------------------------------- MTS-Dialog
TURN_RE = re.compile(r"^(Doctor|Patient|Guest_family|Guest_clinician)\s*:\s*", re.I)


def parse_dialogue(text: str) -> list[tuple[str, str]]:
    turns: list[tuple[str, str]] = []
    for line in text.splitlines():
        m = TURN_RE.match(line.strip())
        if not m:
            if turns and line.strip():
                turns[-1] = (turns[-1][0], turns[-1][1] + " " + line.strip())
            continue
        role = "assistant" if m.group(1).lower() in ("doctor", "guest_clinician") else "user"
        content = clean(line.strip()[m.end():])
        if not content:
            continue
        if turns and turns[-1][0] == role:  # merge consecutive turns by the same side
            turns[-1] = (role, turns[-1][1] + " " + content)
        else:
            turns.append((role, content))
    while turns and turns[0][0] == "assistant":  # conversations must start with the patient
        turns.pop(0)
    return turns


def mts_examples(rows: list[dict], rng: random.Random, per_dialogue: int = 2) -> list[dict]:
    """Each example = dialogue so far (patient/clinician turns) -> the clinician's NEXT question."""
    out = []
    for row in rows:
        turns = parse_dialogue(row["dialogue"])
        candidates = [i for i, (role, text) in enumerate(turns) if role == "assistant" and i >= 1 and "?" in text and len(text) > 12]
        for i in rng.sample(candidates, min(per_dialogue, len(candidates))):
            history = [{"role": r, "content": t} for r, t in turns[: i - 1]]
            out.append(chat(turns[i - 1][1], turns[i][1], history, source=f"mts:{row['section_header']}"))
    return out


# ---------------------------------------------------------------- main
def main() -> None:
    rng = random.Random(SEED)
    OUT.mkdir(parents=True, exist_ok=True)
    EVAL.mkdir(parents=True, exist_ok=True)

    # MedQuAD: topic-level split (8% of topics held out for evaluation)
    topics = load_medquad(rng)
    rng.shuffle(topics)
    n_eval = max(40, len(topics) // 12)
    eval_topics, train_topics = topics[:n_eval], topics[n_eval:]
    medquad = [chat(q, a, source="medquad:" + t["topic"].split("/")[0]) for t in train_topics for q, a in t["pairs"]]
    rng.shuffle(medquad)
    medquad = medquad[: TARGET["medquad"]]
    medquad_eval = [{"question": t["pairs"][0][0], "reference": t["pairs"][0][1], "topic": t["topic"]} for t in eval_topics[:40]]

    # MTS-Dialog: official train/validation for training; official test set held out for evaluation
    mts_dir = RAW / "MTS-Dialog-main" / "Main-Dataset"
    mts_train_rows = list(csv.DictReader(open(mts_dir / "MTS-Dialog-TrainingSet.csv", encoding="utf-8")))
    mts_test_rows = list(csv.DictReader(open(mts_dir / "MTS-Dialog-TestSet-1-MEDIQA-Chat-2023.csv", encoding="utf-8")))
    mts = mts_examples(mts_train_rows, rng)
    rng.shuffle(mts)
    mts = mts[: TARGET["mts"]]
    mts_eval = [
        {"history": ex["messages"][1:-1], "reference": ex["messages"][-1]["content"], "section": ex["source"]}
        for ex in mts_examples(mts_test_rows, random.Random(SEED + 1), per_dialogue=1)[:30]
    ]

    # MedText: drop items with explicit doses/prescribing (AIRA must not prescribe)
    medtext_rows = list(csv.DictReader(open(RAW / "medtext" / "medtext_2.csv", encoding="utf-8")))
    kept = [r for r in medtext_rows if not DOSE_RE.search(r["Completion"])]
    rng.shuffle(kept)
    medtext = [chat(clean(r["Prompt"]), trim(clean(r["Completion"])), source="medtext") for r in kept[: TARGET["medtext"]]]

    # symptom_to_diagnosis: evaluation only (one case per label, max 22)
    sd_eval, seen = [], set()
    for line in open(RAW / "symptom_to_diagnosis" / "test.jsonl", encoding="utf-8"):
        rec = json.loads(line)
        if rec["output_text"] not in seen:
            seen.add(rec["output_text"])
            sd_eval.append({"symptoms": rec["input_text"], "label": rec["output_text"]})

    # Train/valid split (stratified-ish: shuffle the mixture, 6% validation)
    mixture = medquad + mts + medtext
    rng.shuffle(mixture)
    n_valid = max(100, int(len(mixture) * 0.06))
    valid, train = mixture[:n_valid], mixture[n_valid:]

    def dump(path: Path, rows: list[dict], keep_source: bool = False):
        with open(path, "w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r if keep_source else {"messages": r["messages"]}, ensure_ascii=False) + "\n")

    dump(OUT / "train.jsonl", train)
    dump(OUT / "valid.jsonl", valid)
    dump(OUT / "test.jsonl", valid[:50])  # MLX-LM expects a test split; real evaluation uses data/eval/
    dump(OUT / "train_with_sources.jsonl", train, keep_source=True)
    for name, rows in {"medquad_eval": medquad_eval, "mts_eval": mts_eval, "symptom_eval": sd_eval}.items():
        with open(EVAL / f"{name}.jsonl", "w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")

    stats = {
        "train": len(train), "valid": len(valid),
        "train_by_source": Counter(r["source"].split(":")[0] for r in train),
        "mts_sections": Counter(r["source"] for r in train if r["source"].startswith("mts")).most_common(6),
        "medtext_removed_for_dosing": len(medtext_rows) - len(kept),
        "eval_sets": {"medquad_eval": len(medquad_eval), "mts_eval": len(mts_eval), "symptom_eval": len(sd_eval)},
        "held_out_medquad_topics": len(eval_topics),
    }
    (OUT / "stats.json").write_text(json.dumps(stats, indent=2, default=dict))
    print(json.dumps(stats, indent=2, default=dict))


if __name__ == "__main__":
    main()
