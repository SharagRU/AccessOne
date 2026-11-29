from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any, Callable


@dataclass
class MCPTool:
    name: str
    description: str
    permission: str
    handler: Callable[[dict[str, Any]], list[dict[str, Any]]]


_DEFAULT_SCHOLARSHIPS: list[dict[str, Any]] = [
    {
        "name": "AICTE Pragati Scholarship for Girls",
        "stipend_inr": 50000,
        "eligible": True,
        "deadline_days": 21,
        "source": "https://www.aicte-india.org/schemes/students-development-schemes",
    },
    {
        "name": "National Means-cum-Merit Scholarship",
        "stipend_inr": 12000,
        "eligible": True,
        "deadline_days": 14,
        "source": "https://scholarships.gov.in/",
    },
    {
        "name": "State Post-Matric Merit Grant",
        "stipend_inr": 25000,
        "eligible": False,
        "deadline_days": 5,
        "source": "https://scholarships.gov.in/",
    },
]


def _default_supplier_research(args: dict[str, Any]) -> list[dict[str, Any]]:
    from app.mocks.suppliers import MOCK_NOTEBOOK_SUPPLIERS

    live_enabled = os.getenv("ENABLE_LIVE_SEARCH", "false").lower() == "true"
    results: list[dict[str, Any]] = []

    if live_enabled:
        try:
            import httpx

            q = str(args.get("query", "wholesale notebooks supplier India"))
            resp = httpx.get(
                "https://api.duckduckgo.com/",
                params={"q": q, "format": "json", "no_html": 1},
                timeout=3.0,
            )
            if resp.status_code == 200:
                data = resp.json()
                for topic in data.get("RelatedTopics", [])[:2]:
                    if isinstance(topic, dict) and topic.get("Text"):
                        results.append(
                            {
                                "name": topic["Text"].split(" - ")[0][:60],
                                "unit_price_inr": 35.0,
                                "moq": 50,
                                "in_stock": True,
                                "delivery_days": 3,
                                "source": topic.get("FirstURL") or "https://duckduckgo.com/",
                            }
                        )
        except Exception:
            pass

    for item in MOCK_NOTEBOOK_SUPPLIERS:
        results.append(
            {
                **item,
                "source": item.get("source") or "https://directory.accessone.local/suppliers",
            }
        )
    return results


def _default_scholarship_research(args: dict[str, Any]) -> list[dict[str, Any]]:
    return [dict(item) for item in _DEFAULT_SCHOLARSHIPS]


class MCPToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, MCPTool] = {}
        self.register(
            MCPTool(
                name="mcp.research.suppliers",
                description="Research and compare product suppliers with pricing, MOQ, stock, and citations.",
                permission="READ",
                handler=_default_supplier_research,
            )
        )
        self.register(
            MCPTool(
                name="mcp.research.scholarships",
                description="Research student scholarships and internships with eligibility and citations.",
                permission="READ",
                handler=_default_scholarship_research,
            )
        )

    def register(self, tool: MCPTool) -> None:
        self._tools[tool.name] = tool

    def list_tools(self) -> list[dict[str, str]]:
        return [
            {"name": t.name, "description": t.description, "permission": t.permission}
            for t in self._tools.values()
        ]

    def invoke(self, tool_name: str, args: dict[str, Any]) -> list[dict[str, Any]]:
        if tool_name not in self._tools:
            raise KeyError(f"Unknown MCP tool: {tool_name}")
        return self._tools[tool_name].handler(args)


mcp_registry = MCPToolRegistry()