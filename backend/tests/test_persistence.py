from pathlib import Path

from app.security.store import SecurityStore
from app.storage.cache import CacheStore
from app.storage.database import DatabaseManager
from app.storage.vector_store import SemanticVectorIndex


def test_store_persists_across_restarts(tmp_path: Path):
    db_file = tmp_path / "m4_test.db"
    db_url = f"sqlite:///{db_file.as_posix()}"

    store1 = SecurityStore(db=DatabaseManager(db_url), cache=CacheStore(redis_url=""))
    action = store1.create_prepared_action(
        user_id="user_shopkeeper_1",
        action_type="supplier_order",
        payload={"supplier": "Deccan Paper Wholesale", "qty": 100},
    )
    store1.log_audit("user_shopkeeper_1", "task.run", "READ", "allowed", {"test": True})
    store1.set_idempotent("user_shopkeeper_1", "k-persist", {"summary": "cached-summary"})
    store1.db.close()

    store2 = SecurityStore(db=DatabaseManager(db_url), cache=CacheStore(redis_url=""))
    reloaded_action = store2.get_action(action.action_id)
    assert reloaded_action is not None
    assert reloaded_action.status == "PENDING_APPROVAL"

    decided = store2.decide_action(action.action_id, "user_shopkeeper_1", approve=True)
    assert decided.status == "APPROVED"

    logs = store2.list_audit_logs("user_shopkeeper_1")
    assert any(entry["event"] == "task.run" for entry in logs)
    assert store2.get_idempotent("user_shopkeeper_1", "k-persist") == {"summary": "cached-summary"}
    store2.db.close()


def test_semantic_vector_index_ranks_relevant_docs():
    idx = SemanticVectorIndex(database_url="", dim=64)
    idx.upsert_document("s1", "Wholesale notebooks stationery bulk supplier 100 units")
    idx.upsert_document("s2", "Engineering merit scholarship student application deadline")
    idx.upsert_document("s3", "Intercity train bus family travel booking ticket")

    matches = idx.search("Compare wholesale notebook suppliers", top_k=2)
    assert len(matches) == 2
    assert matches[0]["doc_id"] == "s1"