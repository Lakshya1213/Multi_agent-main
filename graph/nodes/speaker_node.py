import os
import json
from groq import Groq
from dotenv import load_dotenv

load_dotenv()

client = Groq(api_key=os.getenv("GROQ_API_KEY"))


def heuristic_detect_speaker(transcript):
    text = (transcript or "").strip().lower()

    advisor_hints = [
        "good morning",
        "good afternoon",
        "good evening",
        "this is",
        "calling from",
        "wanted to speak",
        "we charge",
        "we advise",
        "our plan",
        "i will share",
    ]

    customer_hints = [
        "i have",
        "i want",
        "i need",
        "my portfolio",
        "my investment",
        "what is",
        "what are",
        "how much",
        "charges",
        "brokerage",
        "risk",
        "returns",
    ]

    advisor_score = sum(1 for hint in advisor_hints if hint in text)
    customer_score = sum(1 for hint in customer_hints if hint in text)

    if customer_score > advisor_score:
        return {
            "speaker": "customer",
            "confidence": 0.6,
            "reason": "Detected customer-like wording using fallback rules",
            "llm_usage": {
                "agent": "speaker_node",
                "llm_calls": 0,
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "total_tokens": 0,
            },
        }

    return {
        "speaker": "advisor",
        "confidence": 0.6,
        "reason": "Detected advisor-like wording or defaulted to advisor using fallback rules",
        "llm_usage": {
            "agent": "speaker_node",
            "llm_calls": 0,
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "total_tokens": 0,
        },
    }


def safe_json_parse(text):
    try:
        return json.loads(text)
    except Exception:
        start = text.find("{")
        end = text.rfind("}") + 1

        if start != -1 and end != -1:
            try:
                return json.loads(text[start:end])
            except Exception:
                pass

    return {
        "speaker": "unknown",
        "confidence": 0.0,
        "reason": "Failed to parse LLM response"
    }


def llm_detect_speaker(transcript, conversation_window=None, raw_speaker=None):
    """
    Detect whether current turn is advisor or customer using LLM.
    """

    conversation_window = conversation_window or []

    recent_context = conversation_window[-6:]

    prompt = f"""
You are a speaker identification agent for a sales call copilot.

Your job:
Detect whether the CURRENT TURN is spoken by:
1. advisor
2. customer
3. unknown

Definitions:

Advisor:
- Represents Finideas
- Explains investment plans
- Explains NIFTY, ETF, hedging, PTC, Bharat Bond, fees, KYC
- Gives suggestions or next steps
- Says things like "we charge", "we advise", "I will share", "our plan"

Customer:
- Asks questions
- Shares personal investment details
- Asks about charges, brokerage, returns, NRI, risk
- Says things like "I have", "I want", "my portfolio", "how much", "what is"

Important:
Do not classify only by keywords.
Understand the role from meaning.

Recent conversation:
{json.dumps(recent_context, indent=2, ensure_ascii=False)}

Current turn:
Raw speaker label from transcript:
{raw_speaker or "not provided"}

Current text:
{transcript}

Return ONLY valid JSON.

JSON format:
{{
  "speaker": "advisor | customer | unknown",
  "confidence": 0.0,
  "reason": "short reason"
}}
"""

    if not os.getenv("GROQ_API_KEY"):
        return heuristic_detect_speaker(transcript)

    try:
        response = client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            temperature=0,
            messages=[
                {"role": "user", "content": prompt}
            ]
        )
    except Exception as exc:
        result = heuristic_detect_speaker(transcript)
        result["reason"] = f"{result['reason']}. LLM speaker detection failed: {type(exc).__name__}: {exc}"
        return result

    result = safe_json_parse(response.choices[0].message.content)

    usage = response.usage

    result["llm_usage"] = {
        "agent": "speaker_node",
        "llm_calls": 1,
        "prompt_tokens": usage.prompt_tokens if usage else 0,
        "completion_tokens": usage.completion_tokens if usage else 0,
        "total_tokens": usage.total_tokens if usage else 0,
    }

    return result


