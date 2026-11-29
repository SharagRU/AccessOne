import json
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)
AUTH_HDR = {"Authorization": "Bearer dev-token-shopkeeper"}


def test_stream_task_emits_steps_and_completed():
    with client.stream(
        "POST",
        "/api/v1/tasks/stream",
        headers=AUTH_HDR,
        json={"query": "Compare three suppliers for 100 notebooks.", "language": "hinglish"},
    ) as resp:
        assert resp.status_code == 200
        events = []
        for line in resp.iter_lines():
            if line.startswith("data: "):
                events.append(json.loads(line[6:]))

    steps = [e["step"] for e in events if e.get("event") == "step"]
    assert steps == ["make_plan", "research", "evaluate", "verify", "summarize"]

    completed = [e for e in events if e.get("event") == "completed"]
    assert len(completed) == 1
    assert completed[0]["verified"] is True
    assert completed[0]["ranked"][0]["name"] == "Deccan Paper Wholesale"