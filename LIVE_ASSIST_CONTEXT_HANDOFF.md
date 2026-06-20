# Live Assist MVP Context Handoff

Last updated: 2026-06-15

This document is a handoff file for another coding agent. It summarizes the current state of the central repository `live-assist-mvp`, what has been built so far, why it is structured this way, what flows exist today, what future architecture has been planned, and the major changes made during development.

The central rule: `live-assist-mvp` is the source of truth. Other repos in the workspace are reference/draft sources only. Useful pieces from those repos should be judged and recreated cleanly inside this repo rather than copied wholesale.

## 1. Product Vision And Direction

The long-term product is an automated sales execution platform built around a learning enterprise "sales brain". Live Assist is the entry wedge. The product will later include pre-meeting prep, real-time call guidance, post-meeting extraction/analysis, CRM updates, calendar integration, and multi-agent orchestration.

The current MVP focuses on:

- Capturing live meeting audio from a desktop app.
- Separating Customer/system audio from Worker/manager mic audio.
- Streaming stereo PCM into a backend websocket server.
- Sending audio to Sarvam streaming ASR.
- Buffering partial ASR text into finalized speaker turns.
- Rendering live transcript immediately in Electron.
- Sending finalized Customer turns into Live Assist.
- Sending finalized Worker turns into context update only.
- Running Customer/manual turns through query enrichment, retrieval, answer generation, and summary/product-context updates.
- Uploading PDFs into user-scoped advanced RAG storage.
- Retrieving only from uploaded/indexed documents for the current user.

Core principles already baked into the repo:

- Frontend is pluggable: desktop native, desktop browser fallback, extension, future cloud/mobile/bot.
- Backend audio contract stays stable: stereo PCM16 at 16kHz, left channel = Customer/system audio, right channel = Worker/mic.
- Providers are selected by config: ASR, translation, LLM, RAG.
- RAG must be user-scoped.
- Live transcription must not wait for Live Assist/RAG/LLM.
- Worker turns must update conversation state but must not produce Live Assist answers.
- Customer turns produce answers only after utterance finalization.
- Experimental echo suppression exists but should remain disabled in stable mode.
- Future agents/tools/MCP should plug in via clear seams.

## 2. Repository Shape

High-level folder structure:

```text
live-assist-mvp/
  backend/
    live_assist/
      api/
      audio/
      core/
      documents/
      future/
      ingestion/
      live_cycle/
      mcp/
      providers/
      retrieval/
      storage/
    runtime/
      rag/
    data/
    tests/
    scripts/
    requirements.txt
  config/
    live_assist.example.json
    live_assist.local.json        # local only; may contain secrets
  docs/
  frontends/
    desktop-electron/
    chrome-extension/
  web scoket streaming/
    macos/
    windows/
  scripts/
```

Important note: there is a typo/spaced folder name: `web scoket streaming`. The Electron main process currently expects the native helper under `native-audio-capture/macos`, while the Swift code is present under `web scoket streaming/macos`. If the app currently runs locally, there may be a symlink, copied folder, or local untracked adjustment. Before packaging, normalize this into a clean folder such as `native-audio-capture/macos`.

## 3. Runtime Components

There are three main runtime processes for the desktop MVP:

1. API backend, Terminal 1:
   - FastAPI app.
   - Handles `/livefeedback/webhook`, `/livefeedback/manual_question`, `/documents/upload`, `/documents/jobs/{job_id}`, `/documents`.
   - Runs Live Assist LangGraph workflow.

2. Audio websocket backend, Terminal 2:
   - Receives stereo PCM audio from Electron/native helper on port `8089`.
   - Splits channels.
   - Sends per-speaker audio to Sarvam streaming ASR.
   - Emits partial/final transcript events to UI.
   - Forwards finalized turns to API backend.

3. Electron desktop app, Terminal 3:
   - UI shell.
   - Starts/stops native macOS audio helper.
   - Receives backend transcript/assist websocket events.
   - Renders Live Assist and Live Transcription tabs.

Native helper:

- Swift macOS helper using:
  - `AVAudioEngine` for mic/default input capture.
  - `ScreenCaptureKit` for system/default output capture.
  - `URLSessionWebSocketTask` for sending PCM to websocket backend.
- Current production-ish path is native stable mode.
- Browser `desktopCapturer` path remains as fallback/diagnostic, not preferred.

## 4. Configuration Model

Primary config loader:

- `backend/live_assist/core/config.py`

Config sources:

1. `config/live_assist.local.json` if present.
2. `config/live_assist.example.json` as template/reference.
3. `.env` at project/backend/current directory levels.
4. Environment variables override JSON values.

Important: never commit real API keys. `config/live_assist.local.json`, `.env`, virtualenvs, runtime data, Chroma stores, and local permissions are machine-specific.

Important config keys:

```json
{
  "INPUT_SOURCE": "desktop_native_stable",
  "DESKTOP_AUDIO_CAPTURE_MODE": "desktop_native_stable",
  "LIVE_ASSIST_DIAGNOSTICS_ENABLED": false,

  "PYTHON_WS_PORT": 8089,
  "PYTHON_WS_SAMPLE_RATE": 16000,
  "PYTHON_WS_CHUNK_SIZE": 1024,
  "PYTHON_WS_BUFFER_CHUNKS": 6,
  "PYTHON_WS_ENERGY_THRESHOLD": 100,
  "PYTHON_WS_STT_SEND_RMS_FLOOR": 0,
  "PYTHON_WS_LOW_ENERGY_PACKET_TARGET": 3,
  "PYTHON_WS_MAX_UTTERANCE_SECONDS": 20,

  "PYTHON_WS_EXPERIMENTAL_ECHO_TOOLS": false,
  "PYTHON_WS_ECHO_SUPPRESSION_ENABLED": false,
  "PYTHON_WS_MIC_BLEED_SUPPRESSION_ENABLED": false,
  "PYTHON_WS_SIMPLE_OVERLAP_SUPPRESSION_ENABLED": false,

  "ASR_PROVIDER": "sarvam",
  "TRANSLATION_PROVIDER": "sarvam",
  "LLM_PROVIDER": "groq | openai | openai_compatible",
  "LLM_MODEL": "model-name",
  "LLM_STRUCTURED_OUTPUT_MODE": "json_prompt",

  "RAG_PROVIDER": "advanced",
  "RAG_RETRIEVAL_MODE": "hybrid",
  "RAG_TOP_K": 3,
  "RAG_CANDIDATE_LIMIT": 20,
  "RAG_USER_SCOPE_ENABLED": true,
  "RAG_RUNTIME_DIR": "runtime/rag",
  "RAG_PIPELINE_NAME": "default",
  "RAG_CHROMA_COLLECTION": "LiveAssistDocuments",
  "RAG_BM25_INDEX_NAME": "default",

  "LIVE_FEEDBACK_USER_ID": "user_01",
  "LIVE_FEEDBACK_RECENT_TURNS": 5,

  "LANGFUSE_ENABLED": true
}
```

