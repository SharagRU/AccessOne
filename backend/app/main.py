from __future__ import annotations

import json
from typing import Any
from uuid import uuid4

from fastapi import Depends, FastAPI, Header, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from dotenv import load_dotenv

load_dotenv()

from app.automation.browser_runner import build_browser_plan, execute_browser_plan
from app.eval.evaluator import run_evaluation_suite
from app.graph.workflow import graph
from app.security.auth import Principal, get_current_principal, require_scope
from app.security.injection import sanitize_query
from app.security.store import security_store
from app.tools.mcp_registry import mcp_registry
from app.research.groq_research import research_with_groq
from app.demo_checkout import create_demo_checkout, approve_demo_checkout

app = FastAPI(title="AccessOne M7")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def add_hardening_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Cache-Control"] = "no-store"
    return response


class TaskRequest(BaseModel):
    query: str = Field(min_length=1, max_length=1000)
    language: str = "hinglish"


class PrepareActionRequest(BaseModel):
    action_type: str = Field(min_length=1, max_length=80)
    payload: dict[str, Any] = Field(default_factory=dict)


class PrepareBrowserRequest(BaseModel):
    url: str = Field(min_length=1, max_length=500)
    fields: dict[str, str] = Field(default_factory=dict)
    submit_label: str = "Submit"


class ApprovalDecisionRequest(BaseModel):
    approved: bool


class DemoCheckoutRequest(BaseModel):
    vendor_id: str = Field(min_length=1, max_length=40)
    action_id: str = Field(min_length=1, max_length=80)


class DemoApprovalRequest(BaseModel):
    reference: str = Field(min_length=1, max_length=80)
    amount_inr: float = Field(gt=0, le=1000000)

class VendorSelectionRequest(BaseModel):
    vendor_id: str | None = None
    vendor_name: str = Field(min_length=1, max_length=200)


def _initial_state(query: str, language: str = "hinglish") -> dict:
    return {
        "query": query,
        "language": language,
        "selected_tool": "",
        "plan": [],
        "candidates": [],
        "ranked": [],
        "citations": [],
        "verified": False,
        "summary": "",
        "spoken_summary": "",
    }


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/api/v1/tools")
def list_mcp_tools(principal: Principal = Depends(get_current_principal)):
    require_scope(principal, "READ")
    return {"tools": mcp_registry.list_tools()}


@app.post("/api/v1/evals/run")
def run_evals(principal: Principal = Depends(get_current_principal)):
    require_scope(principal, "READ")
    report = run_evaluation_suite()
    security_store.log_audit(
        user_id=principal.user_id,
        event="eval.run",
        permission="READ",
        outcome="passed" if report["all_passed"] else "below_threshold",
        metadata={"metrics": report["metrics"]},
    )
    return report


@app.post("/api/v1/tasks")
def run_task(
    req: TaskRequest,
    principal: Principal = Depends(get_current_principal),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
):
    require_scope(principal, "READ")

    cached = security_store.get_idempotent(principal.user_id, idempotency_key)
    if cached is not None:
        security_store.log_audit(
            user_id=principal.user_id,
            event="task.run",
            permission="READ",
            outcome="idempotent_hit",
            metadata={"idempotency_key": idempotency_key},
        )
        return cached

    cleaned_query, flagged, patterns = sanitize_query(req.query)
    if flagged:
        security_store.log_audit(
            user_id=principal.user_id,
            event="prompt_injection.detected",
            permission="READ",
            outcome="sanitized",
            metadata={"matched_patterns": patterns},
        )

    result = graph.invoke(_initial_state(cleaned_query, language=req.language))
    task_id = f"tsk_{uuid4().hex[:12]}"
    response = {
        "task_id": task_id,
        "user_id": principal.user_id,
        "selected_tool": result["selected_tool"],
        "verified": result["verified"],
        "ranked": result["ranked"],
        "citations": result["citations"],
        "summary": result["summary"],
        "spoken_summary": result["spoken_summary"],
        "language": req.language,
        "injection_flagged": flagged,
    }
    security_store.save_task(
        {
            "task_id": task_id,
            "user_id": principal.user_id,
            "query": cleaned_query,
            "language": req.language,
            "verified": result["verified"],
            "summary": result["summary"],
            "ranked": result["ranked"],
        }
    )
    security_store.set_idempotent(principal.user_id, idempotency_key, response)
    security_store.log_audit(
        user_id=principal.user_id,
        event="task.run",
        permission="READ",
        outcome="allowed",
        metadata={"task_id": task_id, "verified": result["verified"], "injection_flagged": flagged},
    )
    return response



