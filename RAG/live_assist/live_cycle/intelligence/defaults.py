from __future__ import annotations

DEFAULT_ROLE = "financial advisory sales representative"
DEFAULT_OBJECTIVE = (
    "Understand the customer's situation, answer product questions from approved "
    "knowledge, cover key suitability topics, and agree clear next steps."
)

DEFAULT_STAGE_ORDER = [
    "Introduction",
    "Client Profile",
    "Awareness",
    "Plan Discussion",
    "Cost",
    "Advisory Services",
    "Closing",
]

DEFAULT_STAGE_OBJECTIVES = {
    "Introduction": "Set context and establish why the call is happening.",
    "Client Profile": "Understand customer portfolio, goals, amount, horizon, and constraints.",
    "Awareness": "Explain concepts the customer needs before choosing a product.",
    "Plan Discussion": "Map suitable plans or products to the customer's situation.",
    "Cost": "Explain fees, brokerage, taxes, and cost objections clearly.",
    "Advisory Services": "Explain ongoing service, support, execution, and communication.",
    "Closing": "Confirm interest, summarize, and agree the next action.",
}

DEFAULT_MUST_COVER_BY_STAGE = {
    "Introduction": [
        "introduced_self",
        "introduced_company",
        "stated_purpose",
        "sebi_disclosure",
        "no_return_promise",
    ],
    "Client Profile": [
        "client_experience",
        "existing_portfolio",
        "investment_amount",
        "investment_horizon",
        "swp_requirement",
        "existing_broker",
    ],
    "Awareness": [
        "nifty_or_index",
        "hedging",
        "downside_protection",
        "risk_reward",
    ],
    "Plan Discussion": [
        "product_name",
        "product_structure",
        "minimum_investment",
        "suitability_explained",
    ],
    "Cost": [
        "advisory_cost",
        "brokerage_cost",
        "tax_implication",
        "hedging_cost",
    ],
    "Advisory Services": [
        "research_support",
        "broker_support",
        "execution_process",
        "communication_channel",
    ],
    "Closing": [
        "next_steps",
        "kyc",
        "followup_meeting",
        "client_commitment",
    ],
}

DEFAULT_QUESTIONS = {
    "introduced_self": "Can you briefly introduce yourself to the client?",
    "introduced_company": "Can you mention that you are calling from Finideas?",
    "stated_purpose": "Can you explain the purpose of this call?",
    "sebi_disclosure": "Can you mention that Finideas is SEBI registered?",
    "no_return_promise": "Can you clarify that returns are not guaranteed?",
    "client_experience": "How many years have you been investing or trading?",
    "existing_portfolio": "What is your current portfolio size?",
    "investment_amount": "How much are you planning to invest?",
    "investment_horizon": "What investment horizon are you comfortable with?",
    "swp_requirement": "Do you need monthly withdrawal or SWP?",
    "existing_broker": "Which broker are you currently using?",
    "nifty_or_index": "Would you like me to explain how index exposure works in this strategy?",
    "hedging": "Would you like me to explain how hedging protects the portfolio?",
    "downside_protection": "Should I explain what happens if the market falls sharply?",
    "risk_reward": "Can I explain the risk and reward trade-off in simple terms?",
    "product_name": "Which plan or product are you most interested in?",
    "product_structure": "Should I explain how this product is structured?",
    "minimum_investment": "Can I walk you through the minimum investment requirement?",
    "suitability_explained": "May I explain why this plan may or may not suit your profile?",
    "advisory_cost": "Should I break down the advisory charges for you?",
    "brokerage_cost": "Would you like me to explain the brokerage and transaction costs?",
    "tax_implication": "Should I explain the broad tax implications?",
    "hedging_cost": "Can I explain the indicative hedging cost?",
    "research_support": "Would you like to understand the research support you will receive?",
    "broker_support": "Should I explain how broker support works?",
    "execution_process": "Can I explain how trades are executed in your own account?",
    "communication_channel": "Should we confirm whether details should be shared by WhatsApp or email?",
    "next_steps": "Would you like me to explain the next steps?",
    "kyc": "Should we proceed with the KYC process?",
    "followup_meeting": "Can we schedule a follow-up discussion?",
    "client_commitment": "Would you like to move ahead with the next step?",
}

