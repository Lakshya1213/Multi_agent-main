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

CONFIG_PATH = Path(__file__).resolve().parents[1] / "configs" / "checklist_config.json"
with CONFIG_PATH.open("r", encoding="utf-8") as f:
    CHECKLISTS = json.load(f)

ENABLE_LLM_CHECKLIST_FALLBACK = os.getenv("CHECKLIST_LLM_FALLBACK", "0") == "1"

CHECKLIST_QUESTIONS = {
    "introduced_self": "Can you introduce yourself to the client?",
    "introduced_company": "Can you mention that you are calling from Finideas?",
    "stated_purpose": "Can you explain the purpose of this call?",
    "sebi_disclosure": "Can you mention that Finideas is SEBI registered?",
    "no_return_promise": "Can you clarify that returns are not guaranteed?",
    "client_experience": "How many years have you been investing or trading?",
    "webinar_awareness": "Have you attended our webinar or watched our videos?",
    "existing_portfolio": "What is your current portfolio size?",
    "preferred_plan": "Which plan are you interested in?",
    "investment_amount": "How much amount are you planning to invest?",
    "investment_type": "Do you prefer a one-time investment or SIP?",
    "swp_requirement": "Do you need monthly withdrawal or SWP?",
    "investment_horizon": "What investment horizon are you comfortable with?",
    "debt_preference": "Do you prefer any debt instrument?",
    "existing_broker": "Which broker are you currently using?",
    "annual_cost": "Can you explain the annual cost?",
    "advisory_cost": "Can you explain the advisory charges?",
    "one_time_cost": "Can you explain any one-time cost?",
    "sip_cost": "Can you explain the SIP cost?",
    "net_cost": "Can you explain the net cost?",
    "hedging_cost": "Can you explain the hedging cost?",
    "forwarding_cost": "Can you explain the forwarding cost?",
    "brokerage_cost": "Can you explain the brokerage cost?",
    "tax_implication": "Can you explain the tax implication?",
    "next_steps": "Can you explain the next step?",
    "kyc": "Can you explain the KYC process?",
    "app_download": "Can you guide the client to download the app?",
    "followup_meeting": "Can you schedule a follow-up meeting?",
    "research_support": "Can you explain the research support?",
    "broker_support": "Can you explain broker support?",
    "api_integration": "Can you explain API integration support?",
    "advisor_support": "Can you explain how advisor support will work?",
    "execution_process": "Can you explain how the client should execute trades?",
    "portal_access": "Can you explain the portal or platform access?",
    "communication_channel": "Can you confirm whether details will be shared by WhatsApp or email?",
    "nri_support": "Can you explain whether this is available for NRI or OCI clients?",
    "product_name": "Can you explain the product or plan name?",
    "product_structure": "Can you explain the product structure?",
    "minimum_investment": "Can you explain the minimum investment?",
    "allocation_structure": "Can you explain the allocation structure?",
    "trading_account_requirement": "Can you explain the trading account requirement?",
    "outside_investment_requirement": "Can you explain the outside investment requirement?",
    "suitability_explained": "Can you explain why this plan is suitable?",
}

GENERIC_STOPWORDS = {
    "a", "an", "and", "are", "as", "be", "before", "captured", "checked",
    "client", "discussed", "disclosed", "explained", "for", "in", "is", "item",
    "linked", "of", "or", "positioned", "preference", "seller", "stated",
    "the", "to", "with"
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
            "stage": "",
            "updated_status": {},
            "covered_items": [],
            "missing_items": [],
            "next_best_question": "",
            "reason": "Could not parse LLM response"
        }


def normalize_status(stage_checklist, current_status):
    status = {}

    for item in stage_checklist.keys():
        value = current_status.get(item, [])

        if isinstance(value, list):
            status[item] = value
        elif value:
            status[item] = [value]
        else:
            status[item] = []

    return status


def calculate_progress(status):
    total = len(status)

    if total == 0:
        return 0.0

    covered = sum(1 for value in status.values() if len(value) > 0)

    return round(covered / total, 2)


