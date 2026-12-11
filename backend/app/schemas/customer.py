"""Customer profile and behavior schemas."""

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field, field_validator

BudgetPreference = Literal["affordable", "mid-range", "premium", "luxury"]


class PurchaseRecord(BaseModel):
    product: str = Field(..., min_length=1, max_length=160)
    category: Optional[str] = Field(default=None, max_length=80)
    price_tier: Optional[str] = Field(default=None, max_length=32)
    purchased_at: Optional[str] = Field(default=None, max_length=40)


class CustomerCreateRequest(BaseModel):
    customer_id: Optional[str] = Field(default=None, min_length=3, max_length=64)
    display_name: str = Field(..., min_length=1, max_length=120)
    age_group: str = Field(default="25-34", min_length=2, max_length=32)
    interests: List[str] = Field(default_factory=list, max_length=25)
    preferred_categories: List[str] = Field(default_factory=list, max_length=25)
    budget_preference: BudgetPreference = "mid-range"
    preferred_channel: str = Field(default="email", min_length=2, max_length=64)
    behavior_notes: Optional[str] = Field(default=None, max_length=1500)
    browsing_history: List[str] = Field(default_factory=list, max_length=50)
    purchase_history: List[Dict[str, Any]] = Field(default_factory=list, max_length=50)
    engagement_score: float = Field(default=0.7, ge=0.0, le=1.0)

    @field_validator("interests", "preferred_categories", "browsing_history", mode="before")
    @classmethod
    def clean_string_lists(cls, v: Any) -> List[str]:
        if v is None:
            return []
        return [str(item).strip() for item in v if str(item).strip()]


class CustomerUpdateRequest(BaseModel):
    display_name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    age_group: Optional[str] = Field(default=None, min_length=2, max_length=32)
    interests: Optional[List[str]] = Field(default=None, max_length=25)
    preferred_categories: Optional[List[str]] = Field(default=None, max_length=25)
    budget_preference: Optional[BudgetPreference] = None
    preferred_channel: Optional[str] = Field(default=None, min_length=2, max_length=64)
    behavior_notes: Optional[str] = Field(default=None, max_length=1500)
    browsing_history: Optional[List[str]] = Field(default=None, max_length=50)
    purchase_history: Optional[List[Dict[str, Any]]] = Field(default=None, max_length=50)
    engagement_score: Optional[float] = Field(default=None, ge=0.0, le=1.0)


class CustomerBehaviorResponse(BaseModel):
    browsing_history: List[str]
    purchase_history: List[Dict[str, Any]]
    engagement_score: float
    last_active_at: datetime
    behavior_metadata: Dict[str, Any] = Field(default_factory=dict)


class CustomerResponse(BaseModel):
    id: int
    customer_id: str
    display_name: str
    age_group: str
    interests: List[str]
    preferred_categories: List[str]
    budget_preference: str
    preferred_channel: str
    behavior_notes: Optional[str]
    browsing_history: List[str]
    purchase_history: List[Dict[str, Any]]
    engagement_score: float
    created_at: datetime
    updated_at: datetime
