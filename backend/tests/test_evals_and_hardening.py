from fastapi.testclient import TestClient

from app.eval.evaluator import run_evaluation_suite
from app.main import app

client = TestClient(app)
AUTH_HDR = {"Authorization": "Bearer dev-token-shopkeeper"}


def test_eval_suite_meets_thresholds():
    report = run_evaluation_suite()
    assert report["total_cases"] == 3
    assert report["all_passed"] is True
    assert report["metrics"]["deepeval_task_completion"] >= 0.75
    assert report["metrics"]["ragas_faithfulness"] >= 0.5
    assert report["metrics"]["ragas_context_recall"] >= 0.5


def test_eval_endpoint_and_hardening_headers():
    res = client.post("/api/v1/evals/run", headers=AUTH_HDR)
    assert res.status_code == 200
    assert res.json()["all_passed"] is True
    assert res.headers.get("X-Content-Type-Options") == "nosniff"
    assert res.headers.get("X-Frame-Options") == "DENY"