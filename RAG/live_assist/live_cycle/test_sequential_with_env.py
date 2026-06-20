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

async def main():
    session_id = "test_sequential_env_session"
    user_id = "user_01"

    # Reset call state and playbook suggestions
    playbook_store.clear_call_state(user_id, session_id)

    turns = [
        # === AWARENESS / PLAN DISCUSSION ===
        {"speaker": "Worker", "text": "The one lot Nifty future that we buy has an equivalent of 16 lakh exposure in the Nifty index. That means if Nifty goes up, you will be earning on 16 lakh."},
        {"speaker": "Worker", "text": "To have Nifty ETF account, the minimum investment is around 30 lakh rupees. So what we do, we simply buy 16 lakh of Nifty ETF. We buy one lot of Nifty futures, so that completes the 32 lakh, that is 2 lots of Nifty exposure and hedge it with 2 put options."},
        {"speaker": "Customer", "text": "Okay, so with 16 lakh you like make portfolio equivalent to 30 lakhs, right?"},
        {"speaker": "Worker", "text": "When we say that you want to create exposure of 30 lakhs, in that case investment will also be 30 lakhs."},

        # === CLIENT PROFILE ===
        {"speaker": "Customer", "text": "So if I am just investing only 16 lakhs, how much of that money will you invest in bonds or fixed income?"},
        {"speaker": "Worker", "text": "So 90% will go into fixed income and 10% in F&O."},

        # === PLAN DISCUSSION — PTC / Fixed Income ===
        {"speaker": "Customer", "text": "So when you say 90%, how much is the income generated from that fixed income?"},
        {"speaker": "Worker", "text": "Around 10 lakh rupees we will invest in PTC pass through certificate. We advise which PTCs to buy and that gives around 11 to 12 percent returns annually."},
        {"speaker": "Customer", "text": "PTC means what?"},
        {"speaker": "Worker", "text": "Pass through certificate. It is kind of an invoice discounting structure. I will share details of that as well and the platform that we use to buy the PTCs so you can explore those details."},
        {"speaker": "Customer", "text": "Okay, so for PTC the returns are around 10 to 12, right? Maximum is 12?"},
        {"speaker": "Worker", "text": "Up to 15 is also there but we usually suggest which are the safest PTCs. Companies like IRCTC, their PTCs we buy. So there is no default risk as such."},

        # === PLAN DISCUSSION — BharatBond ===
        {"speaker": "Customer", "text": "So you invest 10 lakh in PTC and what about the rest of the money?"},
        {"speaker": "Worker", "text": "Around 4 lakh 40 thousand will go into BharatBonds, the ETF available in the demat format. They give around 7.5% interest because you need something for the collateral as well as the margin."},
        {"speaker": "Worker", "text": "This combination will give you around 9 to 10% on average. So that means you are running just less than 2% risk on the entire 16 lakh investment."},

        # === COST ===
        {"speaker": "Customer", "text": "And the total cost of hedging will be around 2% or 3%?"},
        {"speaker": "Worker", "text": "Correct. If the remaining 90% funds generate 10%, that means we get around 9% back. So the net hedging cost will be around one and a half percent."},
        {"speaker": "Customer", "text": "Okay, and what is your expense ratio, like MER?"},
        {"speaker": "Worker", "text": "We charge 1.5% annually advisory fee. That is a separate expense, 1.5% on the exposure. So on 16 lakhs, the annual fees will come around 24,000 rupees."},

        # === ADVISORY SERVICES / CLOSING ===
        {"speaker": "Worker", "text": "I will share the detailed structure of all the plans with minimum investment details. I will also share the PTC portal details and the video where we explain the PTC so you can explore that."},
        {"speaker": "Worker", "text": "If you find it suitable, you can simply start the KYC and take the result during market hours at any point of time. I will mention the KYC link as well."},
        {"speaker": "Customer", "text": "Okay. Do you send it through WhatsApp or email?"},
        {"speaker": "Worker", "text": "I am sending it to the email that you have given to us."},

        # === ADVISORY SERVICES — NRI Query ===
        {"speaker": "Customer", "text": "Okay. And do you do it for NRIs? Like OCI card holders from US or Canada?"},
        {"speaker": "Worker", "text": "For NRIs, if they have the NRO account, they can easily deal in Indian equity and F&O."},
        {"speaker": "Worker", "text": "If they directly want to transfer the funds, we also run AIF category 3 fund, alternative investment fund. If you want to invest 1 crore or more, you can directly transfer the funds to a CNIDA growth fund account, just like mutual funds. Minimum investment there is 1 crore and it will be entirely managed by CNIDA."},

        # === ADVISORY SERVICES — Execution Process ===
        {"speaker": "Customer", "text": "So in this one, I have to do the trades myself, right?"},
        {"speaker": "Worker", "text": "We work as an advisor only. Time to time, what to do and when to do will be advised. When advised, you have to execute the trades in your trading account. Number of trades will not be that frequent, we hardly trade 7 to 8 times in a year."},
        {"speaker": "Worker", "text": "So it is not like a trading strategy, it is a wealth creation strategy. We create the long-term position."},

        # === CLOSING ===
        {"speaker": "Worker", "text": "I am sharing the details that will give you more clarity. In case if you have any queries, you can directly call me on this number. My name is Mahesh and I will be your RM from here."},
        {"speaker": "Customer", "text": "Okay, thank you."},
        {"speaker": "Worker", "text": "Okay, anything else that you would like to know at this moment sir?"},
        {"speaker": "Customer", "text": "No, no, thank you."},
    ]

    # Redirect all print output to file AND console at the same time
    output_file = open("new_output.txt", "w", encoding="utf-8")

    class Tee:
        def __init__(self, *streams):
            self.streams = streams
        def write(self, data):
            for s in self.streams:
                s.write(data)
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
        with open("output.json", "w", encoding="utf-8") as f:
            json.dump(
                all_results,
                f,
                indent=4,
                ensure_ascii=False,
                default=str
            )

        print("\n✅ JSON output saved to output.json")

    finally:
            sys.stdout = sys.__stdout__
            output_file.close()

if __name__ == "__main__":
    asyncio.run(main())