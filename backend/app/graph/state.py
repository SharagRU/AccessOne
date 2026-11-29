from typing import TypedDict


class AccessOneState(TypedDict):
    query: str
    language: str
    selected_tool: str
    plan: list[str]
    candidates: list[dict]
    ranked: list[dict]
    citations: list[str]
    verified: bool
    summary: str
    spoken_summary: str