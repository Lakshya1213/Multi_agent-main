from __future__ import annotations

import os
import re
import sys
import tempfile
from pathlib import Path
from typing import Any

import fitz
from docx import Document
from fastapi import FastAPI, File, Form, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

RAG_ROOT = Path(__file__).resolve().parent / "RAG"
if str(RAG_ROOT) not in sys.path:
    sys.path.insert(0, str(RAG_ROOT))

from RAG.live_assist.core.config import get_settings
from RAG.live_assist.core.runtime_diagnostics import startup_banner
from RAG.live_assist.api.routes.diagnostics import router as diagnostics_router
from RAG.live_assist.api.routes.documents import router as documents_router
from RAG.live_assist.api.routes.playbooks import router as playbooks_router
from RAG.live_assist.live_cycle.service import handle_transcript_turn
from RAG.live_assist.storage.playbook_store import playbook_store
from RAG.live_assist.storage.sqlite import init_db
from RAG.live_assist.storage.transcript_store import session_store
from RAG.live_assist.storage.context_store import context_store

app = FastAPI(title="Multi Agent Live Assist Compatibility API")
app.include_router(playbooks_router)
app.include_router(diagnostics_router)
app.include_router(documents_router)

app.mount("/static", StaticFiles(directory="static"), name="static")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

settings = get_settings()


class AnalyzeRequest(BaseModel):
    speaker: str
    transcript: str
    call_id: str | None = None


@app.on_event("startup")
async def startup_event() -> None:
    init_db()
    print(startup_banner(__file__))


@app.get("/")
def home():
    return FileResponse("index.html")


@app.post("/analyze")
async def analyze_conversation(request: AnalyzeRequest):
    session_id = request.call_id or settings.live_feedback_session_id
    return await handle_transcript_turn(
        session_id=session_id,
        speaker=_workflow_speaker(request.speaker),
        text=request.transcript,
        source="compat_analyze",
        metadata={"compat_source": "main.py:/analyze"},
    )


@app.post("/upload")
async def upload_file(
    file: UploadFile = File(...),
    call_id: str | None = Form(default=None),
    speaker_1_role: str = Form(default="customer"),
    speaker_2_role: str = Form(default="advisor"),
):
    session_id = call_id or settings.live_feedback_session_id
    suffix = os.path.splitext(file.filename or "")[1].lower()

    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as temp_file:
        temp_file.write(await file.read())
        temp_path = temp_file.name

    try:
        if suffix == ".pdf":
            text = extract_text_from_pdf(temp_path)
        elif suffix == ".docx":
            text = extract_text_from_docx(temp_path)
        elif suffix == ".txt":
            text = extract_text_from_txt(temp_path)
        else:
            return {"error": "Only PDF, DOCX, and TXT files are supported"}

        turns = split_transcript_into_turns(text)
        if not turns:
            return {"error": "Could not detect dialogue turns in uploaded file"}

        turn_results = []
        speaker_role_map = {
            "Speaker 1": _normalize_upload_role(speaker_1_role, default="customer"),
            "Speaker 2": _normalize_upload_role(speaker_2_role, default="advisor"),
        }
        for index, turn in enumerate(turns, start=1):
            speaker = _resolve_uploaded_speaker(turn, speaker_role_map)
            workflow_speaker = _workflow_speaker(speaker)
            result = await handle_transcript_turn(
                session_id=session_id,
                speaker=workflow_speaker,
                text=turn["text"],
                source="compat_upload",
                metadata={
                    "compat_source": "main.py:/upload",
                    "turn_number": index,
                    "raw_speaker": turn.get("raw_speaker"),
                    "resolved_role": speaker,
                    "workflow_speaker": workflow_speaker,
                },
            )
            turn_trace = _build_turn_trace(index, turn, speaker, workflow_speaker, result)
            turn_results.append(
                {
                    "turn_number": index,
                    "raw_speaker": turn.get("raw_speaker"),
                    "speaker": speaker,
                    "resolved_role": speaker,
                    "workflow_speaker": workflow_speaker,
                    "transcript": turn["text"],
                    **turn_trace,
                    "result": result,
                }
            )

        return {
            "total_turns_detected": len(turns),
            "processed_turns": len(turn_results),
            "turn_results": turn_results,
            "final_result": turn_results[-1]["result"] if turn_results else None,
        }
    finally:
        if os.path.exists(temp_path):
            os.remove(temp_path)


@app.post("/reset")
def reset_conversation(call_id: str | None = None):
    session_id = call_id or settings.live_feedback_session_id
    session_store.clear_all(session_id)
    playbook_store.clear_call_state(settings.live_feedback_user_id, session_id)
    context_store.clear_all(settings.live_feedback_user_id)
    return {"message": "Conversation reset successfully", "call_id": session_id}


def _workflow_speaker(speaker: str) -> str:
    normalized = (speaker or "").strip().lower()
    if normalized in {"customer", "client", "prospect"}:
        return "Customer"
    return "Worker"


def _normalize_upload_role(role: str, default: str = "advisor") -> str:
    normalized = (role or "").strip().lower()
    if normalized in {"customer", "client", "prospect"}:
        return "customer"
    if normalized in {"agent", "advisor", "worker", "seller", "rep"}:
        return "advisor"
    return default


