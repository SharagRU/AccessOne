from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)
AUTH_HDR = {"Authorization": "Bearer dev-token-shopkeeper"}


def test_disallowed_domain_blocked_at_prepare():
    res = client.post(
        "/api/v1/browser/prepare",
        headers=AUTH_HDR,
        json={"url": "https://evil-phishing-site.example.org/form", "fields": {"#qty": "100"}},
    )
    assert res.status_code == 400
    assert "not in ALLOWED_BROWSER_DOMAINS" in res.json()["detail"]


def test_allowed_browser_prepare_and_approve_executes():
    prep = client.post(
        "/api/v1/browser/prepare",
        headers=AUTH_HDR,
        json={
            "url": "https://example.com/supplier-inquiry",
            "fields": {"#item": "notebooks", "#qty": "100"},
            "submit_label": "Request Quote",
        },
    )
    assert prep.status_code == 201
    data = prep.json()
    assert data["status"] == "PENDING_APPROVAL"
    action_id = data["action_id"]

    approve = client.post(
        f"/api/v1/actions/{action_id}/approve",
        headers=AUTH_HDR,
        json={"approved": True},
    )
    assert approve.status_code == 200
    body = approve.json()
    assert body["status"] == "APPROVED"
    assert body["execution"]["submitted"] is True
    assert body["execution"]["mode"] == "guarded_simulator"