def opposite_speaker(speaker):
    if speaker == "advisor":
        return "customer"
    if speaker == "customer":
        return "advisor"
    return None


def infer_from_raw_speaker_map(raw_speaker, speaker_role_by_raw):
    if not raw_speaker or not speaker_role_by_raw:
        return None

    if raw_speaker in speaker_role_by_raw:
        return {
            "speaker": speaker_role_by_raw[raw_speaker],
            "confidence": 1.0,
            "reason": f"Reused saved role for {raw_speaker}",
            "llm_usage": {
                "agent": "speaker_node",
                "llm_calls": 0,
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "total_tokens": 0,
            },
        }

    known_roles = set(speaker_role_by_raw.values())
    if len(speaker_role_by_raw) == 1 and len(known_roles) == 1:
        known_role = next(iter(known_roles))
        inferred_role = opposite_speaker(known_role)
        if inferred_role:
            return {
                "speaker": inferred_role,
                "confidence": 0.85,
                "reason": (
                    f"Inferred {raw_speaker} as the other participant because "
                    f"{next(iter(speaker_role_by_raw.keys()))} is already {known_role}"
                ),
                "llm_usage": {
                    "agent": "speaker_node",
                    "llm_calls": 0,
                    "prompt_tokens": 0,
                    "completion_tokens": 0,
                    "total_tokens": 0,
                },
            }

    return None


def speaker_node(state):
    """
    LangGraph node:
    1. Detect speaker using LLM
    2. Save speaker in state
    3. Decide route
    """

    provided_speaker = (state.get("speaker") or "").strip().lower()
    raw_speaker = state.get("raw_speaker")
    speaker_role_by_raw = state.get("speaker_role_by_raw", {}) or {}

    if provided_speaker in {"advisor", "customer"}:
        speaker_result = {
            "speaker": provided_speaker,
            "confidence": 1.0,
            "reason": "Speaker was provided in input state",
            "llm_usage": {
                "agent": "speaker_node",
                "llm_calls": 0,
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "total_tokens": 0,
            },
        }
    else:
        transcript = state.get("transcript", "")
        conversation_window = state.get("conversation_window", [])
        speaker_result = infer_from_raw_speaker_map(raw_speaker, speaker_role_by_raw)

        if speaker_result is None:
            speaker_result = llm_detect_speaker(
                transcript=transcript,
                conversation_window=conversation_window,
                raw_speaker=raw_speaker
            )

    detected_speaker = speaker_result.get("speaker", "unknown")

    if detected_speaker not in {"advisor", "customer"}:
        inferred_result = infer_from_raw_speaker_map(raw_speaker, speaker_role_by_raw)
        if inferred_result:
            speaker_result = inferred_result
            detected_speaker = speaker_result["speaker"]
        else:
            detected_speaker = "advisor"
            speaker_result["speaker"] = detected_speaker
            speaker_result["reason"] = (
                f"{speaker_result.get('reason', 'Speaker was unknown')}. "
                "Defaulted to advisor because no raw-speaker mapping was available."
            )

    if raw_speaker and detected_speaker in {"advisor", "customer"}:
        existing_role = speaker_role_by_raw.get(raw_speaker)
        if not existing_role:
            speaker_role_by_raw[raw_speaker] = detected_speaker

    state["speaker"] = detected_speaker
    state["speaker_detection"] = speaker_result
    state["speaker_role_by_raw"] = speaker_role_by_raw
    if raw_speaker:
        state["speaker_detection"]["raw_speaker"] = raw_speaker
        state["speaker_detection"]["speaker_role_by_raw"] = speaker_role_by_raw

    if detected_speaker == "customer":
        state["speaker_route"] = "rag_node"
    else:
        state["speaker_route"] = "stage_node"

    return state
