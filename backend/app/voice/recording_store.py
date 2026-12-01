from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from typing import Any
from uuid import uuid4


class RecordingStore:
    """Stores user-owned command audio and metadata on the backend filesystem."""

    MAX_BYTES = 20 * 1024 * 1024
    MIME_EXTENSIONS = {
        "audio/webm": ".webm",
        "audio/mp4": ".mp4",
        "audio/ogg": ".ogg",
        "audio/wav": ".wav",
        "audio/mpeg": ".mp3",
    }

    def __init__(self, root: Path | None = None) -> None:
        self.root = root or Path(__file__).resolve().parents[2] / "data" / "voice_recordings"
        self.root.mkdir(parents=True, exist_ok=True)
        self._lock = Lock()

    def save(
        self,
        *,
        user_id: str,
        task_id: str,
        media_type: str,
        content: bytes,
    ) -> dict[str, Any]:
        normalized_type = media_type.split(";", 1)[0].strip().lower()
        extension = self.MIME_EXTENSIONS.get(normalized_type)
        if not extension:
            raise ValueError("Unsupported audio format")
        if not content:
            raise ValueError("Recording is empty")
        if len(content) > self.MAX_BYTES:
            raise ValueError("Recording exceeds the 20 MB limit")

        recording_id = f"rec_{uuid4().hex[:16]}"
        metadata = {
            "recording_id": recording_id,
            "task_id": task_id,
            "user_id": user_id,
            "media_type": normalized_type,
            "size_bytes": len(content),
            "created_at": datetime.now(timezone.utc).isoformat(),
            "file_name": f"{recording_id}{extension}",
        }
        audio_path = self.root / metadata["file_name"]
        metadata_path = self.root / f"{recording_id}.json"
        with self._lock:
            audio_path.write_bytes(content)
            metadata_path.write_text(json.dumps(metadata), encoding="utf-8")
        return metadata

    def list_for_user(self, user_id: str) -> list[dict[str, Any]]:
        records: list[dict[str, Any]] = []
        with self._lock:
            for metadata_path in self.root.glob("rec_*.json"):
                try:
                    item = json.loads(metadata_path.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError):
                    continue
                if item.get("user_id") == user_id:
                    records.append(item)
        return sorted(records, key=lambda item: item.get("created_at", ""), reverse=True)

    def get_for_user(self, recording_id: str, user_id: str) -> dict[str, Any] | None:
        if not recording_id.startswith("rec_") or "/" in recording_id or "\\" in recording_id:
            return None
        metadata_path = self.root / f"{recording_id}.json"
        with self._lock:
            try:
                item = json.loads(metadata_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                return None
        if item.get("user_id") != user_id:
            return None
        return item

    def audio_path(self, metadata: dict[str, Any]) -> Path:
        return self.root / metadata["file_name"]

    def delete_for_user(self, recording_id: str, user_id: str) -> bool:
        metadata = self.get_for_user(recording_id, user_id)
        if metadata is None:
            return False
        with self._lock:
            (self.root / metadata["file_name"]).unlink(missing_ok=True)
            (self.root / f"{recording_id}.json").unlink(missing_ok=True)
        return True


recording_store = RecordingStore()
