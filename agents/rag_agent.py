from __future__ import annotations

import os
import json
import pickle
import sys
import time
from typing import Any


PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAG_ROOT = os.path.join(PROJECT_ROOT, "RAG")

if RAG_ROOT not in sys.path:
    sys.path.append(RAG_ROOT)


SEARCH_TERMS = (
    "nifty",
    "etf",
    "hedge",
    "hedging",
    "future",
    "futures",
    "put",
    "option",
    "synthetic",
    "debt",
    "bharat bond",
    "portfolio",
    "investment",
    "charges",
    "brokerage",
    "advisory",
    "cost",
    "risk",
    "return",
    "returns",
    "sip",
    "swp",
    "ilts",
    "fgf",
    "finrakshak",
    "finideas",
)

_FAST_RETRIEVER = None
_BM25_PAYLOAD = None


def _is_searchable(text: str) -> bool:
    lowered = text.lower()
    return any(term in lowered for term in SEARCH_TERMS)


def _format_fast_answer(top_chunks: list[str]) -> str:
    if not top_chunks:
        return "NO_MATCH"

    chunk = " ".join(str(top_chunks[0]).split())
    if len(chunk) > 700:
        chunk = f"{chunk[:700].rsplit(' ', 1)[0]}..."

    return f"Relevant knowledge found in the uploaded document: {chunk}"


def _bm25_paths():
    bm25_dir = os.path.join(RAG_ROOT, "runtime", "rag", "bm25")
    return (
        os.path.join(bm25_dir, "default.pkl"),
        os.path.join(bm25_dir, "default.docs.json"),
    )


def _get_bm25_payload():
    global _BM25_PAYLOAD
    if _BM25_PAYLOAD is None:
        index_path, docs_path = _bm25_paths()
        with open(index_path, "rb") as f:
            bm25 = pickle.load(f)
        with open(docs_path, "r", encoding="utf-8") as f:
            docs = json.load(f)
        _BM25_PAYLOAD = bm25, docs
    return _BM25_PAYLOAD


def _bm25_retrieve(query: str, *, user_id: str = "user_01", limit: int = 2) -> dict[str, Any]:
    bm25, docs = _get_bm25_payload()
    scores = bm25.get_scores(query.lower().split())
    max_score = max(float(score) for score in scores) if len(scores) else 1.0
    max_score = max_score or 1.0

    candidates = []
    for chunk, score in zip(docs, scores):
        if str(chunk.get("user_id", "")) != user_id:
            continue
        if str(chunk.get("chunking_strategy", "")) != "default":
            continue
        item = dict(chunk)
        item["score"] = float(score) / max_score
        candidates.append(item)

    candidates.sort(key=lambda item: item["score"], reverse=True)
    chunks = candidates[:limit]
    top_chunks = [chunk.get("text_with_context") or chunk.get("text") or "" for chunk in chunks]
    context = "\n\n".join(
        f"[{chunk.get('source_filename', '')} | p{chunk.get('page', '')}]\n"
        f"{chunk.get('text_with_context') or chunk.get('text') or ''}"
        for chunk in chunks
    )
    return {
        "context": context,
        "top_chunks": top_chunks,
        "raw_chunks": chunks,
    }


def rag_agent(
    query: str,
    *,
    speaker: str = "customer",
    session_id: str | None = None,
) -> dict[str, Any]:
    """
    Fast adapter from the main graph to the indexed RAG documents.

    This avoids running the nested RAG LangGraph and extra LLM calls in the live
    path. It retrieves directly from the uploaded document index and returns a
    concise answer from the top chunk.
    """

    clean_query = (query or "").strip()
    if not clean_query:
        return {
            "status": "skipped",
            "answer": "",
            "context": "",
            "top_chunks": [],
            "metadata": {"reason": "empty_query"},
        }

    if not _is_searchable(clean_query):
        return {
            "status": "skipped",
            "answer": "NO_MATCH",
            "context": "",
            "top_chunks": [],
            "metadata": {
                "reason": "no_search_terms",
                "mode": "fast_direct",
            },
        }

    try:
        started_at = time.perf_counter()
        result = _bm25_retrieve(clean_query, user_id="user_01", limit=2)
        duration_ms = (time.perf_counter() - started_at) * 1000
        top_chunks = result["top_chunks"]

        return {
            "status": "ok",
            "answer": _format_fast_answer(top_chunks),
            "context": result["context"],
            "top_chunks": top_chunks,
            "metadata": {
                "mode": "fast_direct",
                "provider": "bm25_file",
                "retrieval_mode": "bm25",
                "query": clean_query,
                "chunks": len(top_chunks),
                "retrieve_duration_ms": duration_ms,
                "total_duration_ms": duration_ms,
            },
        }
    except Exception as exc:
        return {
            "status": "failed",
            "answer": "",
            "context": "",
            "top_chunks": [],
            "metadata": {
                "error_type": type(exc).__name__,
                "error": str(exc) or repr(exc),
            },
        }
