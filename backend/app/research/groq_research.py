
from __future__ import annotations
from pathlib import Path
from dotenv import load_dotenv
import json
import os
import re
from typing import Any



def _clean_json(text: str) -> dict[str, Any]:
    cleaned = re.sub(
        r"^```(?:json)?\s*|\s*```$",
        "",
        text.strip(),
        flags=re.IGNORECASE,
    )

    try:
        value = json.loads(cleaned)
        return value if isinstance(value, dict) else {
            "answer": cleaned,
            "vendors": [],
        }
    except json.JSONDecodeError:
        return {
            "answer": text.strip(),
            "vendors": [],
            "caveats": ["The AI response was not valid JSON."],
        }


def _extract_citations(response: Any) -> list[dict[str, str]]:
    """Extract URL citations when supplied by Groq."""
    citations: list[dict[str, str]] = []

    try:
        data = response.model_dump()
    except Exception:
        return citations

    def walk(value: Any) -> None:
        if isinstance(value, dict):
            annotation_type = value.get("type", "")

            if annotation_type in ("url_citation", "url"):
                url = value.get("url")
                title = value.get("title") or url

                if isinstance(url, str) and url.startswith(("https://", "http://")):
                    if not any(item["url"] == url for item in citations):
                        citations.append({
                            "title": str(title),
                            "url": url,
                        })

            for child in value.values():
                walk(child)

        elif isinstance(value, list):
            for child in value:
                walk(child)

    walk(data)
    return citations


def research_with_groq(query: str) -> dict[str, Any]:
    """
    Groq-powered web research using the OpenAI-compatible Responses API.
    """
    env_path = Path(__file__).resolve().parents[2] / ".env"
    load_dotenv(env_path, override=True)

    api_key = os.getenv("GROQ_API_KEY")

    if not api_key:
        raise RuntimeError(
            "Groq is not configured. Add GROQ_API_KEY to backend/.env "
            "and restart the backend."
        )

    model = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b")

    try:
        from openai import OpenAI
    except ImportError as exc:
        raise RuntimeError("The OpenAI-compatible SDK is missing. Run pip install -r requirements.txt.") from exc

    prompt = f"""
You are AccessOne, a careful procurement and web research assistant.

Research the user's request using current web information.
Use browser search to find real businesses, suppliers and direct product pages.

For Indian bulk purchasing, prioritize:
- Manufacturers
- Wholesalers
- B2B marketplaces
- Distributors
- Official vendor/product pages

USER REQUEST:
{query}

STRICT RULES:
- Never invent vendors, prices, stock, MOQ, discounts or URLs.
- Never claim that a purchase or payment was completed.
- Distinguish published prices from estimates.
- If a quote is required, explicitly say "Quote required".
- If MOQ cannot be verified, say "Not found".
- Include at most 6 relevant vendors.
- Prefer official websites and direct product pages.
- If the request is not procurement-related, answer normally and return vendors as [].
- Include practical caveats.
- Do not make unsupported claims.

Return ONLY a valid JSON object with this structure:

{{
  "answer": "Clear answer to the user's request",
  "vendors": [
    {{
      "name": "Business/vendor name",
      "description": "Why this vendor is relevant",
      "product_or_service": "Specific product or service",
      "price": "Published price or Quote required / Not found",
      "moq": "Published MOQ or Not found",
      "availability": "Source-supported status or Not confirmed",
      "location": "Verified location or Not stated",
      "url": "Direct source URL"
    }}
  ],
  "caveats": [
    "Information that should be verified before purchasing"
  ]
}}
"""

    client = OpenAI(
        api_key=api_key,
        base_url="https://api.groq.com/openai/v1",
        timeout=90.0,
        max_retries=1,
    )

    try:
        response = client.responses.create(
            model=model,
            input=prompt,
            reasoning={"effort": "low"},
            tools=[
                {"type": "browser_search"}
            ],
            tool_choice="required",
            max_output_tokens=5000,
        )

        output_text = response.output_text or ""

        if not output_text.strip():
            raise RuntimeError("Groq returned an empty research response.")

        parsed = _clean_json(output_text)
        citations = _extract_citations(response)

        vendors = parsed.get("vendors", [])

        if not isinstance(vendors, list):
            vendors = []

        cited_urls = {item["url"] for item in citations}
        safe_vendors = []

        for vendor in vendors[:6]:
            if not isinstance(vendor, dict):
                continue

            url = str(vendor.get("url", "")).strip()

            # Only expose vendor URLs verified in returned citations.
            if url not in cited_urls:
                url = ""

            safe_vendors.append({
                **vendor,
                "url": url,
            })

        caveats = parsed.get("caveats", [])

        return {
            "answer": str(
                parsed.get("answer", "Research completed.")
            ),
            "vendors": safe_vendors,
            "caveats": (
                caveats if isinstance(caveats, list) else []
            ),
            "citations": citations[:12],
            "model": model,
            "grounded": bool(citations),
        }

    except Exception as exc:
        raise RuntimeError(f"Groq research failed: {exc}") from exc

    finally:
        client.close()


# Backwards-compatible alias for older imports.
research_with_gemini = research_with_groq
