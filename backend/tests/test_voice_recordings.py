from fastapi.testclient import TestClient

from app.main import app
from app.security.store import security_store
from app.voice.recording_store import recording_store

client = TestClient(app)
OWNER_HEADERS = {"Authorization": "Bearer dev-token-shopkeeper"}
OTHER_HEADERS = {"Authorization": "Bearer dev-token-second-user"}


def test_command_recording_is_owned_and_deletable(tmp_path, monkeypatch):
    monkeypatch.setattr(recording_store, "root", tmp_path)
    tmp_path.mkdir(exist_ok=True)
    task_id = "tsk_recording_test"
    security_store.save_task(
        {
            "task_id": task_id,
            "user_id": "user_shopkeeper_1",
            "query": "Compare suppliers",
            "language": "en",
            "verified": True,
            "summary": "Test summary",
            "ranked": [],
        }
    )

    uploaded = client.post(
        f"/api/v1/recordings?task_id={task_id}",
        headers={**OWNER_HEADERS, "Content-Type": "audio/webm"},
        content=b"fake-webm-audio",
    )
    assert uploaded.status_code == 201
    record = uploaded.json()
    assert record["task_id"] == task_id
    assert record["user_id"] == "user_shopkeeper_1"

    listed = client.get("/api/v1/recordings", headers=OWNER_HEADERS)
    assert listed.status_code == 200
    assert [item["recording_id"] for item in listed.json()["recordings"]] == [record["recording_id"]]

    audio = client.get(f"/api/v1/recordings/{record['recording_id']}/audio", headers=OWNER_HEADERS)
    assert audio.status_code == 200
    assert audio.content == b"fake-webm-audio"

    forbidden = client.get(f"/api/v1/recordings/{record['recording_id']}/audio", headers=OTHER_HEADERS)
    assert forbidden.status_code == 404

    deleted = client.delete(f"/api/v1/recordings/{record['recording_id']}", headers=OWNER_HEADERS)
    assert deleted.status_code == 204
    assert client.get(f"/api/v1/recordings/{record['recording_id']}/audio", headers=OWNER_HEADERS).status_code == 404


def test_recording_rejects_unsupported_media_type(tmp_path, monkeypatch):
    monkeypatch.setattr(recording_store, "root", tmp_path)
    tmp_path.mkdir(exist_ok=True)
    task_id = "tsk_recording_mime_test"
    security_store.save_task(
        {
            "task_id": task_id,
            "user_id": "user_shopkeeper_1",
            "query": "Test",
            "language": "en",
            "verified": True,
            "summary": "Test",
            "ranked": [],
        }
    )
    response = client.post(
        f"/api/v1/recordings?task_id={task_id}",
        headers={**OWNER_HEADERS, "Content-Type": "application/octet-stream"},
        content=b"not audio",
    )
    assert response.status_code == 400
