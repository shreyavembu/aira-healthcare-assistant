"""Multilingual support: detect non-English (non-Latin-script) input and produce an English rendering.

The English version is used for knowledge retrieval (the embedding model is English-centric) and
for the deterministic safety rules. The patient still converses — and gets replies — in their own language.
"""
import logging

from app.ai.llm import LLMError, LLMProvider, parse_json

log = logging.getLogger("aira.language")

_SCHEMA = {"type": "object", "properties": {"english": {"type": "string"}}, "required": ["english"]}


def needs_translation(text: str) -> bool:
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return False
    non_latin = sum(1 for c in letters if ord(c) > 0x024F)  # beyond Latin Extended
    return non_latin / len(letters) > 0.3


def to_english(llm: LLMProvider, text: str) -> str | None:
    try:
        raw = llm.chat(
            [
                {"role": "system", "content": "Translate the patient's message into plain English. Keep medical meaning, durations and numbers exact. Output JSON only."},
                {"role": "user", "content": text},
            ],
            json_schema=_SCHEMA,
            temperature=0,
        )
        return (parse_json(raw).get("english") or "").strip() or None
    except (LLMError, ValueError, KeyError) as e:
        log.warning("Translation failed: %s", e)
        return None
