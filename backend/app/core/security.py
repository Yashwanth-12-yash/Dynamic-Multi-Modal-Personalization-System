"""Security utilities: JWT auth, API key checks, input sanitization, upload & RAG safety."""

import hmac
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, Optional, Tuple

from fastapi import Depends, Header, HTTPException, UploadFile, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt

from app.config import Settings, get_settings
from app.core.exceptions import ValidationAppError

bearer_scheme = HTTPBearer(auto_error=False)

ALLOWED_EXTENSIONS = {".pdf", ".docx"}
PDF_MAGIC = b"%PDF-"
DOCX_MAGIC = b"PK\x03\x04"

# Patterns commonly used in prompt-injection attempts inside uploaded documents
INJECTION_PATTERNS = [
    re.compile(r"(?i)\bignore\s+(all\s+)?(previous|prior|above)\s+instructions?\b"),
    re.compile(r"(?i)\bdisregard\s+(all\s+)?(previous|system)\s+prompts?\b"),
    re.compile(r"(?i)\byou\s+are\s+now\s+(a|an|in)\s+.*?(mode|assistant|jailbreak)\b"),
    re.compile(r"(?i)<\s*/?\s*(system|assistant|instruction|prompt)\s*>"),
    re.compile(r"(?i)\b(reveal|print|dump|leak)\s+(your\s+)?(system\s+prompt|api\s+key|secrets?)\b"),
]

CONTROL_CHAR_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def sanitize_text(value: str, max_length: Optional[int] = None) -> str:
    """Strip unsafe control characters and normalize whitespace."""
    cleaned = CONTROL_CHAR_RE.sub("", value).strip()
    if max_length is not None and len(cleaned) > max_length:
        cleaned = cleaned[:max_length]
    return cleaned


def sanitize_rag_text(text: str) -> Tuple[str, int]:
    """Neutralize prompt-injection directives in uploaded RAG documents.

    Returns sanitized text and the count of flagged injection sequences.
    """
    cleaned = sanitize_text(text)
    flagged = 0
    for pattern in INJECTION_PATTERNS:
        matches = pattern.findall(cleaned)
        if matches:
            flagged += len(matches)
            cleaned = pattern.sub("[REDACTED_UNTRUSTED_DIRECTIVE]", cleaned)
    return cleaned, flagged


def sanitize_filename(filename: str) -> str:
    """Normalize uploaded filename to prevent path traversal."""
    base = Path(filename).name
    safe = re.sub(r"[^A-Za-z0-9._-]", "_", base)
    return safe[:120] or "uploaded_document"


async def validate_upload_file(file: UploadFile, settings: Settings) -> Tuple[str, bytes, str]:
    """Validate uploaded document extension, magic header, and max file size."""
    if not file.filename:
        raise ValidationAppError("Uploaded file must include a filename.")

    safe_name = sanitize_filename(file.filename)
    ext = Path(safe_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise ValidationAppError(
            f"Unsupported file type '{ext}'. Only PDF (.pdf) and Word (.docx) documents are allowed."
        )

    max_bytes = settings.max_upload_size_mb * 1024 * 1024
    raw_bytes = await file.read(max_bytes + 1)
    if not raw_bytes:
        raise ValidationAppError("Uploaded document is empty.")
    if len(raw_bytes) > max_bytes:
        raise ValidationAppError(
            f"File exceeds maximum allowed size of {settings.max_upload_size_mb} MB."
        )

    if ext == ".pdf" and not raw_bytes.startswith(PDF_MAGIC):
        raise ValidationAppError("Invalid PDF signature. File header does not match %PDF-.")
    if ext == ".docx" and not raw_bytes.startswith(DOCX_MAGIC):
        raise ValidationAppError("Invalid DOCX signature. File header is not a valid ZIP/DOCX container.")

    return safe_name, raw_bytes, ext.lstrip(".")


def create_access_token(subject: str, role: str, settings: Settings) -> str:
    """Create signed JWT access token for administrative endpoints."""
    now = datetime.now(timezone.utc)
    payload: Dict[str, object] = {
        "sub": subject,
        "role": role,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.jwt_expire_minutes)).timestamp()),
    }
    return jwt.encode(payload, settings.secret_key, algorithm=settings.jwt_algorithm)


def verify_admin_credentials(username: str, password: str, settings: Settings) -> bool:
    """Constant-time credential verification against configured admin credentials."""
    user_ok = hmac.compare_digest(username.encode("utf-8"), settings.admin_username.encode("utf-8"))
    pass_ok = hmac.compare_digest(password.encode("utf-8"), settings.admin_password.encode("utf-8"))
    return user_ok and pass_ok


def require_admin(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    x_api_key: Optional[str] = Header(default=None, alias="X-API-Key"),
    settings: Settings = Depends(get_settings),
) -> Dict[str, str]:
    """Authorize admin features using either JWT Bearer token or X-API-Key."""
    if x_api_key and hmac.compare_digest(x_api_key.encode("utf-8"), settings.admin_api_key.encode("utf-8")):
        return {"sub": "api-key-admin", "role": "admin"}

    if credentials and credentials.credentials:
        try:
            payload = jwt.decode(
                credentials.credentials,
                settings.secret_key,
                algorithms=[settings.jwt_algorithm],
            )
            if payload.get("role") == "admin" and payload.get("sub"):
                return {"sub": str(payload["sub"]), "role": "admin"}
        except JWTError as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired administrator token.",
            ) from exc

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Administrator authentication required (Bearer JWT or X-API-Key).",
    )
