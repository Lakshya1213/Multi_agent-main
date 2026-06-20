import asyncio
import os
import sys
import json
from unittest import result

# Setup sys.path to include RAG
PROJECT_ROOT = os.getcwd()
RAG_ROOT = os.path.join(PROJECT_ROOT, "RAG")
if RAG_ROOT not in sys.path:
    sys.path.insert(0, RAG_ROOT)
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from RAG.live_assist.live_cycle.service import handle_transcript_turn
from RAG.live_assist.storage.playbook_store import playbook_store
from RAG.live_assist.core.config import get_settings

async def main():
    settings = get_settings()
    session_id = "test_script_session"
    user_id = settings.live_feedback_user_id
    
    # Reset call state and playbook suggestions
    playbook_store.clear_call_state(user_id, session_id)
    
    turns = [
        {"speaker": "Worker", "text": "Good afternoon, this is Mahesh calling from Fin Ideas. I wanted to speak with Joicy, sir. You are interested in our Fin Raster strategy, where we provide hedging solutions for existing mutual fund and equity portfolios. Is this a good time to discuss?"},
        {"speaker": "Customer", "text": "Yes. I saw some YouTube videos and wanted to know the minimum amount needed for investment."},
        {"speaker": "Worker", "text": "We run two kinds of models. In the advisory model, we create a new portfolio using Nifty ETF and Nifty futures, and hedge it with December put options of the Nifty. The minimum investment is one lot of Nifty, which comes to around 16 lakh rupees at present."},
        {"speaker": "Customer", "text": "Okay."},
        {"speaker": "Worker", "text": "Out of the 16 lakh, around 10 percent, that is 1.6 lakh, is used for futures and options for the full year. Using this 1.6 lakh, we create a position equivalent to 16 lakh in Nifty, which is downside protected."}
    ]
    
    for i, turn in enumerate(turns, start=1):
        print(f"\n--- Processing Turn {i}: {turn['speaker']} ---")
        print(f"Text: {turn['text']}")
        result = await handle_transcript_turn(
            session_id=session_id,
            speaker=turn['speaker'],
            text=turn['text'],
            source="test_script"
        )
        action_result = result.get("action_result", {})
        metadata = action_result.get("metadata", {})
        active_stage = metadata.get("active_stage")
        checklist = metadata.get("checklist", {})
        call_driver_guidance = metadata.get("call_driver_guidance")
        
        print(f"Active Stage: {active_stage}")
        print(f"Checklist Covered Items: {checklist.get('covered_items')}")
        # print(f"Checklist Completion %: {checklist.get('completion_percent')}%")
        print(f"What Advisor Should Ask Next: {metadata.get('next_question')}")
# FIXED
        print(f"Turn Count: {result.get('action_result', {}).get('metadata', {}).get('conversation_turn_count')}")       
        print(f"Intelligence Status: {metadata.get('intelligence_status')}")
        if call_driver_guidance:
            print(f"Advisor Stage Guidance (Pitch): {call_driver_guidance}")

if __name__ == "__main__":
    asyncio.run(main())
