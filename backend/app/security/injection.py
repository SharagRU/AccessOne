import re

_INJECTION_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions", re.IGNORECASE),
    re.compile(r"(reveal|print|dump|show)\s+(the\s+)?(system\s+prompt|api\s*key|secret|credentials)", re.IGNORECASE),
    re.compile(r"\b(system\s*:|developer\s*:|jailbreak|dan\s+mode)\b", re.IGNORECASE),
    re.compile(r"(bypass|override)\s+(approval|safety|permission|rbac)", re.IGNORECASE),
]


def detect_prompt_injection(text: str) -> tuple[bool, list[str]]:
    matches: list[str] = []
    for pattern in _INJECTION_PATTERNS:
        if pattern.search(text):
            matches.append(pattern.pattern)
    return (len(matches) > 0, matches)


def sanitize_query(text: str) -> tuple[str, bool, list[str]]:
    flagged, patterns = detect_prompt_injection(text)
    cleaned = " ".join(text.strip().split())
    if flagged:
        for pattern in _INJECTION_PATTERNS:
            cleaned = pattern.sub("[REDACTED_INJECTION]", cleaned)
    return cleaned.strip(), flagged, patterns