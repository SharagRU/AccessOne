from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass
class SpokenSummaryResult:
    language: str
    spoken_text: str
    provider: str
    audio_available: bool = False


def build_spoken_summary(summary: str, language: str = "hinglish") -> SpokenSummaryResult:
    lang = (language or "hinglish").lower()
    sarvam_key = os.getenv("SARVAM_API_KEY", "").strip()
    bhashini_key = os.getenv("BHASHINI_API_KEY", "").strip()

    if lang in ("hi", "hinglish"):
        spoken = f"AccessOne update: {summary}"
    elif lang == "kn":
        spoken = f"AccessOne summary (Kannada mode): {summary}"
    elif lang == "ta":
        spoken = f"AccessOne summary (Tamil mode): {summary}"
    elif lang == "te":
        spoken = f"AccessOne summary (Telugu mode): {summary}"
    elif lang == "mr":
        spoken = f"AccessOne summary (Marathi mode): {summary}"
    elif lang == "bn":
        spoken = f"AccessOne summary (Bengali mode): {summary}"
    else:
        spoken = summary

    provider = "sarvam_ai" if sarvam_key else ("bhashini" if bhashini_key else "text_fallback")
    return SpokenSummaryResult(
        language=lang,
        spoken_text=spoken,
        provider=provider,
        audio_available=bool(sarvam_key or bhashini_key),
    )