from __future__ import annotations

import importlib
import json
import os
import platform
import sqlite3
import sys
import time
from pathlib import Path
from typing import Any

from live_assist.core.config import BACKEND_DIR, PROJECT_DIR, get_settings
from live_assist.documents import paths


DEPENDENCIES = [
    "langgraph",
    "chromadb",
    "sentence_transformers",
    "rank_bm25",
    "langchain_openai",
    "openai",
]


def _safe_error(exc: BaseException) -> dict[str, str]:
    return {
        "error_type": type(exc).__name__,
        "error_message": str(exc) or repr(exc),
    }


def dependency_status() -> dict[str, dict[str, Any]]:
    output: dict[str, dict[str, Any]] = {}
    for name in DEPENDENCIES:
        started = time.perf_counter()
        try:
            module = importlib.import_module(name)
            output[name] = {
                "available": True,
                "version": str(getattr(module, "__version__", "")),
                "duration_ms": round((time.perf_counter() - started) * 1000, 1),
            }
        except Exception as exc:
            output[name] = {
                "available": False,
                **_safe_error(exc),
                "duration_ms": round((time.perf_counter() - started) * 1000, 1),
            }
    return output


def _count_bm25_docs(index_name: str) -> dict[str, Any]:
    docs_path = paths.bm25_dir() / f"{index_name}.docs.json"
    index_path = paths.bm25_dir() / f"{index_name}.pkl"
    if not docs_path.exists():
        return {
            "docs_path": str(docs_path),
            "index_path": str(index_path),
            "docs_count": 0,
            "exists": False,
            "source_filenames": [],
            "user_ids": [],
            "chunking_strategies": [],
        }
    try:
        docs = json.loads(docs_path.read_text(encoding="utf-8"))
    except Exception as exc:
        return {
            "docs_path": str(docs_path),
            "index_path": str(index_path),
            "docs_count": 0,
            "exists": True,
            **_safe_error(exc),
        }
    return {
        "docs_path": str(docs_path),
        "index_path": str(index_path),
        "docs_count": len(docs),
        "exists": True,
        "index_exists": index_path.exists(),
        "source_filenames": sorted({str(doc.get("source_filename", "")) for doc in docs if doc.get("source_filename")}),
        "user_ids": sorted({str(doc.get("user_id", "")) for doc in docs if doc.get("user_id")}),
        "chunking_strategies": sorted(
            {str(doc.get("chunking_strategy", "")) for doc in docs if doc.get("chunking_strategy")}
        ),
    }


def _count_chroma_embeddings() -> dict[str, Any]:
    chroma_path = paths.chroma_dir() / "chroma.sqlite3"
    if not chroma_path.exists():
        return {
            "path": str(chroma_path),
            "exists": False,
            "collections_count": 0,
            "embeddings_count": 0,
            "collection_names": [],
        }
    try:
        with sqlite3.connect(chroma_path) as conn:
            cur = conn.cursor()
            cur.execute("SELECT count(*) FROM collections")
            collections_count = int(cur.fetchone()[0])
            cur.execute("SELECT count(*) FROM embeddings")
            embeddings_count = int(cur.fetchone()[0])
            cur.execute("SELECT name FROM collections")
            collection_names = [str(row[0]) for row in cur.fetchall()]
    except Exception as exc:
        return {
            "path": str(chroma_path),
            "exists": True,
            "collections_count": 0,
            "embeddings_count": 0,
            "collection_names": [],
            **_safe_error(exc),
        }
    return {
        "path": str(chroma_path),
        "exists": True,
        "collections_count": collections_count,
        "embeddings_count": embeddings_count,
        "collection_names": collection_names,
    }


def rag_artifact_status() -> dict[str, Any]:
    settings = get_settings()
    bm25 = _count_bm25_docs(settings.rag_bm25_index_name)
    chroma = _count_chroma_embeddings()
    return {
        "runtime_dir": str(paths.runtime_dir()),
        "bm25": bm25,
        "chroma": chroma,
        "healthy_for_bm25": bool(bm25.get("docs_count", 0) > 0 and bm25.get("index_exists")),
        "healthy_for_semantic": bool(chroma.get("embeddings_count", 0) > 0),
    }


