import json
import os
import re
from pathlib import Path
from groq import Groq
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

# client = Groq(api_key=os.getenv("GROQ_API_KEY"))

API_KEY = os.getenv("LLM_API_KEY") or os.getenv("OPENAI_API_KEY") or ""
BASE_URL = os.getenv("LLM_BASE_URL") or None
client = OpenAI(api_key=API_KEY, base_url=BASE_URL) if API_KEY else None
CONFIG_PATH = Path(__file__).resolve().parents[1] / "configs" / "call_stage_config.json"
with CONFIG_PATH.open("r", encoding="utf-8") as f:
    STAGES = json.load(f)


STAGE_ORDER = {
    "Introduction": 1,
    "Client Profile": 2,
    "Awareness": 3,
    "Plan Discussion": 4,
    "Cost": 5,
    "Advisory Services": 6,
    "Closing": 7
}

MIN_CONFIDENCE_FOR_TRANSITION = 0.70

ENABLE_LLM_STAGE_FALLBACK = os.getenv("STAGE_LLM_FALLBACK", "1") == "1"

FILLER_PHRASES = {
    "okay",
    "ok",
    "hmm",
    "hmm hmm",
    "uh huh",
    "correct",
    "right",
    "yes",
    "no",
    "hello",
    "bye",
    "thank you",
    "thanks",
    "so",
    "and",
    "and through this",
}


FAST_STAGE_KEYWORDS = {
    "Introduction": [
        "calling from", "finideas", "fin ideas", "good afternoon", "good morning",
        "purpose of call", "introduce", "sebi registered"
    ],
    "Client Profile": [
        "portfolio", "investing", "invested", "investment amount", "invest around",
        "experience", "years", "swp", "monthly withdrawal",
        "horizon", "broker", "webinar"
    ],
    "Awareness": [
        "nifty", "etf", "hedging", "hedge", "futures", "downside protection",
        "risk reward", "debt", "synthetic", "market fluctuation", "sip", "swp",
        "how works", "what is"
    ],
    "Plan Discussion": [
        "relax plan", "basic plan", "comfort", "power booster", "marathon",
        "dynamic", "finrakshak", "fgf", "plan suitable", "which plan"
    ],
    "Cost": [
        "cost", "fee", "fees", "brokerage", "advisory charges", "charges",
        "tax", "gst", "how much"
    ],
    "Advisory Services": [
        "research support", "broker support", "api integration", "advisor",
        "support service", "service"
    ],
    "Closing": [
        "kyc", "app download", "next step", "follow up", "schedule meeting",
        "when should we meet", "send link", "start process"
    ],
}


def safe_json_parse(text):
    try:
        start = text.find("{")
        end = text.rfind("}") + 1

        if start == -1 or end == 0:
            raise ValueError("No JSON object found")

        return json.loads(text[start:end])

    except Exception:
        return {
            "stage": "Unknown",
            "confidence": 0.0,
            "stage_scores": {},
            "reason": "Could not parse LLM response",
            "evidence": []
        }


def detect_jump_type(previous_stage, current_stage):
    if not previous_stage:
        return "none"

    if previous_stage not in STAGE_ORDER or current_stage not in STAGE_ORDER:
        return "none"

    previous_position = STAGE_ORDER[previous_stage]
    current_position = STAGE_ORDER[current_stage]

    if current_position > previous_position:
        return "forward"
    elif current_position < previous_position:
        return "backward"
    else:
        return "same"


def is_large_jump(previous_stage, current_stage):
    if not previous_stage:
        return False

    if previous_stage not in STAGE_ORDER or current_stage not in STAGE_ORDER:
        return False

    jump_size = abs(STAGE_ORDER[current_stage] - STAGE_ORDER[previous_stage])
    return jump_size > 1


