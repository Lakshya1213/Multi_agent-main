import time

from agents.call_stage_agent import detect_stage
from agents.checklist_agent import checklist_agent
from agents.sales_call_agent import generate_stage_pitch


examples = [
    "Good afternoon, this is Mahesh calling from Fin Ideas.",
    "I have been investing in stocks for the last 8 years.",
    "I currently have a portfolio of around 2 crore rupees.",
    "What is NIFTY ETF and how hedging works?",
    "What are your advisory charges and brokerage?",
]


def timed(label, fn):
    start = time.perf_counter()
    result = fn()
    duration = time.perf_counter() - start
    return result, duration


def main():
    previous_stage = None
    checklist_status_by_stage = {}

    for index, text in enumerate(examples, start=1):
        stage_result, stage_seconds = timed(
            "stage",
            lambda: detect_stage(text, previous_stage=previous_stage),
        )

        active_stage = stage_result["stage"]
        current_status = checklist_status_by_stage.get(active_stage, {})

        checklist_result, checklist_seconds = timed(
            "checklist",
            lambda: checklist_agent(active_stage, text, current_status),
        )

        checklist_status_by_stage[active_stage] = checklist_result["final_status"]

        pitch_seconds = 0.0
        pitch_calls = 0
        if previous_stage is not None and previous_stage != active_stage:
            pitch_result, pitch_seconds = timed(
                "stage_pitch",
                lambda: generate_stage_pitch(
                    previous_stage=previous_stage,
                    current_stage=active_stage,
                    transcript=text,
                    checklist_result=checklist_result,
                ),
            )
            pitch_calls = pitch_result["llm_usage"]["llm_calls"]

        print("=" * 70)
        print(f"Turn: {index}")
        print(f"Text: {text}")
        print(f"Stage: {active_stage}")
        print(
            "Latency: "
            f"stage_node={stage_seconds:.4f}s, "
            f"checklist_node={checklist_seconds:.4f}s, "
            f"stage_pitch_node={pitch_seconds:.4f}s"
        )
        print(
            "LLM calls: "
            f"stage={stage_result['llm_usage']['llm_calls']}, "
            f"checklist={checklist_result['llm_usage']['llm_calls']}, "
            f"stage_pitch={pitch_calls}"
        )

        previous_stage = active_stage


if __name__ == "__main__":
    main()
