from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path
from threading import Lock
from typing import Any


class DatabaseManager:
    def __init__(self, database_url: str | None = None) -> None:
        self.database_url = database_url or os.getenv("DATABASE_URL", "sqlite:///./data/accessone.db")
        self._lock = Lock()
        self._pg_conn = None

        if self.database_url.startswith("postgres"):
            import psycopg

            self._dialect = "postgres"
            self._pg_conn = psycopg.connect(self.database_url, autocommit=True)
        else:
            self._dialect = "sqlite"
            db_path = self._resolve_sqlite_path(self.database_url)
            if db_path != ":memory:":
                Path(db_path).parent.mkdir(parents=True, exist_ok=True)
            self._sqlite_conn = sqlite3.connect(db_path, check_same_thread=False)
            self._sqlite_conn.row_factory = sqlite3.Row

        self._init_schema()

    @staticmethod
    def _resolve_sqlite_path(url: str) -> str:
        if url == "sqlite:///:memory:" or url == "sqlite://":
            return ":memory:"
        if url.startswith("sqlite:///"):
            return url[len("sqlite:///") :]
        return url

    def _init_schema(self) -> None:
        with self._lock:
            if self._dialect == "sqlite":
                cur = self._sqlite_conn.cursor()
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS actions (
                        action_id TEXT PRIMARY KEY,
                        user_id TEXT NOT NULL,
                        action_type TEXT NOT NULL,
                        payload_json TEXT NOT NULL,
                        status TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        decided_at TEXT
                    )
                    """
                )
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS audit_logs (
                        id TEXT PRIMARY KEY,
                        timestamp TEXT NOT NULL,
                        user_id TEXT NOT NULL,
                        event TEXT NOT NULL,
                        permission TEXT NOT NULL,
                        outcome TEXT NOT NULL,
                        metadata_json TEXT NOT NULL
                    )
                    """
                )
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS task_records (
                        task_id TEXT PRIMARY KEY,
                        user_id TEXT NOT NULL,
                        query TEXT NOT NULL,
                        language TEXT NOT NULL,
                        verified INTEGER NOT NULL,
                        summary TEXT NOT NULL,
                        ranked_json TEXT NOT NULL
                    )
                    """
                )
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS idempotency_cache (
                        cache_key TEXT PRIMARY KEY,
                        value_json TEXT NOT NULL
                    )
                    """
                )
                self._sqlite_conn.commit()
            else:
                with self._pg_conn.cursor() as cur:
                    cur.execute(
                        """
                        CREATE TABLE IF NOT EXISTS actions (
                            action_id TEXT PRIMARY KEY,
                            user_id TEXT NOT NULL,
                            action_type TEXT NOT NULL,
                            payload_json TEXT NOT NULL,
                            status TEXT NOT NULL,
                            created_at TEXT NOT NULL,
                            decided_at TEXT
                        )
                        """
                    )
                    cur.execute(
                        """
                        CREATE TABLE IF NOT EXISTS audit_logs (
                            id TEXT PRIMARY KEY,
                            timestamp TEXT NOT NULL,
                            user_id TEXT NOT NULL,
                            event TEXT NOT NULL,
                            permission TEXT NOT NULL,
                            outcome TEXT NOT NULL,
                            metadata_json TEXT NOT NULL
                        )
                        """
                    )
                    cur.execute(
                        """
                        CREATE TABLE IF NOT EXISTS task_records (
                            task_id TEXT PRIMARY KEY,
                            user_id TEXT NOT NULL,
                            query TEXT NOT NULL,
                            language TEXT NOT NULL,
                            verified BOOLEAN NOT NULL,
                            summary TEXT NOT NULL,
                            ranked_json TEXT NOT NULL
                        )
                        """
                    )
                    cur.execute(
                        """
                        CREATE TABLE IF NOT EXISTS idempotency_cache (
                            cache_key TEXT PRIMARY KEY,
                            value_json TEXT NOT NULL
                        )
                        """
                    )

    def upsert_action(self, action_dict: dict[str, Any]) -> None:
        with self._lock:
            payload_str = json.dumps(action_dict["payload"])
            if self._dialect == "sqlite":
                self._sqlite_conn.execute(
                    """
                    INSERT OR REPLACE INTO actions
                    (action_id, user_id, action_type, payload_json, status, created_at, decided_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        action_dict["action_id"],
                        action_dict["user_id"],
                        action_dict["action_type"],
                        payload_str,
                        action_dict["status"],
                        action_dict["created_at"],
                        action_dict.get("decided_at"),
                    ),
                )
                self._sqlite_conn.commit()
            else:
                with self._pg_conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO actions
                        (action_id, user_id, action_type, payload_json, status, created_at, decided_at)
                        VALUES (%s, %s, %s, %s, %s, %s, %s)
                        ON CONFLICT (action_id) DO UPDATE SET
                            status = EXCLUDED.status,
                            decided_at = EXCLUDED.decided_at,
                            payload_json = EXCLUDED.payload_json
                        """,
                        (
                            action_dict["action_id"],
                            action_dict["user_id"],
                            action_dict["action_type"],
                            payload_str,
                            action_dict["status"],
                            action_dict["created_at"],
                            action_dict.get("decided_at"),
                        ),
                    )

    def load_actions(self) -> dict[str, dict[str, Any]]:
        with self._lock:
            if self._dialect == "sqlite":
                cur = self._sqlite_conn.execute(
                    "SELECT action_id, user_id, action_type, payload_json, status, created_at, decided_at FROM actions"
                )
                rows = cur.fetchall()
            else:
                with self._pg_conn.cursor() as cur:
                    cur.execute(
                        "SELECT action_id, user_id, action_type, payload_json, status, created_at, decided_at FROM actions"
                    )
                    rows = cur.fetchall()

            result: dict[str, dict[str, Any]] = {}
            for r in rows:
                action_id = r[0]
                result[action_id] = {
                    "action_id": r[0],
                    "user_id": r[1],
                    "action_type": r[2],
                    "payload": json.loads(r[3]),
                    "status": r[4],
                    "created_at": r[5],
                    "decided_at": r[6],
                }
            return result

    def insert_audit_log(self, entry: dict[str, Any]) -> None:
        with self._lock:
            meta_str = json.dumps(entry.get("metadata", {}))
            if self._dialect == "sqlite":
                self._sqlite_conn.execute(
                    """
                    INSERT INTO audit_logs (id, timestamp, user_id, event, permission, outcome, metadata_json)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        entry["id"],
                        entry["timestamp"],
                        entry["user_id"],
                        entry["event"],
                        entry["permission"],
                        entry["outcome"],
                        meta_str,
                    ),
                )
                self._sqlite_conn.commit()
            else:
                with self._pg_conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO audit_logs (id, timestamp, user_id, event, permission, outcome, metadata_json)
                        VALUES (%s, %s, %s, %s, %s, %s, %s)
                        """,
                        (
                            entry["id"],
                            entry["timestamp"],
                            entry["user_id"],
                            entry["event"],
                            entry["permission"],
                            entry["outcome"],
                            meta_str,
                        ),
                    )

    def load_audit_logs(self) -> list[dict[str, Any]]:
        with self._lock:
            if self._dialect == "sqlite":
                cur = self._sqlite_conn.execute(
                    "SELECT id, timestamp, user_id, event, permission, outcome, metadata_json FROM audit_logs ORDER BY timestamp ASC"
                )
                rows = cur.fetchall()
            else:
                with self._pg_conn.cursor() as cur:
                    cur.execute(
                        "SELECT id, timestamp, user_id, event, permission, outcome, metadata_json FROM audit_logs ORDER BY timestamp ASC"
                    )
                    rows = cur.fetchall()

            return [
                {
                    "id": r[0],
                    "timestamp": r[1],
                    "user_id": r[2],
                    "event": r[3],
                    "permission": r[4],
                    "outcome": r[5],
                    "metadata": json.loads(r[6]),
                }
                for r in rows
            ]

    def set_idempotency_value(self, cache_key: str, value: dict[str, Any]) -> None:
        with self._lock:
            val_str = json.dumps(value)
            if self._dialect == "sqlite":
                self._sqlite_conn.execute(
                    "INSERT OR REPLACE INTO idempotency_cache (cache_key, value_json) VALUES (?, ?)",
                    (cache_key, val_str),
                )
                self._sqlite_conn.commit()
            else:
                with self._pg_conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO idempotency_cache (cache_key, value_json)
                        VALUES (%s, %s)
                        ON CONFLICT (cache_key) DO UPDATE SET value_json = EXCLUDED.value_json
                        """,
                        (cache_key, val_str),
                    )

    def get_idempotency_value(self, cache_key: str) -> dict[str, Any] | None:
        with self._lock:
            if self._dialect == "sqlite":
                cur = self._sqlite_conn.execute(
                    "SELECT value_json FROM idempotency_cache WHERE cache_key = ?",
                    (cache_key,),
                )
                row = cur.fetchone()
            else:
                with self._pg_conn.cursor() as cur:
                    cur.execute(
                        "SELECT value_json FROM idempotency_cache WHERE cache_key = %s",
                        (cache_key,),
                    )
                    row = cur.fetchone()
            return json.loads(row[0]) if row else None

    def save_task_record(self, record: dict[str, Any]) -> None:
        with self._lock:
            ranked_str = json.dumps(record.get("ranked", []))
            if self._dialect == "sqlite":
                self._sqlite_conn.execute(
                    """
                    INSERT OR REPLACE INTO task_records
                    (task_id, user_id, query, language, verified, summary, ranked_json)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        record["task_id"],
                        record["user_id"],
                        record["query"],
                        record["language"],
                        1 if record["verified"] else 0,
                        record["summary"],
                        ranked_str,
                    ),
                )
                self._sqlite_conn.commit()
            else:
                with self._pg_conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO task_records
                        (task_id, user_id, query, language, verified, summary, ranked_json)
                        VALUES (%s, %s, %s, %s, %s, %s, %s)
                        ON CONFLICT (task_id) DO UPDATE SET
                            verified = EXCLUDED.verified,
                            summary = EXCLUDED.summary,
                            ranked_json = EXCLUDED.ranked_json
                        """,
                        (
                            record["task_id"],
                            record["user_id"],
                            record["query"],
                            record["language"],
                            bool(record["verified"]),
                            record["summary"],
                            ranked_str,
                        ),
                    )

    def get_task_record(self, task_id: str, user_id: str) -> dict[str, Any] | None:
        with self._lock:
            if self._dialect == "sqlite":
                cur = self._sqlite_conn.execute(
                    """
                    SELECT task_id, user_id, query, language, verified, summary, ranked_json
                    FROM task_records WHERE task_id = ? AND user_id = ?
                    """,
                    (task_id, user_id),
                )
                row = cur.fetchone()
            else:
                with self._pg_conn.cursor() as cur:
                    cur.execute(
                        """
                        SELECT task_id, user_id, query, language, verified, summary, ranked_json
                        FROM task_records WHERE task_id = %s AND user_id = %s
                        """,
                        (task_id, user_id),
                    )
                    row = cur.fetchone()

            if row is None:
                return None
            return {
                "task_id": row[0],
                "user_id": row[1],
                "query": row[2],
                "language": row[3],
                "verified": bool(row[4]),
                "summary": row[5],
                "ranked": json.loads(row[6]),
            }

    def close(self) -> None:
        with self._lock:
            if self._dialect == "sqlite" and getattr(self, "_sqlite_conn", None):
                self._sqlite_conn.close()
            elif self._dialect == "postgres" and self._pg_conn:
                self._pg_conn.close()