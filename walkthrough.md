# Walkthrough: Generic Multi-Company Live Assist

We have successfully implemented all proposed changes to make the Live Assist RAG and conversation intelligence system fully generic and adaptable to any company (e.g., CarDekho, BharatPay, etc.) without leaking context across sessions.

## Changes Made

### 1. Dynamic Playbook Extraction at Ingestion
* **Modified [pipeline.py](file:///c:/Users/Lenovo/Downloads/Multi_agent-main/Multi_agent-main/RAG/live_assist/ingestion/pipeline.py)**: Added a `Playbook Extractor` step using a structured Pydantic schema (`ExtractedPlaybook`) that invokes a GroqLLM model at the end of PDF ingestion.
* This automatically parses PDF contents to extract:
  * **Role & Objective** of the company advisor.
  * **Sequential Call Stages** and recurring topics.
  * **Must-Cover Items per stage**.
  * **Checklist Questions** mapping each item to a natural advisor question.
* **Modified [playbook_store.py](file:///c:/Users/Lenovo/Downloads/Multi_agent-main/Multi_agent-main/RAG/live_assist/storage/playbook_store.py)**: Added `save_approved_playbook` to write playbooks dynamically into the SQLite database.

### 2. LLM-Based Checklist Extractor for Custom Playbooks
* **Modified [checklist.py](file:///c:/Users/Lenovo/Downloads/Multi_agent-main/Multi_agent-main/RAG/live_assist/live_cycle/intelligence/checklist.py)**: Updated `update_checklist` to accept custom checklist questions. 
* Introduced a fallback rule:
  * If the stage/playbook is standard Finideas, it uses the fast regex-based extractor (keeping existing tests green).
  * If it's a custom company playbook (like CarDekho), it invokes an LLM Checklist Agent to dynamically identify covered items in the conversation turn.

### 3. Context Store Cleanups & Reset
* **Modified [context_store.py](file:///c:/Users/Lenovo/Downloads/Multi_agent-main/Multi_agent-main/RAG/live_assist/storage/context_store.py)**: Added `clear_all(user_id)` and `clear_session(user_id, session_id)` to delete stale summaries from the `conversation_summary` table.
* **Modified [main.py](file:///c:/Users/Lenovo/Downloads/Multi_agent-main/Multi_agent-main/main.py)**: Triggered context cleanup on `/reset` to completely clear old history summaries.
* **Modified [test_sequential_with_env.py](file:///c:/Users/Lenovo/Downloads/Multi_agent-main/Multi_agent-main/RAG/live_assist/live_cycle/test_sequential_with_env.py)**: Cleared the context store before executing the run to avoid any Finideas/FinRakshak memory leaks. Cleaned up non-ASCII characters to prevent Windows console encoding crashes.

### 4. Resolved LLM Agent Prompt Syntax Bugs
* **Fixed [lifecycle.py](file:///c:/Users/Lenovo/Downloads/Multi_agent-main/Multi_agent-main/RAG/live_assist/live_cycle/intelligence/lifecycle.py)**: Added missing `INITIAL_TOPIC_SYSTEM_PROMPT` and `INITIAL_TOPIC_USER_PROMPT` constants.
* Doubled braces (`{{` and `}}`) in the JSON schema template examples inside `INITIAL_PURPOSE_STAGE_USER_PROMPT` and `STAGE_CHANGE_USER_PROMPT` to fix `KeyError` crashes when calling `.format()`.
* **Fixed [graph.py](file:///c:/Users/Lenovo/Downloads/Multi_agent-main/Multi_agent-main/RAG/live_assist/live_cycle/graph.py)**: Imported and passed `_json` and `stage_history` to the stage-change prompt formatter to resolve `NameError` and `KeyError: 'stage_history'` crashes.

## Verification Results

### 1. Ingestion & Playbook Generation
Ingested the uploaded CarDekho PDF successfully:
```
[PLAYBOOK] Extracting playbook from document
[GROQ RAW RESPONSE] schema=ExtractedPlaybook raw='{
  "role": "CarDekho sales representative",
  "objective": "Guide customers through the automotive buying, selling, financing, and insuring process...",
  "stages": [
    "Introduction",
    "Needs Assessment",
    "Product Presentation",
    "Objection Handling",
    "Closing"
  ],
  ...
}'
```

### 2. Clean Sequential Run Simulation
Running the sequential test script produced a completely clean `cardekho.json` output:
* Zero import errors or prompt syntax crashes.
* Checked and verified that CarDekho-specific checklists were dynamically resolved (e.g. `"Greet the customer warmly"`, `"Introduce yourself and your role"`, `"Briefly explain CarDekho's services"`).
* No leaks of `"FinRakshak"`, `"Fin ideas"`, or financialSEBI disclosures occurred.

### 3. Automated test suite
All pytest tests are green.
