from __future__ import annotations

from typing import Annotated

from langgraph.graph.message import add_messages
from pydantic import BaseModel, Field


class LiveAssistState(BaseModel):
    user_id: str = ""
    session_id: str = ""
    messages: Annotated[list, add_messages] = Field(default_factory=list)
    speaker: str = ""
    trace_id: str = ""
    utterance_id: str = ""
    chunk_id: int = 0
    turn_id: int = 0
    turn_text: str = ""
    question: str = ""
    rewriten_question: str = ""
    product: str = ""
    product_context: str = ""
    running_summary: str = ""
    last_5_turns: list[dict[str, str]] = Field(default_factory=list)
    context: str = ""
    rag_top_chunks: list[str] = Field(default_factory=list)
    rag_sources: list[str] = Field(default_factory=list)
    web_context: str = ""
    web_top_results: list[dict] = Field(default_factory=list)
    web_search_duration_ms: float = 0.0
    retrieval_scope: str = "kb"
    rag_fallback_query_used: bool = False
    enrich_duration_ms: float = 0.0
    rag_retrieve_duration_ms: float = 0.0
    generation_duration_ms: float = 0.0
    answer: str = ""
    route: str = "context_only"
    manual_question: bool = False
    should_generate_answer: bool = False
    conversation_turn_count: int = 0
    summary_turn_count: int = 0
    call_purpose: str = "NA"
    purpose_status: str = "not_started"
    purpose_confidence: float = 0.0
    call_role: str = ""
    call_objective: str = ""
    agenda_source: str = "empty"
    configured_stages: list[str] = Field(default_factory=list)
    configured_topics: list[str] = Field(default_factory=list)
    configured_checklist: dict = Field(default_factory=dict)
    active_stage: str = "NA"
    previous_stage: str = "NA"
    stage_status: str = "not_started"
    stage_confidence: float = 0.0
    stage_detection: dict = Field(default_factory=dict)
    current_topic: str = "NA"
    previous_topic: str = "NA"
    topic_status: str = "not_started"
    topic_confidence: float = 0.0
    topic_changed: bool = False
    covered_topics: list[str] = Field(default_factory=list)
    must_cover_items: list[str] = Field(default_factory=list)
    checklist_status_by_stage: dict = Field(default_factory=dict)
    checklist: dict = Field(default_factory=dict)
    next_question: str = ""
    call_driver_guidance: str = ""
    assist_events: list[dict] = Field(default_factory=list)
    silence_reason: str = ""
    intelligence_status: str = "not_started"
    intelligence_events: list[dict] = Field(default_factory=list)
    last_intelligence_turn: int = 0
    stage_history: list[dict] = Field(default_factory=list)
    topic_history: list[dict] = Field(default_factory=list)