def add_value(updates, item, value):
    value = (value or "").strip(" .,:;-")
    if not value:
        return

    updates.setdefault(item, [])
    if value not in updates[item]:
        updates[item].append(value)


def find_amount_phrase(text):
    match = re.search(
        r"((?:around|approximately|approx|nearly|about)?\s*\d+(?:\.\d+)?\s*(?:lakh|lakhs|crore|cr|lac|rupees|rs))",
        text,
        flags=re.IGNORECASE
    )
    return match.group(1).strip() if match else ""


def config_terms(item, description):
    source = f"{item.replace('_', ' ')} {description or ''}".lower()
    words = re.findall(r"[a-z0-9]+", source)
    terms = []

    for word in words:
        if len(word) < 3 or word in GENERIC_STOPWORDS:
            continue
        if word not in terms:
            terms.append(word)

    return terms


def apply_config_keyword_updates(stage, transcript, updates):
    text = transcript or ""
    lowered = text.lower()
    stage_checklist = CHECKLISTS.get(stage, {})

    for item, description in stage_checklist.items():
        if item in updates:
            continue

        terms = config_terms(item, description)
        if not terms:
            continue

        matched_terms = [term for term in terms if term in lowered]
        if len(matched_terms) >= 2:
            add_value(updates, item, text)

    return updates


