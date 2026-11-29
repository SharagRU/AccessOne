from __future__ import annotations

import hashlib
import math
import os
from typing import Any


def _tokenize(text: str) -> list[str]:
    return [tok.strip(".,!?;:()[]\"'").lower() for tok in text.split() if tok.strip()]


def embed_text(text: str, dim: int = 64) -> list[float]:
    buckets = [0.0] * dim
    tokens = _tokenize(text)
    if not tokens:
        return buckets
    for tok in tokens:
        digest = hashlib.sha256(tok.encode("utf-8")).digest()
        primary_idx = int.from_bytes(digest[:2], "big") % dim
        secondary_idx = int.from_bytes(digest[2:4], "big") % dim
        buckets[primary_idx] += 1.0
        buckets[secondary_idx] += 0.5
    norm = math.sqrt(sum(v * v for v in buckets))
    if norm == 0.0:
        return buckets
    return [round(v / norm, 6) for v in buckets]


def cosine_similarity(a: list[float], b: list[float]) -> float:
    if len(a) != len(b) or not a:
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


class SemanticVectorIndex:
    def __init__(self, database_url: str | None = None, dim: int | None = None) -> None:
        self.database_url = database_url if database_url is not None else os.getenv("DATABASE_URL", "")
        self.dim = dim or int(os.getenv("PGVECTOR_DIM", "64"))
        self._items: dict[str, dict[str, Any]] = {}
        self._pg_conn = None

        if self.database_url.startswith("postgres"):
            try:
                import psycopg
                from pgvector.psycopg import register_vector

                conn = psycopg.connect(self.database_url, autocommit=True)
                conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
                register_vector(conn)
                conn.execute(
                    f"""
                    CREATE TABLE IF NOT EXISTS supplier_embeddings (
                        doc_id TEXT PRIMARY KEY,
                        content TEXT NOT NULL,
                        metadata_json TEXT NOT NULL,
                        embedding vector({self.dim})
                    )
                    """
                )
                self._pg_conn = conn
            except Exception:
                self._pg_conn = None

    def upsert_document(self, doc_id: str, content: str, metadata: dict[str, Any] | None = None) -> list[float]:
        vec = embed_text(content, dim=self.dim)
        meta = metadata or {}
        self._items[doc_id] = {
            "doc_id": doc_id,
            "content": content,
            "metadata": meta,
            "embedding": vec,
            "tokens": set(_tokenize(content)),
        }

        if self._pg_conn is not None:
            import json

            with self._pg_conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO supplier_embeddings (doc_id, content, metadata_json, embedding)
                    VALUES (%s, %s, %s, %s)
                    ON CONFLICT (doc_id) DO UPDATE SET
                        content = EXCLUDED.content,
                        metadata_json = EXCLUDED.metadata_json,
                        embedding = EXCLUDED.embedding
                    """,
                    (doc_id, content, json.dumps(meta), vec),
                )
        return vec

    def search(self, query: str, top_k: int = 3) -> list[dict[str, Any]]:
        q_vec = embed_text(query, dim=self.dim)
        q_tokens = set(_tokenize(query))
        if self._pg_conn is not None:
            import json

            with self._pg_conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT doc_id, content, metadata_json, 1 - (embedding <=> %s::vector) AS score
                    FROM supplier_embeddings
                    ORDER BY embedding <=> %s::vector
                    LIMIT %s
                    """,
                    (q_vec, q_vec, top_k),
                )
                rows = cur.fetchall()
                return [
                    {
                        "doc_id": r[0],
                        "content": r[1],
                        "metadata": json.loads(r[2]),
                        "score": float(r[3]),
                    }
                    for r in rows
                ]

        scored = []
        for item in self._items.values():
            cos = cosine_similarity(q_vec, item["embedding"])
            overlap = len(q_tokens & item.get("tokens", set()))
            score = cos + (0.25 * overlap)
            scored.append(
                {
                    "doc_id": item["doc_id"],
                    "content": item["content"],
                    "metadata": item["metadata"],
                    "score": score,
                }
            )
        scored.sort(key=lambda x: x["score"], reverse=True)
        return scored[:top_k]