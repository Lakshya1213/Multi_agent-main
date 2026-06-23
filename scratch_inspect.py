import sqlite3
import json

conn = sqlite3.connect('data/finideas_memory.sqlite3')
cur = conn.cursor()
cur.execute("select user_id, playbook_id, status, playbook_json from playbooks")
rows = cur.fetchall()
print(f"Playbooks in DB:")
for row in rows:
    print(f"User: {row[0]}, ID: {row[1]}, Status: {row[2]}")
    try:
        data = json.loads(row[3])
        print(f"Role: {data.get('role')}")
        print(f"Objective: {data.get('objective')}")
        print(f"Stages: {data.get('stages')}")
        print(f"Must cover by stage: {data.get('must_cover_by_stage')}")
    except Exception as e:
        print("Error parsing JSON:", e)
conn.close()