Current caveat: `Settings` code default for `low_energy_packet_target` may differ from local config. The intended current behavior is 3 low-energy processed chunks before final flush. Check the effective runtime config before debugging finalization latency.

## 5. Backend File-Level Explanation

### `backend/live_assist/core/config.py`

Central config and settings.

- Reads JSON config and env files.
- Maps uppercase config keys into pydantic setting field names.
- Holds provider selections, model names, RAG config, audio buffering config, document upload limits, Langfuse settings, future feature flags.
- `workflow_config()` provides prompt/model/RAG config to the graph/LLM layer.

### `backend/live_assist/core/models.py`

Shared pydantic models:

- `Speaker`: `Customer`, `Worker`, `Assistant`, `Unknown`.
- `ProductType`: currently includes ILTS, FGF, FinRakshak, BharatBond, SWP.
- `RewriteQuestion`: query enrichment output. Note spelling is intentionally `rewriten_question` because existing flow uses it.
- `QueryResponse`: final LLM answer wrapper.
- `LiveFeedbackRequest`, `ManualQuestionRequest`.
- `DocumentInfo`, `DocumentUploadResponse`, `JobStatusResponse`, `DocumentListResponse`.
- `TranscriptTurn`, `AssistResult`.

### `backend/live_assist/core/terminal_log.py`

Terminal logging utilities.

- Used for clean API/client timing logs.
- Important distinction:
  - Terminal 2 should show websocket/audio client-side events.
  - Terminal 1 should show API/LangGraph events.

### `backend/live_assist/core/diagnostics.py`

JSONL diagnostic logging.

- Writes detailed events under `backend/data/diagnostics/`.
- Should not block audio path.
- Useful for latency and packet-flow analysis.

### `backend/live_assist/core/observability.py`

Langfuse wrapper.

- Provides `observe(name)`.
- Uses config/env to set Langfuse variables.
- Currently intended to be kept, because Langfuse worked in intern draft and is part of future observability.

### `backend/live_assist/api/app.py`

FastAPI app factory / router registration.

- Includes Live Feedback routes.
- Includes Documents routes.
- Health route exists.

### `backend/live_assist/api/routes/live_feedback.py`

Live Assist API endpoints:

- `POST /livefeedback/webhook`
  - Receives finalized transcript turn from websocket server.
  - Persists transcript.
  - Invokes workflow.
  - Tracks active webhook request count.
  - Logs API timing in Terminal 1.

- `POST /livefeedback/manual_question`
  - Lets UI/manual chat ask a question directly.
  - Runs the same enrichment/RAG/generation path as Customer, without audio.

- `POST /livefeedback/call_end`
  - Clears session store for call end.

### `backend/live_assist/api/routes/documents.py`

Document upload and ingestion routes:

- `POST /documents/upload`
  - Accepts PDF upload.
  - Uses temporary dev `LIVE_FEEDBACK_USER_ID` as user scope until auth exists.
  - Creates document and job records.
  - Starts ingestion in background thread.

- `GET /documents/jobs/{job_id}`
  - Poll ingestion status.

- `GET /documents`
  - Lists documents for current dev user.

### `backend/live_assist/audio/pcm.py`

PCM utilities:

- Converts mono PCM to WAV base64 for Sarvam.
- Calculates RMS.
- Splits stereo PCM16:
  - left = Customer/system.
  - right = Worker/mic.
- Calculates buffering target bytes.

### `backend/live_assist/audio/buffering.py`

Text buffering state:

- `UtteranceState` stores per-speaker partial transcript buffer, silence wait state, interruption flags, utterance id, timestamps.
- `merge_transcript()` merges growing Sarvam partials.
- `build_final_transcript()` creates final text from partial buffer.

### `backend/live_assist/audio/speakers.py`

Speaker normalization and routing helpers.

- Maps raw speaker/channel labels into `Customer` / `Worker`.
- Determines workflow target by speaker.

### `backend/live_assist/audio/websocket_server.py`

Audio websocket server.

Core responsibilities:

- Accepts websocket PCM audio stream.
- Extracts `call_id`/`session_id`.
- Reads binary audio frames.
- Handles optional native metadata frames in diagnostic mode.
- Buffers PCM until target bytes:
  - `target_bytes = chunk_size * 2 bytes/sample * 2 stereo channels * buffer_chunks`.
- Splits stereo PCM into left/right mono channels.
- Calculates RMS per channel.
- Sends both channels to Sarvam STT independently. Intended stable behavior is: do not gate STT on RMS, except optional artificial-silence floor if explicitly enabled.
- Tracks per-speaker silence independently using RMS.
- Finalizes an utterance when that speaker has transcript text and enough consecutive low-energy chunks.
- Emits partial transcript to UI immediately.
- Emits final transcript to UI when flushed.
- For finalized Customer turns, forwards to API Live Assist webhook.
- For finalized Worker turns, forwards to API for context update only.
- Live Assist forwarding runs in background so audio/STT does not wait for RAG/LLM.

Important current flags:

- Stable mode disables echo tools:
  - `PYTHON_WS_EXPERIMENTAL_ECHO_TOOLS=false`
  - `PYTHON_WS_ECHO_SUPPRESSION_ENABLED=false`
  - `PYTHON_WS_MIC_BLEED_SUPPRESSION_ENABLED=false`
  - `PYTHON_WS_SIMPLE_OVERLAP_SUPPRESSION_ENABLED=false`

Historical note:

- Several echo/mic-bleed suppression approaches were tried and caused dropped Worker/mic audio or delays. They remain behind config flags but should not affect stable path.
- Native AEC is deferred.

### `backend/live_assist/providers/asr/sarvam.py`

Sarvam streaming ASR provider wrapper.

- Opens Sarvam streaming STT sessions.
- Used separately for Customer and Worker.

### `backend/live_assist/providers/llm/groq.py`

LLM provider wrapper despite filename `groq.py`.

It now supports:

- `LLM_PROVIDER=groq`
  - Uses Groq OpenAI-compatible endpoint.
  - Reads `GROQ_API_KEY`.

- `LLM_PROVIDER=openai`
  - Uses OpenAI default endpoint.
  - Reads `OPENAI_API_KEY` or `LLM_API_KEY`.