def _resolve_uploaded_speaker(turn: dict[str, Any], speaker_role_map: dict[str, str]) -> str:
    explicit = (turn.get("speaker") or "").strip().lower()
    if explicit in {"advisor", "agent", "worker", "seller", "rep"}:
        return "advisor"
    if explicit in {"customer", "client", "prospect"}:
        return "customer"

    raw_speaker = str(turn.get("raw_speaker") or "")
    if raw_speaker in speaker_role_map:
        return speaker_role_map[raw_speaker]

    return "advisor"


def _extract_action_result(result: dict[str, Any]) -> dict[str, Any]:
    action = result.get("action_result") if isinstance(result, dict) else {}
    return action if isinstance(action, dict) else {}


def _build_turn_trace(
    index: int,
    turn: dict[str, Any],
    resolved_role: str,
    workflow_speaker: str,
    result: dict[str, Any],
) -> dict[str, Any]:
    action = _extract_action_result(result)
    metadata = action.get("metadata") or {}
    stage_detection = metadata.get("stage_detection") or {}
    previous_stage = metadata.get("previous_stage") or stage_detection.get("previous_stage") or ""
    active_stage = metadata.get("active_stage") or stage_detection.get("stage") or ""
    stage_changed = bool(stage_detection.get("stage_changed") or (previous_stage and active_stage != previous_stage))
    assist_events = action.get("assist_events") or []

    return {
        "turn_trace": {
            "turn_number": index,
            "raw_speaker": turn.get("raw_speaker"),
            "resolved_role": resolved_role,
            "workflow_speaker": workflow_speaker,
            "transcript": turn.get("text", ""),
            "active_stage": active_stage,
            "previous_stage": previous_stage,
            "stage_changed": stage_changed,
            "active_topic": metadata.get("current_topic", ""),
            "topic_changed": bool(metadata.get("topic_changed")),
            "stage_agent_output": {
                "stage": active_stage,
                "previous_stage": previous_stage,
                "confidence": stage_detection.get("confidence") or metadata.get("stage_confidence") or 0,
                "reason": stage_detection.get("reason", ""),
                "evidence": stage_detection.get("evidence", []),
            },
            "question_agent_output": metadata.get("next_question", ""),
            "call_driver_output": metadata.get("call_driver_guidance", ""),
            "assist_events": assist_events,
            "checklist": metadata.get("checklist", {}),
        },
        "active_stage": active_stage,
        "previous_stage": previous_stage,
        "stage_changed": stage_changed,
        "active_topic": metadata.get("current_topic", ""),
        "topic_changed": bool(metadata.get("topic_changed")),
        "stage_agent_output": {
            "stage": active_stage,
            "previous_stage": previous_stage,
            "confidence": stage_detection.get("confidence") or metadata.get("stage_confidence") or 0,
            "reason": stage_detection.get("reason", ""),
            "evidence": stage_detection.get("evidence", []),
        },
        "question_agent_output": metadata.get("next_question", ""),
        "call_driver_output": metadata.get("call_driver_guidance", ""),
        "assist_events": assist_events,
        "checklist": metadata.get("checklist", {}),
    }


def extract_text_from_pdf(file_path):
    doc = fitz.open(file_path)
    try:
        return "\n".join(page.get_text() for page in doc)
    finally:
        doc.close()


def extract_text_from_docx(file_path):
    doc = Document(file_path)
    return "\n".join(para.text.strip() for para in doc.paragraphs if para.text.strip())


def extract_text_from_txt(file_path):
    with open(file_path, "r", encoding="utf-8") as f:
        return f.read()


def split_transcript_into_turns(text):
    cleaned = (text or "").replace("\xa0", " ").replace("\r\n", "\n").replace("\r", "\n")
    label_pattern = re.compile(
        r"(?im)^\s*(?:(Speaker\s+\d+)\s*:?\s*|(Advisor|Customer|Agent|Worker)\s*:\s*)"
    )
    matches = list(label_pattern.finditer(cleaned))
    turns = []

    for index, match in enumerate(matches):
        label = match.group(1) or match.group(2) or ""
        raw_speaker = _format_raw_speaker(label)
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(cleaned)
        turn_text = _clean_turn_text(cleaned[start:end])
        if not turn_text:
            continue

        speaker = ""
        named = (match.group(2) or "").strip().lower()
        if named in {"advisor", "agent", "worker"}:
            speaker = "advisor"
        elif named == "customer":
            speaker = "customer"

        turns.append(
            {
                "speaker": speaker,
                "raw_speaker": raw_speaker,
                "text": turn_text,
            }
        )

    return turns


def _format_raw_speaker(label: str) -> str:
    normalized = " ".join((label or "").split())
    if normalized.lower().startswith("speaker"):
        parts = normalized.split()
        return f"Speaker {parts[-1]}" if parts else "Speaker"
    return normalized.capitalize()


def _clean_turn_text(value: str) -> str:
    lines = []
    for line in (value or "").split("\n"):
        stripped = line.strip()
        if not stripped:
            continue
        if "-" in stripped and ":" in stripped and any(ch.isdigit() for ch in stripped):
            continue
        lines.append(stripped)
    return " ".join(lines).strip()
