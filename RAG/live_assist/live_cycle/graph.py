from __future__ import annotations

import os
import time
from typing import Any

from langchain_core.messages import BaseMessage
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from live_assist.live_cycle.intelligence.defaults import DEFAULT_STAGE_ORDER

from live_assist.core.config import get_settings
from live_assist.core.diagnostics import log_event
from live_assist.core.models import ProductType, QueryResponse, RewriteQuestion, Speaker
from live_assist.core.terminal_log import api_timing, compact_text, debug_log
from live_assist.live_cycle.state import LiveAssistState
from live_assist.live_cycle.intelligence.lifecycle import (
    INITIAL_PURPOSE_STAGE_SYSTEM_PROMPT,
    INITIAL_PURPOSE_STAGE_USER_PROMPT,
    INITIAL_TOPIC_SYSTEM_PROMPT,
    INITIAL_TOPIC_USER_PROMPT,
    QUESTION_SYSTEM_PROMPT,
    QUESTION_USER_PROMPT,
    STAGE_CHANGE_SYSTEM_PROMPT,
    STAGE_CHANGE_USER_PROMPT,
    STAGE_PITCH_SYSTEM_PROMPT,
    STAGE_PITCH_USER_PROMPT,
    TOPIC_CHANGE_SYSTEM_PROMPT,
    TOPIC_CHANGE_USER_PROMPT,
    InitialPurposeStageOutput,
    InitialTopicOutput,
    QuestionAgentOutput,
    StageChangeOutput,
    StagePitchOutput,
    TopicChangeOutput,
    RouterOutput,
    context_payload,
    na_checklist,
    _json,
)
from live_assist.live_cycle.intelligence.checklist import update_checklist
from live_assist.live_cycle.intelligence.defaults import DEFAULT_MUST_COVER_BY_STAGE, DEFAULT_STAGE_ORDER
from live_assist.live_cycle.intelligence.stage import detect_stage, infer_topic
from live_assist.providers.llm.groq import GroqLLM
from live_assist.providers.rag.factory import build_rag_retriever
from live_assist.providers.web.factory import build_web_search_provider
from live_assist.storage.context_store import context_store
from live_assist.storage.playbook_store import playbook_store

settings = get_settings()
config = settings.workflow_config()
llm = GroqLLM(config)
retriever = build_rag_retriever(settings)
web_searcher = build_web_search_provider(settings)

# Minimum number of conversation turns required before the intelligence
# pipeline (purpose/stage/topic detection) is allowed to run. Overrides
# settings.min_turns_before_intelligence so tests with short transcripts
# can still see active_stage / checklist populate.
# FIXED
MIN_TURNS_BEFORE_INTELLIGENCE = int(os.environ.get("MIN_TURNS_BEFORE_INTELLIGENCE", "4"))
RAG_INDEXED_PRODUCTS = {
    ProductType.ILTS.value,
    ProductType.FGF.value,
    ProductType.FINRAKSHAK.value,
}
ILTS_ALIASES = (
    "ilts",
    "ielts",
    "index long term strategy",
    "relax",
    "basic",
    "comfort",
    "power booster",
    "dynamic",
    "marathon",
)
FGF_ALIASES = ("fgf", "growth fund", "finideas growth fund")
FINRAKSHAK_ALIASES = ("finrakshak", "fin rakshak", "hedge", "hedging")
RAG_FALLBACK_TERMS = (
    "nifty",
    "etf",
    "hedge",
    "hedging",
    "future",
    "futures",
    "put option",
    "put options",
    "synthetic",
    "debt",
    "bharat bond",
    "portfolio",
    "investment",
    "charges",
    "brokerage",
    "advisory",
    "cost",
    "risk",
    "return",
    "returns",
    "sip",
    "swp",
    "ilts",
    "fgf",
    "finrakshak",
)


def log_text(value: str, limit: int = 400) -> str:
    return compact_text(value, limit)


def get_products_list() -> list[str]:
    return [item.value for item in ProductType]


def get_turn_count(messages: list) -> int:
    def _role_of(message: Any) -> str:
        if isinstance(message, dict):
            return str(message.get("role", ""))
        if isinstance(message, BaseMessage):
            if message.type == "human":
                return "user"
            if message.type == "ai":
                return "assistant"
            return message.type
        return ""

    return len([message for message in messages if _role_of(message) == "user"])


def get_recent_messages(
    messages: list,
    last_n_turns: int = 5,
    include_roles: tuple[str, ...] = ("user", "assistant"),
) -> list[dict[str, str]]:
    def _serialize_message(message: Any) -> dict[str, str] | None:
        if isinstance(message, dict):
            role = str(message.get("role", ""))
            content = str(message.get("content", ""))
        elif isinstance(message, BaseMessage):
            if message.type == "human":
                role = "user"           
            elif message.type == "ai":
                role = "assistant"
            else:
                role = message.type
            content = str(message.content)
        else:
            return None

        if role not in include_roles:
            return None
        return {"role": role, "content": content}

    conversation = [
        serialized
        for serialized in (_serialize_message(message) for message in messages)
        if serialized is not None
    ]
    if include_roles == ("user", "assistant"):
        return conversation[-(last_n_turns * 2) :]
    return conversation[-last_n_turns:]


def format_summary_turns(summary_turns: list[dict[str, str]]) -> str:
    formatted_turns = []
    for index, turn in enumerate(summary_turns, start=1):
        if "speaker" in turn:
            formatted_turns.append(
                f"TURN {index}\n{turn.get('speaker', '').strip()}: {turn.get('text', '').strip()}".strip()
            )
        else:
            formatted_turns.append(
                "\n".join(
                    [
                        f"TURN {index}",
                        f"QUESTION: {turn.get('question', '').strip()}",
                        f"ASSISTANT: {turn.get('assistant', '').strip()}",
                        f"HUMAN_WORKER: {turn.get('human_worker', '').strip()}",
                    ]
                ).strip()
            )
    return "\n\n".join(turn for turn in formatted_turns if turn.strip())


