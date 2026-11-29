from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)
AUTH_HDR = {"Authorization": "Bearer dev-token-shopkeeper"}


def test_notebook_supplier_vertical_slice():
    res = client.post(
        "/api/v1/tasks",
        headers=AUTH_HDR,
        json={"query": "Compare three suppliers for 100 notebooks."},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["verified"] is True
    assert data["ranked"][0]["name"] == "Deccan Paper Wholesale"
    assert "Rs 34.5" in data["summary"]