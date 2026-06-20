import sqlite3
import json

conn = sqlite3.connect('data/finideas_memory.sqlite3')
cur = conn.cursor()
cur.execute("select state_json from call_context_state where session_id='test_script_session'")
row = cur.fetchone()
if row:
    state = json.loads(row[0])
    for k, v in state.items():
        if k != 'conversation_window':
            print(f"{k}: {v}")
        else:
            print(f"conversation_window length: {len(v)}")
            print("turns:")
            for t in v:
                print(f"  - {t.get('speaker')}: {t.get('text')[:60]}...")
else:
    print("No state found for test_script_session")
conn.close()