def summarize_conversation(
    user_id: str,
    session_id: str,
    summary_turns: list[dict[str, str]],
    product: str = "",
) -> dict[str, Any]:
    started_at = time.perf_counter()
    existing_summary = context_store.get_current_session_summary(user_id, session_id)
    conversation_text = format_summary_turns(summary_turns).strip()
    if not conversation_text:
        return {"status": "summary_skipped_empty"}

    if existing_summary:
        user_prompt = f"""
        ## Existing Summary
        {existing_summary}

        ## New Conversation
        {conversation_text}

        Update the existing summary by incorporating the new conversation.
        Keep it under 200 words. Return updated summary text only.
        """
    else:
        user_prompt = f"""
        ## Conversation
        {conversation_text}

        Summarize this financial advisory conversation.
        Keep it under 200 words. Return summary text only.
        """

    summary = llm.invoke_model(
        system_prompt=config["SUMMARIZATION_PROMPT"],
        user_prompt=user_prompt,
        variables={},
    )
    context_store.save_summary(user_id, session_id, product, summary)
    debug_log(
        f"[Timing] call={session_id} stage=summarize_conversation "
        f"duration_ms={(time.perf_counter() - started_at) * 1000:.1f}"
    )
    return {"status": "summary_updated"}


def _merge_product_context(existing: str, detected: str) -> str:
    detected = _normalize_rag_product(detected) or detected
    products = [item.strip() for item in (existing or "").split(",") if item.strip()]
    if detected and detected not in products:
        products.append(detected)
    return ", ".join(products)


def _normalize_rag_product(value: str) -> str:
    lowered = (value or "").strip().lower()
    if not lowered:
        return ""

    for product in RAG_INDEXED_PRODUCTS:
        if lowered == product.lower():
            return product

    if any(alias in lowered for alias in ILTS_ALIASES):
        return ProductType.ILTS.value
    if any(alias in lowered for alias in FGF_ALIASES):
        return ProductType.FGF.value
    if any(alias in lowered for alias in FINRAKSHAK_ALIASES):
        return ProductType.FINRAKSHAK.value
    return ""


def _rag_product_filter(*values: str) -> dict[str, str] | None:
    for value in values:
        product = _normalize_rag_product(value)
        if product:
            return {"product": product}
    return None


def _detect_product(text: str, existing: str = "") -> str:
    lowered = (text or "").lower()
    detected = ""
    for product in get_products_list():
        if product.lower() in lowered:
            detected = product
            break
    if not detected:
        detected = _normalize_rag_product(text)
    return _merge_product_context(existing, detected)


def _fallback_rag_query(text: str) -> str:
    cleaned = " ".join((text or "").split()).strip()
    if len(cleaned) < 12:
        return ""

    lowered = cleaned.lower()
    if not any(term in lowered for term in RAG_FALLBACK_TERMS):
        return ""

    return cleaned


def _format_conversation_turns(turns: list[dict[str, str]]) -> str:
    if not turns:
        return ""
    return "\n".join(
        f"{turn.get('speaker', '').strip()}: {turn.get('text', '').strip()}"
        for turn in turns
        if turn.get("text", "").strip()
    )


def ingest_turn(state: LiveAssistState) -> dict[str, Any]:
    started_at = time.perf_counter()
    print(f"[Stage Trace] Start ingest_turn: active_stage={state.active_stage}")
    api_timing(state.session_id, "langgraph_started", chunk_id=state.chunk_id, turn_id=state.turn_id)
    speaker = state.speaker or Speaker.UNKNOWN.value
    text = (state.turn_text or state.question or "").strip()
    last_5_turns = [dict(turn) for turn in state.last_5_turns]
    conversation_turn_count = state.conversation_turn_count

    should_generate = False
    if state.manual_question:
        should_generate = True
    elif speaker == Speaker.CUSTOMER.value:
        # Check if this customer turn is an informational question that requires RAG retrieval
        try:
            import time as _time
            print(f"[Router Trace] Router input text: '{text}'")
            router_decision = _invoke_intelligence(
                RouterOutput,
                "You are a routing agent that decides whether a customer statement is a direct question seeking information that requires looking up knowledge/rules.",
                f"Customer statement: {text}\nRunning summary of the call: {state.running_summary}\nTimestamp: {_time.time()}\n\nDecide if this turn is an informational question requiring knowledge retrieval/lookup. Return is_informational_question as true if yes, or false if it is just a greeting, sharing of preference details (like budget, experience, horizon), answering the advisor's question, or expressing general confusion/discovery."
            )
            should_generate = router_decision.is_informational_question
            debug_log(f"[Router decision] question={text} is_informational={should_generate} reason={router_decision.reason}")
        except Exception as e:
            # Fallback to true on exception to be safe
            debug_log(f"[Router Error] Failed to classify turn, falling back to RAG: {e}")
            should_generate = True

    route = "rag_answer" if should_generate else "context_only"

    if text and not state.manual_question:
        # FIX #3: Increment FIRST for every new turn (not just on speaker changes)
        conversation_turn_count += 1
        
        # Now handle turn merging or appending
        if last_5_turns and last_5_turns[-1].get("speaker") == speaker:
            previous = last_5_turns[-1].get("text", "").strip()
            last_5_turns[-1]["text"] = f"{previous} {text}".strip()
        else:
            last_5_turns.append({"speaker": speaker, "text": text})
        last_5_turns = last_5_turns[-settings.live_feedback_recent_turns :]

    debug_log(
        f"[Conversation Context] call={state.session_id} speaker={speaker} "
        f"route={route} conversation_turns={conversation_turn_count} "
        f"last_5={len(last_5_turns)} text={log_text(text)}"
    )
    debug_log(
        f"[Timing] call={state.session_id} stage=ingest_turn "
        f"duration_ms={(time.perf_counter() - started_at) * 1000:.1f}"
    )
    log_event(
        "ingest_turn",
        call_id=state.session_id,
        trace_id=state.trace_id,
        utterance_id=state.utterance_id,
        speaker=speaker,
        route=route,
        duration_ms=(time.perf_counter() - started_at) * 1000,
        text=text,
    )
    print(f"[Stage Trace] End ingest_turn: active_stage={state.active_stage} route={route}")
    return {
        "turn_text": text,
        "question": state.question or text,
        "last_5_turns": last_5_turns,
        "conversation_turn_count": conversation_turn_count,
        "should_generate_answer": should_generate,
        "route": route,
    }


def update_product_context(state: LiveAssistState) -> dict[str, Any]:
    existing = state.product_context or context_store.get_current_product_context(
        state.user_id,
        state.session_id,
    )
    product_context = _detect_product(state.turn_text or state.question, existing)
    if product_context:
        context_store.save_product_context(state.user_id, state.session_id, product_context)
    debug_log(f"[Product Context] call={state.session_id} product_context={log_text(product_context)}")
    return {
        "product_context": product_context,
        "product": state.product or (product_context.split(",")[0].strip() if product_context else ""),
    }


