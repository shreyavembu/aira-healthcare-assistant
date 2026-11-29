"""Pluggable LLM provider layer.

AIRA uses an existing pretrained model — nothing is trained or fine-tuned here. The default
provider is a local Ollama server (e.g. Qwen3 8B). To use another backend (OpenAI, Azure OpenAI,
vLLM, …) implement `LLMProvider` and register it in `get_llm()`.
"""
import json
import os
import logging
import re
from functools import lru_cache
from typing import Protocol

import httpx

from app.config import get_settings

log = logging.getLogger("aira.llm")


class LLMError(RuntimeError):
    pass


class LLMProvider(Protocol):
    name: str
    model: str

    def chat(self, messages: list[dict], json_schema: dict | None = None, temperature: float | None = None) -> str: ...

    def embed(self, texts: list[str], model: str | None = None) -> list[list[float]]: ...

    def health(self) -> dict: ...


class OllamaProvider:
    name = "ollama"

    def __init__(self, base_url: str, model: str, temperature: float, timeout: float):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.temperature = temperature
        self.client = httpx.Client(timeout=httpx.Timeout(timeout, connect=5.0))

    def chat(self, messages, json_schema=None, temperature=None) -> str:
        body = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "think": False,  # disable Qwen3 'thinking' traces; we ask for explicit reasoning fields instead
            "keep_alive": "30m",
            "options": {"temperature": self.temperature if temperature is None else temperature, "num_ctx": 8192},
        }
        if json_schema is not None:
            body["format"] = json_schema
        if os.environ.get("AIRA_DEBUG_PROMPTS"):  # developer aid: record exactly what the model receives
            with open(os.environ["AIRA_DEBUG_PROMPTS"], "a", encoding="utf-8") as f:
                f.write(json.dumps({"model": self.model, "messages": messages}, ensure_ascii=False) + "\n")
        try:
            r = self.client.post(f"{self.base_url}/api/chat", json=body)
            if r.status_code == 400 and "think" in r.text:  # model without thinking support
                body.pop("think")
                r = self.client.post(f"{self.base_url}/api/chat", json=body)
            r.raise_for_status()
        except httpx.HTTPError as e:
            raise LLMError(f"Ollama request failed: {e}") from e
        return r.json()["message"]["content"]

    def embed(self, texts, model=None) -> list[list[float]]:
        try:
            r = self.client.post(f"{self.base_url}/api/embed", json={"model": model or get_settings().embedding_model, "input": texts})
            r.raise_for_status()
        except httpx.HTTPError as e:
            raise LLMError(f"Ollama embedding failed: {e}") from e
        return r.json()["embeddings"]

    def health(self) -> dict:
        try:
            r = self.client.get(f"{self.base_url}/api/tags", timeout=3)
            r.raise_for_status()
            names = [m["name"] for m in r.json().get("models", [])]
        except Exception as e:
            return {"provider": self.name, "online": False, "model": self.model, "error": str(e)}
        s = get_settings()

        def present(m: str) -> bool:
            return any(n == m or n.split(":")[0] == m or n == f"{m}:latest" for n in names)

        return {
            "provider": self.name,
            "online": True,
            "model": self.model,
            "model_available": present(self.model),
            "embedding_model": s.embedding_model,
            "embedding_available": present(s.embedding_model),
            "installed_models": names,
        }


@lru_cache
def get_llm() -> LLMProvider:
    s = get_settings()
    if s.llm_provider == "ollama":
        return OllamaProvider(s.ollama_url, s.llm_model, s.llm_temperature, s.llm_timeout_seconds)
    raise ValueError(f"Unknown LLM provider: {s.llm_provider}")


def parse_json(text: str) -> dict:
    """Robustly parse a JSON object from model output (handles code fences / stray text)."""
    text = text.strip()
    text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.M).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", text, re.S)
        if m:
            return json.loads(m.group(0))
        raise
