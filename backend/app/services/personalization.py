"""Customer personalization engine analyzing stored profiles and behaviors."""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.models.entities import Customer, CustomerBehavior


@dataclass
class PersonalizationContext:
    """Structured personalization context constructed strictly from stored customer data."""

    customer_pk: int
    customer_id: str
    display_name: str
    age_group: str
    interests: List[str]
    preferred_categories: List[str]
    budget_preference: str
    preferred_channel: str
    browsing_history: List[str]
    purchase_history: List[Dict[str, Any]]
    engagement_score: float
    behavior_notes: Optional[str] = None
    value_proposition_angle: str = ""
    visual_style_cues: str = ""
    signal_summary: Dict[str, Any] = field(default_factory=dict)

    def to_prompt_block(self) -> str:
        """Render clean structured customer context for LLM prompt construction."""
        purchases_text = ", ".join(
            str(p.get("product") or p) for p in self.purchase_history[:5]
        ) or "None recorded"
        browsing_text = ", ".join(self.browsing_history[:8]) or "None recorded"
        interests_text = ", ".join(self.interests) or "General"
        categories_text = ", ".join(self.preferred_categories) or "General"

        return (
            f"Customer ID: {self.customer_id}\n"
            f"Profile Name: {self.display_name} (Age Group: {self.age_group})\n"
            f"Interests: {interests_text}\n"
            f"Preferred Categories: {categories_text}\n"
            f"Budget Preference: {self.budget_preference}\n"
            f"Preferred Communication Channel: {self.preferred_channel}\n"
            f"Recent Browsing History: {browsing_text}\n"
            f"Previous Purchases: {purchases_text}\n"
            f"Engagement Score: {self.engagement_score:.2f}\n"
            f"Value Framing Guidance: {self.value_proposition_angle}\n"
            f"Behavior Notes: {self.behavior_notes or 'None'}"
        )


BUDGET_ANGLE_MAP = {
    "affordable": (
        "Emphasize cost-effectiveness, everyday value, transparent savings, and accessible pricing "
        "without sacrificing reliability."
    ),
    "mid-range": (
        "Balance quality, smart features, durability, and fair value-for-money."
    ),
    "premium": (
        "Highlight craftsmanship, advanced engineering, superior materials, elevated performance, "
        "and refined ownership experience."
    ),
    "luxury": (
        "Emphasize exclusivity, flagship innovation, bespoke design, and prestige."
    ),
}

BUDGET_VISUAL_MAP = {
    "affordable": "bright clean studio lighting, inviting accessible lifestyle backdrop, crisp value-forward composition",
    "mid-range": "modern contemporary lifestyle setting, balanced natural lighting, clean product focus",
    "premium": "sleek dark architectural studio lighting, dramatic rim highlights, refined luxury textures",
    "luxury": "high-fashion editorial studio photography, brushed metal and marble accents, dramatic chiaroscuro lighting",
}


class PersonalizationEngine:
    """Constructs structured personalization contexts from MySQL customer records."""

    def load_customer(self, db: Session, customer_id: str) -> Customer:
        customer = db.query(Customer).filter(Customer.customer_id == customer_id).first()
        if not customer:
            raise NotFoundError(f"Customer '{customer_id}' was not found.")
        return customer

    def build_context(self, db: Session, customer_id: str) -> PersonalizationContext:
        customer = self.load_customer(db, customer_id)
        latest_behavior: Optional[CustomerBehavior] = (
            customer.behaviors[-1] if customer.behaviors else None
        )

        browsing = list(latest_behavior.browsing_history) if latest_behavior else []
        purchases = list(latest_behavior.purchase_history) if latest_behavior else []
        engagement = float(latest_behavior.engagement_score) if latest_behavior else 0.5

        budget = (customer.budget_preference or "mid-range").lower()
        angle = BUDGET_ANGLE_MAP.get(budget, BUDGET_ANGLE_MAP["mid-range"])
        visual_cues = BUDGET_VISUAL_MAP.get(budget, BUDGET_VISUAL_MAP["mid-range"])

        signal_summary = {
            "interest_count": len(customer.interests or []),
            "browsing_count": len(browsing),
            "purchase_count": len(purchases),
            "budget_tier": budget,
            "channel": customer.preferred_channel,
            "engagement_score": engagement,
        }

        return PersonalizationContext(
            customer_pk=customer.id,
            customer_id=customer.customer_id,
            display_name=customer.display_name,
            age_group=customer.age_group,
            interests=list(customer.interests or []),
            preferred_categories=list(customer.preferred_categories or []),
            budget_preference=budget,
            preferred_channel=customer.preferred_channel,
            browsing_history=browsing,
            purchase_history=purchases,
            engagement_score=engagement,
            behavior_notes=customer.behavior_notes,
            value_proposition_angle=angle,
            visual_style_cues=visual_cues,
            signal_summary=signal_summary,
        )

    @staticmethod
    def build_rag_query(
        context: PersonalizationContext,
        product_name: str,
        campaign_type: str,
        campaign_objective: str,
    ) -> str:
        """Build a focused semantic retrieval query for the brand knowledge base."""
        interests = " ".join(context.interests[:4])
        return (
            f"{campaign_type} for {product_name}. "
            f"Budget tier: {context.budget_preference}. "
            f"Interests: {interests}. "
            f"Objective: {campaign_objective}. "
            f"Brand tone, guidelines, restricted phrases, slogans, product positioning."
        )


personalization_engine = PersonalizationEngine()
