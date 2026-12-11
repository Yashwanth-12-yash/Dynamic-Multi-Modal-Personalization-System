"""Brand knowledge base endpoints: upload, ingest, list, search, and delete."""

import asyncio
import math
import uuid
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.core.exceptions import NotFoundError
from app.core.logging import get_logger
from app.core.security import sanitize_text, validate_upload_file
from app.database.session import get_db
from app.models.entities import BrandDocument
from app.rag.ingestion import chunk_document_text, extract_document_text
from app.rag.retriever import brand_retriever
from app.schemas.brand import (
    BrandDocumentResponse,
    BrandSearchResponse,
    DocumentCategory,
)
from app.schemas.common import PaginatedResponse

router = APIRouter(prefix="/brand", tags=["Brand Knowledge Base"])
logger = get_logger(__name__)


def _to_doc_response(doc: BrandDocument) -> BrandDocumentResponse:
    return BrandDocumentResponse(
        id=doc.id,
        document_id=doc.document_id,
        brand_name=doc.brand_name,
        title=doc.title,
        filename=doc.filename,
        file_type=doc.file_type,
        file_size_bytes=doc.file_size_bytes,
        document_category=doc.document_category,
        ingestion_status=doc.ingestion_status,  # type: ignore[arg-type]
        chunk_count=doc.chunk_count,
        error_message=doc.error_message,
        metadata_json=doc.metadata_json or {},
        created_at=doc.created_at,
        updated_at=doc.updated_at,
    )


def ingest_brand_document(db: Session, doc: BrandDocument, settings: Settings) -> BrandDocument:
    """Extract, sanitize, chunk, embed, and store a BrandDocument in FAISS."""
    doc.ingestion_status = "processing"
    doc.error_message = None
    db.commit()

    try:
        file_path = Path(doc.file_path)
        sanitized_text, flagged_injections = extract_document_text(file_path, doc.file_type)
        chunks = chunk_document_text(
            document_id=doc.document_id,
            brand_name=doc.brand_name,
            document_category=doc.document_category,
            title=doc.title,
            filename=doc.filename,
            text=sanitized_text,
            settings=settings,
        )
        added = brand_retriever.add_chunks(chunks)
        doc.chunk_count = added
        doc.ingestion_status = "completed"
        doc.metadata_json = {
            **(doc.metadata_json or {}),
            "sanitized_injection_directives": flagged_injections,
            "character_count": len(sanitized_text),
        }
        db.commit()
        db.refresh(doc)
        return doc
    except Exception as exc:
        doc.ingestion_status = "failed"
        doc.error_message = str(exc)
        db.commit()
        db.refresh(doc)
        logger.error("Document ingestion failed for %s: %s", doc.document_id, exc)
        return doc


@router.post("/upload", response_model=BrandDocumentResponse, status_code=status.HTTP_201_CREATED)
async def upload_brand_document(
    file: UploadFile = File(...),
    brand_name: str = Form(default="Aether Audio"),
    title: Optional[str] = Form(default=None),
    document_category: DocumentCategory = Form(default="brand_guidelines"),
    auto_process: bool = Form(default=True),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> BrandDocumentResponse:
    """Upload a PDF or DOCX brand document, persist metadata, and optionally run RAG ingestion."""
    safe_name, raw_bytes, file_type = await validate_upload_file(file, settings)
    doc_id = f"DOC_{uuid.uuid4().hex[:10].upper()}"
    upload_dir = settings.upload_path
    upload_dir.mkdir(parents=True, exist_ok=True)
    stored_path = upload_dir / f"{doc_id}_{safe_name}"
    stored_path.write_bytes(raw_bytes)

    doc_title = sanitize_text(title or Path(safe_name).stem.replace("_", " ").title(), 255)
    doc = BrandDocument(
        document_id=doc_id,
        brand_name=sanitize_text(brand_name, 120) or "Default Brand",
        title=doc_title,
        filename=safe_name,
        file_type=file_type,
        file_path=str(stored_path),
        file_size_bytes=len(raw_bytes),
        document_category=document_category,
        ingestion_status="pending",
        chunk_count=0,
        metadata_json={"original_filename": safe_name},
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)

    if auto_process:
        doc = await asyncio.to_thread(ingest_brand_document, db, doc, settings)
    return _to_doc_response(doc)


@router.post("/documents/{document_id}/process", response_model=BrandDocumentResponse)
async def process_brand_document(
    document_id: str,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> BrandDocumentResponse:
    """Trigger or re-run RAG extraction, chunking, and FAISS indexing for a document."""
    doc = db.query(BrandDocument).filter(BrandDocument.document_id == document_id).first()
    if not doc:
        raise NotFoundError(f"Brand document '{document_id}' was not found.")
    updated = await asyncio.to_thread(ingest_brand_document, db, doc, settings)
    return _to_doc_response(updated)


@router.get("/documents", response_model=PaginatedResponse[BrandDocumentResponse])
def list_brand_documents(
    brand_name: Optional[str] = Query(default=None, max_length=120),
    status_filter: Optional[str] = Query(default=None, alias="status", max_length=32),
    search: Optional[str] = Query(default=None, max_length=120),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> PaginatedResponse[BrandDocumentResponse]:
    """List uploaded brand knowledge documents with pagination and filters."""
    query = db.query(BrandDocument)
    if brand_name:
        query = query.filter(BrandDocument.brand_name.ilike(f"%{brand_name.strip()}%"))
    if status_filter:
        query = query.filter(BrandDocument.ingestion_status == status_filter.strip().lower())
    if search:
        term = f"%{search.strip()}%"
        query = query.filter(
            or_(
                BrandDocument.title.ilike(term),
                BrandDocument.filename.ilike(term),
                BrandDocument.brand_name.ilike(term),
                BrandDocument.document_category.ilike(term),
            )
        )

    total = query.count()
    docs = (
        query.order_by(BrandDocument.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return PaginatedResponse[BrandDocumentResponse](
        items=[_to_doc_response(d) for d in docs],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=max(1, math.ceil(total / page_size)),
    )


@router.delete("/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_brand_document(document_id: str, db: Session = Depends(get_db)) -> None:
    """Delete a brand document from DB, FAISS vector store, and local storage."""
    doc = db.query(BrandDocument).filter(BrandDocument.document_id == document_id).first()
    if not doc:
        raise NotFoundError(f"Brand document '{document_id}' was not found.")

    brand_retriever.remove_document(doc.document_id)
    stored_path = Path(doc.file_path)
    if stored_path.exists():
        stored_path.unlink(missing_ok=True)
    db.delete(doc)
    db.commit()


@router.get("/search", response_model=BrandSearchResponse)
async def search_brand_knowledge(
    query: str = Query(..., min_length=2, max_length=500),
    brand_name: Optional[str] = Query(default=None, max_length=120),
    document_category: Optional[str] = Query(default=None, max_length=64),
    top_k: int = Query(default=4, ge=1, le=20),
) -> BrandSearchResponse:
    """Semantic search over indexed brand guidelines in FAISS without blocking event loop."""
    hits = await asyncio.to_thread(
        brand_retriever.search,
        query=query,
        brand_name=brand_name,
        document_category=document_category,
        top_k=top_k,
        similarity_threshold=0.0 if brand_name else 0.15,
    )
    return BrandSearchResponse(
        query=query,
        brand_name=brand_name,
        faiss_available=brand_retriever.is_available,
        total_hits=len(hits),
        results=hits,
    )
