from fastapi.testclient import TestClient

import main
from main import _resolve_uploaded_speaker, _workflow_speaker, split_transcript_into_turns


def test_workflow_speaker_maps_customer_and_advisor():
    assert _workflow_speaker("customer") == "Customer"
    assert _workflow_speaker("advisor") == "Worker"


def test_split_transcript_detects_labeled_turns():
    turns = split_transcript_into_turns(
        """
        Advisor: Hello, I am calling from Finideas.
        Customer: I have a 50 lakh portfolio.
        """
    )

    assert len(turns) == 2
    assert turns[0]["speaker"] == "advisor"
    assert turns[1]["speaker"] == "customer"


def test_split_transcript_detects_inline_speaker_turns():
    turns = split_transcript_into_turns(
        """
        Speaker 1: Hello, I have a 50 lakh portfolio.
        Speaker 2: Great, I can explain the hedging plan.
        """
    )

    assert len(turns) == 2
    assert turns[0]["raw_speaker"] == "Speaker 1"
    assert turns[0]["text"] == "Hello, I have a 50 lakh portfolio."
    assert turns[1]["raw_speaker"] == "Speaker 2"
    assert turns[1]["text"] == "Great, I can explain the hedging plan."


def test_split_transcript_groups_multiline_speaker_blocks():
    turns = split_transcript_into_turns(
        """
        Speaker 1:
        I want to understand charges.
        Also tell me the risk.
        Speaker 2:
        I will explain both.
        """
    )

    assert len(turns) == 2
    assert turns[0]["text"] == "I want to understand charges. Also tell me the risk."
    assert turns[1]["text"] == "I will explain both."


def test_speaker_number_roles_resolve_from_mapping():
    speaker_map = {"Speaker 1": "customer", "Speaker 2": "advisor"}

    assert _resolve_uploaded_speaker({"raw_speaker": "Speaker 1", "speaker": ""}, speaker_map) == "customer"
    assert _resolve_uploaded_speaker({"raw_speaker": "Speaker 2", "speaker": ""}, speaker_map) == "advisor"


def test_upload_response_contains_turn_trace(monkeypatch):
    async def fake_handle_transcript_turn(**kwargs):
        return {
            "status": "processed",
            "speaker": kwargs["speaker"],
            "action_result": {
                "answer": "sample answer" if kwargs["speaker"] == "Customer" else "",
                "assist_events": [
                    {"type": "next_question", "text": "What is your investment amount?"}
                ],
                "metadata": {
                    "active_stage": "Client Profile",
                    "previous_stage": "Introduction",
                    "stage_detection": {
                        "confidence": 0.82,
                        "stage_changed": True,
                        "reason": "Keyword and role based stage evidence.",
                    },
                    "current_topic": "portfolio",
                    "topic_changed": True,
                    "checklist": {"completion_percent": 20, "missing_items": ["risk_profile"]},
                    "next_question": "What is your investment amount?",
                    "call_driver_guidance": "Move into profiling.",
                },
            },
        }

    monkeypatch.setattr(main, "handle_transcript_turn", fake_handle_transcript_turn)
    client = TestClient(main.app)
    response = client.post(
        "/upload",
        data={"speaker_1_role": "customer", "speaker_2_role": "advisor"},
        files={
            "file": (
                "transcript.txt",
                b"Speaker 1: I have a 50 lakh portfolio.\nSpeaker 2: I can explain the plan.",
                "text/plain",
            )
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["total_turns_detected"] == 2
    first = payload["turn_results"][0]
    second = payload["turn_results"][1]
    assert first["turn_trace"]["resolved_role"] == "customer"
    assert first["turn_trace"]["workflow_speaker"] == "Customer"
    assert first["turn_trace"]["active_stage"] == "Client Profile"
    assert first["turn_trace"]["question_agent_output"] == "What is your investment amount?"
    assert second["turn_trace"]["resolved_role"] == "advisor"
    assert second["turn_trace"]["workflow_speaker"] == "Worker"
