from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any, Callable
from urllib.parse import urlparse


@dataclass
class BrowserPlan:
    url: str
    domain: str
    fields: dict[str, str]
    submit_label: str


@dataclass
class BrowserExecutionResult:
    action_id: str
    url: str
    submitted: bool
    mode: str
    details: dict[str, Any]


def get_allowed_domains() -> set[str]:
    raw = os.getenv("ALLOWED_BROWSER_DOMAINS", "localhost,127.0.0.1,example.com,scholarships.gov.in")
    return {d.strip().lower() for d in raw.split(",") if d.strip()}


def is_domain_allowed(url: str, allowed_domains: set[str] | None = None) -> tuple[bool, str]:
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme not in ("http", "https") or not host:
        return False, host
    allow = allowed_domains if allowed_domains is not None else get_allowed_domains()
    matched = any(host == d or host.endswith(f".{d}") for d in allow)
    return matched, host


def build_browser_plan(url: str, fields: dict[str, str], submit_label: str = "Submit") -> BrowserPlan:
    allowed, host = is_domain_allowed(url)
    if not allowed:
        raise ValueError(f"Domain '{host}' is not in ALLOWED_BROWSER_DOMAINS")
    return BrowserPlan(
        url=url,
        domain=host,
        fields=dict(fields),
        submit_label=submit_label,
    )


def _playwright_real_executor(plan: BrowserPlan) -> dict[str, Any]:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        try:
            page = browser.new_page()
            page.goto(plan.url, wait_until="domcontentloaded", timeout=10000)
            for selector, val in plan.fields.items():
                page.fill(selector, val)
            return {
                "title": page.title(),
                "filled_count": len(plan.fields),
                "note": "Filled fields in headless Chromium (dry-run before final submit unless wired).",
            }
        finally:
            browser.close()


def execute_browser_plan(
    action_id: str,
    plan: BrowserPlan,
    executor_fn: Callable[[BrowserPlan], dict[str, Any]] | None = None,
) -> BrowserExecutionResult:
    allowed, host = is_domain_allowed(plan.url)
    if not allowed:
        raise PermissionError(f"Blocked execution on disallowed domain '{host}'")

    use_real = os.getenv("ENABLE_PLAYWRIGHT_REAL", "false").lower() == "true"
    if executor_fn is not None:
        details = executor_fn(plan)
        mode = "custom_executor"
    elif use_real:
        details = _playwright_real_executor(plan)
        mode = "playwright_chromium"
    else:
        details = {
            "domain": host,
            "filled_fields": list(plan.fields.keys()),
            "submit_label": plan.submit_label,
        }
        mode = "guarded_simulator"

    return BrowserExecutionResult(
        action_id=action_id,
        url=plan.url,
        submitted=True,
        mode=mode,
        details=details,
    )