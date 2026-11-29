"""Vector database layer (Qdrant, embedded local mode — same engine/API as a Qdrant server).

Collections:
  medical_knowledge  – chunks of trusted public medical guidance (RAG knowledge base)
  patient_memory     – per-patient semantic memory (consultation summaries, report text),
                       always filtered by patient_id for data isolation
"""
import logging
import threading
import uuid
from functools import lru_cache

from qdrant_client import QdrantClient
from qdrant_client.http import models as qm

from app.ai.llm import get_llm
from app.config import get_settings

log = logging.getLogger("aira.rag")

KNOWLEDGE = "medical_knowledge"
MEMORY = "patient_memory"

# nomic-embed-text expects task prefixes
_Q = "search_query: "
_D = "search_document: "


class VectorStore:
    def __init__(self, path: str | None = None, client: QdrantClient | None = None):
        self.client = client or QdrantClient(path=path or get_settings().qdrant_path)
        self._lock = threading.Lock()
        self._dim: int | None = None

    # ---- embeddings ----
    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        out: list[list[float]] = []
        for i in range(0, len(texts), 32):
            out.extend(get_llm().embed([_D + t for t in texts[i:i + 32]]))
        return out

    def embed_query(self, text: str) -> list[float]:
        return get_llm().embed([_Q + text])[0]

    def _ensure(self, name: str, dim: int) -> None:
        with self._lock:
            if not self.client.collection_exists(name):
                self.client.create_collection(name, vectors_config=qm.VectorParams(size=dim, distance=qm.Distance.COSINE))
                if name == MEMORY and not self.client._client.__class__.__name__.startswith("QdrantLocal"):
                    # payload index for patient isolation filters (only meaningful on a Qdrant server)
                    self.client.create_payload_index(name, "patient_id", qm.PayloadSchemaType.INTEGER)

    # ---- writes ----
    def upsert(self, collection: str, items: list[dict]) -> int:
        """items: [{id: str, text: str, payload: dict}]"""
        if not items:
            return 0
        vectors = self.embed_documents([it["text"] for it in items])
        self._ensure(collection, len(vectors[0]))
        points = [
            qm.PointStruct(id=str(uuid.uuid5(uuid.NAMESPACE_URL, it["id"])), vector=v, payload={**it["payload"], "text": it["text"]})
            for it, v in zip(items, vectors)
        ]
        with self._lock:
            self.client.upsert(collection, points)
        return len(points)

    def delete_by(self, collection: str, key: str, value) -> None:
        if not self.client.collection_exists(collection):
            return
        with self._lock:
            self.client.delete(collection, points_selector=qm.FilterSelector(
                filter=qm.Filter(must=[qm.FieldCondition(key=key, match=qm.MatchValue(value=value))])))

    # ---- reads ----
    def search(self, collection: str, query: str, limit: int, patient_id: int | None = None, min_score: float = 0.0) -> list[dict]:
        if not self.client.collection_exists(collection):
            return []
        vector = self.embed_query(query)
        flt = None
        if patient_id is not None:
            flt = qm.Filter(must=[qm.FieldCondition(key="patient_id", match=qm.MatchValue(value=patient_id))])
        with self._lock:
            res = self.client.query_points(collection, query=vector, limit=limit, query_filter=flt, with_payload=True)
        return [{**p.payload, "score": round(p.score, 3)} for p in res.points if p.score >= min_score]

    def count(self, collection: str) -> int:
        if not self.client.collection_exists(collection):
            return 0
        return self.client.count(collection).count


@lru_cache
def get_store() -> VectorStore:
    return VectorStore()
