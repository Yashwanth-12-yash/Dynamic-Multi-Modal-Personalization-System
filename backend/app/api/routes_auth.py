"""Admin authentication and protected administrative diagnostics endpoints."""

from typing import Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.core.security import create_access_token, require_admin, verify_admin_credentials
from app.database.session import get_db
from app.models.entities import SystemLog
from app.schemas.common import LoginRequest, TokenResponse
from app.services.fallback import image_service_breaker, llm_fallback_breaker, llm_primary_breaker

router = APIRouter(tags=["Admin & Authentication"])


@router.post("/auth/login", response_model=TokenResponse)
def admin_login(
    payload: LoginRequest,
    settings: Settings = Depends(get_settings),
) -> TokenResponse:
    """Authenticate an administrator and return a signed JWT token."""
    if not verify_admin_credentials(payload.username, payload.password, settings):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid administrator username or password.",
        )
    token = create_access_token(payload.username, "admin", settings)
    return TokenResponse(
        access_token=token,
        expires_in_minutes=settings.jwt_expire_minutes,
        username=payload.username,
        role="admin",
    )


@router.get("/auth/me")
def get_current_admin(admin: Dict[str, str] = Depends(require_admin)) -> Dict[str, str]:
    """Verify current administrator JWT or API key."""
    return admin


@router.get("/admin/logs")
def get_system_logs(
    limit: int = Query(default=50, ge=1, le=200),
    _admin: Dict[str, str] = Depends(require_admin),
    db: Session = Depends(get_db),
) -> List[Dict[str, Any]]:
    """Protected endpoint returning recent structured audit logs."""
    logs = db.query(SystemLog).order_by(SystemLog.request_timestamp.desc()).limit(limit).all()
    return [
        {
            "id": row.id,
            "request_id": row.request_id,
            "customer_id": row.customer_id,
            "generation_type": row.generation_type,
            "selected_model": row.selected_model,
            "level": row.level,
            "event": row.event,
            "status": row.status,
            "duration_ms": row.duration_ms,
            "error_details": row.error_details,
            "request_timestamp": row.request_timestamp.isoformat(),
        }
        for row in logs
    ]


@router.post("/admin/circuits/reset")
def reset_circuit_breakers(
    _admin: Dict[str, str] = Depends(require_admin),
) -> Dict[str, Any]:
    """Reset AI inference circuit breakers manually (admin only)."""
    llm_primary_breaker.reset()
    llm_fallback_breaker.reset()
    image_service_breaker.reset()
    return {
        "status": "reset",
        "circuits": [
            llm_primary_breaker.status,
            llm_fallback_breaker.status,
            image_service_breaker.status,
        ],
    }
