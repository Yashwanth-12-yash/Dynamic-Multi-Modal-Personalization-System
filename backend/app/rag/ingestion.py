"""Document extraction, sanitization, and chunking for PDF and DOCX brand documents."""

from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from docx import Document as DocxDocument
from langchain_text_splitters import RecursiveCharacterTextSplitter
from pypdf import PdfReader

from app.config import Settings, get_settings
from app.core.exceptions import ValidationAppError
from app.core.logging import get_logger
from app.core.security import sanitize_rag_text

logger = get_logger(__name__)


@dataclass
class DocumentChunk:
    """Represents a single chunk ready for embedding and FAISS indexing."""

    chunk_id: str
    document_id: str
    brand_name: str
    document_category: str
    title: str
    filename: str
    chunk_index: int
    content: str
    metadata: Dict[str, object]


def extract_text_from_pdf(file_path: Path) -> str:
    """Extract readable text across all pages of a PDF file."""
    reader = PdfReader(str(file_path))
    pages: List[str] = []
    for idx, page in enumerate(reader.pages):
        text = page.extract_text() or ""
        if text.strip():
            pages.append(f"[Page {idx + 1}]\n{text.strip()}")
    return "\n\n".join(pages)


def extract_text_from_docx(file_path: Path) -> str:
    """Extract paragraphs and table cells from a DOCX document."""
    doc = DocxDocument(str(file_path))
    parts: List[str] = []
    for para in doc.paragraphs:
        if para.text and para.text.strip():
            parts.append(para.text.strip())
    for table in doc.tables:
        for row in table.rows:
            row_cells = [cell.text.strip() for cell in row.cells if cell.text and cell.text.strip()]
            if row_cells:
                parts.append(" | ".join(row_cells))
    return "\n\n".join(parts)


def extract_document_text(file_path: Path, file_type: str) -> Tuple[str, int]:
    """Extract and sanitize text from a PDF or DOCX document.

    Returns (sanitized_text, injection_flags_count).
    """
    ftype = file_type.lower().lstrip(".")
    if ftype == "pdf":
        raw_text = extract_text_from_pdf(file_path)
    elif ftype == "docx":
        raw_text = extract_text_from_docx(file_path)
    else:
        raise ValidationAppError(f"Unsupported document format: {file_type}")

    if not raw_text.strip():
        raise ValidationAppError("No readable text content could be extracted from the uploaded document.")

    sanitized, flagged_count = sanitize_rag_text(raw_text)
    if flagged_count > 0:
        logger.warning(
            "Sanitized %d potential prompt-injection directive(s) in %s",
            flagged_count,
            file_path.name,
        )
    return sanitized, flagged_count


def chunk_document_text(
    *,
    document_id: str,
    brand_name: str,
    document_category: str,
    title: str,
    filename: str,
    text: str,
    settings: Optional[Settings] = None,
) -> List[DocumentChunk]:
    """Split sanitized document text into overlapping chunks with metadata."""
    cfg = settings or get_settings()
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=cfg.rag_chunk_size,
        chunk_overlap=cfg.rag_chunk_overlap,
        separators=["\n\n", "\n", ". ", " ", ""],
    )
    raw_chunks = splitter.split_text(text)
    chunks: List[DocumentChunk] = []
    for idx, content in enumerate(raw_chunks):
        cleaned = content.strip()
        if not cleaned:
            continue
        chunks.append(
            DocumentChunk(
                chunk_id=f"{document_id}::chunk_{idx}",
                document_id=document_id,
                brand_name=brand_name,
                document_category=document_category,
                title=title,
                filename=filename,
                chunk_index=idx,
                content=cleaned,
                metadata={
                    "document_id": document_id,
                    "brand_name": brand_name,
                    "document_category": document_category,
                    "title": title,
                    "filename": filename,
                    "chunk_index": idx,
                },
            )
        )
    return chunks