- `LLM_PROVIDER=openai_compatible`
  - Uses arbitrary OpenAI-compatible provider.
  - Reads `LLM_API_KEY` and `LLM_BASE_URL`.
  - Example used locally: LLM API provider at `https://api.llmapi.ai/v1`.

Structured output mode:

- `LLM_STRUCTURED_OUTPUT_MODE=json_prompt` is current default.
- `json_prompt` uses a strict JSON schema prompt instead of native provider structured output.
- This was done because one provider returned `None` from native structured output.
- `native` and `native_fallback` remain available for future providers.

### `backend/live_assist/providers/rag/base.py`

Defines retriever protocol and `RetrievalResult`.

All RAG providers should return:

- `context`
- `rag_top_chunks`
- `raw_chunks`
- `duration_ms`
- metadata

### `backend/live_assist/providers/rag/factory.py`

Builds retriever from config.

- `RAG_PROVIDER=advanced` -> `AdvancedRetriever`.
- `RAG_PROVIDER=legacy_chroma` or `chroma` -> legacy adapter.

### `backend/live_assist/providers/rag/advanced.py`

Advanced user-scoped RAG provider.

- Builds effective flat filters:
  - `chunking_strategy`
  - `user_id` when enabled
  - optional `document_id`
  - optional `source_filename`
- Calls semantic/BM25/hybrid/reranked retrieval.
- Ignores product filters for advanced RAG for now because uploaded chunks do not yet contain extracted product metadata.
- Returns empty context on retrieval exceptions so live transcription does not break.

Recent important bug fix:

- Chroma semantic filter originally passed a multi-key flat dict directly to Chroma, causing:
  - `ValueError: Expected where to have exactly one operator`
- Fixed in `retrieval/advanced_search.py` by converting flat filters to Chroma `$and` format.

### `backend/live_assist/retrieval/advanced_search.py`

Low-level advanced retrieval functions:

- `semantic_search()`
  - Loads SentenceTransformer embedding model.
  - Queries Chroma collection under `runtime/rag/chroma_db`.
  - Uses Chroma `$and` where format for multiple filters.

- `bm25_search()`
  - Loads BM25 pickle and docs JSON under `runtime/rag/bm25`.
  - Applies flat Python metadata filters.

- `reciprocal_rank_fusion()`
  - Combines semantic and BM25 ranks for hybrid mode.

- `rerank_local()`
  - Optional local CrossEncoder reranking.

### `backend/live_assist/ingestion/*`

PDF ingestion pipeline.

- `parser.py`
  - Uses `pypdf.PdfReader`.
  - Extracts page text.

- `chunker.py`
  - Chunks text with overlap.
  - Adds metadata:
    - `chunk_id`
    - `user_id`
    - `document_id`
    - `source_filename`
    - `chunking_strategy`
    - page/section/token metadata
    - `text`
    - `text_with_context`

- `indexer.py`
  - Embeds chunks with SentenceTransformer.
  - Upserts to Chroma collection.
  - Rebuilds BM25 index/docs from chunk JSON files.

- `pipeline.py`
  - Orchestrates parse -> chunk -> optional prefix/refinement -> index -> BM25.

Runtime outputs:

```text
backend/runtime/rag/uploads/
backend/runtime/rag/chunks/
backend/runtime/rag/chroma_db/
backend/runtime/rag/bm25/
```

### `backend/live_assist/documents/*`

Document upload/job persistence.

- `paths.py`
  - Central runtime path helper for uploads/chunks/bm25/chroma.

- `storage.py`
  - SQLite persistence for documents.

- `jobs.py`
  - SQLite persistence for job status/stages.

- `service.py`
  - Validates PDF, saves file, creates job, runs ingestion.

### `backend/live_assist/storage/sqlite.py`

SQLite setup and low-level helpers.

Creates tables for:

- transcript turns
- context/memory
- documents
- document jobs

### `backend/live_assist/storage/transcript_store.py`

Persists transcript turns.

Used for:

- audit/history
- call transcript
- future post-meeting extraction

### `backend/live_assist/storage/context_store.py`

Stores:

- running summaries
- product context
- memory/context state

Used by graph nodes to carry session context across turns.

### `backend/live_assist/live_cycle/state.py`

LangGraph state schema.

Important fields include:

- `speaker`
- `turn_text`
- `question`
- `rewriten_question`
- `last_5_turns`
- `running_summary`
- `product_context`
- `manual_question`
- `should_generate_answer`
- `chunk_id`
- `turn_id`
- `trace_id`
- `utterance_id`

### `backend/live_assist/live_cycle/service.py`

Workflow service layer.

Responsibilities:

- Normalize speaker.
- Persist transcript turn.
- Decide whether workflow target is Customer answer path or Worker context-only path.
- Invoke LangGraph in `asyncio.to_thread`.
- Return `AssistResult`.
- Persist assistant answer as transcript turn when generated.

Important behavior:

- `asyncio.to_thread` keeps FastAPI event loop free while synchronous LangGraph/LLM/RAG work runs in a worker thread.
- The webhook response still waits for the worker result, but it does not block the event loop globally.

### `backend/live_assist/live_cycle/graph.py`

Main LangGraph flow.

Current graph:

```text
START
  -> ingest_turn
  -> update_product_context
  -> maybe_update_summary
  -> route_by_speaker

Customer/manual route:
  -> enrich_query
  -> retrieve_knowledge
  -> generate_assist_response
  -> END

Worker route:
  -> context_only
  -> END
```

Current intended behavior:

- Every finalized transcript turn enters graph.
- Customer turn:
  - updates conversation turns.
  - updates product context.
  - maybe updates summary.
  - enriches query.
  - retrieves RAG context.
  - generates final answer.

- Worker turn:
  - updates conversation turns.
  - updates product context.
  - maybe updates summary.
  - does not call enrichment/RAG/generation.

- Manual chat:
  - runs answer route like Customer.

Conversation turn logic:

- Same consecutive speaker chunks are appended to the same conversation turn.
- Speaker change creates new turn.
- `last_5_turns` is FIFO based on `LIVE_FEEDBACK_RECENT_TURNS`.
- Summary updates every `LIVE_FEEDBACK_RECENT_TURNS` conversation turns.
- Product context persists per session.

Known limitations:

- LangGraph uses in-memory `MemorySaver`, while SQLite context store holds summaries/product context. Future production should replace/extend checkpointer persistence.
- Product metadata extraction from uploaded PDFs is not yet implemented. Product detection currently relies on query text/product aliases.

