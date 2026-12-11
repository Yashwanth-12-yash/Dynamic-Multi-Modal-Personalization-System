"""Customer profile CRUD endpoints."""

import math
import uuid
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError
from app.core.security import sanitize_text
from app.database.session import get_db
from app.models.entities import Customer, CustomerBehavior
from app.schemas.common import PaginatedResponse
from app.schemas.customer import (
    CustomerCreateRequest,
    CustomerResponse,
    CustomerUpdateRequest,
)

router = APIRouter(prefix="/users", tags=["Customers"])


def _to_customer_response(customer: Customer) -> CustomerResponse:
    behavior = customer.behaviors[-1] if customer.behaviors else None
    return CustomerResponse(
        id=customer.id,
        customer_id=customer.customer_id,
        display_name=customer.display_name,
        age_group=customer.age_group,
        interests=list(customer.interests or []),
        preferred_categories=list(customer.preferred_categories or []),
        budget_preference=customer.budget_preference,
        preferred_channel=customer.preferred_channel,
        behavior_notes=customer.behavior_notes,
        browsing_history=list(behavior.browsing_history) if behavior else [],
        purchase_history=list(behavior.purchase_history) if behavior else [],
        engagement_score=float(behavior.engagement_score) if behavior else 0.5,
        created_at=customer.created_at,
        updated_at=customer.updated_at,
    )


@router.post("/profile", response_model=CustomerResponse, status_code=status.HTTP_201_CREATED)
def create_customer_profile(
    payload: CustomerCreateRequest,
    db: Session = Depends(get_db),
) -> CustomerResponse:
    """Create a new customer profile and initial behavioral record."""
    cust_id = sanitize_text(payload.customer_id or f"CUST_{uuid.uuid4().hex[:8].upper()}", max_length=64)
    existing = db.query(Customer).filter(Customer.customer_id == cust_id).first()
    if existing:
        raise ConflictError(f"Customer ID '{cust_id}' already exists.")

    customer = Customer(
        customer_id=cust_id,
        display_name=sanitize_text(payload.display_name, max_length=120),
        age_group=sanitize_text(payload.age_group, max_length=32),
        interests=[sanitize_text(x, 64) for x in payload.interests],
        preferred_categories=[sanitize_text(x, 64) for x in payload.preferred_categories],
        budget_preference=payload.budget_preference,
        preferred_channel=sanitize_text(payload.preferred_channel, max_length=64),
        behavior_notes=sanitize_text(payload.behavior_notes, 1500) if payload.behavior_notes else None,
    )
    db.add(customer)
    db.flush()

    behavior = CustomerBehavior(
        customer_pk=customer.id,
        browsing_history=[sanitize_text(x, 120) for x in payload.browsing_history],
        purchase_history=payload.purchase_history,
        engagement_score=payload.engagement_score,
        last_active_at=datetime.now(timezone.utc),
    )
    db.add(behavior)
    db.commit()
    db.refresh(customer)
    return _to_customer_response(customer)


@router.get("", response_model=PaginatedResponse[CustomerResponse])
def list_customers(
    search: Optional[str] = Query(default=None, max_length=120),
    budget: Optional[str] = Query(default=None, max_length=32),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> PaginatedResponse[CustomerResponse]:
    """List customer profiles with optional search, budget filter, and pagination."""
    query = db.query(Customer)
    if search:
        term = f"%{search.strip()}%"
        query = query.filter(
            or_(
                Customer.customer_id.ilike(term),
                Customer.display_name.ilike(term),
                Customer.preferred_channel.ilike(term),
            )
        )
    if budget:
        query = query.filter(Customer.budget_preference == budget.strip().lower())

    total = query.count()
    items = (
        query.order_by(Customer.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    total_pages = max(1, math.ceil(total / page_size))
    return PaginatedResponse[CustomerResponse](
        items=[_to_customer_response(c) for c in items],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.get("/{user_id}", response_model=CustomerResponse)
def get_customer(user_id: str, db: Session = Depends(get_db)) -> CustomerResponse:
    """Retrieve a single customer profile by customer_id."""
    customer = db.query(Customer).filter(Customer.customer_id == user_id).first()
    if not customer:
        raise NotFoundError(f"Customer '{user_id}' was not found.")
    return _to_customer_response(customer)


@router.put("/{user_id}", response_model=CustomerResponse)
def update_customer(
    user_id: str,
    payload: CustomerUpdateRequest,
    db: Session = Depends(get_db),
) -> CustomerResponse:
    """Update an existing customer profile and behavioral signals."""
    customer = db.query(Customer).filter(Customer.customer_id == user_id).first()
    if not customer:
        raise NotFoundError(f"Customer '{user_id}' was not found.")

    if payload.display_name is not None:
        customer.display_name = sanitize_text(payload.display_name, 120)
    if payload.age_group is not None:
        customer.age_group = sanitize_text(payload.age_group, 32)
    if payload.interests is not None:
        customer.interests = [sanitize_text(x, 64) for x in payload.interests]
    if payload.preferred_categories is not None:
        customer.preferred_categories = [sanitize_text(x, 64) for x in payload.preferred_categories]
    if payload.budget_preference is not None:
        customer.budget_preference = payload.budget_preference
    if payload.preferred_channel is not None:
        customer.preferred_channel = sanitize_text(payload.preferred_channel, 64)
    if payload.behavior_notes is not None:
        customer.behavior_notes = sanitize_text(payload.behavior_notes, 1500)

    behavior = customer.behaviors[-1] if customer.behaviors else None
    if any(
        val is not None
        for val in (payload.browsing_history, payload.purchase_history, payload.engagement_score)
    ):
        if behavior is None:
            behavior = CustomerBehavior(customer_pk=customer.id)
            db.add(behavior)
        if payload.browsing_history is not None:
            behavior.browsing_history = [sanitize_text(x, 120) for x in payload.browsing_history]
        if payload.purchase_history is not None:
            behavior.purchase_history = payload.purchase_history
        if payload.engagement_score is not None:
            behavior.engagement_score = payload.engagement_score
        behavior.last_active_at = datetime.now(timezone.utc)

    db.commit()
    db.refresh(customer)
    return _to_customer_response(customer)


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_customer(user_id: str, db: Session = Depends(get_db)) -> None:
    """Delete a customer profile."""
    customer = db.query(Customer).filter(Customer.customer_id == user_id).first()
    if not customer:
        raise NotFoundError(f"Customer '{user_id}' was not found.")
    db.delete(customer)
    db.commit()
