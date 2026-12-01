from __future__ import annotations

import json
from typing import Any
from uuid import uuid4

from fastapi import Depends, FastAPI, Header, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field

from app.automation.browser_runner import build_browser_plan, execute_browser_plan
from app.eval.evaluator import run_evaluation_suite
from app.graph.workflow import graph
from app.security.auth import Principal, get_current_principal, require_scope
from app.security.injection import sanitize_query
from app.security.store import security_store
from app.tools.mcp_registry import mcp_registry
from app.voice.recording_store import recording_store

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

    task_id = f"tsk_{uuid4().hex[:12]}"

    def event_generator():
        final_state = _initial_state(cleaned_query, language=req.language)
        for chunk in graph.stream(final_state, stream_mode="updates"):
            for node_name, updates in chunk.items():
                final_state.update(updates)
                payload = {"event": "step", "step": node_name, "state": updates}
                yield f"data: {json.dumps(payload)}\n\n"

        security_store.save_task(
            {
                "task_id": task_id,
                "user_id": principal.user_id,
                "query": cleaned_query,
                "language": req.language,
                "verified": final_state["verified"],
                "summary": final_state["summary"],
                "ranked": final_state["ranked"],
            }
        )
        done_payload = {
            "event": "completed",
            "task_id": task_id,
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


@app.post("/api/v1/recordings", status_code=status.HTTP_201_CREATED)
async def upload_command_recording(
    request: Request,
    task_id: str,
    principal: Principal = Depends(get_current_principal),
):
    require_scope(principal, "READ")
    task = security_store.get_task(task_id=task_id, user_id=principal.user_id)
    if task is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")

    content_length = request.headers.get("content-length")
    if content_length:
        try:
            if int(content_length) > recording_store.MAX_BYTES:
                raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail="Recording exceeds the 20 MB limit")
        except ValueError:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid Content-Length header")

    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > recording_store.MAX_BYTES:
            raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail="Recording exceeds the 20 MB limit")
    content = bytes(body)
    media_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    try:
        record = recording_store.save(
            user_id=principal.user_id,
            task_id=task_id,
            media_type=media_type,
            content=content,
        )
    except ValueError as exc:
        status_code = status.HTTP_413_REQUEST_ENTITY_TOO_LARGE if "20 MB" in str(exc) else status.HTTP_400_BAD_REQUEST
        raise HTTPException(status_code=status_code, detail=str(exc))

    security_store.log_audit(
        user_id=principal.user_id,
        event="voice.recording.upload",
        permission="READ",
        outcome="stored",
        metadata={"recording_id": record["recording_id"], "task_id": task_id, "size_bytes": record["size_bytes"]},
    )
    return record


@app.get("/api/v1/recordings")
def list_command_recordings(principal: Principal = Depends(get_current_principal)):
    require_scope(principal, "READ")
    return {"recordings": recording_store.list_for_user(principal.user_id)}


@app.get("/api/v1/recordings/{recording_id}/audio")
def get_command_recording_audio(
    recording_id: str,
    principal: Principal = Depends(get_current_principal),
):
    require_scope(principal, "READ")
    record = recording_store.get_for_user(recording_id, principal.user_id)
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Recording not found")
    audio_path = recording_store.audio_path(record)
    if not audio_path.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Recording audio not found")
    return FileResponse(audio_path, media_type=record["media_type"], filename=record["file_name"])


@app.delete("/api/v1/recordings/{recording_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_command_recording(
    recording_id: str,
    principal: Principal = Depends(get_current_principal),
):
    require_scope(principal, "READ")
    if not recording_store.delete_for_user(recording_id, principal.user_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Recording not found")
    security_store.log_audit(
        user_id=principal.user_id,
        event="voice.recording.delete",
        permission="READ",
        outcome="deleted",
        metadata={"recording_id": recording_id},
    )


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


@app.post("/api/v1/actions/{action_id}/approve")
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
def select_vendor_and_order(
    action_id: str,
    req: VendorSelectionRequest,
    principal: Principal = Depends(get_current_principal),
):
    require_scope(principal, "EXECUTE")
    security_store.log_audit(
        user_id=principal.user_id,
        event="action.order_sent",
        permission="EXECUTE",
        outcome="order_sent",
        metadata={
            "action_id": action_id,
            "vendor_id": req.vendor_id,
            "vendor_name": req.vendor_name,
        },
    )
    return {
        "action_id": action_id,
        "status": "ORDER_SENT",
        "selected_vendor": {
            "vendor_id": req.vendor_id,
            "vendor_name": req.vendor_name,
        },
        "message": "Your order sent",
    }


@app.get("/api/v1/audit")
def get_audit_logs(principal: Principal = Depends(get_current_principal)):
    require_scope(principal, "READ")
    return {"user_id": principal.user_id, "logs": security_store.list_audit_logs(principal.user_id)}