## 6. Frontend File-Level Explanation

### `frontends/desktop-electron/main.js`

Electron main process.

Responsibilities:

- Creates browser window.
- Grants media/display permissions.
- Exposes runtime config over IPC.
- Exposes desktop source picker for browser fallback.
- Starts/stops native Swift helper using `spawn('swift', args)`.
- Pipes native helper logs to renderer.
- Forwards native backend events to renderer.

Configurable values:

- `DESKTOP_AUDIO_CAPTURE_MODE`
- `DESKTOP_STREAM_WS_URL`
- `DESKTOP_API_URL`
- `PYTHON_WS_PORT`
- `API_PORT`
- `DESKTOP_NATIVE_CHUNK_FRAMES`
- `LIVE_ASSIST_DIAGNOSTICS_ENABLED`

### `frontends/desktop-electron/preload.js`

Context bridge.

Exposes safe APIs:

- runtime config
- source picker
- native audio start/stop
- native audio logs/events

Note: there was previously a preload error around `module not found: path`; this was fixed by keeping Node-only imports in preload/main and safe bridge usage in renderer.

### `frontends/desktop-electron/renderer.js`

Renderer UI logic.

Responsibilities:

- Loads runtime config.
- Starts native capture in stable mode.
- Maintains recording session ids.
- Handles direct websocket messages for browser fallback.
- Handles native backend events for native mode.
- Renders transcript partials/finals.
- Renders Live Assist answers/errors/pending entries.
- Sends manual assist questions to API.

Transcript UI behavior:

- Partial transcript entries update live draft entries.
- Final transcript entries finalize the draft or append a new entry.
- Older final transcript entries should not be overwritten.

Live Assist UI behavior:

- Live Assist tab shows generated answers and manual question answers.
- Manager/Worker turns should not produce Live Assist pending/no-match cards.

Known UI caveat:

- `LIVE_ASSIST_PENDING` support was discussed/partially shaped historically. Ensure current renderer behavior matches backend event types if adding/altering pending events.

### `frontends/desktop-electron/index.html`

Single-page Electron UI.

Tabs:

- Live Assist
- Live Transcription

Includes source picker modal for browser fallback.

### `frontends/desktop-electron/audio-processor.js`

Browser fallback AudioWorklet.

Used when Electron browser capture path is enabled, not the main stable path.

### `frontends/chrome-extension/*`

Early extension source.

Not currently central/default. Future frontend should use the same backend audio/transcript contracts.

## 7. Native macOS Audio Helper

Location currently:

```text
web scoket streaming/macos/Sources/NativeAudioStreamer/main.swift
```

Primary roles:

- Capture mic/default input via `AVAudioEngine`.
- Capture system audio/default output via `ScreenCaptureKit`.
- Resample both to 16kHz.
- Mix into stereo PCM16:
  - left = system/customer
  - right = mic/worker
- Send chunks over websocket to `ws://127.0.0.1:8089?call_id=...&session_id=...`.

Important current design decisions:

- Stable mode does not automatically restart mic engine on device changes because CoreAudio restart caused `-10868` errors.
- In stable mode, if input changes or callbacks stop:
  - log warning.
  - user should Stop/Start Listening to pick new default input.
- Diagnostic mode can attempt restart and print packet-level logs.
- External headset/AirPods support:
  - uses OS default input.
  - install tap with `format: nil`, allowing device-provided format.
  - supports Float32, Int16, Int32 PCM extraction.
- Mixer does not wait for both sides:
  - if one side has enough frames, missing side is padded with silence.
  - this prevents mic-only/headset from being blocked by silent system channel.

macOS permissions needed:

- Microphone permission for terminal/app host.
- Screen & System Audio Recording permission for ScreenCaptureKit system audio.
- After changing permissions, quit/reopen Terminal/Electron host.

## 8. Current Audio/STT Buffering Flow

End-to-end:

```text
Native helper
  -> websocket binary PCM frame
  -> websocket_server.py
  -> audio_buffer accumulates
  -> when target bytes reached
  -> split stereo into left/right
  -> calculate RMS
  -> enqueue Customer STT chunk
  -> enqueue Worker STT chunk
  -> per-speaker STT sender sends to Sarvam
  -> Sarvam partial text receiver
  -> partial transcript event to UI immediately
  -> merge partial into per-speaker utterance buffer
  -> silence counting with RMS
  -> after N low-energy chunks, flush final utterance
  -> final transcript event to UI
  -> API webhook in background
```

Current intended policy:

- RMS should not gate STT.
- RMS is for:
  - silence/finalization.
  - diagnostics.
  - optional padded/artificial silence skip only if explicitly enabled.
- Final flush rule:
  - once a speaker has partial text and is waiting for silence,
  - count processed chunks for that speaker where RMS < threshold,
  - flush after `PYTHON_WS_LOW_ENERGY_PACKET_TARGET`, intended 3.
- Customer and Worker finalization run independently.

Why this matters:

- Earlier broken behavior gated STT with RMS > threshold, causing quiet speech/chunks to be lost.
- Later suppression attempts added delay/loss. Stable path should avoid suppression.

## 9. Current Live Assist Flow

Only finalized transcript chunks should call Live Assist.

Customer:

```text
final Customer transcript
  -> /livefeedback/webhook
  -> persist transcript
  -> LangGraph
  -> ingest_turn
  -> update_product_context
  -> maybe_update_summary
  -> enrich_query
  -> retrieve_knowledge
  -> generate_assist_response
  -> persist assistant answer
  -> return result to websocket/UI
```

Worker:

```text
final Worker transcript
  -> /livefeedback/webhook
  -> persist transcript
  -> LangGraph
  -> ingest_turn
  -> update_product_context
  -> maybe_update_summary
  -> context_only
  -> no answer
```

Manual question:

```text
UI manual input
  -> /livefeedback/manual_question
  -> Customer-like query route
  -> enrich_query
  -> retrieve_knowledge
  -> generate_assist_response
```

Important business logic:

- Customer turns trigger answer generation.
- Worker turns only update context.
- Same speaker consecutive final chunks are merged into one conversation turn in context.
- Different speaker creates a new turn.
- After recent turn window is full, summary updates and FIFO window continues.

## 10. Current RAG Flow

Advanced RAG is now default.

PDF upload:

```text
POST /documents/upload
  -> validate PDF
  -> save upload
  -> create SQLite document/job records
  -> background ingestion job
  -> parse PDF
  -> chunk pages
  -> embed chunks
  -> upsert Chroma
  -> rebuild BM25
  -> mark document ready
```

