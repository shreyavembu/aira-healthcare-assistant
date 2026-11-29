"""Knowledge ingestion: medical documents -> chunks -> embeddings -> Qdrant."""
import hashlib
import logging
import re
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import KnowledgeDocument
from app.models._common import utcnow
from app.rag.store import KNOWLEDGE, get_store

log = logging.getLogger("aira.rag")
KNOWLEDGE_DIR = Path(__file__).parent / "knowledge"


def parse_document(raw: str, fallback_title: str) -> tuple[dict, str]:
    """Parse simple `---` front matter (key: value lines) followed by markdown body."""
    meta: dict = {}
    body = raw
    if raw.startswith("---"):
        _, fm, body = raw.split("---", 2)
        for line in fm.strip().splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                meta[k.strip()] = v.strip()
    meta.setdefault("title", fallback_title)
    return meta, body.strip()


def chunk_markdown(body: str, title: str, max_chars: int = 900, overlap: int = 150) -> list[dict]:
    """Split by markdown headings, then by size, keeping the section heading as context."""
    sections = re.split(r"\n(?=#{1,3} )", "\n" + body)
    chunks = []
    for sec in sections:
        sec = sec.strip()
        if not sec:
            continue
        heading = sec.splitlines()[0].lstrip("# ").strip() if sec.startswith("#") else "Overview"
        text = sec
        start = 0
        while start < len(text):
            piece = text[start:start + max_chars]
            if start + max_chars < len(text):  # break on paragraph/sentence boundary
                cut = max(piece.rfind("\n\n"), piece.rfind(". "))
                if cut > max_chars // 2:
                    piece = piece[:cut + 1]
            chunks.append({"section": heading, "text": f"{title} — {heading}\n{piece.strip()}"})
            if start + len(piece) >= len(text):
                break
            start += max(len(piece) - overlap, 1)
    return chunks


def ingest_text(db: Session, doc_key: str, raw: str, force: bool = False) -> int:
    meta, body = parse_document(raw, doc_key.replace("_", " ").title())
    digest = hashlib.sha256(raw.encode()).hexdigest()
    existing = db.scalar(select(KnowledgeDocument).where(KnowledgeDocument.doc_key == doc_key))
    store = get_store()
    if existing and existing.content_hash == digest and not force and store.count(KNOWLEDGE) > 0:
        return 0
    chunks = chunk_markdown(body, meta["title"])
    store.delete_by(KNOWLEDGE, "doc_key", doc_key)
    store.upsert(KNOWLEDGE, [
        {
            "id": f"{doc_key}:{i}",
            "text": c["text"],
            "payload": {
                "doc_key": doc_key, "title": meta["title"], "section": c["section"],
                "source_name": meta.get("source_name"), "source_url": meta.get("source_url"),
            },
        }
        for i, c in enumerate(chunks)
    ])
    if existing is None:
        existing = KnowledgeDocument(doc_key=doc_key, title=meta["title"], content_hash=digest)
        db.add(existing)
    existing.title = meta["title"]
    existing.source_name = meta.get("source_name")
    existing.source_url = meta.get("source_url")
    existing.chunk_count = len(chunks)
    existing.content_hash = digest
    existing.ingested_at = utcnow()
    db.commit()
    log.info("Ingested %s (%d chunks)", doc_key, len(chunks))
    return len(chunks)


def ingest_directory(db: Session, directory: Path = KNOWLEDGE_DIR, force: bool = False) -> dict:
    """Ingest every .md file; unchanged files are skipped (content hash)."""
    stats = {"documents": 0, "chunks": 0, "skipped": 0}
    for path in sorted(directory.glob("*.md")):
        n = ingest_text(db, path.stem, path.read_text(encoding="utf-8"), force=force)
        if n:
            stats["documents"] += 1
            stats["chunks"] += n
        else:
            stats["skipped"] += 1
    return stats
