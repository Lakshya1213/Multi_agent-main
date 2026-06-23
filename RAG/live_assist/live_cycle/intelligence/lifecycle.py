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


class RouterOutput(BaseModel):
    is_informational_question: bool = False
    reason: str = ""


class StageChangeOutput(BaseModel):
    stage_changed: bool = False
    previous_stage: str = NA
    new_stage: str = NA
    confidence: float = 0.0
    status: Literal["same_stage", "changed", "stage_changed", "insufficient_evidence"] = "same_stage"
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
        "configured_stage_hint": _json(configured_stages),
        "configured_topics": _json(configured_topics),
        "configured_checklist": _json(configured_checklist),
    }


INITIAL_PURPOSE_STAGE_SYSTEM_PROMPT = """
You are a deterministic live-call intelligence agent for generic business calls.

Your job is to infer the initial call purpose, the current functional call stage, and a broad configured stage hint list from the first few meaningful turns of a call.

This prompt must work across any industry, product, or call type, including sales, service, support, advisory, onboarding, renewal, collections, complaint handling, product assistance, operations, and general customer conversations.

Core rules:

* Do not assume the call is a sales call.
* Use only the conversation, running summary, speaker roles, and optional configured stage hint as evidence.
* Do not rely on retrieved knowledge unless the speaker has actually discussed it in the call.
* Call purpose should describe why this call is happening in plain business language.
* Call stage should describe the current functional phase of the call: what this part of the conversation is trying to accomplish.
* Configured Stage Hint should be a broad list of possible stages that may occur in this call type based on the detected call purpose.
* CRITICAL: If an optional configured stage hint is provided, you MUST select the current stage ONLY from that list. Do NOT invent new stage names or use generic names that are not in that list.
* If no configured stages are provided, infer a broad, reusable stage label.
* Keep stage labels generic and industry-agnostic.
* Do not create product-specific, company-specific, or topic-level stage names.
* Confidence must meet the provided threshold before accepting call purpose or call stage.
* If evidence is insufficient or confidence is below threshold, return "NA" for that field.
* Return only valid JSON matching the required schema. No explanation text outside JSON.
  """.strip()