def add_transition_metadata(result, previous_stage, conversation_window):
    current_stage = result.get("stage", "Unknown")
    confidence = float(result.get("confidence", 0.0))

    stage_changed = False

    if previous_stage and current_stage != previous_stage:
        stage_changed = True

    jump_type = detect_jump_type(previous_stage, current_stage)
    large_jump = is_large_jump(previous_stage, current_stage)

    transition_allowed = True

    if stage_changed and confidence < MIN_CONFIDENCE_FOR_TRANSITION:
        transition_allowed = False

    if jump_type == "backward" and confidence < 0.85:
        transition_allowed = False

    if large_jump and confidence < 0.85:
        transition_allowed = False

    result["previous_stage"] = previous_stage
    result["stage_changed"] = stage_changed
    result["from_stage"] = previous_stage
    result["to_stage"] = current_stage if stage_changed else None
    result["jump_type"] = jump_type
    result["large_jump"] = large_jump
    result["transition_allowed"] = transition_allowed
    result["conversation_window_size"] = len(conversation_window or [])

    return result


def is_customer_sharing_own_profile(transcript, speaker=None):
    lowered = (transcript or "").lower()
    speaker = (speaker or "").strip().lower()
    own_profile_terms = [
        "my portfolio",
        "current portfolio",
        "i have",
        "i currently have",
        "i currently",
        "i hold",
        "i own",
        "i am investing",
        "i have been investing",
        "i can invest",
        "i want to invest",
        "my investment",
        "my horizon",
        "my broker",
        "i use",
        "i prefer",
        "risk appetite",
        "i can take risk",
        "i cannot take risk"
    ]
    profile_detail_terms = [
        "portfolio",
        "experience",
        "years",
        "investment amount",
        "invest around",
        "horizon",
        "broker",
        "risk appetite"
    ]

    speaker_allows_profile = speaker in {"customer", "", "unknown", None}

    return (
        speaker_allows_profile
        and any(term in lowered for term in own_profile_terms)
        and any(term in lowered for term in profile_detail_terms)
    )


def fast_detect_stage(transcript, previous_stage=None, conversation_window=None, speaker=None):
    text = (transcript or "").strip()
    lowered = text.lower()
    speaker = (speaker or "").strip().lower()
    stage_scores = {stage: 0.0 for stage in STAGES.keys()}
    evidence_by_stage = {stage: [] for stage in STAGES.keys()}

    if not lowered:
        stage = previous_stage or "Introduction"
        stage_scores[stage] = 0.55
        return {
            "stage": stage,
            "confidence": 0.55,
            "stage_scores": stage_scores,
            "reason": "Empty transcript, keeping previous stage",
            "evidence": [],
            "llm_usage": {
                "agent": "call_stage_agent",
                "llm_calls": 0,
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "total_tokens": 0
            }
        }

    normalized_filler = re.sub(r"[^a-z0-9 ]+", " ", lowered)
    normalized_filler = re.sub(r"\s+", " ", normalized_filler).strip()
    word_count = len(normalized_filler.split())

    if previous_stage and (
        normalized_filler in FILLER_PHRASES
        or (word_count <= 3 and not re.search(r"\d", normalized_filler))
    ):
        stage_scores[previous_stage] = 0.90
        return {
            "stage": previous_stage,
            "confidence": 0.90,
            "stage_scores": stage_scores,
            "reason": "Short filler turn, keeping previous stage",
            "evidence": [text],
            "llm_usage": {
                "agent": "call_stage_agent",
                "llm_calls": 0,
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "total_tokens": 0
            }
        }

    for stage, keywords in FAST_STAGE_KEYWORDS.items():
        if stage not in stage_scores:
            continue

        score = 0
        for keyword in keywords:
            if keyword in lowered:
                score += 1
                evidence_by_stage[stage].append(keyword)

        stage_scores[stage] = float(score)

    concept_terms = ["nifty", "etf", "hedg", "future", "futures", "put option", "exposure", "index", "equivalent"]
    has_concept_terms = any(term in lowered for term in concept_terms)
    cost_terms = [
        "charge", "charges", "fee", "fees", "cost", "brokerage", "gst", "tax",
        "expense", "expense ratio", "m.e.r", "mer", "annually", "annual fee",
        "advisory fee", "advisory charges"
    ]
    has_cost_terms = any(term in lowered for term in cost_terms)
    is_customer_own_profile = is_customer_sharing_own_profile(text, speaker)

    if has_cost_terms:
        stage_scores["Cost"] += 5
        evidence_by_stage["Cost"].append("cost or fee discussion")
        stage_scores["Awareness"] = max(0.0, stage_scores["Awareness"] - 2)
        stage_scores["Client Profile"] = max(0.0, stage_scores["Client Profile"] - 2)

    if speaker == "advisor" and has_concept_terms:
        stage_scores["Awareness"] += 4
        evidence_by_stage["Awareness"].append("advisor explaining market/product concept")
        stage_scores["Client Profile"] = max(0.0, stage_scores["Client Profile"] - 2)

    if re.search(r"\b\d+\s*(year|years|yr|yrs)\b", lowered) and is_customer_own_profile:
        stage_scores["Client Profile"] += 2
        evidence_by_stage["Client Profile"].append("experience duration")

    if re.search(r"\b\d+(\.\d+)?\s*(lakh|lakhs|crore|cr|lac)\b", lowered) and is_customer_own_profile:
        stage_scores["Client Profile"] += 2
        evidence_by_stage["Client Profile"].append("investment or portfolio amount")

    if "?" in text and any(word in lowered for word in ["what", "how", "explain", "right"]):
        if any(word in lowered for word in ["nifty", "etf", "hedg", "future", "debt", "sip", "swp", "exposure"]):
            stage_scores["Awareness"] += 3
            evidence_by_stage["Awareness"].append("concept clarification question")

    if speaker == "customer" and any(term in lowered for term in ["equivalent", "right", "means", "you make"]):
        if re.search(r"\b\d+(\.\d+)?\s*(lakh|lakhs|crore|cr|lac)\b", lowered):
            stage_scores["Awareness"] += 4
            stage_scores["Client Profile"] = max(0.0, stage_scores["Client Profile"] - 2)
            evidence_by_stage["Awareness"].append("customer clarifying explained exposure")

    if not is_customer_own_profile:
        stage_scores["Client Profile"] = 0.0
        evidence_by_stage["Client Profile"] = []

    best_stage = max(stage_scores, key=stage_scores.get)
    best_score = stage_scores.get(best_stage, 0.0)

    if best_score <= 0:
        return None

    confidence = min(0.95, 0.72 + (best_score * 0.06))
    max_score = max(stage_scores.values()) or 1.0
    normalized_scores = {
        stage: round(min(0.95, score / max_score * confidence), 2)
        for stage, score in stage_scores.items()
    }
    normalized_scores[best_stage] = round(confidence, 2)

    return {
        "stage": best_stage,
        "confidence": round(confidence, 2),
        "stage_scores": normalized_scores,
        "reason": "Fast keyword stage detection",
        "evidence": evidence_by_stage.get(best_stage, [])[:5],
        "llm_usage": {
            "agent": "call_stage_agent",
            "llm_calls": 0,
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "total_tokens": 0
        }
    }