def maybe_update_summary(state: LiveAssistState) -> dict[str, Any]:
    if (
        state.conversation_turn_count < settings.live_feedback_recent_turns
        or state.conversation_turn_count % settings.live_feedback_recent_turns != 0
        or state.summary_turn_count == state.conversation_turn_count
    ):
        running_summary = context_store.get_current_session_summary(state.user_id, state.session_id)
        return {"running_summary": running_summary}

    result = summarize_conversation(
        user_id=state.user_id,
        session_id=state.session_id,
        summary_turns=state.last_5_turns,
        product=state.product_context or state.product,
    )
    running_summary = context_store.get_current_session_summary(state.user_id, state.session_id)
    debug_log(
        f"[Summary Context] call={state.session_id} status={result.get('status')} "
        f"conversation_turns={state.conversation_turn_count}"
    )
    return {
        "running_summary": running_summary,
        "summary_turn_count": state.conversation_turn_count,
    }


def _accepted(value: str) -> bool:
    return bool(value and value != "NA")


def _invoke_intelligence(schema: type, system_prompt: str, user_prompt: str):
    return llm.invoke_model_with_structured_output(
        schema=schema,
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        variables={},
    )


def _base_intelligence_result(
    *,
    call_purpose: str = "NA",
    purpose_status: str = "not_started",
    purpose_confidence: float = 0.0,
    active_stage: str = "NA",
    stage_status: str = "not_started",
    stage_confidence: float = 0.0,
    current_topic: str = "NA",
    topic_status: str = "not_started",
    topic_confidence: float = 0.0,
    checklist: dict[str, Any] | None = None,
    intelligence_status: str = "not_started",
    intelligence_events: list[dict[str, Any]] | None = None,
    next_question: str = "",
    call_driver_guidance: str = "",
    assist_events: list[dict[str, Any]] | None = None,
    stage_history: list[dict[str, Any]] | None = None,
    topic_history: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    return {
        "call_purpose": call_purpose,
        "purpose_status": purpose_status,
        "purpose_confidence": purpose_confidence,
        "active_stage": active_stage,
        "stage_status": stage_status,
        "stage_confidence": stage_confidence,
        "stage_detection": {
            "stage": active_stage,
            "confidence": stage_confidence,
            "status": stage_status,
            "source": "rag_first_lifecycle",
        },
        "current_topic": current_topic,
        "topic_status": topic_status,
        "topic_confidence": topic_confidence,
        "topic_changed": False,
        "checklist": checklist or na_checklist(),
        "must_cover_items": [],
        "checklist_status_by_stage": {},
        "covered_topics": [topic for topic in [current_topic] if _accepted(topic)],
        "next_question": next_question,
        "call_driver_guidance": call_driver_guidance,
        "assist_events": assist_events or [],
        "intelligence_status": intelligence_status,
        "intelligence_events": intelligence_events or [],
        "last_intelligence_turn": 0,
        "stage_history": stage_history or [],
        "topic_history": topic_history or [],
        "silence_reason": "",
    }


def _format_prompt(template: str, payload: dict[str, Any], **extra: Any) -> str:
    values = {**payload, **extra}
    return template.format(**values)


def run_post_rag_intelligence(state: LiveAssistState) -> dict[str, Any]:
    # [Rest of function remains unchanged - keeping it as-is from original]
    # This is the original code with no modifications needed for Fix #3
    user_id = state.user_id or settings.live_feedback_user_id
    session_id = state.session_id or settings.live_feedback_session_id
    stored_state = playbook_store.get_call_state(user_id, session_id)
    playbook = playbook_store.get_approved_playbook(user_id)
    configured_stages = list(playbook.get("stages") or DEFAULT_STAGE_ORDER)
    configured_topics = list(playbook.get("topics") or [])
    configured_checklist = dict(playbook.get("must_cover_by_stage") or {})
    call_purpose = str(stored_state.get("call_purpose") or state.call_purpose or "NA")
    purpose_status = str(stored_state.get("purpose_status") or state.purpose_status or "not_started")
    purpose_confidence = float(stored_state.get("purpose_confidence") or state.purpose_confidence or 0.0)
    active_stage = str(stored_state.get("active_stage") or state.active_stage or "NA")
    print(f"[Stage Trace] Start run_post_rag_intelligence: active_stage={active_stage}")
    previous_stage = active_stage
    stage_status = str(stored_state.get("stage_status") or state.stage_status or "not_started")
    stage_confidence = float(stored_state.get("stage_confidence") or state.stage_confidence or 0.0)
    stage_reason = str(stored_state.get("stage_reason") or "")
    stage_evidence = list(stored_state.get("stage_evidence") or [])
    current_topic = str(stored_state.get("current_topic") or state.current_topic or "NA")
    previous_topic = current_topic
    topic_status = str(stored_state.get("topic_status") or state.topic_status or "not_started")
    topic_confidence = float(stored_state.get("topic_confidence") or state.topic_confidence or 0.0)
    stage_history = list(stored_state.get("stage_history") or state.stage_history or [])
    topic_history = list(stored_state.get("topic_history") or state.topic_history or [])
    conversation_window = list(stored_state.get("conversation_window") or state.last_5_turns or [])
    intelligence_events: list[dict[str, Any]] = []
    assist_events = list(state.assist_events or [])
    next_question = ""
    call_driver = ""
    checklist = na_checklist("NA")

    conversation_window.append(
        {
            "speaker": state.speaker,
            "stage": active_stage,
            "topic": current_topic,
            "text": state.turn_text or state.question,
        }
    )
    conversation_window = conversation_window[-settings.live_feedback_recent_turns :]

    payload = context_payload(
        turn_number=state.conversation_turn_count,
        speaker=state.speaker,
        turn_text=state.turn_text or state.question,
        recent_turns=conversation_window,
        running_summary=state.running_summary,
        rag_query=state.rewriten_question or state.question,
        rag_answer=state.answer,
        rag_context=state.context,
        call_purpose=call_purpose,
        active_stage=active_stage,
        active_topic=current_topic,
        configured_stages=configured_stages,
        configured_topics=configured_topics,
        configured_checklist=configured_checklist,
    )

    intelligence_status = "skipped"
    if state.conversation_turn_count < MIN_TURNS_BEFORE_INTELLIGENCE:
        intelligence_status = "purpose_stage_skipped_min_turns"
        intelligence_events.append(
            {
                "type": "purpose_stage_skipped_min_turns",
                "text": "",
                "confidence": 1.0,
                "reason": f"Need at least {MIN_TURNS_BEFORE_INTELLIGENCE} turns before intelligence inference.",
                "metadata": {"turn_count": state.conversation_turn_count},
            }
        )
    else:
        try:
            if not (_accepted(call_purpose) and _accepted(active_stage)):
                purpose_stage = _invoke_intelligence(
                    InitialPurposeStageOutput,
                    INITIAL_PURPOSE_STAGE_SYSTEM_PROMPT,
                    _format_prompt(
                        INITIAL_PURPOSE_STAGE_USER_PROMPT,
                        payload,
                        purpose_threshold=settings.purpose_accept_threshold,
                        stage_threshold=settings.initial_stage_accept_threshold,
                    ),
                )
                print(
                    f"[Purpose/Stage Debug] call={session_id} status={purpose_stage.status} "
                    f"call_purpose={purpose_stage.call_purpose} stage_hint={purpose_stage.stage_hint} "
                    f"purpose_conf={purpose_stage.purpose_confidence} stage_conf={purpose_stage.stage_confidence} "
                    f"reason={purpose_stage.reason} | thresholds: purpose>={settings.purpose_accept_threshold} "
                    f"stage>={settings.initial_stage_accept_threshold}"
                )
                if (
                    purpose_stage.status == "accepted"
                    and purpose_stage.purpose_confidence >= settings.purpose_accept_threshold
                    and purpose_stage.stage_confidence >= settings.initial_stage_accept_threshold
                    and _accepted(purpose_stage.call_purpose)
                    and _accepted(purpose_stage.stage_hint)
                ):
                    # Ensure the initial stage hint is valid if configured_stages is provided
                    matched_stage = None
                    if configured_stages:
                        for s in configured_stages:
                            if s.lower() == purpose_stage.stage_hint.lower():
                                matched_stage = s
                                break
                    else:
                        matched_stage = purpose_stage.stage_hint

                    if matched_stage:
                        call_purpose = purpose_stage.call_purpose
                        purpose_status = "accepted"
                        purpose_confidence = purpose_stage.purpose_confidence
                        active_stage = matched_stage
                        stage_status = "accepted"
                        stage_confidence = purpose_stage.stage_confidence
                        stage_reason = purpose_stage.reason
                        stage_evidence = list(purpose_stage.evidence or [])
                        stage_history.append(
                            {
                                "turn": state.conversation_turn_count,
                                "stage": active_stage,
                                "confidence": stage_confidence,
                                "reason": purpose_stage.reason,
                            }
                        )
                        intelligence_status = "initial_purpose_stage_accepted"
                    else:
                        print(f"[Stage Trace] Rejected invalid initial stage hint: {purpose_stage.stage_hint}")
                        purpose_status = "insufficient_evidence"
                        stage_status = "insufficient_evidence"
                        intelligence_status = "initial_purpose_stage_insufficient"
                intelligence_events.append(
                    {
                        "type": intelligence_status,
                        "text": active_stage if stage_status == "accepted" else "",
                        "confidence": min(purpose_stage.purpose_confidence, purpose_stage.stage_confidence),
                        "reason": purpose_stage.reason,
                        "metadata": purpose_stage.model_dump(),
                    }
                )

            if _accepted(call_purpose) and _accepted(active_stage) and not _accepted(current_topic):
                initial_topic = _invoke_intelligence(
                    InitialTopicOutput,
                    INITIAL_TOPIC_SYSTEM_PROMPT,
                    _format_prompt(
                        INITIAL_TOPIC_USER_PROMPT,
                        payload,
                        topic_threshold=settings.topic_accept_threshold,
                        call_purpose=call_purpose,
                        active_stage=active_stage,
                    ),
                )
                if (
                    initial_topic.status == "accepted"
                    and initial_topic.topic_confidence >= settings.topic_accept_threshold
                    and _accepted(initial_topic.active_topic)
                ):
                    current_topic = initial_topic.active_topic
                    topic_status = "accepted"
                    topic_confidence = initial_topic.topic_confidence
                    topic_history.append(
                        {
                            "turn": state.conversation_turn_count,
                            "topic": current_topic,
                            "confidence": topic_confidence,
                            "reason": initial_topic.reason,
                        }
                    )
                    intelligence_status = "initial_topic_accepted"
                else:
                    topic_status = "insufficient_evidence"
                    intelligence_status = "initial_topic_insufficient"
                intelligence_events.append(
                    {
                        "type": intelligence_status,
                        "text": current_topic if topic_status == "accepted" else "",
                        "confidence": initial_topic.topic_confidence,
                        "reason": initial_topic.reason,
                        "metadata": initial_topic.model_dump(),
                    }
                )
            elif _accepted(call_purpose) and _accepted(active_stage) and _accepted(current_topic):
                topic_change = _invoke_intelligence(
                    TopicChangeOutput,
                    TOPIC_CHANGE_SYSTEM_PROMPT,
                    _format_prompt(
                        TOPIC_CHANGE_USER_PROMPT,
                        payload,
                        topic_change_threshold=settings.topic_change_threshold,
                        call_purpose=call_purpose,
                        active_stage=active_stage,
                        active_topic=current_topic,
                    ),
                )
                if (
                    topic_change.status == "changed"
                    and topic_change.topic_changed
                    and topic_change.topic_confidence >= settings.topic_change_threshold
                    and _accepted(topic_change.new_topic)
                ):
                    previous_topic = current_topic
                    current_topic = topic_change.new_topic
                    topic_confidence = topic_change.topic_confidence
                    topic_history.append(
                        {
                            "turn": state.conversation_turn_count,
                            "topic": current_topic,
                            "previous_topic": previous_topic,
                            "confidence": topic_confidence,
                            "reason": topic_change.reason,
                        }
                    )
                    intelligence_status = "topic_changed"
                    question = _invoke_intelligence(
                        QuestionAgentOutput,
                        QUESTION_SYSTEM_PROMPT,
                        _format_prompt(
                            QUESTION_USER_PROMPT,
                            payload,
                            call_purpose=call_purpose,
                            active_stage=active_stage,
                            previous_topic=previous_topic,
                            new_topic=current_topic,
                        ),
                    )
                    if question.should_ask_question and question.question and question.confidence >= 0.65:
                        next_question = question.question
                        assist_events.append(
                            {
                                "type": "next_question",
                                "text": next_question,
                                "confidence": question.confidence,
                                "reason": question.reason,
                                "metadata": question.model_dump(),
                            }
                        )
                        intelligence_events.append(
                            {
                                "type": "question_generated",
                                "text": next_question,
                                "confidence": question.confidence,
                                "reason": question.reason,
                                "metadata": question.model_dump(),
                            }
                        )
                else:
                    intelligence_status = "topic_same"
                    next_question = ""
                intelligence_events.append(
                    {
                        "type": intelligence_status,
                        "text": current_topic,
                        "confidence": topic_change.topic_confidence,
                        "reason": topic_change.reason,
                        "metadata": topic_change.model_dump(),
                    }
                )

            if _accepted(call_purpose) and _accepted(active_stage):
                stage_change = _invoke_intelligence(
                    StageChangeOutput,
                    STAGE_CHANGE_SYSTEM_PROMPT,
                    _format_prompt(
                        STAGE_CHANGE_USER_PROMPT,
                        payload,
                        stage_change_threshold=settings.stage_change_threshold,
                        call_purpose=call_purpose,
                        active_stage=active_stage,
                        active_topic=current_topic,
                        stage_history=_json(stage_history),
                    ),
                )
                if (
                    (stage_change.status in ("changed", "stage_changed") or stage_change.stage_changed)
                    and stage_change.confidence >= settings.stage_change_threshold
                    and _accepted(stage_change.new_stage)
                ):
                    # Ensure the new stage is valid if configured_stages is provided
                    matched_stage = None
                    if configured_stages:
                        for s in configured_stages:
                            if s.lower() == stage_change.new_stage.lower():
                                matched_stage = s
                                break
                    else:
                        matched_stage = stage_change.new_stage

                    if matched_stage:
                        previous_stage = active_stage
                        active_stage = matched_stage
                        stage_confidence = stage_change.confidence
                        stage_status = "accepted"
                        stage_reason = stage_change.reason
                        stage_evidence = list(stage_change.evidence or [])
                        stage_history.append(
                            {
                                "turn": state.conversation_turn_count,
                                "stage": active_stage,
                                "previous_stage": previous_stage,
                                "confidence": stage_confidence,
                                "reason": stage_change.reason,
                            }
                        )
                        intelligence_status = "stage_changed"
                    else:
                        print(f"[Stage Trace] Rejected invalid stage transition to: {stage_change.new_stage}")
                        intelligence_events.append(
                            {
                                "type": "stage_same",
                                "text": active_stage,
                                "confidence": stage_change.confidence,
                                "reason": f"Rejected transition to invalid stage '{stage_change.new_stage}'.",
                                "metadata": stage_change.model_dump(),
                            }
                        )
                else:
                    intelligence_events.append(
                        {
                            "type": "stage_same",
                            "text": active_stage,
                            "confidence": stage_change.confidence,
                            "reason": stage_change.reason,
                            "metadata": stage_change.model_dump(),
                        }
                    )
        except Exception as exc:
            import traceback
            print(f"[INTELLIGENCE ERROR] Exception in post-RAG intelligence: {exc}")
            traceback.print_exc()
            intelligence_status = "intelligence_failed"
            intelligence_events.append(
                {
                    "type": "intelligence_failed",
                    "text": "",
                    "confidence": 0.0,
                    "reason": str(exc) or repr(exc),
                    "metadata": {"error_type": type(exc).__name__},
                }
            )

    can_use_rule_based_fallback = (
        state.conversation_turn_count >= MIN_TURNS_BEFORE_INTELLIGENCE
        or str(state.speaker or "").lower() != Speaker.CUSTOMER.value.lower()
    )
    if not _accepted(active_stage) and can_use_rule_based_fallback:
        fallback_stage = detect_stage(
            transcript=state.turn_text or state.question or "",
            speaker=state.speaker or "",
            previous_stage=previous_stage if _accepted(previous_stage) else "",
            conversation_window=conversation_window,
            configured_stages=configured_stages or None,
        )
        fallback_active_stage = str(fallback_stage.get("stage") or "NA")
        if _accepted(fallback_active_stage):
            active_stage = fallback_active_stage
            stage_status = "rule_based"
            stage_confidence = float(fallback_stage.get("confidence") or 0.0)
            stage_reason = str(fallback_stage.get("reason") or "Rule-based stage fallback.")
            stage_evidence = list(fallback_stage.get("evidence") or [])
            if not _accepted(call_purpose):
                call_purpose = "financial advisory sales conversation"
                purpose_status = "rule_based"
                purpose_confidence = max(purpose_confidence, 0.6)
            inferred_topic = infer_topic(state.turn_text or state.question or "")
            if inferred_topic and not _accepted(current_topic):
                current_topic = inferred_topic
                topic_status = "rule_based"
                topic_confidence = 0.65
                topic_history.append(
                    {
                        "turn": state.conversation_turn_count,
                        "topic": current_topic,
                        "confidence": topic_confidence,
                        "reason": "Rule-based topic fallback.",
                    }
                )
            stage_history.append(
                {
                    "turn": state.conversation_turn_count,
                    "stage": active_stage,
                    "confidence": stage_confidence,
                    "reason": stage_reason,
                    "source": "rule_based_fallback",
                }
            )
            intelligence_status = (
                "rule_based_stage_fallback"
                if intelligence_status in {"skipped", "purpose_stage_skipped_min_turns"}
                else f"{intelligence_status}_rule_based_stage_fallback"
            )
            intelligence_events.append(
                {
                    "type": "rule_based_stage_fallback",
                    "text": active_stage,
                    "confidence": stage_confidence,
                    "reason": stage_reason,
                    "metadata": fallback_stage,
                }
            )

    # Run Checklist Updates
    if _accepted(active_stage):
        must_cover = configured_checklist.get(active_stage) or DEFAULT_MUST_COVER_BY_STAGE.get(active_stage, [])
        checklist_status_by_stage = stored_state.get("checklist_status_by_stage") or {}
        if not isinstance(checklist_status_by_stage, dict):
            checklist_status_by_stage = {}
        existing_status = checklist_status_by_stage.get(active_stage)
        
        checklist = update_checklist(
            stage=active_stage,
            transcript=state.turn_text or state.question or "",
            speaker=state.speaker or "",
            existing_status=existing_status,
            must_cover_items=must_cover,
            checklist_questions=playbook.get("checklist_questions"),
        )
        checklist_status_by_stage[active_stage] = checklist.get("final_status") or {}
    else:
        checklist_status_by_stage = {}
        checklist = na_checklist("NA")

    # Run Stage Pitch Agent (Call Driver) to generate guidance for the current stage on every turn
    if _accepted(active_stage):
        try:
            pitch = _invoke_intelligence(
                StagePitchOutput,
                STAGE_PITCH_SYSTEM_PROMPT,
                _format_prompt(
                    STAGE_PITCH_USER_PROMPT,
                    payload,
                    call_purpose=call_purpose,
                    previous_stage=previous_stage,
                    new_stage=active_stage,
                    active_topic=current_topic,
                    covered_items=_json(checklist.get("covered_items", [])),
                    missing_items=_json(checklist.get("missing_items", [])),
                ),
            )
            if pitch.should_pitch and pitch.pitch and pitch.confidence >= 0.65:
                call_driver = pitch.pitch
                assist_events.append(
                    {
                        "type": "call_driver",
                        "text": call_driver,
                        "confidence": pitch.confidence,
                        "reason": pitch.reason,
                        "metadata": pitch.model_dump(),
                    }
                )
                intelligence_events.append(
                    {
                        "type": "stage_pitch_generated",
                        "text": call_driver,
                        "confidence": pitch.confidence,
                        "reason": pitch.reason,
                        "metadata": pitch.model_dump(),
                    }
                )
        except Exception as exc:
            debug_log(
                f"[Stage Pitch Agent Error] call={session_id} error={type(exc).__name__}: {str(exc)}"
            )

    new_state = {
        "call_purpose": call_purpose,
        "purpose_status": purpose_status,
        "purpose_confidence": purpose_confidence,
        "active_stage": active_stage,
        "stage_status": stage_status,
        "stage_confidence": stage_confidence,
        "stage_reason": stage_reason,
        "stage_evidence": stage_evidence,
        "current_topic": current_topic,
        "topic_status": topic_status,
        "topic_confidence": topic_confidence,
        "checklist_status_by_stage": checklist_status_by_stage,
        "covered_topics": [topic for topic in [current_topic] if _accepted(topic)],
        "conversation_window": conversation_window,
        "intelligence_status": intelligence_status,
        "last_intelligence_turn": state.conversation_turn_count,
        "stage_history": stage_history,
        "topic_history": topic_history,
        "call_driver_guidance": call_driver,
    }
    playbook_store.save_call_state(user_id, session_id, new_state)
    print(f"[Stage Trace] End run_post_rag_intelligence: active_stage={active_stage}")
    return {
        "call_role": str(playbook.get("role", "")),
        "call_objective": str(playbook.get("objective", "")),
        "agenda_source": str(playbook.get("source", "empty")),
        "configured_stages": configured_stages,
        "configured_topics": configured_topics,
        "configured_checklist": configured_checklist,
        "call_purpose": call_purpose,
        "purpose_status": purpose_status,
        "purpose_confidence": purpose_confidence,
        "previous_stage": previous_stage,
        "active_stage": active_stage,
        "stage_status": stage_status,
        "stage_confidence": stage_confidence,
        "stage_detection": {
            "stage": active_stage,
            "previous_stage": previous_stage,
            "confidence": stage_confidence,
            "status": stage_status,
            "source": "rag_first_lifecycle",
            "intelligence_status": intelligence_status,
            "reason": stage_reason,
            "evidence": stage_evidence,
        },
        "previous_topic": previous_topic,
        "current_topic": current_topic,
        "topic_status": topic_status,
        "topic_confidence": topic_confidence,
        "topic_changed": previous_topic != current_topic and _accepted(previous_topic) and _accepted(current_topic),
        "covered_topics": [topic for topic in [current_topic] if _accepted(topic)],
        "must_cover_items": configured_checklist.get(active_stage) or DEFAULT_MUST_COVER_BY_STAGE.get(active_stage, []) if _accepted(active_stage) else [],
        "checklist_status_by_stage": checklist_status_by_stage,
        "checklist": checklist,
        "next_question": next_question,
        "call_driver_guidance": call_driver,
        "assist_events": assist_events,
        "intelligence_events": intelligence_events,
        "intelligence_status": intelligence_status,
        "last_intelligence_turn": state.conversation_turn_count,
        "stage_history": stage_history,
        "topic_history": topic_history,
        "silence_reason": "",
    }


def route_by_speaker(state: LiveAssistState) -> str:
    if state.should_generate_answer:
        return "answer"
    return "context_only"


def context_only(state: LiveAssistState) -> dict[str, Any]:
    debug_log(
        f"[Context Only] call={state.session_id} speaker={state.speaker} "
        f"text={log_text(state.turn_text)}"
    )
    return {"answer": "", "route": "context_only"}


def enrich_query(state: LiveAssistState) -> dict[str, Any]:
    started_at = time.perf_counter()
    api_timing(state.session_id, "enrichment_started", chunk_id=state.chunk_id, turn_id=state.turn_id)
    user_prompt = f"""
    ## User Question
    {state.question}

    ## Known Products
    {get_products_list()}

    ## Last Conversation Turns
    {_format_conversation_turns(state.last_5_turns)}

    ## Running Summary
    {state.running_summary}

    ## Product Context
    {state.product_context}

    {config["REWRITE_QUESTION_USER_PROMPT"]}
    """
    try:
        response = llm.invoke_model_with_structured_output(
            schema=RewriteQuestion,
            system_prompt=config["REWRITE_QUESTION_SYSTEM_PROMPT"],
            user_prompt=user_prompt,
            variables={"question": state.question},
        )
    except Exception as exc:
        debug_log(
            "Enrichment failed; continuing with deterministic fallback | "
            f"error={type(exc).__name__}: {log_text(str(exc) or repr(exc))}"
        )
        response = RewriteQuestion(
            rewriten_question=_fallback_rag_query(state.question or state.turn_text),
            product="",
        )
    if not isinstance(response, RewriteQuestion):
        response = RewriteQuestion(rewriten_question="", product="")
    enriched_query = (response.rewriten_question or "").strip()
    fallback_query = ""
    if not enriched_query:
        fallback_query = _fallback_rag_query(state.question or state.turn_text)
        enriched_query = fallback_query

    enrich_duration_ms = (time.perf_counter() - started_at) * 1000
    api_timing(
        state.session_id,
        "enrichment_completed",
        chunk_id=state.chunk_id,
        turn_id=state.turn_id,
        duration_ms=f"{enrich_duration_ms:.1f}",
        query=log_text(enriched_query) if enriched_query else "NO_MATCH",
    )
    debug_log(
        "Enriched query created | "
        f"query={log_text(enriched_query) if enriched_query else 'NO MATCH'} | "
        f"fallback={'yes' if fallback_query else 'no'} | "
        f"duration_ms={enrich_duration_ms:.1f}"
    )
    log_event(
        "enriched_query_created",
        call_id=state.session_id,
        trace_id=state.trace_id,
        utterance_id=state.utterance_id,
        speaker=state.speaker,
        duration_ms=(time.perf_counter() - started_at) * 1000,
        raw_question=state.question,
        enriched_query=enriched_query,
        product=response.product or "",
        fallback_used=bool(fallback_query),
    )
    product_context = _merge_product_context(state.product_context, response.product or "")
    if product_context:
        context_store.save_product_context(state.user_id, state.session_id, product_context)
    selected_product = _normalize_rag_product(response.product or "") or _normalize_rag_product(state.product or "") or (
        product_context.split(",")[0].strip() if product_context else ""
    )
    return {
        "rewriten_question": enriched_query,
        "product": selected_product,
        "product_context": product_context,
        "rag_fallback_query_used": bool(fallback_query),
        "enrich_duration_ms": enrich_duration_ms,
    }


def retrieve_knowledge(state: LiveAssistState) -> dict[str, Any]:
    started_at = time.perf_counter()
    api_timing(state.session_id, "retrieval_started", chunk_id=state.chunk_id, turn_id=state.turn_id)
    query = state.rewriten_question
    if not query:
        api_timing(
            state.session_id,
            "retrieval_completed",
            chunk_id=state.chunk_id,
            turn_id=state.turn_id,
            duration_ms="0.0",
            chunks=0,
        )
        return {
            "context": "",
            "rag_top_chunks": [],
            "rag_retrieve_duration_ms": 0.0,
        }

    result = None
    rag_duration_ms = 0.0
    filter_dict = None
    if state.retrieval_scope in {"kb", "kb_web"}:
        filter_dict = _rag_product_filter(
            state.product,
            state.product_context,
            state.rewriten_question,
            state.question,
        )
        result = retriever.retrieve(
            query=query,
            user_id=state.user_id or settings.live_feedback_user_id,
            filters=filter_dict,
        )
        if (
            settings.rag_provider != "advanced"
            and not result.raw_chunks
            and filter_dict
        ):
            debug_log(
                "Top 3 chunks retreived | "
                f"filtered_chunks=0 | filter_product={filter_dict.get('product')} | retry=unfiltered"
            )
            result = retriever.retrieve(
                query=query,
                user_id=state.user_id or settings.live_feedback_user_id,
                filters=None,
            )
        rag_duration_ms = result.duration_ms or ((time.perf_counter() - started_at) * 1000)
    api_timing(
        state.session_id,
        "retrieval_completed",
        chunk_id=state.chunk_id,
        turn_id=state.turn_id,
        duration_ms=f"{rag_duration_ms:.1f}",
        chunks=len(result.rag_top_chunks) if result else 0,
        filter_product=filter_dict.get("product") if filter_dict else "",
        provider=result.metadata.get("provider", settings.rag_provider) if result else "",
        mode=result.metadata.get("mode", "") if result else "",
    )
    debug_log(
        "Top 3 chunks retreived | "
        f"duration_ms={rag_duration_ms:.1f} | chunks={len(result.rag_top_chunks) if result else 0}"
    )
    log_event(
        "rag_retrieved",
        call_id=state.session_id,
        trace_id=state.trace_id,
        utterance_id=state.utterance_id,
        speaker=state.speaker,
        duration_ms=(time.perf_counter() - started_at) * 1000,
        query=query,
        product=state.product or "",
        chunks=len(result.raw_chunks) if result else 0,
    )
    web_context = ""
    web_top_results: list[dict[str, Any]] = []
    web_duration_ms = 0.0
    if state.manual_question and state.retrieval_scope in {"web", "kb_web"}:
        web_result = web_searcher.search(query, user_id=state.user_id or settings.live_feedback_user_id)
        web_context = web_result.context
        web_top_results = web_result.top_results
        web_duration_ms = web_result.duration_ms

    kb_context = result.context if result else ""
    kb_top_chunks = result.rag_top_chunks if result else []
    rag_sources = []
    if result:
        rag_sources = sorted(
            {
                str(chunk.get("source_filename", ""))
                for chunk in result.raw_chunks
                if chunk.get("source_filename")
            }
        )
    combined_context = kb_context
    if web_context:
        combined_context = "\n\n".join(part for part in [kb_context, f"## Web Search Context\n{web_context}"] if part)

    return {
        "context": combined_context,
        "rag_top_chunks": kb_top_chunks,
        "rag_sources": rag_sources,
        "web_context": web_context,
        "web_top_results": web_top_results,
        "web_search_duration_ms": web_duration_ms,
        "rag_retrieve_duration_ms": rag_duration_ms,
    }


def _knowledge_fallback_answer(state: LiveAssistState) -> str:
    chunks = [chunk.strip() for chunk in state.rag_top_chunks if str(chunk).strip()]
    if not chunks:
        return ""

    first_chunk = " ".join(chunks[0].split())
    if len(first_chunk) > 700:
        first_chunk = f"{first_chunk[:700].rsplit(' ', 1)[0]}..."

    return (
        "Relevant knowledge found in the uploaded document: "
        f"{first_chunk}"
    )


def generate_assist_response(state: LiveAssistState) -> dict[str, Any]:
    started_at = time.perf_counter()
    print(f"[Stage Trace] Start generate_assist_response: active_stage={state.active_stage}")
    api_timing(state.session_id, "final_generation_started", chunk_id=state.chunk_id, turn_id=state.turn_id)
    if state.rag_fallback_query_used and state.rag_top_chunks:
        final_answer = _knowledge_fallback_answer(state)
        generation_duration_ms = (time.perf_counter() - started_at) * 1000
        api_timing(
            state.session_id,
            "final_generation_completed",
            chunk_id=state.chunk_id,
            turn_id=state.turn_id,
            duration_ms=f"{generation_duration_ms:.1f}",
            answer_len=len(final_answer),
            fallback_used="true",
        )
        print(f"[Stage Trace] End generate_assist_response: active_stage={state.active_stage}")
        return {
            "answer": final_answer,
            "generation_duration_ms": generation_duration_ms,
            "assist_events": [
                {
                    "type": "answer",
                    "text": final_answer,
                    "confidence": 0.72,
                    "reason": "Fast answer generated from the top retrieved knowledge chunk.",
                    "metadata": {"retrieval_scope": state.retrieval_scope},
                },
                *list(state.assist_events or []),
            ],
            "messages": [
                {"role": "user", "content": state.question},
                {"role": "assistant", "content": f"{final_answer} [PRODUCT:{state.product}]"},
            ],
        }

    if not (state.rewriten_question or "").strip():
        api_timing(
            state.session_id,
            "final_generation_completed",
            chunk_id=state.chunk_id,
            turn_id=state.turn_id,
            duration_ms="0.0",
            answer_len=8,
        )
        debug_log("Final generation | duration_ms=0.0 | answer_len=8")
        print(f"[Stage Trace] End generate_assist_response: active_stage={state.active_stage}")
        return {
            "answer": "NO_MATCH",
            "generation_duration_ms": 0.0,
            "assist_events": list(state.assist_events or []),
            "messages": [
                {"role": "user", "content": state.question},
                {"role": "assistant", "content": "NO_MATCH"},
            ],
        }

    summary_context = ""
    if state.conversation_turn_count == 0 and state.user_id:
        prior = context_store.get_previous_session_summary(state.user_id, state.session_id)
        if prior:
            summary_context = f"\n\n## Prior Session Context\n{prior}"
    elif state.running_summary:
        summary_context = f"\n\n## Conversation Summary So Far\n{state.running_summary}"

    system_prompt = f"""
    {config['FINAL_RESPONSE_SYSTEM_PROMPT']}

    {summary_context}
    """
    user_prompt = f"""
    ## Question
    {state.rewriten_question or state.question}

    ## Product
    {state.product or state.product_context}

    ## Last Conversation Turns
    {_format_conversation_turns(state.last_5_turns)}

    ## Context
    {state.context}

    {config["FINAL_RESPONSE_USER_PROMPT"]}
    """
    try:
        result = llm.invoke_model_with_structured_output(
            schema=QueryResponse,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            variables={
                "question": state.rewriten_question or state.question,
                "chat_history": get_recent_messages(
                    state.messages,
                    last_n_turns=int(config["RECENT_N_MESSAGES_CONTEXT"]),
                ),
            },
        )
    except Exception as exc:
        generation_duration_ms = (time.perf_counter() - started_at) * 1000
        debug_log(
            "Final generation failed; returning stage/question guidance only | "
            f"error={type(exc).__name__}: {log_text(str(exc) or repr(exc))}"
        )
        api_timing(
            state.session_id,
            "final_generation_completed",
            chunk_id=state.chunk_id,
            turn_id=state.turn_id,
            duration_ms=f"{generation_duration_ms:.1f}",
            answer_len=0,
            fallback_used="false",
            error=type(exc).__name__,
        )
        print(f"[Stage Trace] End generate_assist_response: active_stage={state.active_stage}")
        return {
            "answer": "",
            "generation_duration_ms": generation_duration_ms,
            "assist_events": list(state.assist_events or []),
            "messages": [
                {"role": "user", "content": state.question},
                {"role": "assistant", "content": "GENERATION_FAILED"},
            ],
        }
    final_answer = result.answer or ""
    fallback_used = False
    if final_answer.strip().upper() == "NO_MATCH" and state.rag_top_chunks:
        fallback_answer = _knowledge_fallback_answer(state)
        if fallback_answer:
            final_answer = fallback_answer
            fallback_used = True

    generation_duration_ms = (time.perf_counter() - started_at) * 1000
    api_timing(
        state.session_id,
        "final_generation_completed",
        chunk_id=state.chunk_id,
        turn_id=state.turn_id,
        duration_ms=f"{generation_duration_ms:.1f}",
        answer_len=len(final_answer or ""),
        fallback_used=str(fallback_used).lower(),
    )
    debug_log(
        "Final generation | "
        f"duration_ms={generation_duration_ms:.1f} | "
        f"answer_len={len(final_answer or '')} | "
        f"fallback_used={fallback_used}"
    )
    log_event(
        "final_answer_generated",
        call_id=state.session_id,
        trace_id=state.trace_id,
        utterance_id=state.utterance_id,
        speaker=state.speaker,
        duration_ms=(time.perf_counter() - started_at) * 1000,
        question=state.rewriten_question or state.question,
        answer=final_answer,
        product=state.product or state.product_context,
        fallback_used=fallback_used,
    )
    assist_events = list(state.assist_events or [])
    if final_answer and final_answer.strip().upper() != "NO_MATCH":
        assist_events.insert(
            0,
            {
                "type": "answer",
                "text": final_answer,
                "confidence": 0.8,
                "reason": "Generated from retrieved knowledge context.",
                "metadata": {
                    "retrieval_scope": state.retrieval_scope,
                    "product": state.product or state.product_context,
                },
            },
        )
    print(f"[Stage Trace] End generate_assist_response: active_stage={state.active_stage}")
    return {
        "answer": final_answer,
        "generation_duration_ms": generation_duration_ms,
        "assist_events": assist_events,
        "messages": [
            {"role": "user", "content": state.question},
            {"role": "assistant", "content": f"{final_answer} [PRODUCT:{state.product}]"},
        ],
    }


def create_workflow():
    workflow = StateGraph(LiveAssistState)
    workflow.add_node("ingest_turn", ingest_turn)
    workflow.add_node("update_product_context", update_product_context)
    workflow.add_node("maybe_update_summary", maybe_update_summary)
    workflow.add_node("post_rag_intelligence", run_post_rag_intelligence)
    workflow.add_node("context_only", context_only)
    workflow.add_node("enrich_query", enrich_query)
    workflow.add_node("retrieve_knowledge", retrieve_knowledge)
    workflow.add_node("generate_assist_response", generate_assist_response)

    workflow.add_edge(START, "ingest_turn")
    workflow.add_edge("ingest_turn", "update_product_context")
    workflow.add_edge("update_product_context", "maybe_update_summary")
    workflow.add_conditional_edges(
        "maybe_update_summary",
        route_by_speaker,
        {
            "answer": "enrich_query",
            "context_only": "context_only",
        },
    )
    workflow.add_edge("context_only", "post_rag_intelligence")
    workflow.add_edge("enrich_query", "retrieve_knowledge")
    workflow.add_edge("retrieve_knowledge", "generate_assist_response")
    workflow.add_edge("generate_assist_response", "post_rag_intelligence")
    workflow.add_edge("post_rag_intelligence", END)
    return workflow.compile(checkpointer=MemorySaver())