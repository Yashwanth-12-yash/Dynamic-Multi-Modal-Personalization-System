"""Locust concurrent load test suite for Dynamic Multi-Modal Personalization System."""

from locust import HttpUser, between, task


class PersonalizationApiUser(HttpUser):
    wait_time = between(0.5, 1.5)

    @task(3)
    def list_customers(self) -> None:
        self.client.get("/api/v1/users?page=1&page_size=20", name="/api/v1/users")

    @task(2)
    def search_brand_knowledge(self) -> None:
        self.client.get(
            "/api/v1/brand/search",
            params={"query": "wireless headphones premium tone", "brand_name": "Aether Audio"},
            name="/api/v1/brand/search",
        )

    @task(2)
    def dashboard_stats(self) -> None:
        self.client.get("/api/v1/dashboard", name="/api/v1/dashboard")

    @task(3)
    def generate_personalized_text(self) -> None:
        self.client.post(
            "/api/v1/generate/text",
            json={
                "customer_id": "CUST001",
                "brand_name": "Aether Audio",
                "product_name": "Aether Studio Pro Wireless Headphones",
                "product_description": "Flagship hybrid active noise-canceling over-ear wireless headphones.",
                "campaign_type": "Product promotion",
                "target_audience": "Hi-fi audio enthusiasts",
                "campaign_objective": "Promote wireless studio clarity",
                "preferred_tone": "Premium",
                "content_language": "English",
            },
            name="/api/v1/generate/text",
        )

    @task(1)
    def health_check(self) -> None:
        self.client.get("/api/v1/health", name="/api/v1/health")
