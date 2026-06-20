from __future__ import annotations

import re
from typing import Any

from live_assist.live_cycle.intelligence.defaults import DEFAULT_STAGE_ORDER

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
}

STAGE_KEYWORDS = {
    "Introduction": [
        "calling from",
        "good morning",
        "good afternoon",
        "purpose of call",
        "introduce",
        "sebi",
        "finideas",
    ],
    "Client Profile": [
        "portfolio",
        "investing",
        "investment amount",
        "invest around",
        "experience",
        "years",
        "monthly withdrawal",
        "horizon",
        "broker",
    ],
    "Awareness": [
        "nifty",
        "etf",
        "hedge",
        "hedging",
        "futures",
        "downside",
        "risk reward",
        "synthetic",
        "how works",
        "what is",
    ],
    "Plan Discussion": [
        "relax",
        "basic",
        "comfort",
        "power booster",
        "marathon",
        "dynamic",
        "finrakshak",
        "fgf",
        "plan",
        "suitable",
    ],
    "Cost": [
        "cost",
        "fee",
        "fees",
        "brokerage",
        "advisory charges",
        "charges",
        "tax",
        "gst",
    ],
    "Advisory Services": [
        "research support",
        "broker support",
        "api",
        "advisor",
        "support",
        "service",
        "execute",
        "portal",
    ],
    "Closing": [
        "kyc",
        "next step",
        "follow up",
        "schedule",
        "send link",
        "start process",
        "proceed",
    ],
}


def normalize_text(text: str) -> str:
    lowered = (text or "").lower()
    lowered = re.sub(r"[^a-z0-9?% ]+", " ", lowered)
    return re.sub(r"\s+", " ", lowered).strip()


def is_filler(text: str) -> bool:
    normalized = normalize_text(text)
    if not normalized:
        return True
    word_count = len(normalized.split())
    return normalized in FILLER_PHRASES or (word_count <= 3 and not re.search(r"\d", normalized))


def _stage_order(stages: list[str]) -> dict[str, int]:
    return {stage: index for index, stage in enumerate(stages)}


def _transition_allowed(
    previous_stage: str,
    detected_stage: str,
    confidence: float,
    stages: list[str],
) -> bool:
    if not previous_stage or previous_stage == detected_stage:
        return True
    order = _stage_order(stages)
    previous_index = order.get(previous_stage)
    detected_index = order.get(detected_stage)
    if previous_index is None or detected_index is None:
        return confidence >= 0.85
    jump = abs(detected_index - previous_index)
    if detected_index < previous_index:
        return confidence >= 0.85
    if jump > 1:
        return confidence >= 0.85
    return confidence >= 0.72


def detect_stage(
    *,
    transcript: str,
    speaker: str = "",
    previous_stage: str = "",
    conversation_window: list[dict[str, Any]] | None = None,
    configured_stages: list[str] | None = None,
) -> dict[str, Any]:
    stages = configured_stages or DEFAULT_STAGE_ORDER
    conversation_window = conversation_window or []
    normalized = normalize_text(transcript)

    if is_filler(transcript):
        stage = previous_stage or (stages[0] if stages else "")
        return {
            "stage": stage,
            "confidence": 0.9 if previous_stage else 0.55,
            "stage_changed": False,
            "transition_allowed": False if previous_stage else True,
            "reason": "Filler or empty turn; keeping existing stage.",
            "evidence": [],
            "source": "cold_start_filler_gate",
        }

    scores = {stage: 0.0 for stage in stages}
    evidence: dict[str, list[str]] = {stage: [] for stage in stages}
    for stage in stages:
        for keyword in STAGE_KEYWORDS.get(stage, []):
            if keyword in normalized:
                scores[stage] = scores.get(stage, 0.0) + 1.0
                evidence.setdefault(stage, []).append(keyword)

    if speaker.lower() == "customer" and any(term in normalized for term in ["my ", "i have", "i want", "i can invest"]):
        if "Client Profile" in scores and any(term in normalized for term in ["portfolio", "invest", "horizon", "broker", "risk"]):
            scores["Client Profile"] += 2.0
            evidence["Client Profile"].append("customer profile detail")

    if any(term in normalized for term in ["cost", "fees", "charges", "brokerage", "gst"]):
        if "Cost" in scores:
            scores["Cost"] += 3.0
            evidence["Cost"].append("cost discussion")

    detected_stage = max(scores, key=scores.get) if scores else ""
    best_score = scores.get(detected_stage, 0.0)
    if best_score <= 0:
        detected_stage = previous_stage or (stages[0] if stages else "Introduction")
        confidence = 0.55 if not previous_stage else 0.68
        reason = "No clear stage evidence; using previous or default stage."
    else:
        confidence = min(0.95, 0.66 + best_score * 0.08)
        reason = "Keyword and role based stage evidence."

    allowed = _transition_allowed(previous_stage, detected_stage, confidence, stages)
    active_stage = detected_stage if allowed else previous_stage or detected_stage
    return {
        "stage": active_stage,
        "detected_stage": detected_stage,
        "confidence": round(confidence, 2),
        "stage_scores": {stage: round(score, 2) for stage, score in scores.items()},
        "stage_changed": bool(previous_stage and active_stage != previous_stage),
        "transition_allowed": allowed,
        "reason": reason,
        "evidence": evidence.get(detected_stage, [])[:5],
        "conversation_window_size": len(conversation_window),
        "source": "self_contained_stage_detector",
    }


def infer_topic(text: str) -> str:
    normalized = normalize_text(text)
    topic_terms = [
        ("cost", ["cost", "fee", "fees", "charge", "charges", "brokerage", "gst", "tax"]),
        ("hedging", ["hedge", "hedging", "put option", "downside", "protection"]),
        ("portfolio", ["portfolio", "investment amount", "invest", "horizon", "broker"]),
        ("plan", ["relax", "basic", "comfort", "power booster", "marathon", "dynamic", "plan"]),
        ("closing", ["kyc", "next step", "follow up", "proceed", "schedule"]),
    ]
    for topic, terms in topic_terms:
        if any(term in normalized for term in terms):
            return topic
    words = [word for word in normalized.split() if len(word) > 3]
    return " ".join(words[:4]) if words else ""

