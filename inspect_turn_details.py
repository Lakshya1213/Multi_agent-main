import sqlite3
import json

conn = sqlite3.connect('data/finideas_memory.sqlite3')
cur = conn.cursor()
cur.execute("select state_json from call_context_state where session_id='test_sequential_env_session'")
row = cur.fetchone()
if row:
    state = json.loads(row[0])
    print("Call Purpose Status:", state.get("purpose_status"))
    print("Call Purpose Confidence:", state.get("purpose_confidence"))
    print("Stage Status:", state.get("stage_status"))
    print("Stage Confidence:", state.get("stage_confidence"))
    print("Stage Reason:", state.get("stage_reason"))
    print("Stage Evidence:", state.get("stage_evidence"))
    print("Intelligence Status:", state.get("intelligence_status"))
else:
    print("No state found for test_sequential_env_session")
conn.close()
