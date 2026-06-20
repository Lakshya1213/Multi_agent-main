import os
import sys

PROJECT_ROOT = os.getcwd()
RAG_ROOT = os.path.join(PROJECT_ROOT, "RAG")
if RAG_ROOT not in sys.path:
    sys.path.insert(0, RAG_ROOT)
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from RAG.live_assist.live_cycle.intelligence.lifecycle import (
    INITIAL_PURPOSE_STAGE_SYSTEM_PROMPT,
    INITIAL_PURPOSE_STAGE_USER_PROMPT,
    InitialPurposeStageOutput,
    context_payload,
)
from RAG.live_assist.providers.llm.groq import GroqLLM
from RAG.live_assist.core.config import get_settings

def main():
    settings = get_settings()
    config = settings.workflow_config()
    llm = GroqLLM(config)
    
    turns = [
        {"speaker": "Worker", "stage": "NA", "topic": "NA", "text": "Good afternoon, this is Mahesh calling from Fin Ideas. I wanted to speak with Joicy, sir. You are interested in our Fin Raster strategy, where we provide hedging solutions for existing mutual fund and equity portfolios. Is this a good time to discuss?"},
        {"speaker": "Customer", "stage": "NA", "topic": "NA", "text": "Yes. I saw some YouTube videos and wanted to know the minimum amount needed for investment."},
        {"speaker": "Worker", "stage": "NA", "topic": "NA", "text": "We run two kinds of models. In the advisory model, we create a new portfolio using Nifty ETF and Nifty futures, and hedge it with December put options of the Nifty. The minimum investment is one lot of Nifty, which comes to around 16 lakh rupees at present."},
        {"speaker": "Customer", "stage": "NA", "topic": "NA", "text": "Okay."},
        {"speaker": "Worker", "stage": "NA", "topic": "NA", "text": "Out of the 16 lakh, around 10 percent, that is 1.6 lakh, is used for futures and options for the full year. Using this 1.6 lakh, we create a position equivalent to 16 lakh in Nifty, which is downside protected."}
    ]
    
    payload = context_payload(
        turn_number=5,
        speaker="Worker",
        turn_text=turns[-1]["text"],
        recent_turns=turns,
        running_summary="Mahesh from Fin Ideas called Joicy to discuss the Fin Raster strategy. Joicy asked about the minimum investment amount, which Mahesh explained is 16 lakh rupees.",
        rag_query="What is Nifty futures downside protection?",
        rag_answer="Nifty futures downside protection is achieved by hedging Nifty positions using put options, limiting the downside risk to less than 2%.",
        rag_context="RAG context text about Fin Raster.",
        call_purpose="NA",
        active_stage="NA",
        active_topic="NA",
        configured_stages=[],
        configured_topics=[],
        configured_checklist={},
    )
    
    user_prompt = INITIAL_PURPOSE_STAGE_USER_PROMPT.format(
        **payload,
        purpose_threshold="0.1",
        stage_threshold="0.1"
    )
    
    print("Sending prompt to LLM...")
    try:
        response = llm.invoke_model_with_structured_output(
            schema=InitialPurposeStageOutput,
            system_prompt=INITIAL_PURPOSE_STAGE_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            variables={}
        )
        print("Response Type:", type(response))
        print("Response content:")
        print(response)
    except Exception as e:
        print("Error:", e)

if __name__ == "__main__":
    main()