RAG retrieval during Live Assist:

```python
query = state.rewriten_question
user_id = state.user_id or settings.live_feedback_user_id
retriever = build_rag_retriever(settings)
result = retriever.retrieve(query=query, user_id=user_id, filters=...)
return context/rag_top_chunks/rag_retrieve_duration_ms
```

Interpretation:

- `state.rewriten_question`: enriched/RAG-friendly customer query produced by LLM1.
- `user_id`: temporary dev user id until auth exists.
- `build_rag_retriever(settings)`: chooses `AdvancedRetriever` or legacy based on config.
- `retrieve()`: queries only chunks for the current user when user scoping is enabled.
- Result goes to final generation LLM.

Current advanced RAG storage:

```text
backend/runtime/rag/uploads/
backend/runtime/rag/chunks/
backend/runtime/rag/chroma_db/
backend/runtime/rag/bm25/
```

Current example verified:

- Uploaded Finideas PDF under user `user_01`.
- Chunks include Finideas, ILTS, FGF, FinRakshak.
- Direct retrieval now returns chunks for:
  - `What is ILTS plan of finideas?`
  - `ILTS Relax Plan`
  - `minimum investment required in ILTS`

Important:

- Advanced RAG does not use old static `backend/rag_chunks_improved.json` at runtime.
- Advanced RAG does not use old legacy `backend/chroma_db` unless `RAG_PROVIDER` is set to legacy.
- Copying a file into a folder is not enough; user must upload via `/documents/upload` so ingestion/indexing runs.

## 11. Logging And Diagnostics

Current desired concise logs:

Backend Terminal 2 / websocket side:

- Customer chunk flushed with text and timestamp.
- Client-side timing around ASR/final flush/webhook.
- Optional detailed audio logs only in diagnostic mode.

Backend Terminal 1 / API side:

- `Enriched query created | query=...`
- `Top 3 chunks retreived | duration_ms=... | chunks=N`
- `Final generation | duration_ms=... | answer_len=N`
- `[APITiming]` for webhook/graph/enrichment/retrieval/generation.

Important logging lesson:

- Do not print API step timings in Terminal 2 after webhook response as normal live timings. That made delays look like they happened later than they did.
- API execution logs belong to Terminal 1.
- Websocket/audio client-side logs belong to Terminal 2.
- Logging must not add provider/API calls.

## 12. Major Development History And Decisions

### Audio capture debugging

Initial issue:

- Electron browser capture sent only one audio chunk.
- Both mic and tab tracks ended.
- Root cause was around Electron/browser desktop capture fragility on macOS.

Actions:

- Added source-node retention and diagnostics.
- Added track lifecycle logs.
- Isolated mic-only path.
- Verified mic-only worked.
- Determined Electron `desktopCapturer` is fragile for production system audio.

Decision:

- Use native desktop audio helper for production desktop capture.
- Keep Electron for UI shell.
- Keep browser capture only as fallback/diagnostic.

### Native capture

Built macOS native helper:

- Mic via AVAudioEngine.
- System audio via ScreenCaptureKit.
- Stereo PCM contract unchanged.
- External headset/AirPods support via OS default input.
- Stable mode avoids automatic mic restart.

Known future:

- Windows helper should use WASAPI loopback for system output and WASAPI/default input for mic.
- Linux deferred; likely PipeWire/PulseAudio monitor source.

### Echo suppression attempts

Observed issue:

- Speaker audio can bleed into built-in mic, causing Customer text to appear as Worker.

Tried:

- Text-level similarity suppression.
- Source-level mic-bleed suppression.
- Simple overlap suppression.

Result:

- Suppression created dropped Worker chunks, messy timing, and headset issues.

Decision:

- Stable MVP disables all suppression.
- Product assumption: headset support first.
- Native AEC/source-level echo cancellation deferred.
- Experimental code can remain but must be behind `PYTHON_WS_EXPERIMENTAL_ECHO_TOOLS=false`.

### STT and buffering

Important correction:

- STT should not require RMS > threshold.
- RMS threshold is only for finalization and diagnostics.
- Partial ASR text should render immediately.
- Final transcript should be sent to Live Assist after silence count.

### Live Assist graph

Refactored intended flow:

- Every final turn enters LangGraph.
- Customer/manual route gets enrichment -> RAG -> answer.
- Worker route updates context only.
- Last 5 turns and running summary/product context are maintained.

### LLM provider

Added OpenAI-compatible provider config.

- Provider can be switched from config only:
  - `LLM_PROVIDER`
  - relevant key
  - `LLM_BASE_URL`
  - `LLM_MODEL`
- `json_prompt` structured mode became default due to provider-native structured output returning `None`.

### Advanced RAG / PDF upload

Integrated user-scoped async PDF ingestion.

- Advanced RAG default.
- Legacy Chroma still available behind config.
- Langfuse wrapper added.
- Retrieval node only changed retrieval behavior; transcription, speaker handling, query enrichment, summary/context, answer generation remain owned by live flow.

## 13. Future Architecture Plan

Build sequence currently planned:

1. Sequence Step 2 first: PDF Upload + Advanced Retrieval Integration.
   - This has been implemented in backend.
   - Needs further hardening/tests/UI upload flow.

2. Functional UI later:
   - Sign up.
   - Setup.
   - PDF upload.
   - Live Assist.
   - Placeholders: Calendar, Pre meeting, Post meeting, Configure.
   - User will provide a separate draft UI folder later.

3. Entity extraction after meeting ends:
   - Integrate `Extractor Code`.
   - Clean full call transcript.
   - Extract grounded entities with transcript evidence.
   - Store processed entities.

4. Post-meeting flow:
   - Integrate useful parts from `Sales_Call_Assistant-main`.
   - Rationalize Yashika's UI into current frontend.

5. Pre-meeting flow:
   - Build UI and backend connected to entity-extraction table/calendar dummy.

6. Multi-agent flow:
   - Fold useful pieces from `Multi_agent-main`.
   - Add question agent, stage agent, orchestrator-style routing.
   - New agents should be one folder + registration, not graph rewrites.

7. Local ASR:
   - `Final Project` local Whisper ASR is last.
   - It should plug behind `ASR_PROVIDER`.

Long-term seams already present:

- `providers/asr`
- `providers/translation`
- `providers/llm`
- `providers/rag`
- `future/agents.py`
- `future/integrations.py`
- `future/memory.py`
- `mcp/client.py`
- `mcp/server_tools.py`
- feature flags in config

## 14. Current Known Risks / Cleanup Needed

