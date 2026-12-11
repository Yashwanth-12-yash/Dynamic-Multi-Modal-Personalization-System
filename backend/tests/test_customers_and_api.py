"""Tests for customer CRUD, validation, admin auth, and database error handling."""

from fastapi.testclient import TestClient

from app.core.exceptions import DatabaseUnavailableError
from app.database.session import get_db


def test_customer_create_retrieve_update_delete(client: TestClient) -> None:
    payload = {
        "customer_id": "CUST_TEST_01",
        "display_name": "Elena Tech",
        "age_group": "25-34",
        "interests": ["technology", "wireless audio"],
        "preferred_categories": ["Wireless Headphones"],
        "budget_preference": "premium",
        "preferred_channel": "email",
        "browsing_history": ["ANC headphones", "hi-fi DAC"],
        "purchase_history": [{"product": "Studio DAC", "price_tier": "premium"}],
        "engagement_score": 0.9,
    }
    create_resp = client.post("/api/v1/users/profile", json=payload)
    assert create_resp.status_code == 201
    created = create_resp.json()
    assert created["customer_id"] == "CUST_TEST_01"
    assert created["budget_preference"] == "premium"

    # Duplicate customer_id returns 409
    dup_resp = client.post("/api/v1/users/profile", json=payload)
    assert dup_resp.status_code == 409

    # Retrieve single
    get_resp = client.get("/api/v1/users/CUST_TEST_01")
    assert get_resp.status_code == 200
    assert get_resp.json()["browsing_history"] == ["ANC headphones", "hi-fi DAC"]

    # Update customer
    upd_resp = client.put(
        "/api/v1/users/CUST_TEST_01",
        json={"budget_preference": "luxury", "interests": ["technology", "travel"]},
    )
    assert upd_resp.status_code == 200
    assert upd_resp.json()["budget_preference"] == "luxury"

    # Search list
    list_resp = client.get("/api/v1/users", params={"search": "Elena Tech"})
    assert list_resp.status_code == 200
    assert list_resp.json()["total"] == 1

    # Delete
    del_resp = client.delete("/api/v1/users/CUST_TEST_01")
    assert del_resp.status_code == 204
    assert client.get("/api/v1/users/CUST_TEST_01").status_code == 404


def test_invalid_api_requests_and_admin_auth(client: TestClient) -> None:
    # Invalid budget_preference -> 422
    bad_user = client.post(
        "/api/v1/users/profile",
        json={"display_name": "Bad Budget", "budget_preference": "ultra-cheap"},
    )
    assert bad_user.status_code == 422

    # Protected admin logs without token -> 401
    unauth = client.get("/api/v1/admin/logs")
    assert unauth.status_code == 401

    # Login and access protected logs
    login_resp = client.post("/api/v1/auth/login", json={"username": "admin", "password": "admin123"})
    assert login_resp.status_code == 200
    token = login_resp.json()["access_token"]
    auth_resp = client.get("/api/v1/admin/logs", headers={"Authorization": f"Bearer {token}"})
    assert auth_resp.status_code == 200


def test_database_unavailable_returns_controlled_503(client: TestClient) -> None:
    def _broken_db():
        raise DatabaseUnavailableError("Simulated MySQL connection outage")

    client.app.dependency_overrides[get_db] = _broken_db  # type: ignore[attr-defined]
    resp = client.get("/api/v1/users")
    assert resp.status_code == 503
    assert resp.json()["error"]["code"] == "database_unavailable"
