import os
import sys

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAG_ROOT = os.path.join(PROJECT_ROOT, "RAG")
if RAG_ROOT not in sys.path:
    sys.path.insert(0, RAG_ROOT)

from live_assist.core.models import ManualQuestionRequest
from live_assist.live_cycle.intelligence.checklist import update_checklist
from live_assist.live_cycle.intelligence.stage import detect_stage
from live_assist.live_cycle.intelligence.suggestions import build_guidance_events
from live_assist.providers.web.disabled import DisabledWebSearchProvider
from live_assist.providers.web.factory import build_web_search_provider
from live_assist.live_cycle.graph import run_post_rag_intelligence
from live_assist.live_cycle.state import LiveAssistState
from live_assist.storage.playbook_store import playbook_store


def test_stage_detector_runs_without_prior_context():
    result = detect_stage(
        transcript="I have a portfolio of around 50 lakh and I can invest for 5 years.",
        speaker="Customer",
        previous_stage="",
        conversation_window=[],
        configured_stages=[],
    )

    assert result["stage"] == "Client Profile"
    assert result["confidence"] > 0
    assert result["transition_allowed"] is True


def test_checklist_suggests_question_without_prior_context():
    result = update_checklist(
        stage="Client Profile",
        transcript="I have a portfolio of around 50 lakh.",
        speaker="Customer",
        existing_status=None,
        must_cover_items=None,
    )

    assert "existing_portfolio" in result["covered_items"]
    assert result["next_best_question"]


def test_guidance_stays_silent_on_filler():
    result = build_guidance_events(
        transcript="okay",
        previous_stage="Awareness",
        active_stage="Awareness",
        previous_topic="hedging",
        checklist_result={"next_best_question": "Should I explain hedging?"},
    )

    assert result["events"][0]["type"] == "silence"
    assert result["topic_changed"] is False


def test_manual_question_defaults_to_kb_web_scope():
    request = ManualQuestionRequest(call_id="call_1", question="What changed today?")

    assert request.retrieval_scope == "kb_web"


def test_disabled_web_provider_is_safe_without_external_config():
    class Settings:
        web_search_provider = "disabled"

    provider = build_web_search_provider(Settings())

    assert isinstance(provider, DisabledWebSearchProvider)
    assert provider.search("current market news").context == ""


def test_workflow_graph_imports_and_compiles():
    from live_assist.live_cycle.graph import create_workflow

    workflow = create_workflow()

    assert workflow is not None


def test_default_playbook_is_empty_for_local_runtime():
    playbook = playbook_store.default_playbook()

    assert playbook["stages"] == []
    assert playbook["topics"] == []
    assert playbook["must_cover_by_stage"] == {}
    assert playbook["source"] == "empty"


def test_post_rag_intelligence_keeps_na_before_minimum_turns():
    state = LiveAssistState(
        user_id="user_01",
        session_id="early_lifecycle_test",
        speaker="Customer",
        turn_text="I have a 50 lakh portfolio and want downside protection.",
        question="I have a 50 lakh portfolio and want downside protection.",
        conversation_turn_count=1,
        last_5_turns=[
            {
                "speaker": "Customer",
                "text": "I have a 50 lakh portfolio and want downside protection.",
            }
        ],
        answer="RAG answer text.",
        context="RAG context text.",
        rag_top_chunks=["chunk"],
    )

    playbook_store.clear_call_state("user_01", "early_lifecycle_test")
    result = run_post_rag_intelligence(state)

    assert result["active_stage"] == "NA"
    assert result["current_topic"] == "NA"
    assert result["checklist"]["status"] == "NA"
    assert result["checklist"]["missing_items"] == []
    assert result["next_question"] == ""
    assert result["intelligence_status"] == "purpose_stage_skipped_min_turns"