1. Folder naming/path mismatch
   - Native Swift code lives under `web scoket streaming/macos`.
   - Electron expects `native-audio-capture/macos`.
   - Normalize before packaging.

2. Secrets
   - Local config may contain real API keys.
   - Do not commit local config or `.env`.
   - Rotate any keys pasted in chat before GitHub/Azure.

3. Auth/session not implemented
   - `LIVE_FEEDBACK_USER_ID=user_01` is temporary.
   - Uploads and retrieval are user-scoped structurally, but true auth is missing.

4. Advanced RAG tests incomplete
   - Some unit sanity exists under `backend/tests`.
   - `pytest` may not be installed locally.
   - Need proper tests for upload, user isolation, semantic/BM25/hybrid/reranked modes.

5. Product metadata extraction missing
   - Uploaded chunks do not yet include extracted product metadata.
   - Advanced RAG ignores product filters for now.
   - Future setup flow should extract product/company context from PDFs.

6. Echo/AEC unresolved
   - Stable headset path works better.
   - Built-in speaker + built-in mic can still echo.
   - Native AEC / OS voice-processing should be investigated later.

7. UI still MVP
   - Desktop UI is minimal and not the planned full signup/setup app.
   - No PDF upload UI yet.
   - Manual upload/test is via API.

8. Runtime data is local
   - `backend/runtime/rag`, `backend/data`, Chroma/BM25 indexes are local generated artifacts.
   - Deployment needs persistent storage strategy.

9. LangGraph checkpoint
   - Current graph compiles with `MemorySaver`.
   - SQLite context store exists, but durable graph checkpointing needs production decision.

10. Observability
   - Langfuse wrapper exists.
   - Need verify every critical graph node has useful traces and no secret leakage.

## 15. How To Test Current Advanced RAG Manually

From `backend/`, start API backend. Then:

Upload PDF:

```bash
curl -F "file=@/absolute/path/to/file.pdf" http://127.0.0.1:8000/documents/upload
```

Poll job:

```bash
curl http://127.0.0.1:8000/documents/jobs/<job_id>
```

List documents:

```bash
curl http://127.0.0.1:8000/documents
```

Check chunks:

```bash
cd "/Users/shubham/Downloads/Both Code Files/live-assist-mvp/backend"
ls runtime/rag/chunks
rg -n "ILTS|Finideas|Relax|FGF|FinRakshak" runtime/rag/chunks
```

Direct retrieval check:

```bash
cd "/Users/shubham/Downloads/Both Code Files/live-assist-mvp/backend"
.venv311/bin/python - <<'PY'
from live_assist.core.config import get_settings
from live_assist.providers.rag.factory import build_rag_retriever

s = get_settings()
r = build_rag_retriever(s)
res = r.retrieve(query="What is ILTS Relax Plan?", user_id=s.live_feedback_user_id)
print("chunks", len(res.rag_top_chunks), "duration", round(res.duration_ms, 2))
print("metadata", res.metadata)
for i, chunk in enumerate(res.rag_top_chunks, 1):
    print("---", i, "---")
    print(chunk[:500])
PY
```

Manual Live Assist question:

```bash
curl -X POST http://127.0.0.1:8000/livefeedback/manual_question \
  -H "Content-Type: application/json" \
  -d '{"call_id":"rag-debug-1","question":"What is ILTS Relax Plan?","source":"agent_manual_question","metadata":{}}'
```

## 16. How To Test Desktop Audio Path

Expected terminal layout:

Terminal 1: API backend.

Terminal 2: websocket audio server.

Terminal 3: Electron app.

Desktop flow:

1. Ensure API and websocket server are running.
2. Ensure macOS permissions:
   - Microphone.
   - Screen & System Audio Recording.
3. Select headset/default input before starting app for stable mode.
4. Start Electron.
5. Click Start Listening.
6. Speak into mic and play meeting/system audio.
7. Confirm:
   - Native logs show mic/system energy.
   - Backend receives audio.
   - Live Transcription shows partial/final transcript.
   - Customer final turn triggers Live Assist answer.
   - Worker final turn updates context only.

## 17. Guidance For Future Coding Agents

Do not start by changing audio again unless the bug is clearly in audio. The most fragile parts historically were audio capture and suppression. Stable mode should remain simple.

When debugging:

1. Determine which layer is failing:
   - native capture
   - websocket receive
   - STT send
   - STT text receive
   - final flush
   - API webhook
   - graph enrichment
   - RAG retrieval
   - final generation
   - UI render

2. Preserve separation:
   - transcript UI should be immediate.
   - Live Assist can be slower but must not block transcript.
   - Worker turns must not produce answers.
   - RAG failure must return empty context/NO_MATCH, not break live transcription.

3. Prefer config switches over hardcoded behavior.

4. Keep advanced RAG user-scoped.

5. Do not re-enable echo suppression by default.

6. Do not put secrets in source or docs.

7. If adding UI signup/setup, do not disturb the proven backend contracts:
   - `/documents/upload`
   - `/livefeedback/webhook`
   - `/livefeedback/manual_question`
   - stereo PCM websocket contract

8. For future provider support:
   - add provider behind existing interface/factory.
   - add config keys.
   - do not branch business logic directly on vendor APIs.

9. For future multi-agent work:
   - add nodes/agents around current graph, not by replacing transcript/audio/RAG foundations.

10. For future packaging:
   - normalize native helper path.
   - create clear Mac/Windows helper directories.
   - move runtime data paths to configurable persistent volumes.
   - add CI checks for backend tests and frontend install/build.

## 18. Minimal File Bundles For Interns / Other Agents

The codebase has several independent concerns. When giving work to an intern or another AI, do not send the full repo unless they need the whole product. Use the smallest bundle that matches the task.

### Audio Capture + ASR Only

Use this when the task is noise removal, mic/system capture, audio packet quality, ASR delay, Sarvam streaming, or stereo channel correctness.

Must send native macOS capture:

```text
web scoket streaming/macos/Package.swift
web scoket streaming/macos/README.md
web scoket streaming/macos/Sources/NativeAudioStreamer/main.swift
web scoket streaming/macos/Sources/NativeAudioProbe/main.swift
```

Must send backend audio/ASR receiver:

```text
backend/live_assist/audio/websocket_server.py
backend/live_assist/audio/pcm.py
backend/live_assist/audio/buffering.py
backend/live_assist/audio/speakers.py
backend/live_assist/providers/asr/sarvam.py
backend/live_assist/core/config.py
backend/live_assist/core/models.py
backend/live_assist/core/diagnostics.py
backend/live_assist/core/terminal_log.py
backend/requirements.txt
config/live_assist.example.json
```

