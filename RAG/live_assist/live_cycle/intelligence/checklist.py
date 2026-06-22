from __future__ import annotations

import re
from typing import Any

from pydantic import BaseModel, Field
from live_assist.core.config import get_settings
from live_assist.providers.llm.groq import GroqLLM
from live_assist.live_cycle.intelligence.defaults import (
    DEFAULT_MUST_COVER_BY_STAGE,
    DEFAULT_QUESTIONS,
)


def _add(updates: dict[str, list[str]], item: str, value: str) -> None:
    value = " ".join((value or "").split()).strip(" .,:;-")
    if not value:
        return
    updates.setdefault(item, [])
    if value not in updates[item]:
        updates[item].append(value)


def _amount(text: str) -> str:
    match = re.search(
        r"((?:around|approximately|approx|about)?\s*\d+(?:\.\d+)?\s*(?:lakh|lakhs|crore|cr|lac|rupees|rs))",
        text,
        flags=re.IGNORECASE,
    )
    return match.group(1).strip() if match else ""


def extract_covered_items(stage: str, transcript: str, speaker: str = "") -> dict[str, list[str]]:
    text = transcript or ""
    lowered = text.lower()
    speaker = speaker.lower()
    updates: dict[str, list[str]] = {}

    if stage == "Introduction":
        if any(term in lowered for term in ["this is", "my name", "i am", "i'm", "calling from"]):
            _add(updates, "introduced_self", text)
        if "finideas" in lowered or "fin ideas" in lowered:
            _add(updates, "introduced_company", "Finideas")
        if any(term in lowered for term in ["purpose", "wanted to speak", "calling"]):
            _add(updates, "stated_purpose", text)
        if "sebi" in lowered:
            _add(updates, "sebi_disclosure", text)
        if "guarantee" in lowered:
            _add(updates, "no_return_promise", text)

    if stage == "Client Profile" and speaker in {"customer", ""}:
        if re.search(r"\d+\s*(?:years?|yrs?)", lowered):
            _add(updates, "client_experience", text)
        amount = _amount(text)
        if amount and "portfolio" in lowered:
            _add(updates, "existing_portfolio", amount)
        if amount and any(term in lowered for term in ["invest", "investment", "initially"]):
            _add(updates, "investment_amount", amount)
        if any(term in lowered for term in ["horizon", "long term", "years"]):
            _add(updates, "investment_horizon", text)
        if "swp" in lowered or "withdrawal" in lowered:
            _add(updates, "swp_requirement", text)
        if "broker" in lowered or "zerodha" in lowered or "angel" in lowered or "upstox" in lowered:
            _add(updates, "existing_broker", text)

    if stage == "Awareness":
        if "nifty" in lowered or "index" in lowered or "etf" in lowered:
            _add(updates, "nifty_or_index", text)
        if "hedge" in lowered or "hedging" in lowered:
            _add(updates, "hedging", text)
        if "downside" in lowered or "protection" in lowered:
            _add(updates, "downside_protection", text)
        if "risk" in lowered or "reward" in lowered:
            _add(updates, "risk_reward", text)

    if stage == "Plan Discussion":
        if any(term in lowered for term in ["relax", "basic", "comfort", "power booster", "marathon", "dynamic", "finrakshak", "fgf", "plan"]):
            _add(updates, "product_name", text)
        if any(term in lowered for term in ["structure", "strategy", "allocation"]):
            _add(updates, "product_structure", text)
        if "minimum" in lowered or _amount(text):
            _add(updates, "minimum_investment", text)
        if "suitable" in lowered or "profile" in lowered:
            _add(updates, "suitability_explained", text)

    if stage == "Cost":
        if "advisory" in lowered or "fee" in lowered or "charges" in lowered:
            _add(updates, "advisory_cost", text)
        if "brokerage" in lowered:
            _add(updates, "brokerage_cost", text)
        if "tax" in lowered or "gst" in lowered:
            _add(updates, "tax_implication", text)
        if "hedging" in lowered and "cost" in lowered:
            _add(updates, "hedging_cost", text)

    if stage == "Advisory Services":
        if "research" in lowered:
            _add(updates, "research_support", text)
        if "broker" in lowered:
            _add(updates, "broker_support", text)
        if "execute" in lowered or "execution" in lowered or "trade" in lowered:
            _add(updates, "execution_process", text)
        if "whatsapp" in lowered or "email" in lowered or "mail" in lowered:
            _add(updates, "communication_channel", text)

    if stage == "Closing":
        if "next step" in lowered or "start process" in lowered:
            _add(updates, "next_steps", text)
        if "kyc" in lowered:
            _add(updates, "kyc", text)
        if "follow" in lowered or "meeting" in lowered or "schedule" in lowered:
            _add(updates, "followup_meeting", text)
        if any(term in lowered for term in ["ready", "proceed", "yes", "okay"]):
            _add(updates, "client_commitment", text)

    return updates


def update_checklist(
    *,
    stage: str,
    transcript: str,
    speaker: str = "",
    existing_status: dict[str, list[str]] | None = None,
    must_cover_items: list[str] | None = None,
    checklist_questions: dict[str, str] | None = None,
) -> dict[str, Any]:
    must_cover = must_cover_items or DEFAULT_MUST_COVER_BY_STAGE.get(stage, [])
    status = {item: list((existing_status or {}).get(item, [])) for item in must_cover}

    is_default = stage in DEFAULT_MUST_COVER_BY_STAGE
    if is_default and must_cover_items is not None:
        if set(must_cover_items) != set(DEFAULT_MUST_COVER_BY_STAGE[stage]):
            is_default = False

    if is_default:
        updates = extract_covered_items(stage, transcript, speaker=speaker)
    else:
        try:
            settings = get_settings()
            llm = GroqLLM(settings.workflow_config())

            class ChecklistExtractionOutput(BaseModel):
                covered_items_updates: dict[str, str] = Field(
                    default_factory=dict,
                    description="Keys are covered items, values are exact phrases/sentences from the turn verifying the item is covered."
                )

            system_prompt = (
                "You are an expert sales quality assurance agent analyzing call transcripts.\n"
                f"Analyze the transcript turn and determine if any of the following checklist items for stage '{stage}' are covered:\n"
                f"{must_cover}.\n\n"
                "Return a mapping of covered checklist item keys to the exact phrase/sentence from the transcript that verified it was covered.\n"
                "Only include keys that are present in the provided checklist items and are actually covered."
            )
            user_prompt = f"Transcript turn: {transcript}"

            extracted = llm.invoke_model_with_structured_output(
                schema=ChecklistExtractionOutput,
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                variables={},
            )

            updates = {k: [v] for k, v in extracted.covered_items_updates.items() if k in must_cover and v}
        except Exception:
            updates = {}

    for item, values in updates.items():
        if item not in status:
            status[item] = []
        for value in values:
            if value not in status[item]:
                status[item].append(value)

    covered = [item for item, values in status.items() if values]
    missing = [item for item, values in status.items() if not values]
    next_item = missing[0] if missing else ""
    questions_map = checklist_questions or DEFAULT_QUESTIONS
    return {
        "stage": stage,
        "final_status": status,
        "covered_items": covered,
        "missing_items": missing,
        "next_best_item": next_item,
        "next_best_question": questions_map.get(next_item, "") if next_item else "",
        "completion_percent": round((len(covered) / len(status) * 100), 2) if status else 0.0,
        "updated_status": updates,
        "reason": "Self-contained checklist extraction; no prior context required.",
    }

