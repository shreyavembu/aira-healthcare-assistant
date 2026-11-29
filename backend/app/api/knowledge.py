import re

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.deps import get_current_user, require_roles
from app.database import get_db
from app.models import KnowledgeDocument, Role, User
from app.rag.ingest import KNOWLEDGE_DIR, ingest_directory, ingest_text
from app.rag.retriever import retrieve_knowledge
from app.rag.store import KNOWLEDGE, get_store
from app.services.audit import audit

router = APIRouter(prefix="/knowledge", tags=["medical knowledge (RAG)"])


@router.get("/search")
def search_knowledge(q: str = Query(min_length=2, max_length=500), k: int = Query(5, ge=1, le=10), user: User = Depends(get_current_user)):
    """Semantic search over the medical knowledge base (the RAG retrieval step, exposed for transparency)."""
    return {"query": q, "results": retrieve_knowledge(q, k)}


@router.get("/documents")
def list_documents(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    docs = db.scalars(select(KnowledgeDocument).order_by(KnowledgeDocument.title)).all()
    try:
        chunks = get_store().count(KNOWLEDGE)
    except Exception:
        chunks = None
    return {
        "vector_chunks": chunks,
        "documents": [
            {"id": d.id, "doc_key": d.doc_key, "title": d.title, "source_name": d.source_name, "source_url": d.source_url,
             "chunk_count": d.chunk_count, "ingested_at": d.ingested_at}
            for d in docs
        ],
    }


@router.post("/reindex")
async def reindex(request: Request, force: bool = False, db: Session = Depends(get_db), user: User = Depends(require_roles(Role.admin))):
    stats = await run_in_threadpool(ingest_directory, db, KNOWLEDGE_DIR, force)
    audit(db, "knowledge.reindex", user, "knowledge", None, request, stats)
    return stats


@router.post("/documents", status_code=201)
async def add_document(request: Request, file: UploadFile = File(...), db: Session = Depends(get_db), user: User = Depends(require_roles(Role.admin))):
    """Admin: add a markdown/text document to the knowledge base (saved to the knowledge folder and embedded)."""
    if not (file.filename or "").lower().endswith((".md", ".txt")):
        raise HTTPException(400, "Upload a .md or .txt file (optional front matter: title, source_name, source_url)")
    raw = (await file.read()).decode("utf-8", errors="replace")
    key = re.sub(r"[^a-z0-9_]+", "_", (file.filename or "doc").rsplit(".", 1)[0].lower()).strip("_")[:80] or "document"
    (KNOWLEDGE_DIR / f"{key}.md").write_text(raw, encoding="utf-8")
    n = await run_in_threadpool(ingest_text, db, key, raw, True)
    audit(db, "knowledge.add_document", user, "knowledge", key, request, {"chunks": n})
    return {"doc_key": key, "chunks": n}
