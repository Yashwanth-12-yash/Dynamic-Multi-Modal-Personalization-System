"""Integration tests for seed data, health/metrics endpoints, and real RAG ingestion."""

from fastapi.testclient import TestClient

from app.database.session import db_manager
from app.services.seed_data import ensure_seed_data


def test_seed_data_dashboard_and_monitoring_endpoints(client: TestClient) -> None:
    # Lifespan already ran ensure_seed_data idempotently; calling again should create 0 duplicates
    with db_manager.session_scope() as session:
        summary = ensure_seed_data(session)
        assert summary["customers_created"] == 0
        assert summary["documents_created"] == 0
        assert summary["campaigns_created"] == 0

    # Verify dashboard stats reflect real seeded DB records
    dash_resp = client.get("/api/v1/dashboard")
    assert dash_resp.status_code == 200
    dash = dash_resp.json()
    assert dash["total_customers"] == 5
    assert dash["total_campaigns"] == 3
    assert dash["total_brand_documents"] == 3
    assert len(dash["daily_analytics"]) == 7

    # Verify health endpoint reports component status cleanly
    health_resp = client.get("/api/v1/health")
    assert health_resp.status_code == 200
    health = health_resp.json()
    assert health["database"]["available"] is True
    assert health["faiss"]["available"] is True
    assert health["faiss"]["total_vectors"] >= 3

    # Verify Prometheus /metrics endpoint exports dmps_* metrics
    prom_resp = client.get("/metrics")
    assert prom_resp.status_code == 200
    assert "dmps_http_requests_total" in prom_resp.text