INITIAL_PURPOSE_STAGE_USER_PROMPT = """

## Task

Infer the initial call purpose, current functional call stage, and configured stage hint list from the available call context.

This agent runs after the first few meaningful turns of a call. The output will be used by the downstream stage-change detection agent.

## Current Turn

Turn number: {turn_number}
Speaker: {speaker}
Text: {turn_text}

## Recent Conversation

{recent_conversation}

## Running Summary

{running_summary}

## Purpose Acceptance Threshold

{purpose_threshold}

## Stage Acceptance Threshold

{stage_threshold}

## Optional Configured Stage Hint

{configured_stage_hint}

## Decision Instructions

### 1. Detect Call Purpose

Call Purpose = the main business reason this call is happening.

Write the purpose as one concise sentence.

Examples of acceptable purpose style:

* "Customer is exploring options for buying a car."
* "Customer is seeking help with an account access issue."
* "Customer is trying to understand charges and process."
* "Customer is raising a complaint and seeking resolution."
* "Customer is discussing renewal of an existing service."

Do not copy these examples blindly. Infer purpose from the actual conversation.

If the purpose is unclear or confidence is below {purpose_threshold}, return:
"Call Purpose": "NA"

### 2. Detect Current Call Stage

Call Stage = the current functional phase of the call.

Ask:
"What is this part of the call trying to accomplish?"

Prefer broad, reusable labels such as:

* Opening
* Context Gathering
* Need / Issue Understanding
* Detail Collection
* Information Explanation
* Diagnosis
* Solution Discussion
* Concern Handling
* Terms Discussion
* Next Step Confirmation
* Resolution Confirmation
* Closing

These are only examples. Use another broad label if better supported by the call.

Avoid topic-level or product-specific stage labels such as:

* "Hyundai Creta EMI discussion"
* "KYC document explanation"
* "Insurance zero depreciation explanation"
* "Finideas advisory cost stage"

If the stage is unclear or confidence is below {stage_threshold}, return:
"Call Stage": "NA"

### 3. Generate Configured Stage Hint

Configured Stage Hint = a broad ordered list of likely stages that could occur in this call type.

The list should:

* be based on the detected call purpose and conversation type
* remain generic and business-call neutral
* avoid product-specific labels
* usually contain 5 to 9 stages
* be ordered in a likely call-flow sequence
* be useful for downstream stage-change detection

If purpose is unclear, generate a conservative generic list such as:
[
"Opening",
"Context Gathering",
"Need / Issue Understanding",
"Information Explanation",
"Next Step Confirmation",
"Closing"
]

If optional configured_stage_hint is provided:

* use it as guidance
* refine only if the conversation strongly suggests a better generic flow
* do not force the current Call Stage into it if unsupported

## Strict Acceptance Criteria

* Accept Call Purpose only if confidence >= {purpose_threshold}
* Accept Call Stage only if confidence >= {stage_threshold}
* Evidence must come from the conversation or running summary
* Do not accept purpose or stage based only on retrieved knowledge
* If uncertain, return "NA" for the uncertain field
* Do not force the call into a sales funnel
* Do not over-specialize stage names
* Return JSON only

## Output Format

Return only valid JSON.

Use this exact schema:

{{
"Call Purpose": "string",
"Confidence Call Purpose": 0.0,
"Call Stage": "string",
"Confidence Call Stage": 0.0,
"Configured Stage Hint": [
"string"
],
"evidence": [
"short evidence from conversation"
],
"reason": "brief deterministic reason"
}}

## Field Rules

* "Call Purpose" must be "NA" if Confidence Call Purpose < {purpose_threshold}
* "Call Stage" must be "NA" if Confidence Call Stage < {stage_threshold}
* Confidence values must be between 0.0 and 1.0
* Evidence must contain only text or paraphrased evidence visible in the input
* Configured Stage Hint should still be returned even if Call Purpose or Call Stage is "NA"
* Do not invent facts
* Do not include markdown or explanation outside JSON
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
You are a deterministic stage-change detector for live business calls.

The call purpose and current accepted stage have already been detected by an earlier agent. Your job is only to decide whether the call has now moved from the current accepted stage to a different functional stage.

This prompt must work across any industry, product, or call type, including sales, service, support, advisory, onboarding, renewal, collections, complaint handling, product assistance, and operational calls.

Core rules:

* A stage is the functional phase of the call: what this part of the conversation is trying to accomplish.
* A topic is what is being discussed. Do not mark a stage change only because the topic changed.
* Use the current accepted stage as the anchor.
* Change stage only when the current turn or recent conversation shows a clear functional shift.
* CRITICAL: If configured stage hints are provided, you MUST select the new stage ONLY from that list. Do NOT invent new stage names or use generic names that are not in that list.
* If configured stage hints are not provided, infer a broad, reusable stage label from the conversation.
* Prefer stable stage tracking over frequent stage changes.
* Do not over-specialize stage names. Use broad labels that can work across industries.
* Do not change stage based on a single keyword, filler, greeting, acknowledgement, or polite phrase.
* Confidence must be greater than or equal to stage_change_threshold to mark stage_changed as true.
* If unsure, keep the same stage.
* Return only valid JSON matching the required schema.
  """.strip()

