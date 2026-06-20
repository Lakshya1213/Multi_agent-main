# Live Assist Change Walkthrough

## What Changed

This repository was converted from the intern-style multi-agent prototype into a self-contained Live Assist app with:

- a compatibility FastAPI app in `main.py`
- the mature `RAG/live_assist` workflow used as the runtime engine
- self-contained RAG, diagnostics, playbook/state storage, and UI rendering
- no runtime dependency on the sibling `live-assist-mvp` folder
- deterministic upload speaker mapping
- turn-by-turn upload results
- RAG-first conversation flow
- empty default call config/checklist for local testing

The newest architecture starts every call with:

```json
{
  "call_purpose": "NA",
  "purpose_status": "not_started",
  "active_stage": "NA",
  "stage_status": "not_started",
  "active_topic": "NA",
  "topic_status": "not_started",
  "checklist": {
    "status": "NA",
    "covered_items": [],
    "missing_items": [],
    "completion_percent": null
  }
}
```

No default stage, default topic, or default checklist gaps are shown at the start of a call.

## Runtime Flow

### Single Turn

The browser calls:

```text
POST /analyze
```

`main.py` maps the UI speaker to the workflow speaker:

- `Customer` -> `Customer`
- `Advisor` / `Agent` -> `Worker`

The turn is passed to:

```text
live_assist.live_cycle.service.handle_transcript_turn
```

The LangGraph workflow now runs in this order:

```text
ingest_turn
update_product_context
maybe_update_summary
RAG path or context-only path
post_rag_intelligence
```

For customer/manual turns:

```text
enrich_query
retrieve_knowledge
generate_assist_response
post_rag_intelligence
```

For worker/agent turns:

```text
context_only
post_rag_intelligence
```

RAG now runs before stage/topic intelligence.

### Uploaded Transcript

The browser calls:

```text
POST /upload
```

The upload parser supports:

```text
Speaker 1: ...
Speaker 2: ...
Advisor: ...
Customer: ...
```

The upload UI sends role mapping:

```text
Speaker 1 Role = Customer
Speaker 2 Role = Agent
```

Each parsed turn is processed independently through the same Live Assist workflow. The response includes `turn_trace` for every turn.

## RAG Behavior

RAG artifacts currently exist under:

```text
RAG/runtime/rag/
```

The indexed source PDF is:

```text
Gen AI Q_As (2).pdf
```

The active local environment has:

- BM25 docs: `146`
- Chroma embeddings: `146`
- Chroma collection: `LiveAssistDocuments`

Because Python 3.14 does not have all semantic dependencies installed, RAG uses BM25 fallback when semantic retrieval fails.

Important behavior:

- Missing `sentence_transformers` no longer makes retrieval return zero.
- Missing semantic retrieval produces metadata errors but BM25 still returns chunks.
- RAG source filenames are exposed in metadata as `rag_sources`.

## Conversation Intelligence Lifecycle

Conversation intelligence is implemented in:

```text
RAG/live_assist/live_cycle/intelligence/lifecycle.py
```

It contains the structured LLM schemas and prompts for:

- Initial Purpose + Stage Agent
- Initial Topic Agent
- Topic Change Agent
- Question Agent
- Stage Change Detector
- Stage Agent / Call Driver

### Turns 1-4

For the first four conversation turns:

- RAG runs.
- Answer generation can happen.
- Stage remains `NA`.
- Topic remains `NA`.
- Checklist remains `NA`.
- Intelligence status is `purpose_stage_skipped_min_turns`.

### Turn 5 Onward

After enough context exists:

1. Initial Purpose + Stage Agent runs until purpose and initial stage are accepted.
2. Initial Topic Agent runs after purpose/stage are accepted.
3. Topic Change Agent runs after initial topic is accepted.
4. Question Agent runs only after confirmed topic change.
5. Stage Change Detector runs only after initial stage exists.
6. Stage Agent / Call Driver runs only after confirmed stage change.

If an LLM intelligence step fails, RAG output is preserved and the failure is reported in `intelligence_events`.

## Checklist Behavior

For local testing and default run:

```json
{
  "stages": [],
  "topics": [],
  "must_cover_by_stage": {}
}
```

Checklist behavior:

- no default checklist is injected
- no remaining checklist items are shown at call start
- if config is empty, checklist status is `NA`
- if a stage exists but no checklist config exists, checklist status is `not_configured`

The old Finideas default checklist remains only in old helper files and is not used by the production lifecycle path.

## Diagnostics

Diagnostics endpoints are mounted in both app entrypoints:

