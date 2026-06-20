from __future__ import annotations

import json
from typing import Any, Literal

from pydantic import BaseModel, Field


NA = "NA"


class InitialPurposeStageOutput(BaseModel):
    call_purpose: str = NA
    purpose_confidence: float = 0.0
    stage_hint: str = NA
    stage_confidence: float = 0.0
    status: Literal["accepted", "insufficient_evidence"] = "insufficient_evidence"
    evidence: list[str] = Field(default_factory=list)
    reason: str = ""


class InitialTopicOutput(BaseModel):
    active_topic: str = NA
    topic_confidence: float = 0.0
    status: Literal["accepted", "insufficient_evidence"] = "insufficient_evidence"
    evidence: list[str] = Field(default_factory=list)
    reason: str = ""


class TopicChangeOutput(BaseModel):
    topic_changed: bool = False
    previous_topic: str = NA
    new_topic: str = NA
    topic_confidence: float = 0.0
    status: Literal["same_topic", "changed", "insufficient_evidence"] = "same_topic"
    evidence: list[str] = Field(default_factory=list)
    reason: str = ""


class QuestionAgentOutput(BaseModel):
    should_ask_question: bool = False
    question: str = ""
    reason: str = ""
    confidence: float = 0.0


class StageChangeOutput(BaseModel):
    stage_changed: bool = False
    previous_stage: str = NA
    new_stage: str = NA
    confidence: float = 0.0
    status: Literal["same_stage", "changed", "insufficient_evidence"] = "same_stage"
    evidence: list[str] = Field(default_factory=list)
    reason: str = ""


class StagePitchOutput(BaseModel):
    should_pitch: bool = False
    pitch: str = ""
    reason: str = ""
    confidence: float = 0.0


def na_checklist(status: str = "NA") -> dict[str, Any]:
    return {
        "status": status,
        "covered_items": [],
        "missing_items": [],
        "completion_percent": None,
        "final_status": {},
        "updated_status": {},
        "reason": "Checklist config is empty; checklist is not active.",
    }


def _json(value: Any) -> str:
    return json.dumps(value or {}, ensure_ascii=False, indent=2)


def _conversation(turns: list[dict[str, Any]]) -> str:
    lines = []
    for index, turn in enumerate(turns or [], start=1):
        speaker = str(turn.get("speaker", "")).strip()
        text = str(turn.get("text", "")).strip()
        stage = str(turn.get("stage", "")).strip()
        topic = str(turn.get("topic", "")).strip()
        extras = " ".join(part for part in [f"stage={stage}" if stage else "", f"topic={topic}" if topic else ""] if part)
        if text:
            lines.append(f"TURN {index} | {speaker} | {extras}\n{text}".strip())
    return "\n\n".join(lines) or "No recent conversation."


def context_payload(
    *,
    turn_number: int,
    speaker: str,
    turn_text: str,
    recent_turns: list[dict[str, Any]],
    running_summary: str,
    rag_query: str,
    rag_answer: str,
    rag_context: str,
    call_purpose: str,
    active_stage: str,
    active_topic: str,
    configured_stages: list[str],
    configured_topics: list[str],
    configured_checklist: dict[str, Any],
) -> dict[str, str]:
    return {
        "turn_number": str(turn_number),
        "speaker": speaker or "",
        "turn_text": turn_text or "",
        "recent_conversation": _conversation(recent_turns),
        "running_summary": running_summary or "No running summary yet.",
        "rag_query": rag_query or "",
        "rag_answer": rag_answer or "",
        "rag_context": rag_context or "",
        "call_purpose": call_purpose or NA,
        "active_stage": active_stage or NA,
        "active_topic": active_topic or NA,
        "configured_stages": _json(configured_stages),
        "configured_topics": _json(configured_topics),
        "configured_checklist": _json(configured_checklist),
    }


INITIAL_PURPOSE_STAGE_SYSTEM_PROMPT = """
You are a live-call intelligence agent for a financial advisory sales team.

Your job is to infer the purpose of the call and the initial stage hint from the conversation.

Rules:
- Use the full recent conversation, running summary, and speaker roles as evidence.
- call_purpose should describe why this call is happening in plain language.
- stage_hint must describe the current phase of the call (e.g. Introduction, Client Profile, Awareness, Plan Discussion, Cost, Closing).
- If configured stages are provided, stage_hint MUST be one of those exact stage names.
- Be practical — a worker introducing themselves and explaining a product IS sufficient evidence.
- Confidence of 0.5 or above is acceptable if the evidence is clear from the conversation.
- Return only valid JSON matching the schema. No explanation text outside JSON.
""".strip()

