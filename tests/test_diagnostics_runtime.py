from fastapi.testclient import TestClient

import main
from live_assist.core.runtime_diagnostics import (
    dependency_status,
    rag_artifact_status,
    rag_search_status,
    runtime_status,
)


def test_required_runtime_dependencies_are_available():
    deps = dependency_status()

    assert deps["langgraph"]["available"] is True
    assert deps["rank_bm25"]["available"] is True
    assert deps["langchain_openai"]["available"] is True
    assert deps["openai"]["available"] is True


def test_rag_artifacts_have_bm25_chunks():
    status = rag_artifact_status()

    assert status["bm25"]["docs_count"] > 0
    assert "Gen AI Q_As (2).pdf" in status["bm25"]["source_filenames"]
    assert "user_01" in status["bm25"]["user_ids"]
    assert "default" in status["bm25"]["chunking_strategies"]


def test_rag_search_returns_bm25_chunks_when_semantic_is_unavailable():
    result = rag_search_status("charges risk hedging plan")

    assert result["status"] == "ok"
    assert result["chunk_count"] > 0
    assert result["metadata"]["bm25_count"] > 0


def test_runtime_diagnostics_never_exposes_api_key_value():
    status = runtime_status(app_path="test")

    assert status["config"]["llm"]["api_key_present"] in {True, False}
    assert "api_key" not in status["config"]["llm"]


def test_diagnostics_routes_are_mounted():
    client = TestClient(main.app)

    runtime_response = client.get("/diagnostics/runtime")
    rag_response = client.get("/diagnostics/rag-search?q=charges%20risk%20hedging%20plan")

    assert runtime_response.status_code == 200
    assert rag_response.status_code == 200
    assert rag_response.json()["chunk_count"] > 0