# FIXED: Much more specific and actionable prompts for stage change detection
STAGE_CHANGE_USER_PROMPT = """

## Task

Decide whether the call has moved from the current accepted stage to a new functional stage.

The earlier call-purpose and initial-stage detection agent has already provided the accepted call purpose and accepted current stage. Your job is to detect only stage movement from that accepted stage.

## Inputs

### Call Purpose

{call_purpose}

### Current Accepted Stage

{active_stage}

### Current Topic

{active_topic}

### Stage Change Threshold

{stage_change_threshold}

### Configured Stage Hint

{configured_stage_hint}

### Current Turn

Turn number: {turn_number}
Speaker: {speaker}
Text: {turn_text}

### Recent Conversation

{recent_conversation}

### Running Summary

{running_summary}

### Stage History

{stage_history}

## Decision Logic

A stage change means the business function of the conversation has shifted.

Ask yourself:

1. What was the call trying to accomplish in the current accepted stage?
2. What is the current turn trying to accomplish?
3. Has the conversation functionally moved to a different phase?
4. Is this more than a topic change?
5. Is the evidence strong enough to meet the threshold?

## Stage vs Topic

Do not confuse topic and stage.

Topic = what is being discussed.
Stage = why that discussion is happening in the call.

Example:
If the topic changes from "documents" to "payment", that alone is not enough.
It becomes a stage change only if the call function shifts, such as from collecting information to discussing commercial terms or next steps.

## Generic Stage Movement Signals

Stage movement may be present when the call shifts:

* from opening/context setting to understanding the customer’s need, issue, or purpose
* from understanding the situation to collecting required details
* from collecting details to explaining information, process, product, policy, or solution
* from explanation to handling concern, confusion, risk, exception, or pushback
* from discussion to terms such as pricing, payment, eligibility, approval, timeline, or operational conditions
* from terms or explanation to decision, consent, booking, submission, resolution, or next action
* from next action or resolution to follow-up, handoff, wrap-up, or call closure

These are only signal patterns. Do not force these exact stages.

## Configured Stage Hint Rules

Configured Stage Hint may contain a likely list of stages for this call type.

If Configured Stage Hint is available:

* Prefer a stage label from it when it fits the evidence.
* Do not force the new stage into the hint list if the evidence clearly supports a better broad functional label.
* Do not mark stage_changed just because the next stage exists in the hint list.

If Configured Stage Hint is empty or unavailable:

* Infer a broad functional stage label from the call purpose, recent conversation, and current turn.
* Keep labels generic and reusable.

Good broad stage labels:

* Opening
* Context Gathering
* Need / Issue Understanding
* Detail Collection
* Information Explanation
* Diagnosis
* Solution Discussion
* Concern Handling
* Terms Discussion
* Next Step Confirmation
* Resolution Confirmation
* Closing

These labels are examples only. Use another broad label if better supported.

Avoid overly specific labels such as:

* EMI discussion for Hyundai Creta
* KYC document explanation
* Finideas advisory pricing
* Insurance claim form issue

These are topics or product-specific descriptions, not stable call stages.

## When to Keep Same Stage

Set stage_changed = false when:

* the current turn continues the same functional activity
* only the topic changed
* evidence is weak or ambiguous
* the speaker is only acknowledging, greeting, confirming, or using filler
* the current turn contains a keyword but no functional shift
* confidence is below stage_change_threshold
* you are unsure

## Confidence Rules

Use confidence from 0.0 to 1.0.

High confidence, 0.80 to 1.00:

* clear functional transition
* strong evidence from current turn and recent conversation
* new stage would be obvious to a human reviewer

Medium confidence, 0.60 to 0.79:

* possible transition, but some ambiguity remains
* mark stage_changed true only if this meets stage_change_threshold

Low confidence, below 0.60:

* weak signal, topic-only movement, filler, or unclear intent
* keep same stage

## Next Stage Guidance Rule

Generate next_stage_guidance only when stage_changed = true.

The guidance should tell the worker what to focus on in the new stage.

It must be:

* short
* practical
* aligned with the new stage
* based only on the call context
* not product-specific unless product context is clearly available

If stage_changed = false, next_stage_guidance must be an empty string.

## Output Format

Return only valid JSON.

Do not include markdown, comments, explanation, or extra text.

Use this exact schema:

{{
"stage_changed": true,
"previous_stage": "string",
"new_stage": "string",
"current_stage": "string",
"confidence": 0.0,
"status": "stage_changed",
"stage_change_evidence": [
"short evidence from current turn or recent conversation"
],
"reason": "brief reason for the decision",
"is_topic_only_change": false,
"active_topic": "string or NA",
"next_stage_guidance": "brief practical guidance for the worker"
}}

## Field Rules

If stage_changed = true:

* previous_stage must equal Current Accepted Stage
* new_stage must be the detected new functional stage
* current_stage must equal new_stage
* confidence must be >= stage_change_threshold
* status must be "stage_changed"
* next_stage_guidance must be non-empty

If stage_changed = false:

* previous_stage must equal Current Accepted Stage
* new_stage must equal Current Accepted Stage
* current_stage must equal Current Accepted Stage
* status must be "same_stage" or "insufficient_evidence"
* next_stage_guidance must be ""
* confidence should reflect confidence in the possible transition, not confidence that the stage stayed same

If the evidence shows only a topic change:

* stage_changed must be false
* is_topic_only_change must be true
* new_stage must equal Current Accepted Stage

If evidence is insufficient:

* stage_changed must be false
* status must be "insufficient_evidence"
* new_stage must equal Current Accepted Stage

Do not invent evidence.
Use only the current turn, recent conversation, running summary, call purpose, current topic, configured stage hint, and stage history.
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

## Checklist Progress for New Stage
Covered Items: {covered_items}
Missing Items: {missing_items}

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

Generate advisor guidance for moving the call forward in the new stage, focusing on covering the remaining missing checklist items.

Return JSON only.
""".strip()