def sanitized_config_status() -> dict[str, Any]:
    settings = get_settings()
    return {
        "llm": {
            "provider": settings.llm_provider,
            "base_url": settings.llm_base_url,
            "model": settings.llm_model,
            "structured_output_mode": settings.llm_structured_output_mode,
            "api_key_present": bool(settings.llm_api_key or settings.openai_api_key or settings.groq_api_key),
        },
        "rag": {
            "provider": settings.rag_provider,
            "retrieval_mode": settings.rag_retrieval_mode,
            "chroma_collection": settings.rag_chroma_collection,
            "bm25_index_name": settings.rag_bm25_index_name,
            "pipeline_name": settings.rag_pipeline_name,
            "user_scope_enabled": settings.rag_user_scope_enabled,
            "top_k": settings.rag_top_k,
            "candidate_limit": settings.rag_candidate_limit,
            "embedding_model": settings.embedding_model,
        },
        "storage": {
            "live_feedback_sqlite_path": settings.live_feedback_sqlite_path,
            "memory_sqlite_path": settings.memory_sqlite_path,
        },
    }


def runtime_status(app_path: str = "") -> dict[str, Any]:
    return {
        "python": {
            "executable": sys.executable,
            "version": sys.version,
            "platform": platform.platform(),
        },
        "process": {
            "cwd": os.getcwd(),
            "pid": os.getpid(),
            "app_path": app_path,
            "project_dir": str(PROJECT_DIR),
            "backend_dir": str(BACKEND_DIR),
        },
        "dependencies": dependency_status(),
        "config": sanitized_config_status(),
        "rag_artifacts": rag_artifact_status(),
    }


def rag_search_status(query: str, *, user_id: str = "") -> dict[str, Any]:
    started = time.perf_counter()
    settings = get_settings()
    try:
        from live_assist.providers.rag.factory import build_rag_retriever

        retriever = build_rag_retriever(settings)
        result = retriever.retrieve(
            query=query,
            user_id=user_id or settings.live_feedback_user_id,
            filters=None,
        )
        return {
            "status": "ok",
            "query": query,
            "duration_ms": round((time.perf_counter() - started) * 1000, 1),
            "chunk_count": len(result.rag_top_chunks),
            "raw_chunk_count": len(result.raw_chunks),
            "top_chunks": [
                {
                    "text": chunk[:500],
                    "source_filename": (
                        result.raw_chunks[index].get("source_filename", "")
                        if index < len(result.raw_chunks)
                        else ""
                    ),
                    "source": (
                        result.raw_chunks[index].get("source", "")
                        if index < len(result.raw_chunks)
                        else ""
                    ),
                }
                for index, chunk in enumerate(result.rag_top_chunks[:3])
            ],
            "metadata": result.metadata,
        }
    except Exception as exc:
        return {
            "status": "failed",
            "query": query,
            "duration_ms": round((time.perf_counter() - started) * 1000, 1),
            **_safe_error(exc),
        }


def classify_workflow_error(exc: BaseException) -> str:
    message = f"{type(exc).__name__}: {exc}"
    if "langgraph" in message:
        return "graph_import"
    if "sentence_transformers" in message or "chromadb" in message:
        return "rag_retrieve"
    if "openai" in message.lower() or "api" in message.lower() or "llm" in message.lower():
        return "llm_generation"
    if "sqlite" in message.lower() or "no such table" in message.lower():
        return "storage"
    return "workflow"


def startup_banner(app_path: str) -> str:
    status = runtime_status(app_path=app_path)
    deps = status["dependencies"]
    rag = status["rag_artifacts"]
    return (
        "[LiveAssist Startup] "
        f"app={app_path} python={sys.executable} "
        f"langgraph={deps.get('langgraph', {}).get('available')} "
        f"chromadb={deps.get('chromadb', {}).get('available')} "
        f"sentence_transformers={deps.get('sentence_transformers', {}).get('available')} "
        f"bm25_docs={rag.get('bm25', {}).get('docs_count', 0)} "
        f"chroma_embeddings={rag.get('chroma', {}).get('embeddings_count', 0)}"
    )