@app.post("/api/v1/research")
def groq_research(
    req: TaskRequest,
    principal: Principal = Depends(get_current_principal),
):
    require_scope(principal, "READ")
    cleaned_query, flagged, patterns = sanitize_query(req.query)
    try:
        result = research_with_groq(cleaned_query)
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    security_store.log_audit(
        user_id=principal.user_id,
        event="groq.web_research",
        permission="READ",
        outcome="completed",
        metadata={"grounded": result.get("grounded", False), "vendor_count": len(result.get("vendors", [])), "injection_flagged": flagged},
    )
    return {**result, "injection_flagged": flagged}


@app.post("/api/v1/demo/checkout")
def create_demo_checkout_route(req: DemoCheckoutRequest, principal: Principal = Depends(get_current_principal)):
    require_scope(principal, "PREPARE")
    action = security_store.get_action(req.action_id)
    if action is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Approved demo action not found")
    if action.user_id != principal.user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot generate a demo QR for another user's action")
    if action.status != "APPROVED":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Approve the demo action before generating its QR")
    if action.action_type != "demo_checkout" or action.payload.get("vendor_id") != req.vendor_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Demo vendor does not match the approved action")
    try:
        result = create_demo_checkout(req.vendor_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    security_store.log_audit(user_id=principal.user_id, event="demo.qr.generated_after_approval", permission="PREPARE", outcome="demo_only_non_payment_qr", metadata={"action_id": req.action_id, "reference": result["reference"], "real_payment": False})
    return result


@app.post("/api/v1/demo/approve")
def approve_demo_checkout_route(
    req: DemoApprovalRequest,
    principal: Principal = Depends(get_current_principal),
):
    require_scope(principal, "EXECUTE")
    result = approve_demo_checkout(req.reference)
    result["amount_inr"] = req.amount_inr
    security_store.log_audit(user_id=principal.user_id, event="demo.checkout.approved", permission="EXECUTE", outcome="simulated_only", metadata={"reference": req.reference, "amount_inr": req.amount_inr})
    return result

@app.get("/api/v1/tasks/{task_id}")
def get_task(
    task_id: str,
    principal: Principal = Depends(get_current_principal),
):
    require_scope(principal, "READ")
    record = security_store.get_task(task_id=task_id, user_id=principal.user_id)
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")
    return record


@app.post("/api/v1/tasks/stream")
def stream_task(
    req: TaskRequest,
    principal: Principal = Depends(get_current_principal),
):
    require_scope(principal, "READ")
    cleaned_query, flagged, patterns = sanitize_query(req.query)
    security_store.log_audit(
        user_id=principal.user_id,
        event="task.stream",
        permission="READ",
        outcome="allowed",
        metadata={"injection_flagged": flagged, "matched_patterns": patterns if flagged else []},
    )

    def event_generator():
        final_state = _initial_state(cleaned_query, language=req.language)
        for chunk in graph.stream(final_state, stream_mode="updates"):
            for node_name, updates in chunk.items():
                final_state.update(updates)
                payload = {"event": "step", "step": node_name, "state": updates}
                yield f"data: {json.dumps(payload)}\n\n"
        done_payload = {
            "event": "completed",
            "user_id": principal.user_id,
            "selected_tool": final_state["selected_tool"],
            "verified": final_state["verified"],
            "ranked": final_state["ranked"],
            "citations": final_state["citations"],
            "summary": final_state["summary"],
            "spoken_summary": final_state["spoken_summary"],
            "language": req.language,
            "injection_flagged": flagged,
        }
        yield f"data: {json.dumps(done_payload)}\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")


@app.post("/api/v1/browser/prepare", status_code=status.HTTP_201_CREATED)
def prepare_browser_action(
    req: PrepareBrowserRequest,
    principal: Principal = Depends(get_current_principal),
):
    require_scope(principal, "PREPARE")
    try:
        plan = build_browser_plan(url=req.url, fields=req.fields, submit_label=req.submit_label)
    except ValueError as exc:
        security_store.log_audit(
            user_id=principal.user_id,
            event="browser.prepare",
            permission="PREPARE",
            outcome="blocked_domain",
            metadata={"url": req.url},
        )
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    action = security_store.create_prepared_action(
        user_id=principal.user_id,
        action_type="browser_form_submit",
        payload={
            "url": plan.url,
            "domain": plan.domain,
            "fields": plan.fields,
            "submit_label": plan.submit_label,
        },
    )
    security_store.log_audit(
        user_id=principal.user_id,
        event="browser.prepare",
        permission="PREPARE",
        outcome="pending_approval",
        metadata={"action_id": action.action_id, "domain": plan.domain},
    )
    return {
        "action_id": action.action_id,
        "user_id": action.user_id,
        "action_type": action.action_type,
        "status": action.status,
        "plan": action.payload,
    }


