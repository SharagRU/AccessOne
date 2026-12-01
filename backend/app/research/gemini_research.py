"""Backward-compatible imports for projects using the old module name."""
from app.research.groq_research import (
    _clean_json,
    _extract_citations,
    research_with_groq,
)

research_with_gemini = research_with_groq