def fast_extract_checklist(stage, transcript, speaker=None):
    text = transcript or ""
    lowered = text.lower()
    speaker = (speaker or "").strip().lower()
    updates = {}

    if stage == "Client Profile" and speaker and speaker != "customer":
        return updates

    if stage == "Introduction":
        if any(term in lowered for term in ["this is", "my name", "i am", "i'm", "calling from"]):
            add_value(updates, "introduced_self", text)
        if "finideas" in lowered or "fin ideas" in lowered:
            add_value(updates, "introduced_company", "Finideas")
        if "purpose" in lowered or "wanted to speak" in lowered or "calling" in lowered:
            add_value(updates, "stated_purpose", text)
        if "sebi" in lowered:
            add_value(updates, "sebi_disclosure", text)
        if "guarantee" in lowered or "guaranteed" in lowered:
            add_value(updates, "no_return_promise", text)

    elif stage == "Client Profile":
        experience = re.search(r"(\d+\s*(?:years?|yrs?)\b[^.?,]*)", text, flags=re.IGNORECASE)
        if experience and any(term in lowered for term in ["invest", "trading", "stocks", "market"]):
            add_value(updates, "client_experience", experience.group(1))

        if "webinar" in lowered or "video" in lowered:
            add_value(updates, "webinar_awareness", text)

        amount = find_amount_phrase(text)
        if amount and "portfolio" in lowered:
            add_value(updates, "existing_portfolio", amount)
        elif amount and any(term in lowered for term in ["invest", "investment", "initially"]):
            add_value(updates, "investment_amount", amount)

        if any(term in lowered for term in ["relax", "basic", "comfort", "power booster", "marathon", "dynamic", "finrakshak", "fgf"]):
            add_value(updates, "preferred_plan", text)
        if "sip" in lowered or "monthly invest" in lowered:
            add_value(updates, "investment_type", text)
        if "swp" in lowered or "monthly withdrawal" in lowered or "withdrawal" in lowered:
            add_value(updates, "swp_requirement", text)
        if any(term in lowered for term in ["horizon", "long term", "for next"]):
            add_value(updates, "investment_horizon", text)
        if any(term in lowered for term in ["debt", "bond", "bharat bond", "gold"]):
            add_value(updates, "debt_preference", text)
        if "broker" in lowered or "zerodha" in lowered or "angel" in lowered or "upstox" in lowered:
            add_value(updates, "existing_broker", text)

    elif stage == "Awareness":
        awareness_terms = {
            "nifty": ["nifty"],
            "nifty_etf": ["nifty etf", "etf"],
            "debt": ["debt", "bond"],
            "downside_protection": ["downside", "protection"],
            "hedging": ["hedging", "hedge"],
            "futures": ["futures", "future"],
            "synthetic_futures": ["synthetic"],
            "risk_reward": ["risk reward", "risk/reward"],
            "market_fluctuation": ["fluctuation", "volatility"],
            "interest_arbitrage": ["interest arbitrage", "arbitrage"],
            "sip": ["sip"],
            "swp": ["swp"]
        }
        for item, terms in awareness_terms.items():
            if any(term in lowered for term in terms):
                add_value(updates, item, text)

    elif stage == "Plan Discussion":
        plan_terms = ["relax", "basic", "comfort", "power booster", "marathon", "dynamic", "finrakshak", "fgf", "plan"]
        if any(term in lowered for term in plan_terms):
            add_value(updates, "product_name", text)
        if any(term in lowered for term in ["structure", "strategy", "wealth creation"]):
            add_value(updates, "product_structure", text)
        if any(term in lowered for term in ["minimum investment", "minimum", "lakh", "crore"]):
            add_value(updates, "minimum_investment", text)
        if any(term in lowered for term in ["allocation", "90%", "10%", "30%", "70%", "fixed income", "f&o", "bond"]):
            add_value(updates, "allocation_structure", text)
        if any(term in lowered for term in ["trading account", "demat", "execute", "trade"]):
            add_value(updates, "trading_account_requirement", text)
        if any(term in lowered for term in ["outside", "remaining", "fixed income", "bond", "ptc"]):
            add_value(updates, "outside_investment_requirement", text)
        if "sip" in lowered:
            add_value(updates, "sip_requirement", text)
        if "swp" in lowered or "withdraw" in lowered:
            add_value(updates, "swp_availability", text)
            add_value(updates, "withdrawal_explained", text)
        if any(term in lowered for term in ["horizon", "5 year", "10 year", "long term"]):
            add_value(updates, "investment_horizon", text)
        if any(term in lowered for term in ["risk", "downside", "hedge", "hedging"]):
            add_value(updates, "risk_explained", text)
        if any(term in lowered for term in ["suitable", "suitability", "for you", "profile"]):
            add_value(updates, "suitability_explained", text)
        if any(term in lowered for term in ["compare", "comparison", "which plan"]):
            add_value(updates, "product_comparison", text)
        if any(term in lowered for term in ["clarity", "understand", "okay", "correct"]):
            add_value(updates, "plan_clarity", text)

    elif stage == "Cost":
        if "annual" in lowered or "yearly" in lowered:
            add_value(updates, "annual_cost", text)
        if "advisory" in lowered or "charges" in lowered or "fee" in lowered or "fees" in lowered:
            add_value(updates, "advisory_cost", text)
        if "one time" in lowered or "one-time" in lowered:
            add_value(updates, "one_time_cost", text)
        if "sip" in lowered:
            add_value(updates, "sip_cost", text)
        if "net cost" in lowered:
            add_value(updates, "net_cost", text)
        if "hedging cost" in lowered or ("hedging" in lowered and "cost" in lowered):
            add_value(updates, "hedging_cost", text)
        if "forwarding" in lowered:
            add_value(updates, "forwarding_cost", text)
        if "brokerage" in lowered:
            add_value(updates, "brokerage_cost", text)
        if "tax" in lowered or "gst" in lowered:
            add_value(updates, "tax_implication", text)
        if any(term in lowered for term in ["cost", "fee", "fees", "charges", "expense", "ratio"]):
            add_value(updates, "cost_explained", text)
        if any(term in lowered for term in ["too high", "expensive", "costly", "objection"]):
            add_value(updates, "cost_objection", text)

    elif stage == "Advisory Services":
        if any(term in lowered for term in ["research", "recommendation", "advise", "advice"]):
            add_value(updates, "research_support", text)
        if "broker" in lowered:
            add_value(updates, "broker_support", text)
        if "api" in lowered:
            add_value(updates, "api_integration", text)
        if any(term in lowered for term in ["advisor", "advisory", "support"]):
            add_value(updates, "advisor_support", text)
        if any(term in lowered for term in ["execute", "execution", "trade", "trading account"]):
            add_value(updates, "execution_process", text)
        if any(term in lowered for term in ["portal", "platform", "app"]):
            add_value(updates, "portal_access", text)
        if any(term in lowered for term in ["whatsapp", "email", "mail"]):
            add_value(updates, "communication_channel", text)
        if any(term in lowered for term in ["nri", "oci", "nro", "us", "canada"]):
            add_value(updates, "nri_support", text)
        if "sip" in lowered:
            add_value(updates, "sip_objection", text)
        if any(term in lowered for term in ["lock", "lockin", "lock-in"]):
            add_value(updates, "lockin_objection", text)
        if "risk" in lowered:
            add_value(updates, "risk_objection", text)
        if "collateral" in lowered:
            add_value(updates, "collateral_objection", text)
        if any(term in lowered for term in ["market timing", "timing"]):
            add_value(updates, "market_timing_objection", text)
        if any(term in lowered for term in ["withdraw", "withdrawal"]):
            add_value(updates, "withdrawal_objection", text)

    elif stage == "Closing":
        if "next step" in lowered or "next steps" in lowered or "start process" in lowered:
            add_value(updates, "next_steps", text)
        if "kyc" in lowered:
            add_value(updates, "kyc", text)
        if "app" in lowered or "download" in lowered:
            add_value(updates, "app_download", text)
        if "webinar" in lowered:
            add_value(updates, "webinar", text)
        if "follow" in lowered or "meeting" in lowered or "schedule" in lowered:
            add_value(updates, "followup_meeting", text)
        if "fund" in lowered:
            add_value(updates, "fund_initiation", text)
        if "yes" in lowered or "okay" in lowered or "ready" in lowered:
            add_value(updates, "client_commitment", text)
        if any(term in lowered for term in ["budget", "fit"]):
            add_value(updates, "budget_match", text)
        if any(term in lowered for term in ["urgent", "urgency", "soon"]):
            add_value(updates, "urgency", text)
        if any(term in lowered for term in ["purpose", "goal"]):
            add_value(updates, "purpose_match", text)
        if any(term in lowered for term in ["timeline", "when", "date"]):
            add_value(updates, "timeline", text)
        if any(term in lowered for term in ["ready", "proceed", "next action", "start"]):
            add_value(updates, "next_action_readiness", text)

    return apply_config_keyword_updates(stage, transcript, updates)


