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
    {"speaker": "Worker", "text": "Good afternoon! Welcome to CarDekho. My name is Rahul. How can I help you today?"},
    {"speaker": "Customer", "text": "Hi Rahul. I'm planning to buy my first car in the next couple of months, but I'm honestly confused about where to start."},

    {"speaker": "Worker", "text": "That's completely normal. I'd be happy to help. Do you already have a budget in mind?"},
    {"speaker": "Customer", "text": "Around Rs 10-12 lakh. I'll mostly use it in the city, but I also travel on highways once or twice a month."},

    {"speaker": "Worker", "text": "Great. Are there any cars you’ve shortlisted?"},
    {"speaker": "Customer", "text": "I’m considering the Brezza, Nexon, and Venue. Is there a way I can compare all three side by side before making a decision?"},

    {"speaker": "Worker", "text": "Absolutely."},

    {"speaker": "Customer", "text": "I also don’t want to visit multiple showrooms just to understand the cars. Can I actually explore the cars online?"},
    {"speaker": "Worker", "text": "Yes, you can."},

    {"speaker": "Customer", "text": "Can I see the interiors as well? Like the dashboard, seats, and maybe even hear how the engine or horn sounds?"},
    {"speaker": "Worker", "text": "Certainly."},

    {"speaker": "Customer", "text": "That’s helpful. One concern I have is pricing. Dealers often quote one price initially, but later there are so many additional charges. How do I know the actual amount I’ll pay?"},
    {"speaker": "Worker", "text": "Good question."},

    {"speaker": "Customer", "text": "Do your prices include registration, insurance, road tax and everything, or are they just ex-showroom prices?"},
    {"speaker": "Worker", "text": "We can help with that."},

    {"speaker": "Customer", "text": "Suppose I find a better deal from another dealer. Am I required to buy through the dealer connected with CarDekho?"},
    {"speaker": "Worker", "text": "Not at all."},

    {"speaker": "Customer", "text": "I also have an old WagonR which I want to sell before buying the new car."},
    {"speaker": "Worker", "text": "Sure."},

    {"speaker": "Customer", "text": "Do you purchase used cars yourselves, or do you connect me with buyers?"},
    {"speaker": "Worker", "text": "We have options for that."},

    {"speaker": "Customer", "text": "How do I know whether I’m getting the right value for my old car? I don’t want someone to underpay me."},
    {"speaker": "Worker", "text": "That’s understandable."},

    {"speaker": "Customer", "text": "What factors are actually considered while calculating my car’s value?"},
    {"speaker": "Worker", "text": "Several factors are considered."},

    {"speaker": "Customer", "text": "Depending on the resale value, I may still need a loan for the remaining amount."},
    {"speaker": "Worker", "text": "We can definitely assist."},

    {"speaker": "Customer", "text": "Is the loan application completely online, or will I have to visit a bank branch?"},
    {"speaker": "Worker", "text": "Mostly online."}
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
