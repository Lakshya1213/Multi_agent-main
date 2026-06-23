import os
import sys

# Set environment variables before importing any app modules
os.environ["MIN_TURNS_BEFORE_INTELLIGENCE"] = "1"
os.environ["PURPOSE_ACCEPT_THRESHOLD"] = "0.1"
os.environ["INITIAL_STAGE_ACCEPT_THRESHOLD"] = "0.1"
os.environ["TOPIC_ACCEPT_THRESHOLD"] = "0.1"
os.environ["TOPIC_CHANGE_THRESHOLD"] = "0.1"
os.environ["STAGE_CHANGE_THRESHOLD"] = "0.1"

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
from RAG.live_assist.storage.context_store import context_store

async def main():
    session_id = "test_sequential_env_session"
    user_id = "user_01"

    # Reset call state and playbook suggestions
    playbook_store.clear_call_state(user_id, session_id)
    context_store.clear_all(user_id)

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
    {"speaker": "Worker", "text": "We have options for that."}

    # {"speaker": "Customer", "text": "How do I know whether I’m getting the right value for my old car? I don’t want someone to underpay me."},
    # {"speaker": "Worker", "text": "That’s understandable."},

    # {"speaker": "Customer", "text": "What factors are actually considered while calculating my car’s value?"},
    # {"speaker": "Worker", "text": "Several factors are considered."},

    # {"speaker": "Customer", "text": "Depending on the resale value, I may still need a loan for the remaining amount."},
    # {"speaker": "Worker", "text": "We can definitely assist."},

    # {"speaker": "Customer", "text": "Is the loan application completely online, or will I have to visit a bank branch?"},
    # {"speaker": "Worker", "text": "Mostly online."}

    # {"speaker": "Customer", "text": "Which banks do you work with? I’d like to compare interest rates."},
    # {"speaker": "Worker", "text": "We have multiple banking partners."},

    # {"speaker": "Customer", "text": "What’s the minimum loan amount someone can get? And what’s the maximum repayment period?"},
    # {"speaker": "Worker", "text": "That depends on eligibility."},

    # {"speaker": "Customer", "text": "After submitting the documents, how long does approval usually take?"},
    # {"speaker": "Worker", "text": "Usually quite fast."},

    # {"speaker": "Customer", "text": "I’ll also need insurance for the car."},
    # {"speaker": "Worker", "text": "Sure."},

    # {"speaker": "Customer", "text": "I always get confused between third-party insurance and comprehensive insurance. Could you explain the difference?"},
    # {"speaker": "Worker", "text": "Of course."},

    # {"speaker": "Customer", "text": "Can I compare policies from different insurance companies before choosing one?"},
    # {"speaker": "Worker", "text": "Yes."},

    # {"speaker": "Customer", "text": "Once I make the payment, do I receive the policy immediately, or does it take a few days?"},
    # {"speaker": "Worker", "text": "It is generally quick."},

    # {"speaker": "Customer", "text": "By the way, how reliable is CarDekho? There are so many websites these days, so I just wanted to know a little about the company."},
    # {"speaker": "Worker", "text": "Happy to share."},

    # {"speaker": "Customer", "text": "How many people actually use CarDekho every month?"},
    # {"speaker": "Worker", "text": "We have a very large user base."},

    # {"speaker": "Customer", "text": "Do you only operate in India, or are you present in other countries as well?"},
    # {"speaker": "Worker", "text": "We have an international presence too."},

    # {"speaker": "Customer", "text": "I also keep hearing that CarDekho uses AI. Apart from recommending cars, where else is AI used?"},
    # {"speaker": "Worker", "text": "AI is used across several services."},

    # {"speaker": "Customer", "text": "Does AI also help while approving loans or detecting fraud?"},
    # {"speaker": "Worker", "text": "Yes, it does."},

    # {"speaker": "Customer", "text": "That’s interesting. If I decide to go ahead today, what would be the first step for me?"},
    # {"speaker": "Worker", "text": "I’d be happy to guide you through the process."}
]
    
    # Redirect all print output to file AND console at the same time
    output_file = open("cardekho_output.json", "w", encoding="utf-8")

    class Tee:
        def __init__(self, *streams):
            self.streams = streams
        def write(self, data):
            for s in self.streams:
                try:
                    s.write(data)
                except UnicodeEncodeError:
                    s.write(data.encode('ascii', errors='replace').decode('ascii'))
        def flush(self):
            for s in self.streams:
                s.flush()

    sys.stdout = Tee(sys.__stdout__, output_file)

    try:
        all_results = []

        for i, turn in enumerate(turns, start=1):
            print(f"\n--- Processing Turn {i}: {turn['speaker']} ---")
            print(f"Text: {turn['text']}")

            result = await handle_transcript_turn(
                session_id=session_id,
                speaker=turn["speaker"],
                text=turn["text"],
                source="test_script"
            )

            action_result = result.get("action_result", {})
            metadata = action_result.get("metadata", {})
            checklist = metadata.get("checklist", {})

            turn_data = {
                "turn_number": i,
                "speaker": turn["speaker"],
                "text": turn["text"],

                # Clean summary
                "summary": {
                    "active_stage": metadata.get("active_stage"),
                    "checklist_covered_items": checklist.get("covered_items", []),
                    "next_question": metadata.get("next_question"),
                    "turn_count": action_result.get("summary_result", {}).get(
                        "conversation_turn_count"
                    ),
                    "intelligence_status": metadata.get("intelligence_status"),
                    "call_driver_guidance": metadata.get("call_driver_guidance")
                },

                # Full response from pipeline
                "raw_result": result
            }

            all_results.append(turn_data)

        # Save JSON output
        with open("cardekho.json", "w", encoding="utf-8") as f:
            json.dump(
                all_results,
                f,
                indent=4,
                ensure_ascii=False,
                default=str
            )

        print("\n✅ JSON output saved to cardekho.json")

    finally:
            sys.stdout = sys.__stdout__
            output_file.close()

if __name__ == "__main__":
    asyncio.run(main())