from __future__ import annotations

import time
from typing import Any

from fastapi import APIRouter, Query

from live_assist.core.config import get_settings
from live_assist.core.runtime_diagnostics import rag_search_status, runtime_status
from live_assist.providers.llm.groq import GroqLLM

router = APIRouter(prefix="/diagnostics", tags=["diagnostics"])


@router.get("/runtime")
async def runtime() -> dict[str, Any]:
    return runtime_status(app_path=__file__)


@router.get("/rag-search")
async def rag_search(q: str = Query(default="charges risk hedging plan")) -> dict[str, Any]:
    return rag_search_status(q)


@router.post("/llm-smoke")
async def llm_smoke() -> dict[str, Any]:
    started = time.perf_counter()
    settings = get_settings()
    try:
        llm = GroqLLM(settings.workflow_config())
        response = llm.invoke_model(
            system_prompt="Reply with exactly OK.",
            user_prompt="Reply with exactly OK.",
            variables={},
        )
        return {
            "status": "ok",
            "duration_ms": round((time.perf_counter() - started) * 1000, 1),
            "model": settings.llm_model,
            "provider": settings.llm_provider,
            "response": response.strip()[:120],
        }
    except Exception as exc:
        return {
            "status": "failed",
            "duration_ms": round((time.perf_counter() - started) * 1000, 1),
            "provider": settings.llm_provider,
            "model": settings.llm_model,
            "error_type": type(exc).__name__,
            "error_message": str(exc) or repr(exc),
        }


@router.post("/workflow-smoke")
async def workflow_smoke() -> dict[str, Any]:
    started = time.perf_counter()
    call_id = f"diagnostic_{int(time.time())}"
    query = "I have a 50 lakh portfolio and want downside protection. What are the charges?"
    graph_import = {"status": "not_started"}
    try:
        from live_assist.live_cycle.graph import create_workflow

        create_workflow()
        graph_import = {"status": "ok"}
    except Exception as exc:
        graph_import = {
            "status": "failed",
            "error_type": type(exc).__name__,
            "error_message": str(exc) or repr(exc),
        }

    try:
        from live_assist.live_cycle.service import handle_transcript_turn

        result = await handle_transcript_turn(
            session_id=call_id,
            speaker="Customer",
            text=query,
            source="diagnostic_workflow_smoke",
            metadata={"diagnostic": True},
        )
    except Exception as exc:
        return {
            "status": "failed",
            "duration_ms": round((time.perf_counter() - started) * 1000, 1),
            "graph_import": graph_import,
            "error_type": type(exc).__name__,
            "error_message": str(exc) or repr(exc),
        }

    action = result.get("action_result", {}) if isinstance(result, dict) else {}
    metadata = action.get("metadata", {}) if isinstance(action, dict) else {}
    return {
        "status": "ok" if action.get("status") != "workflow_failed" else "failed",
        "duration_ms": round((time.perf_counter() - started) * 1000, 1),
        "graph_import": graph_import,
        "top_status": result.get("status"),
        "action_status": action.get("status"),
        "stage": metadata.get("active_stage", ""),
        "next_question": metadata.get("next_question", ""),
        "rag_chunk_count": len(metadata.get("rag_top_chunks") or []),
        "route": metadata.get("route", ""),
        "error_type": metadata.get("error_type", ""),
        "error_message": metadata.get("error_message") or metadata.get("error", ""),
        "failed_node": metadata.get("failed_node", ""),
    }