def build_checklist_result(stage, normalized_status, updated_status, reason, llm_calls=0):
    final_status = normalized_status.copy()

    for item, values in updated_status.items():
        if item not in final_status:
            continue

        if not isinstance(values, list):
            values = [values]

        for value in values:
            if value and value not in final_status[item]:
                final_status[item].append(value)

    covered_items = [
        item for item, values in final_status.items()
        if len(values) > 0
    ]

    missing_items = [
        item for item, values in final_status.items()
        if len(values) == 0
    ]

    completion_score = calculate_progress(final_status)
    next_best_question = ""
    if missing_items:
        missing_item = missing_items[0]
        description = CHECKLISTS.get(stage, {}).get(missing_item, "")
        next_best_question = CHECKLIST_QUESTIONS.get(
            missing_item,
            f"Can you cover this checklist topic: {description or missing_item.replace('_', ' ')}?"
        )

    return {
        "stage": stage,
        "updated_status": updated_status,
        "covered_items": covered_items,
        "missing_items": missing_items,
        "next_best_question": next_best_question,
        "reason": reason,
        "llm_usage": {
            "agent": "checklist_agent",
            "llm_calls": llm_calls,
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "total_tokens": 0
        },
        "final_status": final_status,
        "completion_score": completion_score,
        "completion_percent": round(completion_score * 100, 2)
    }


def question_for_checklist_item(stage, item):
    description = CHECKLISTS.get(stage, {}).get(item, "")
    return CHECKLIST_QUESTIONS.get(
        item,
        f"Can you cover this checklist topic: {description or item.replace('_', ' ')}?"
    )


