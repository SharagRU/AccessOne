from __future__ import annotations

from langgraph.graph import END, START, StateGraph

from app.graph.state import AccessOneState
from app.tools.mcp_registry import mcp_registry
from app.voice.tts_provider import build_spoken_summary


def _select_tool(query: str) -> str:
    lowered = query.lower()
    if any(word in lowered for word in ("scholarship", "internship", "student", "stipend")):
        return "mcp.research.scholarships"
    return "mcp.research.suppliers"


def plan_node(state: AccessOneState) -> dict:
    tool_name = _select_tool(state["query"])
    return {
        "selected_tool": tool_name,
        "plan": ["parse_query", f"mcp_call:{tool_name}", "evaluate_offers", "verify_items", "summarize"],
    }


def research_node(state: AccessOneState) -> dict:
    tool_name = state.get("selected_tool") or _select_tool(state["query"])
    items = mcp_registry.invoke(tool_name, {"query": state["query"]})
    citations = [str(item["source"]) for item in items if item.get("source")]
    return {"candidates": items, "citations": citations}


def evaluate_node(state: AccessOneState) -> dict:
    tool_name = state.get("selected_tool", "mcp.research.suppliers")
    if tool_name == "mcp.research.scholarships":
        ranked = sorted(state["candidates"], key=lambda x: x.get("stipend_inr", 0), reverse=True)
    else:
        ranked = sorted(state["candidates"], key=lambda x: x.get("unit_price_inr", 10**9))
    return {"ranked": ranked}


def verify_node(state: AccessOneState) -> dict:
    tool_name = state.get("selected_tool", "mcp.research.suppliers")
    if tool_name == "mcp.research.scholarships":
        verified_items = [item for item in state["ranked"] if item.get("eligible") is True]
    else:
        verified_items = [
            item
            for item in state["ranked"]
            if item.get("in_stock") is True and item.get("moq", 100) <= 100
        ]
    return {"ranked": verified_items, "verified": len(verified_items) > 0}


def summary_node(state: AccessOneState) -> dict:
    lang = state.get("language", "hinglish")
    if not state["verified"]:
        summary = "No verified options matched eligibility or stock criteria."
        spoken = build_spoken_summary(summary, language=lang)
        return {"summary": summary, "spoken_summary": spoken.spoken_text}

    tool_name = state.get("selected_tool", "mcp.research.suppliers")
    if tool_name == "mcp.research.scholarships":
        top = state["ranked"][0]
        options = ", ".join(f"{r['name']} (Rs {r['stipend_inr']})" for r in state["ranked"])
        summary = f"Best option: {top['name']} at Rs {top['stipend_inr']}. Compared: {options}."
    else:
        best = state["ranked"][0]
        options = ", ".join(f"{r['name']} (Rs {r['unit_price_inr']}/unit)" for r in state["ranked"])
        summary = f"Best option: {best['name']} at Rs {best['unit_price_inr']} each. Compared: {options}."

    spoken = build_spoken_summary(summary, language=lang)
    return {"summary": summary, "spoken_summary": spoken.spoken_text}


builder = StateGraph(AccessOneState)
builder.add_node("make_plan", plan_node)
builder.add_node("research", research_node)
builder.add_node("evaluate", evaluate_node)
builder.add_node("verify", verify_node)
builder.add_node("summarize", summary_node)

builder.add_edge(START, "make_plan")
builder.add_edge("make_plan", "research")
builder.add_edge("research", "evaluate")
builder.add_edge("evaluate", "verify")
builder.add_edge("verify", "summarize")
builder.add_edge("summarize", END)

graph = builder.compile()