Optional only if they need Electron start/stop integration:

```text
frontends/desktop-electron/main.js
frontends/desktop-electron/preload.js
frontends/desktop-electron/renderer.js
frontends/desktop-electron/index.html
frontends/desktop-electron/package.json
frontends/desktop-electron/package-lock.json
```

Do not send:

```text
node_modules/
.venv/
.venv311/
runtime/
data/
chroma_db/
config/live_assist.local.json
.env
live_cycle/
retrieval/
documents/
ingestion/
```

Main file for noise removal:

```text
web scoket streaming/macos/Sources/NativeAudioStreamer/main.swift
```

Important areas inside it:

- `monoSamples(...)`
- `resampleLinear(...)`
- `StereoMixer`
- `MicCapture`
- `SystemAudioCapture`

Backend verification file:

```text
backend/live_assist/audio/websocket_server.py
```

### Live Assist Pipeline Only

Use this when the task is query enrichment, RAG answer generation, turn/context memory, product context, summary, manual question behavior, or API workflow.

Must send:

```text
backend/live_assist/api/app.py
backend/live_assist/api/routes/live_feedback.py

backend/live_assist/live_cycle/state.py
backend/live_assist/live_cycle/service.py
backend/live_assist/live_cycle/graph.py

backend/live_assist/core/config.py
backend/live_assist/core/models.py
backend/live_assist/core/terminal_log.py
backend/live_assist/core/diagnostics.py
backend/live_assist/core/observability.py

backend/live_assist/providers/llm/groq.py

backend/live_assist/providers/rag/base.py
backend/live_assist/providers/rag/factory.py
backend/live_assist/providers/rag/advanced.py
backend/live_assist/providers/rag/legacy_chroma.py
backend/live_assist/providers/rag/chroma.py

backend/live_assist/retrieval/advanced_search.py
backend/live_assist/documents/paths.py

backend/live_assist/storage/sqlite.py
backend/live_assist/storage/transcript_store.py
backend/live_assist/storage/context_store.py

backend/requirements.txt
config/live_assist.example.json
LIVE_ASSIST_CONTEXT_HANDOFF.md
```

Optional if they need PDF upload/advanced RAG ingestion:

```text
backend/live_assist/api/routes/documents.py
backend/live_assist/documents/
backend/live_assist/ingestion/
```

Optional if they need current local indexed RAG data:

```text
backend/runtime/rag/
```

This is generated local data, not clean source code.

Do not send:

```text
backend/live_assist/audio/
backend/live_assist/providers/asr/
frontends/
web scoket streaming/
backend/.venv/
backend/.venv311/
config/live_assist.local.json
.env
```

Start reading from:

```text
backend/live_assist/live_cycle/graph.py
```

Then read:

```text
backend/live_assist/api/routes/live_feedback.py
backend/live_assist/live_cycle/service.py
backend/live_assist/providers/llm/groq.py
backend/live_assist/providers/rag/advanced.py
```

## 19. `Multi_agent-main` Analysis

`Multi_agent-main` is a separate standalone prototype for sales-call stage and question guidance. It is not yet integrated into `live-assist-mvp`.

It contains two overlapping implementations:

1. Direct function orchestrator:

```text
agents/sales_call_agent.py
```

2. LangGraph implementation:

```text
graph/state.py
graph/workflow.py
graph/nodes/*
```

The LangGraph implementation is structurally closer to the target `live-assist-mvp` approach, but the direct function orchestrator contains extra useful behavior such as auto-moving to the next stage when checklist completion reaches a threshold.

### Current Standalone Flow

FastAPI app:

```text
Multi_agent-main/main.py
```

Endpoints:

```text
GET /
POST /analyze
POST /upload
POST /reset
```

`POST /analyze` accepts:

```json
{
  "speaker": "customer/advisor",
  "transcript": "text"
}
```

It calls:

```python
sales_call_agent(
    transcript=request.transcript,
    speaker=request.speaker.lower(),
    previous_stage=previous_stage,
    checklist_status_by_stage=checklist_status_by_stage,
    conversation_window=conversation_window,
)
```

Important limitation: state is stored in global variables:

```python
previous_stage = None
conversation_window = []
checklist_status_by_stage = {}
```

This is acceptable only for a local single-user demo. It is not session-safe or deployable as-is.

### Current LangGraph Flow

`graph/workflow.py` builds:

```text
stage_node
  -> checklist_node
      -> stage_pitch_node -> END   # if stage changed
      -> question_node    -> END   # if stage stayed same
```

Routing rule:

```python
if previous_stage is not None and previous_stage != active_stage:
    return "stage_pitch_node"
return "question_node"
```

Meaning:

- If a new stage is detected, generate a stage transition pitch.
- If the stage is unchanged, suggest the next best question.

### `Multi_agent-main` File Roles

#### `main.py`

Standalone FastAPI demo app.

- Hosts static UI.
- Accepts a single pasted transcript turn.
- Accepts uploaded transcript files: PDF, DOCX, TXT.
- Splits uploaded transcripts into speaker turns.
- Processes only first six turns in upload mode.
- Mutates global in-memory stage/checklist/conversation state.

#### `graph/state.py`

Defines `LiveAssistState` as a `TypedDict`.

Important fields:

```text
speaker
transcript
previous_stage
previous_stage_before_detection
checklist_status_by_stage
conversation_window
stage_detection
active_stage
checklist
stage_completed
next_best_question
stage_pitch
suggested_question
llm_usage
result
```

#### `graph/nodes/stage_node.py`

Calls:

```python
detect_stage(...)
```

Then:

- stores stage detection result
- stores previous stage before detection
- applies `transition_allowed`
- sets `active_stage`
- updates rolling conversation window

#### `graph/nodes/checklist_node.py`

Calls:

```python
checklist_agent(stage, transcript, current_status)
```

Then updates:

- current checklist result
- `checklist_status_by_stage`
- `next_best_question`
- `stage_completed`

Current graph completion rule is strict:

```python
completion_percent == 100
```

The direct function flow uses `>= 95.0`.

#### `graph/nodes/stage_pitch_node.py`

If stage changed, calls:

```python
generate_stage_pitch(...)
```

Output includes:

- pitch
- objective
- covered item summary
- focus items
- next question
- reason

#### `graph/nodes/question_node.py`

Sets:

```python
suggested_question = checklist_result.get("next_best_question")
```

This is the simplest "question agent" output.

#### `agents/call_stage_agent.py`

Stage detection agent.

Current behavior:

- Loads stage config.
- Sends current transcript, previous stage, and last 5 conversation turns to LLM.
- Expects JSON-only classification.
- Adds transition control:
  - blocks low-confidence stage changes.
  - blocks backward jumps below a higher confidence threshold.
  - blocks large jumps below a higher confidence threshold.

Current stage order:

```text
Introduction
Client Profile
Awareness
Plan Discussion
Cost
Advisory Services
Closing
```

Major issues:

- hardcoded API key
- hardcoded Windows config path
- hardcoded model
- standalone OpenAI client instead of `live-assist-mvp` provider wrapper

#### `agents/checklist_agent.py`

Checklist and next-question agent.

Current behavior:

- Loads checklist config by stage.
- Normalizes current stage checklist status.
- Sends current transcript and current checklist status to LLM.
- Extracts actual values, not booleans.
- Merges new extracted values into existing status.
- Computes:
  - covered items
  - missing items
  - completion score
  - completion percent
  - next best question

Example stored value:

```json
"investment_amount": ["25 lakh initially"]
```

Major issues:

- hardcoded API key
- hardcoded Windows config path
- hardcoded model
- not using central config or provider wrapper

#### `agents/sales_call_agent.py`

Direct non-LangGraph orchestrator.

Flow:

```text
detect_stage
  -> choose active stage
  -> checklist_agent
  -> if stage complete, move to next stage
  -> generate stage assistance
  -> if stage changed, generate stage pitch
  -> calculate total LLM usage
  -> return combined result
```

This direct flow has richer orchestration than the graph flow:

- auto-advances stage when completion >= 95%
- generates stage assistance summary
- calculates total LLM usage across stage/checklist/pitch calls

But it is less modular than the graph implementation.

#### `configs/call_stage_config.json`

Defines stage taxonomy:

```text
Introduction
Client Profile
Awareness
Plan Discussion
Cost
Advisory Services
Closing
```

Each stage has:

- description
- keywords
- examples

#### `configs/checklist_config.json`

Defines checklist items per stage.

Important mismatch: this file contains extra stages that `call_stage_config.json` does not classify:

```text
Need & Product Fitment
Product Pitch
Risk & Compliance
Objection Handling
Intent Confirmation
```

These are currently unused unless the stage taxonomy is expanded.

#### `index.html` and `static/script.js`

Standalone demo UI.

Shows:

- current call stage
- confidence
- stage completed
- checklist progress
- next question
- covered/missing items
- conversation history
- reasoning cards

This UI should not be copied into the current desktop app as-is.

#### Empty / Draft Files

These appear empty or effectively unused:

```text
agents/action_agent.py
agents/rag_agent.py
agents/response_merger.py
router/router.py
tools/crm_tool.py
tools/email_tool.py
tools/teams_tool.py
tests/test_router.py
docs/agent_contract.md
docs/notes.md
```

#### Tests

Tests are mostly script-style LLM demos, not isolated unit tests:

```text
test_graph.py
tests/test_call_stage.py
tests/test_checklist.py
test_api.py
```

They make live LLM calls and print/write traces. They should be converted into real tests with mocked LLM responses before integration.

### What Is Reusable From `Multi_agent-main`

Reusable concepts:

- Stage taxonomy.
- Stage detection prompt logic.
- Stage transition safety rules.
- Checklist status model using extracted values.
- Next-best-question generation from missing checklist items.
- Stage-pitch generation on stage changes.
- Rolling 5-turn conversation window.

Best reusable source files:

```text
graph/workflow.py
graph/nodes/*
agents/call_stage_agent.py
agents/checklist_agent.py
agents/sales_call_agent.py
configs/*
```

Do not copy as-is. Recreate inside `live-assist-mvp` using current config, provider, graph, storage, logging, and response patterns.

### What Must Not Be Carried Over As-Is

Do not carry over:

- hardcoded API key
- hardcoded Windows paths
- hardcoded model names
- global FastAPI state
- standalone UI
- direct OpenAI client creation
- empty draft tools/agents
- script-style tests as real tests

### Integration Direction For `live-assist-mvp`

Desired eventual behavior:

On each finalized Customer turn, all three capabilities should be evaluated:

1. RAG answer agent
2. Question agent
3. Stage agent / stage pitch agent

Priority:

```text
RAG answer > question suggestion > stage guidance
```

Meaning:

- If RAG generates a useful answer, UI should prioritize that.
- Question suggestion and stage guidance can still be computed and shown lower priority or in separate sections/cards.
- Worker turns should update conversation context and may update stage/checklist state, but should not generate RAG answers.

Recommended implementation shape:

- Add stage/checklist state fields into existing `live_assist.live_cycle.state.LiveAssistState`.
- Add a new module under `backend/live_assist/live_cycle/agents/` or `backend/live_assist/providers/sales_guidance/`.
- Port prompts/configs into central config-controlled files.
- Use existing `GroqLLM`/OpenAI-compatible wrapper, not direct OpenAI clients.
- Persist stage/checklist state through existing SQLite context store or a new session-context table.
- Extend current graph after `maybe_update_summary`:

```text
ingest_turn
  -> update_product_context
  -> maybe_update_summary
  -> update_stage_context
  -> update_checklist_context
  -> route_by_speaker

Customer/manual:
  -> enrich_query
  -> retrieve_knowledge
  -> generate_assist_response
  -> assemble_multi_agent_result

Worker:
  -> context_only
  -> assemble_context_update_result
```

Alternative if latency is too high:

```text
Customer turn:
  -> RAG answer path first
  -> stage/question agents in background
```

But the user preference stated so far is: all 3 should work and be tested for every turn, with RAG having display priority.

### Open Decisions For Future Multi-Agent Plan

Before implementation, lock these decisions:

1. Whether stage/checklist agents run for Worker turns too.
   - Recommendation: yes, for context/checklist updates, but no RAG answer.

2. Whether question/stage agents run synchronously after RAG or in parallel/background.
   - Recommendation: initially fixed chaining after RAG for simplicity and testability; later parallelize if latency is high.

3. Where outputs show in UI.
   - Recommendation: Live Assist tab gets cards in priority order:
     - Answer
     - Suggested question
     - Stage guidance
     - Current stage/checklist status

4. Whether to expand the stage taxonomy to match all checklist stages.
   - Recommendation: yes, but as a deliberate config change, not silently.

5. Persistence model.
   - Recommendation: store stage/checklist state per `user_id + session_id` in SQLite context store first, then migrate to durable memory later.

### Security Warning

`Multi_agent-main` contains hardcoded API keys in source files. These keys should be considered compromised and rotated before any GitHub/Azure use.