def checklist_agent(stage, transcript, current_status=None, speaker=None):
    if current_status is None:
        current_status = {}

    stage_checklist = CHECKLISTS.get(stage, {})
    normalized_status = normalize_status(stage_checklist, current_status)
    fast_updates = fast_extract_checklist(stage, transcript, speaker=speaker)

    if fast_updates or not ENABLE_LLM_CHECKLIST_FALLBACK:
        return build_checklist_result(
            stage=stage,
            normalized_status=normalized_status,
            updated_status=fast_updates,
            reason="Fast checklist extraction from transcript",
            llm_calls=0
        )

    prompt = f"""
You are a Finideas Checklist Agent.

Your job:
1. Read the transcript.
2. Check which checklist items are covered.
3. Extract actual values from the transcript.
4. Update checklist status.
5. Find missing items.
6. Suggest ONE next best question for seller.

Important rules:
1. Return JSON only.
2. updated_status must store actual extracted text/value, not true/false.
3. Use exact checklist item names only.
4. Do not remove old values from current checklist status.
5. If nothing is found for an item, do not include that item in updated_status.
6. covered_items means items that have at least one value after update.
7. missing_items means items that still have empty list after update.
8. next_best_question should ask only about the most important missing item.
9. Do not repeat questions whose values are already present in current checklist status.

Example:
If transcript says: "I can invest around 25 lakh initially"
Return:
"updated_status": {{
  "investment_amount": ["25 lakh initially"]
}}

Stage:
{stage}

Checklist for this stage:
{json.dumps(stage_checklist, indent=2)}

Current checklist status:
{json.dumps(normalized_status, indent=2)}

Transcript:
{transcript}

Return JSON only in this format:
{{
  "stage": "{stage}",
  "updated_status": {{
    "item_name": ["actual value found in transcript"]
  }},
  "covered_items": [],
  "missing_items": [],
  "next_best_question": "",
  "reason": ""
}}
"""

    if client is None:
        return build_checklist_result(
            stage=stage,
            normalized_status=normalized_status,
            updated_status={},
            reason="LLM checklist fallback unavailable because no API key is configured",
            llm_calls=0,
        )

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
        "agent": "checklist_agent",
        "llm_calls": 1,
        "prompt_tokens": usage.prompt_tokens if usage else 0,
        "completion_tokens": usage.completion_tokens if usage else 0,
        "total_tokens": usage.total_tokens if usage else 0
    }

    updated_status = result.get("updated_status", {})
    final_status = normalized_status.copy()

    for item, values in updated_status.items():
        if item not in final_status:
            continue

        if not isinstance(values, list):
            values = [values]

        for value in values:
            if value and value not in final_status[item]:
                final_status[item].append(value)

    covered_items = [
        item for item, values in final_status.items()
        if len(values) > 0
    ]

    missing_items = [
        item for item, values in final_status.items()
        if len(values) == 0
    ]

    completion_score = calculate_progress(final_status)

    result["stage"] = stage
    result["final_status"] = final_status
    result["covered_items"] = covered_items
    result["missing_items"] = missing_items
    result["completion_score"] = completion_score
    result["completion_percent"] = round(completion_score * 100, 2)

    return result


if __name__ == "__main__":
    stage = "Client Profile"

    current_status = {
        "client_experience": [],
        "webinar_awareness": [],
        "existing_portfolio": [],
        "preferred_plan": [],
        "investment_amount": [],
        "investment_type": [],
        "swp_requirement": [],
        "investment_horizon": [],
        "debt_preference": [],
        "existing_broker": []
    }

    examples = [
        "I have been investing in stocks for the last 8 years.",
        "I attended your webinar yesterday.",
        "I have around 50 lakh portfolio.",
        "I can invest around 20 lakh.",
        "I want monthly withdrawal also.",
        "My horizon is around 10 years."
    ]

    for transcript in examples:
        print("=" * 70)
        print("Transcript:", transcript)

        result = checklist_agent(
            stage=stage,
            transcript=transcript,
            current_status=current_status
        )

        print(json.dumps(result, indent=2))

        current_status = result["final_status"]