def update_conversation_window(conversation_window, speaker, text, stage=None, max_turns=5):
    if conversation_window is None:
        conversation_window = []

    conversation_window.append({
        "speaker": speaker,
        "stage": stage,
        "text": text
    })

    return conversation_window[-max_turns:]


def detect_stage(transcript, previous_stage=None, conversation_window=None, speaker=None):
    if conversation_window is None:
        conversation_window = []

    fast_result = fast_detect_stage(
        transcript=transcript,
        previous_stage=previous_stage,
        conversation_window=conversation_window,
        speaker=speaker
    )

    if fast_result is not None or not ENABLE_LLM_STAGE_FALLBACK:
        if fast_result is None:
            fast_result = fast_detect_stage(
                transcript="",
                previous_stage=previous_stage or "Introduction",
                conversation_window=conversation_window,
                speaker=speaker
            )
        return add_transition_metadata(fast_result, previous_stage, conversation_window)

    stage_names = list(STAGES.keys())

    prompt = f"""
You are a Finideas sales call stage classifier.

Stages:
{json.dumps(STAGES, indent=2)}

Stage order:
{json.dumps(STAGE_ORDER, indent=2)}

Previous stage:
{previous_stage}

Detected speaker:
{speaker}

Recent conversation context - last 5 turns:
{json.dumps(conversation_window, indent=2)}

Task:
Classify the CURRENT transcript into ONE most likely stage.

Important:
- Use the recent conversation context to understand short or unclear messages.
- But classify mainly based on the current transcript.
- Do not jump stages unless the transcript clearly supports it.
- If current transcript is ambiguous, use previous_stage and recent context.

Rules:
1. Return JSON only.
2. stage must be only one of these:
{stage_names}
3. confidence must be the score of selected stage.
4. stage_scores must contain all stages.
5. Scores should reflect how strongly the transcript belongs to each stage.
6. evidence must contain exact short phrases from current transcript or recent context.
7. Do not add extra text outside JSON.

Return format:
{{
  "stage": "Client Profile",
  "confidence": 0.92,
  "stage_scores": {{
    "Introduction": 0.05,
    "Client Profile": 0.92,
    "Awareness": 0.10,
    "Plan Discussion": 0.15,
    "Cost": 0.02,
    "Advisory Services": 0.01,
    "Closing": 0.01
  }},
  "reason": "Customer is discussing portfolio and investment amount",
  "evidence": [
    "50 lakh portfolio",
    "invest 20 lakh"
  ]
}}

Current transcript:
{transcript}
"""

    if client is None:
        fallback = fast_detect_stage(
            transcript="",
            previous_stage=previous_stage or "Introduction",
            conversation_window=conversation_window,
            speaker=speaker,
        )
        return add_transition_metadata(fallback, previous_stage, conversation_window)

    response = client.chat.completions.create(
        model="gpt-4o-mini",
        temperature=0,
        messages=[
            {"role": "user", "content": prompt}
        ]
    )

    result = safe_json_parse(response.choices[0].message.content)
    
    usage = response.usage

    result["llm_usage"] = {
        "agent": "call_stage_agent",
        "llm_calls": 1,
        "prompt_tokens": usage.prompt_tokens if usage else 0,
        "completion_tokens": usage.completion_tokens if usage else 0,
        "total_tokens": usage.total_tokens if usage else 0
    }

    if result.get("stage") == "Client Profile" and not is_customer_sharing_own_profile(transcript, speaker):
        fallback_stage = previous_stage if previous_stage and previous_stage != "Client Profile" else "Awareness"
        result["stage"] = fallback_stage
        result["confidence"] = min(float(result.get("confidence", 0.0)), 0.85)
        result["reason"] = (
            f"{result.get('reason', '')} Blocked Client Profile because the speaker "
            "is not sharing their own profile details."
        ).strip()
        result["evidence"] = result.get("evidence", []) + [
            "Client Profile requires customer-owned profile details"
        ]
        stage_scores = result.get("stage_scores", {})
        if isinstance(stage_scores, dict):
            stage_scores["Client Profile"] = 0.0
            stage_scores[fallback_stage] = max(float(stage_scores.get(fallback_stage, 0.0)), result["confidence"])
            result["stage_scores"] = stage_scores

    return add_transition_metadata(result, previous_stage, conversation_window)