INITIAL_PURPOSE_STAGE_USER_PROMPT = """
## Current Turn
Turn number: {turn_number}
Speaker: {speaker}
Text: {turn_text}

## Recent Conversation
{recent_conversation}

## Running Summary
{running_summary}

## RAG Query
{rag_query}

## RAG Answer
{rag_answer}

## Retrieved Knowledge Snippets
{rag_context}

## Existing Intelligence State
call_purpose: {call_purpose}
active_stage: {active_stage}
active_topic: {active_topic}

## Explicit Config
Configured stages: {configured_stages}
Configured checklist: {configured_checklist}
Configured topics: {configured_topics}

Decide whether the call purpose and initial stage hint can be accepted.

Strict acceptance criteria:
- purpose_confidence >= {purpose_threshold}
- stage_confidence >= {stage_threshold}
- evidence must come from the conversation, not only from retrieved knowledge
- if configured stages are empty, use a generic stage label
- if uncertain, keep both as NA

Return JSON only.
""".strip()

INITIAL_TOPIC_SYSTEM_PROMPT = """
You are a topic intelligence agent for a live financial advisory call.

Your job is to determine the first active topic being discussed after the call purpose and stage have been accepted.

Rules:
- Topic is not the same as stage. Topic is what is specifically being discussed right now.
- Examples of topics: minimum investment, hedging strategy, nifty ETF, advisory fees, client portfolio.
- Use the current turn text and recent conversation as your primary evidence.
- Be practical — if the customer is asking about minimum investment amount, the topic is "minimum investment".
- A confidence of 0.5 or above is acceptable when the topic is clear from the conversation.
- Return only valid JSON matching the schema. No explanation text outside JSON.
""".strip()


INITIAL_TOPIC_USER_PROMPT = """
## Accepted Call Purpose
{call_purpose}

## Accepted Initial Stage
{active_stage}

## Current Turn
Turn number: {turn_number}
Speaker: {speaker}
Text: {turn_text}

## Recent Conversation
{recent_conversation}

## Running Summary
{running_summary}

## RAG Answer
{rag_answer}

## Retrieved Knowledge Snippets
{rag_context}

## Existing Topic
{active_topic}

Determine the first active topic.

Strict acceptance criteria:
- topic_confidence >= {topic_threshold}
- topic must be supported by recent conversation
- if topic is vague or too broad, return insufficient_evidence

Return JSON only.
""".strip()


TOPIC_CHANGE_SYSTEM_PROMPT = """
You are a cautious topic-change detector.

Your job is to decide whether the conversation has materially moved to a new topic.

Rules:
- If in doubt, keep the previous topic.
- Do not mark minor clarifications, follow-up questions, or examples as topic changes.
- A topic change requires a new customer concern, product, objection, requirement, or discussion theme.
- Use current turn, recent conversation, previous topic, call purpose, and current stage.
- Return only valid JSON matching the schema.
""".strip()


TOPIC_CHANGE_USER_PROMPT = """
## Accepted Call Purpose
{call_purpose}

## Current Stage
{active_stage}

## Previous Topic
{active_topic}

## Current Turn
Turn number: {turn_number}
Speaker: {speaker}
Text: {turn_text}

## Recent Conversation
{recent_conversation}

## Running Summary
{running_summary}

## RAG Answer
{rag_answer}

## Retrieved Knowledge Snippets
{rag_context}

Decide whether the topic materially changed.

## Topic Change Guide
These are DISTINCT topics — always treat them as a new topic, not a sub-topic of "minimum investment":
- hedging cost / net cost / expense ratio / advisory fee → topic: "cost and fees"
- NRI eligibility / OCI card / NRO account → topic: "NRI eligibility"
- trade execution / how trades work / who executes → topic: "execution process"
- WhatsApp / email / communication method → topic: "communication"
- KYC / next steps / proceed / start process → topic: "closing and next steps"
- BharatBond / PTC / fixed income returns → topic: "fixed income allocation"
- product suitability / who is it for → topic: "suitability"

Strict criteria:
- topic_confidence >= {topic_change_threshold}
- if the current turn asks about a DIFFERENT aspect of the call (cost, eligibility, execution, communication, closing), mark it as topic_changed = true
- if the current turn is only restating or confirming the exact same point as previous_topic, return same_topic
- if uncertain, return same_topic
- new_topic must be short and specific (3-5 words max)

Return JSON only.
""".strip()



QUESTION_SYSTEM_PROMPT = """
You are a next-question advisor agent.

You are called only after a topic change has been confirmed.

Your job is to decide whether the advisor should ask a question. Generate a question only if it naturally moves the conversation forward.

Rules:
- Do not ask a question just because the topic changed.
- Consider previous discussion so you do not repeat already covered questions.
- The question must be relevant to the new topic, call purpose, and current stage.
- If the advisor should explain or answer instead of ask, return should_ask_question false.
- If enough information is already available, return should_ask_question false.
- Return only valid JSON matching the schema.
""".strip()