```text
GET  /diagnostics/runtime
GET  /diagnostics/rag-search?q=charges%20risk%20hedging%20plan
POST /diagnostics/llm-smoke
POST /diagnostics/workflow-smoke
```

Use these to check:

- which Python executable is running
- whether `langgraph` is installed
- whether semantic dependencies are missing
- RAG artifact counts
- LLM key/model connectivity
- whether the workflow returns `workflow_failed`

Startup logs now print a banner like:

```text
[LiveAssist Startup] app=... python=... langgraph=True chromadb=False sentence_transformers=False bm25_docs=146 chroma_embeddings=146
```

This confirms whether the browser is connected to the correct repo and venv.

## API/UI Changes

The UI now shows:

- final RAG/guidance output
- Live Assist events
- retrieval route, chunk counts, sources, and error details
- turn-by-turn analysis for uploads
- stage/topic/checklist lifecycle status

The upload UI now has:

- `Speaker 1 Role`
- `Speaker 2 Role`

Defaults:

```text
Speaker 1 = Customer
Speaker 2 = Agent
```

## Important Files Changed

### Entry/UI

- `main.py`
- `index.html`
- `static/script copy.js`
- `static/style.css`

### Core Runtime

- `RAG/live_assist/live_cycle/graph.py`
- `RAG/live_assist/live_cycle/service.py`
- `RAG/live_assist/live_cycle/state.py`
- `RAG/live_assist/live_cycle/intelligence/lifecycle.py`
- `RAG/live_assist/storage/playbook_store.py`
- `RAG/live_assist/core/config.py`
- `RAG/live_assist/core/runtime_diagnostics.py`

### RAG/Diagnostics

- `RAG/live_assist/providers/rag/factory.py`
- `RAG/live_assist/providers/rag/advanced.py`
- `RAG/live_assist/api/routes/diagnostics.py`
- `RAG/live_assist/api/app.py`

### Tests

- `tests/test_live_assist_intelligence.py`
- `tests/test_diagnostics_runtime.py`
- `tests/test_compat_main.py`

### Requirements

- `requirements.txt`
- `requirements-test.txt`
- `.python-version`

## New Requirements

Minimum local runtime now needs:

```text
langgraph==1.2.5
langchain-core==1.4.7
langchain-openai==1.3.2
openai==2.41.1
rank-bm25==0.2.2
fastapi==0.137.1
uvicorn==0.49.0
```

Full semantic RAG requires Python 3.11 and full `requirements.txt`, including:

```text
chromadb
sentence-transformers
onnxruntime
```

On the current Python 3.14 venv, semantic RAG is expected to degrade to BM25 fallback.

## How To Run

```bash
cd "/Users/shubham/Downloads/Both Code Files/Multi_agent-main"
PYTHONPATH=.:RAG .venv/bin/python -m uvicorn main:app --reload
```

Open:

```text
http://127.0.0.1:8000
```

If port 8000 is busy:

```bash
PYTHONPATH=.:RAG .venv/bin/python -m uvicorn main:app --reload --port 8001
```

## Useful Diagnostic URLs

```text
http://127.0.0.1:8000/diagnostics/runtime
http://127.0.0.1:8000/diagnostics/rag-search?q=charges%20risk%20hedging%20plan
```

LLM and workflow diagnostics:

```bash
curl -X POST http://127.0.0.1:8000/diagnostics/llm-smoke
curl -X POST http://127.0.0.1:8000/diagnostics/workflow-smoke
```

## Verification Performed

Latest checks passed:

```text
PYTHONPATH=.:RAG .venv/bin/python -m pytest -q tests
19 passed

PYTHONPATH=.:RAG .venv/bin/python -m compileall -q main.py RAG/live_assist tests
passed

node --check "static/script copy.js"
passed
```

End-to-end first-turn smoke confirmed:

```text
workflow_invoked
route = rag_answer
rag_chunks = 3
answer generated
stage = NA
topic = NA
checklist = NA
intelligence = purpose_stage_skipped_min_turns
```

## Previous Behavior vs New Behavior

Previous behavior:

- default Finideas stages were always present
- first turn could immediately become `Cost`, `Introduction`, etc.
- checklist gaps appeared even without user config
- keyword stage/topic logic ran before RAG
- RAG failure could collapse the whole workflow
- upload output was not clear turn-by-turn

New behavior:

- no stage/topic/checklist assumed at call start
- RAG runs first
- intelligence starts only after enough turns
- no checklist gaps without explicit checklist config
- RAG fallback works with BM25 when semantic deps are missing
- workflow diagnostics explain failures clearly
- upload output includes per-turn role, transcript, stage/topic/checklist status, RAG status, and assist events
