from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from threading import Lock
from typing import Any
from uuid import uuid4

from app.storage.cache import CacheStore
from app.storage.database import DatabaseManager


@dataclass
class PendingAction:
    action_id: str
    user_id: str
    action_type: str
    payload: dict[str, Any]
    status: str = "PENDING_APPROVAL"
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    decided_at: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "action_id": self.action_id,
            "user_id": self.user_id,
            "action_type": self.action_type,
            "payload": self.payload,
            "status": self.status,
            "created_at": self.created_at,
            "decided_at": self.decided_at,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PendingAction:
        return cls(
            action_id=data["action_id"],
            user_id=data["user_id"],
            action_type=data["action_type"],
            payload=data["payload"],
            status=data["status"],
            created_at=data["created_at"],
            decided_at=data.get("decided_at"),
        )


class SecurityStore:
    def __init__(
        self,
        db: DatabaseManager | None = None,
        cache: CacheStore | None = None,
    ) -> None:
        self._lock = Lock()
        self.db = db or DatabaseManager()
        self.cache = cache or CacheStore()

        loaded_actions = self.db.load_actions()
        self._actions: dict[str, PendingAction] = {
            aid: PendingAction.from_dict(data) for aid, data in loaded_actions.items()
        }
        self._audit_logs: list[dict[str, Any]] = self.db.load_audit_logs()

    def log_audit(
        self,
        user_id: str,
        event: str,
        permission: str,
        outcome: str,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        entry = {
            "id": str(uuid4()),
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "user_id": user_id,
            "event": event,
            "permission": permission,
            "outcome": outcome,
            "metadata": metadata or {},
        }
        with self._lock:
            self._audit_logs.append(entry)
            self.db.insert_audit_log(entry)
        return entry

    def get_idempotent(self, user_id: str, key: str | None) -> dict[str, Any] | None:
        if not key:
            return None
        cached = self.cache.get_json(user_id, key)
        if cached is not None:
            return cached
        return self.db.get_idempotency_value(f"{user_id}:{key}")

    def set_idempotent(self, user_id: str, key: str | None, response: dict[str, Any]) -> None:
        if not key:
            return
        self.cache.set_json(user_id, key, response)
        self.db.set_idempotency_value(f"{user_id}:{key}", response)

    def save_task(self, record: dict[str, Any]) -> None:
        with self._lock:
            self.db.save_task_record(record)

    def get_task(self, task_id: str, user_id: str) -> dict[str, Any] | None:
        with self._lock:
            return self.db.get_task_record(task_id=task_id, user_id=user_id)

    def create_prepared_action(self, user_id: str, action_type: str, payload: dict[str, Any]) -> PendingAction:
        action = PendingAction(
            action_id=f"act_{uuid4().hex[:12]}",
            user_id=user_id,
            action_type=action_type,
            payload=payload,
        )
        with self._lock:
            self._actions[action.action_id] = action
            self.db.upsert_action(action.to_dict())
        return action

    def get_action(self, action_id: str) -> PendingAction | None:
        with self._lock:
            return self._actions.get(action_id)

    def decide_action(self, action_id: str, user_id: str, approve: bool) -> PendingAction:
        with self._lock:
            action = self._actions.get(action_id)
            if action is None:
                raise KeyError("Action not found")
            if action.user_id != user_id:
                raise PermissionError("Action belongs to another user")
            if action.status != "PENDING_APPROVAL":
                raise ValueError(f"Action already {action.status}")
            action.status = "APPROVED" if approve else "CANCELLED"
            action.decided_at = datetime.now(timezone.utc).isoformat()
            self.db.upsert_action(action.to_dict())
            return action

    def list_audit_logs(self, user_id: str) -> list[dict[str, Any]]:
        with self._lock:
            return [entry for entry in self._audit_logs if entry["user_id"] == user_id]


security_store = SecurityStore()