if __name__ == "__main__":

    previous_stage = None
    conversation_window = []

    examples = [
        {
            "speaker": "advisor",
            "text": "Hello sir, I am calling from Finideas."
        },
        {
            "speaker": "customer",
            "text": "I have been investing in stocks for the last 8 years."
        },
        {
            "speaker": "customer",
            "text": "I currently have a portfolio of around 2 crore rupees."
        },
        {
            "speaker": "customer",
            "text": "I can invest around 25 lakh initially."
        },
        {
            "speaker": "customer",
            "text": "What is NIFTY ETF and how hedging works?"
        },
        {
            "speaker": "advisor",
            "text": "Let me explain the Relax Plan and Basic Plan."
        },
        {
            "speaker": "customer",
            "text": "What are your advisory charges and brokerage?"
        },
        {
            "speaker": "customer",
            "text": "Okay, what is the next step for KYC?"
        }
    ]

    for item in examples:
        transcript = item["text"]
        speaker = item["speaker"]

        print("=" * 70)
        print("Speaker:", speaker)
        print("Transcript:", transcript)

        result = detect_stage(
            transcript=transcript,
            previous_stage=previous_stage,
            conversation_window=conversation_window
        )

        print(json.dumps(result, indent=2))

        if result["transition_allowed"]:
            previous_stage = result["stage"]
        else:
            print("Stage transition blocked due to low confidence or suspicious jump.")

        conversation_window = update_conversation_window(
            conversation_window=conversation_window,
            speaker=speaker,
            text=transcript,
            stage=previous_stage,
            max_turns=5
        )

        print("\nLast 5 conversation turns:")
        print(json.dumps(conversation_window, indent=2))
