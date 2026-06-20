from fastapi.testclient import TestClient

import main
from live_assist.ingestion.indexer import index_chunks
from live_assist.providers.translation import runtime as translation_runtime


def test_hindi_detection_works():
    assert translation_runtime.looks_like_hindi("मुझे डाउनसाइड प्रोटेक्शन चाहिए") is True
    assert translation_runtime.looks_like_hindi("I need downside protection") is False


def test_hindi_translation_uses_llm_path(monkeypatch):
    class FakeLLM:
        def __init__(self, config):
            self.config = config

        def invoke_model(self, system_prompt: str, user_prompt: str, variables=None):
            return "I need downside protection."

    monkeypatch.setattr(translation_runtime, "GroqLLM", FakeLLM)

    result = translation_runtime.translate_text_for_workflow("मुझे डाउनसाइड प्रोटेक्शन चाहिए")

    assert result["translated"] is True
    assert result["used_text"] == "I need downside protection."
    assert result["source"] == "llm_translation"


def test_index_chunks_falls_back_to_bm25_only_when_semantic_deps_are_missing():
    result = index_chunks(
        chunks=[
            {
                "chunk_id": "chunk_1",
                "text": "Finideas charges and downside protection.",
                "text_with_context": "Finideas charges and downside protection.",
                "source_filename": "test.pdf",
                "user_id": "user_01",
                "document_id": "doc_1",
            }
        ],
        collection_name="LiveAssistDocuments",
        embedding_model_name="all-MiniLM-L6-v2",
    )

    assert result["mode"] in {"bm25_only", "semantic_and_bm25"}
    if result["mode"] == "bm25_only":
        assert "error" in result


def test_documents_routes_are_mounted():
    client = TestClient(main.app)
    response = client.get("/documents")

    assert response.status_code == 200
