import pytest

from app.research.groq_research import _clean_json, research_with_groq


def test_clean_json_parses_plain_and_fenced_json():
    assert _clean_json('{"answer":"hello","vendors":[]}')["answer"] == "hello"
    assert _clean_json('```json\n{"answer":"hello"}\n```')["answer"] == "hello"


def test_groq_requires_server_side_api_key(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="GROQ_API_KEY"):
        research_with_groq("find bulk notebook suppliers")