@app.post("/api/v1/actions/prepare", status_code=status.HTTP_201_CREATED)
def prepare_action(
    req: PrepareActionRequest,
    principal: Principal = Depends(get_current_principal),
):
    require_scope(principal, "PREPARE")
    action = security_store.create_prepared_action(
        user_id=principal.user_id,
        action_type=req.action_type,
        payload=req.payload,
    )
    security_store.log_audit(
        user_id=principal.user_id,
        event="action.prepare",
        permission="PREPARE",
        outcome="pending_approval",
        metadata={"action_id": action.action_id, "action_type": action.action_type},
    )
    return {
        "action_id": action.action_id,
        "user_id": action.user_id,
        "action_type": action.action_type,
        "status": action.status,
        "payload": action.payload,
    }


class VendorSelectionRequest(BaseModel):
    vendor_id: str | None = None
    vendor_name: str = Field(min_length=1, max_length=200)


@app.post("/api/v1/actions/{action_id}/approve")
def decide_prepared_action(
    action_id: str,
    req: ApprovalDecisionRequest,
    principal: Principal = Depends(get_current_principal),
):
    require_scope(principal, "EXECUTE")
    try:
        action = security_store.decide_action(action_id=action_id, user_id=principal.user_id, approve=req.approved)
    except KeyError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Action not found")
    except PermissionError:
        security_store.log_audit(
            user_id=principal.user_id,
            event="action.execute",
            permission="EXECUTE",
            outcome="denied_cross_user",
            metadata={"action_id": action_id},
        )
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot approve another user's action")
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))

    execution_result: dict[str, Any] | None = None
    if action.status == "APPROVED":
        if action.action_type == "browser_form_submit":
            from app.automation.browser_runner import BrowserPlan

            bplan = BrowserPlan(
                url=action.payload["url"],
                domain=action.payload["domain"],
                fields=action.payload.get("fields", {}),
                submit_label=action.payload.get("submit_label", "Submit"),
            )
            exec_res = execute_browser_plan(action_id=action.action_id, plan=bplan)
            execution_result = {
                "submitted": exec_res.submitted,
                "mode": exec_res.mode,
                "url": exec_res.url,
                "details": exec_res.details,
            }
        else:
            raw_options = (
                action.payload.get("options")
                or action.payload.get("ranked")
                or action.payload.get("vendors")
                or []
            )
            execution_result = {
                "step": "SELECT_VENDOR",
                "prompt": "Which shop would you like to buy from?",
                "options": raw_options[:2],
            }

    security_store.log_audit(
        user_id=principal.user_id,
        event="action.execute",
        permission="EXECUTE",
        outcome=action.status.lower(),
        metadata={"action_id": action.action_id, "action_type": action.action_type},
    )
    return {
        "action_id": action.action_id,
        "user_id": action.user_id,
        "action_type": action.action_type,
        "status": action.status,
        "decided_at": action.decided_at,
        "execution": execution_result,
    }


@app.post("/api/v1/actions/{action_id}/select-vendor")
def select_vendor_only(
    action_id: str,
    req: VendorSelectionRequest,
    principal: Principal = Depends(get_current_principal),
):
    require_scope(principal, "EXECUTE")
    # Require a real, user-owned, approved action before recording a choice.
    action = security_store.get_action(action_id)
    if action is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Prepared action not found")
    if action.user_id != principal.user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot select a vendor for another user's action")
    if action.status != "APPROVED":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Approve the prepared action before selecting a vendor")
    if action.action_type != "vendor_selection":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="This action is not a vendor-selection action")
    if action.payload.get("vendor_name") != req.vendor_name:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Selected vendor does not match the approved action")

    # This records the approved vendor choice only. It does not create a
    # purchase order, contact a supplier, or initiate a payment.
    security_store.log_audit(
        user_id=principal.user_id,
        event="vendor.selected",
        permission="EXECUTE",
        outcome="selection_recorded_only",
        metadata={
            "action_id": action_id,
            "vendor_id": req.vendor_id,
            "vendor_name": req.vendor_name,
            "external_order_created": False,
        },
    )
    return {
        "action_id": action_id,
        "status": "VENDOR_SELECTED",
        "selected_vendor": {
            "vendor_id": req.vendor_id,
            "vendor_name": req.vendor_name,
        },
        "order_placed": False,
        "payment_initiated": False,
        "message": "Vendor selected. No order has been placed.",
    }


@app.get("/api/v1/audit")
def get_audit_logs(principal: Principal = Depends(get_current_principal)):
    require_scope(principal, "READ")
    return {"user_id": principal.user_id, "logs": security_store.list_audit_logs(principal.user_id)}