from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)
AUTH_HDR = {"Authorization": "Bearer dev-token-shopkeeper"}


def test_list_mcp_tools():
    res = client.get("/api/v1/tools", headers=AUTH_HDR)
    assert res.status_code == 200
    names = [t["name"] for t in res.json()["tools"]]
    assert "mcp.research.suppliers" in names
    assert "mcp.research.scholarships" in names


def test_scholarship_research_returns_citations_and_spoken_summary():
    res = client.post(
        "/api/v1/tasks",
        headers=AUTH_HDR,
        json={"query": "Find scholarships and internships matching my interests.", "language": "hi"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["selected_tool"] == "mcp.research.scholarships"
    assert data["verified"] is True
    assert len(data["citations"]) > 0
    assert data["spoken_summary"].startswith("AccessOne update:")
    assert "AICTE Pragati Scholarship for Girls" in data["summary"]