QUESTION_USER_PROMPT = """
## Call Purpose
{call_purpose}

## Current Stage
{active_stage}

## Previous Topic
{previous_topic}

## New Topic
{new_topic}

## Current Turn
Speaker: {speaker}
Text: {turn_text}

## Recent Conversation
{recent_conversation}

## Running Summary
{running_summary}

## RAG Answer
{rag_answer}

## Retrieved Knowledge Snippets
{rag_context}

Decide whether to ask a next question.

If yes:
- one question only
- plain spoken language
- must drive the call forward
- must not repeat already covered information

Return JSON only.
""".strip()


STAGE_CHANGE_SYSTEM_PROMPT = """
You are a stage-change detector for financial advisory sales calls.

The call purpose and current stage have already been accepted. Your job is to decide whether there is evidence that the call has moved to a different stage.

Rules:
- Pay attention to what the customer is asking about or what the advisor is explaining.
- Use the stage definitions to guide your decision.
- Stage changes happen when the conversation focus shifts from one phase to the next.
- Use current turn, recent conversation, and previous stage to make the decision.
- Confidence must be >= stage_change_threshold for acceptance.
- If unsure, keep the same stage.
- Return only valid JSON matching the schema.
""".strip()


# FIXED: Much more specific and actionable prompts for stage change detection
STAGE_CHANGE_USER_PROMPT = """
## Call Purpose
{call_purpose}

## Current Accepted Stage
{active_stage}

## Current Topic
{active_topic}

## Current Turn
Turn number: {turn_number}
Speaker: {speaker}
Text: {turn_text}

## Recent Conversation
{recent_conversation}

## Running Summary
{running_summary}

## RAG Answer
{rag_answer}

## Retrieved Knowledge Snippets
{rag_context}

## Explicit Config
Configured stages: {configured_stages}

## Stage Change Guide - Use These Rules

When the conversation contains these keywords/topics, the stage has clearly moved:

**FROM Plan Discussion → TO Cost Stage when:**
- Customer asks: "How much will you charge?", "What's the cost?", "What are your fees?", "What's the expense ratio?", "How much is the hedging cost?"
- Worker explains: "Advisory fee is 1.5%", "The hedging cost is around 1-2%", "Brokerage charges are...", "The net cost after returns is..."
- Topics: cost, fee, charges, advisory charges, brokerage, hedging cost, expense ratio, net cost

**FROM Cost → TO Advisory Services when:**
- Customer asks: "How will I get support?", "How do you communicate?", "Do you execute trades?", "What's the process?", "Will you send updates via email or WhatsApp?"
- Worker explains: "We'll advise you on trades", "You execute in your own account", "We send updates via email", "Here's the platform link", "We'll share KYC details"
- Topics: execution process, communication, support, how it works, email, WhatsApp

**FROM Advisory Services → TO Closing when:**
- Customer says: "Okay thank you", "Thank you", "No, no, thank you", "No more questions", 
  "Okay, let's proceed", "I'm interested", "Yes, I want to start", "How do I begin?",
  "That's all", "I think I understand", "No thank you"
- Worker says: "Anything else you'd like to know?", "Ready to start?", "I will be your RM", 
  "Let's move forward", "Call me on this number", "My name is Mahesh and I will be your RM",
  "I am sharing the details", "In case if you have any queries you can directly call me"
- Topics: RM introduction, final thank you, no further questions, call me, contact number, 
  closing remarks, next steps, KYC, proceed, ready

**IMPORTANT closing signal rules:**
- If the customer says "thank you" or "no thank you" or "no more questions" after a full product 
  explanation → this IS Closing, mark stage_changed = true
- If the worker introduces themselves as RM or says "call me on this number" → this IS Closing
- A simple "okay thank you" from the customer at the end of a call = Closing signal

Decision criteria:

- confidence >= {stage_change_threshold}
- If current turn contains keywords or topics matching the guide above → stage_changed = true
- Otherwise → stage_changed = false, keep current stage
- new_stage must be one of the configured_stages
- if uncertain, return same_stage

Return JSON only.
""".strip()


STAGE_PITCH_SYSTEM_PROMPT = """
You are a live-call guidance agent for the advisor.

You are called only after a stage change has already been confirmed.

Your job is to produce a short pitch or guidance that helps the advisor move the call forward in the new stage.

Rules:
- Do not summarize the whole call.
- Do not invent product facts.
- Use retrieved knowledge only when relevant.
- Keep guidance short and speakable.
- If no pitch is needed, return should_pitch false.
- Return only valid JSON matching the schema.
""".strip()


STAGE_PITCH_USER_PROMPT = """
## Call Purpose
{call_purpose}

## Previous Stage
{previous_stage}

## New Stage
{new_stage}

## Current Topic
{active_topic}

## Current Turn
Speaker: {speaker}
Text: {turn_text}

## Recent Conversation
{recent_conversation}

## Running Summary
{running_summary}

## RAG Answer
{rag_answer}

## Retrieved Knowledge Snippets
{rag_context}

Generate advisor guidance for moving the call forward in the new stage.

Return JSON only.
""".strip()