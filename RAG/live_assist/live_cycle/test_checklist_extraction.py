import os
import sys

# Set environment variables before importing any app modules
os.environ["MIN_TURNS_BEFORE_INTELLIGENCE"] = "1"
os.environ["PURPOSE_ACCEPT_THRESHOLD"] = "0.1"
os.environ["INITIAL_STAGE_ACCEPT_THRESHOLD"] = "0.1"
os.environ["TOPIC_ACCEPT_THRESHOLD"] = "0.1"

import asyncio
import json

PROJECT_ROOT = os.getcwd()
RAG_ROOT = os.path.join(PROJECT_ROOT, "RAG")
if RAG_ROOT not in sys.path:
    sys.path.insert(0, RAG_ROOT)
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from RAG.live_assist.live_cycle.service import handle_transcript_turn
from RAG.live_assist.storage.playbook_store import playbook_store

async def main():
    session_id = "test_checklist_session"
    user_id = "user_01"
    
    # 1. Clear call state
    playbook_store.clear_call_state(user_id, session_id)
    
    # 2. Inject initial call state with active_stage="NA" and previous_stage="NA"
    initial_state = {
        "call_purpose": "NA",
        "purpose_status": "not_started",
        "purpose_confidence": 0.0,
        "active_stage": "NA",
        "stage_status": "not_started",
        "stage_confidence": 0.0,
        "current_topic": "NA",
        "topic_status": "not_started",
        "topic_confidence": 0.0,
        "checklist_status_by_stage": {},
        "covered_topics": [],
        "conversation_window": [],
        "intelligence_status": "not_started",
        "last_intelligence_turn": 0,
        "stage_history": [],
        "topic_history": [],
    }
    playbook_store.save_call_state(user_id, session_id, initial_state)
    
    # 3. Process Turn 1: Worker introducing self
    turn_text = "Good afternoon, this is Mahesh calling from Fin Ideas. I wanted to speak with Joicy, sir. You are interested in our Fin Raster strategy, where we provide hedging solutions for existing mutual fund and equity portfolios. Is this a good time to discuss?"
    print(f"Text: {turn_text}")
    
    result = await handle_transcript_turn(
        session_id=session_id,
        speaker="Worker",
        text=turn_text,
        source="test_script"
    )
    
    action_result = result.get("action_result", {})
    metadata = action_result.get("metadata", {})
    checklist = metadata.get("checklist", {})
    
    print("\n--- Results ---")
    print(f"Active Stage: {metadata.get('active_stage')}")
    print(f"Stage Detection Detail: {metadata.get('stage_detection')}")
    print(f"Advisor Stage Guidance (Pitch): {metadata.get('call_driver_guidance')}")
    print(f"Assist Events: {action_result.get('assist_events')}")
    print(f"Checklist Covered Items: {checklist.get('covered_items')}")
    # print(f"Checklist Completion %: {checklist.get('completion_percent')}%")

if __name__ == "__main__":
    asyncio.run(main())
