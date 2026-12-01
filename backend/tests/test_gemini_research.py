import pytest

from app.research.gemini_research import _clean_json, research_with_gemini


def test_clean_json_parses_plain_and_fenced_json():
    assert _clean_json('{"answer":"hello","vendors":[]}')["answer"] == "hello"
    assert _clean_json('```json\n{"answer":"hello"}\n```')["answer"] == "hello"


def test_gemini_requires_server_side_api_key(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="GEMINI_API_KEY"):
        research_with_gemini("find bulk notebook suppliers")
