from __future__ import annotations

from typing import Any

from live_assist.live_cycle.intelligence.stage import infer_topic, is_filler


def topic_changed(previous_topic: str, current_topic: str) -> bool:
    if not current_topic:
        return False
    if not previous_topic:
        return True
    return previous_topic != current_topic


def build_guidance_events(
    *,
    transcript: str,
    previous_stage: str,
    active_stage: str,
    previous_topic: str,
    checklist_result: dict[str, Any],
    recent_event_types: list[str] | None = None,
) -> dict[str, Any]:
    recent_event_types = recent_event_types or []
    current_topic = infer_topic(transcript)
    changed_topic = topic_changed(previous_topic, current_topic)
    events: list[dict[str, Any]] = []

    if is_filler(transcript):
        return {
            "current_topic": previous_topic or current_topic,
            "topic_changed": False,
            "events": [
                {
                    "type": "silence",
                    "text": "",
                    "confidence": 0.9,
                    "reason": "Filler or acknowledgement; staying quiet.",
                    "metadata": {},
                }
            ],
            "silence_reason": "filler",
        }

    stage_changed = bool(previous_stage and active_stage and previous_stage != active_stage)
    if stage_changed and "call_driver" not in recent_event_types:
        events.append(
            {
                "type": "call_driver",
                "text": (
                    f"The call has moved into {active_stage}. "
                    "Acknowledge the customer, keep the discussion focused, and cover the most important missing item next."
                ),
                "confidence": 0.78,
                "reason": f"Stable phase change from {previous_stage} to {active_stage}.",
                "metadata": {"from_stage": previous_stage, "to_stage": active_stage},
            }
        )

    next_question = checklist_result.get("next_best_question", "")
    if changed_topic and next_question and "next_question" not in recent_event_types:
        events.append(
            {
                "type": "next_question",
                "text": next_question,
                "confidence": 0.74,
                "reason": "Topic changed and a relevant must-cover item is still missing.",
                "metadata": {
                    "topic": current_topic,
                    "next_best_item": checklist_result.get("next_best_item", ""),
                },
            }
        )

    if not events:
        events.append(
            {
                "type": "silence",
                "text": "",
                "confidence": 0.65,
                "reason": "No high-value guidance to add on this turn.",
                "metadata": {},
            }
        )

    return {
        "current_topic": current_topic or previous_topic,
        "topic_changed": changed_topic,
        "events": events,
        "silence_reason": events[0]["reason"] if events and events[0]["type"] == "silence" else "",
    }
