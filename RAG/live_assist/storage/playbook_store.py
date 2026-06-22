from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any

from live_assist.core.config import get_settings
from live_assist.live_cycle.intelligence.defaults import DEFAULT_STAGE_ORDER, DEFAULT_MUST_COVER_BY_STAGE


class SQLitePlaybookStore:
    def __init__(self) -> None:
        settings = get_settings()
        path = Path(settings.memory_sqlite_path)
        if not path.is_absolute():
            path = Path.cwd() / path
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db_path = str(path)
        self.lock = threading.RLock()
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.db_path, check_same_thread=False)

    def _init_db(self) -> None:
        with self.lock:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS call_context_state (
                        user_id TEXT NOT NULL,
                        session_id TEXT NOT NULL,
                        state_json TEXT NOT NULL,
                        updated_at REAL NOT NULL,
                        PRIMARY KEY (user_id, session_id)
                    )
                    """
                )
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS playbooks (
                        user_id TEXT NOT NULL,
                        playbook_id TEXT NOT NULL,
                        status TEXT NOT NULL,
                        playbook_json TEXT NOT NULL,
                        updated_at REAL NOT NULL,
                        PRIMARY KEY (user_id, playbook_id)
                    )
                    """
                )
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS playbook_suggestions (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        user_id TEXT NOT NULL,
                        session_id TEXT NOT NULL,
                        status TEXT NOT NULL,
                        suggestion_json TEXT NOT NULL,
                        created_at REAL NOT NULL
                    )
                    """
                )
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS assist_events (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        user_id TEXT NOT NULL,
                        session_id TEXT NOT NULL,
                        event_type TEXT NOT NULL,
                        text TEXT,
                        event_json TEXT NOT NULL,
                        created_at REAL NOT NULL
                    )
                    """
                )
                conn.commit()
            finally:
                conn.close()

    def default_playbook(self) -> dict[str, Any]:
        return {
            "role": "",
            "objective": "",
            "stages": [],
            "topics": [],
            "must_cover_by_stage": {},
            "source": "empty",
        }

    def get_approved_playbook(self, user_id: str) -> dict[str, Any]:
        with self.lock:
            conn = self._connect()
            try:
                cursor = conn.execute(
                    """
                    SELECT playbook_json FROM playbooks
                    WHERE user_id = ? AND status = 'approved'
                    ORDER BY updated_at DESC
                    LIMIT 1
                    """,
                    (user_id,),
                )
                row = cursor.fetchone()
            finally:
                conn.close()
        if not row:
            return self.default_playbook()
        try:
            playbook = json.loads(row[0])
        except json.JSONDecodeError:
            return self.default_playbook()
        defaults = self.default_playbook()
        defaults.update(playbook)
        defaults["source"] = playbook.get("source", "playbook")
        defaults.setdefault("topics", [])
        defaults.setdefault("must_cover_by_stage", {})
        return defaults

    def save_approved_playbook(self, user_id: str, playbook: dict[str, Any]) -> None:
        with self.lock:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    INSERT INTO playbooks (user_id, playbook_id, status, playbook_json, updated_at)
                    VALUES (?, 'default', 'approved', ?, ?)
                    ON CONFLICT(user_id, playbook_id) DO UPDATE SET
                        status = excluded.status,
                        playbook_json = excluded.playbook_json,
                        updated_at = excluded.updated_at
                    """,
                    (user_id, json.dumps(playbook, ensure_ascii=True), time.time()),
                )
                conn.commit()
            finally:
                conn.close()

    def get_call_state(self, user_id: str, session_id: str) -> dict[str, Any]:
        with self.lock:
            conn = self._connect()
            try:
                cursor = conn.execute(
                    """
                    SELECT state_json FROM call_context_state
                    WHERE user_id = ? AND session_id = ?
                    """,
                    (user_id, session_id),
                )
                row = cursor.fetchone()
            finally:
                conn.close()
        if not row:
            return {}
        try:
            return json.loads(row[0])
        except json.JSONDecodeError:
            return {}

    def save_call_state(self, user_id: str, session_id: str, state: dict[str, Any]) -> None:
        with self.lock:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    INSERT INTO call_context_state (user_id, session_id, state_json, updated_at)
                    VALUES (?, ?, ?, ?)
                    ON CONFLICT(user_id, session_id) DO UPDATE SET
                        state_json = excluded.state_json,
                        updated_at = excluded.updated_at
                    """,
                    (user_id, session_id, json.dumps(state, ensure_ascii=True), time.time()),
                )
                conn.commit()
            finally:
                conn.close()

    def clear_call_state(self, user_id: str, session_id: str) -> None:
        with self.lock:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    DELETE FROM call_context_state
                    WHERE user_id = ? AND session_id = ?
                    """,
                    (user_id, session_id),
                )
                conn.commit()
            finally:
                conn.close()

    def save_assist_events(
        self,
        user_id: str,
        session_id: str,
        events: list[dict[str, Any]],
    ) -> None:
        if not events:
            return
        now = time.time()
        with self.lock:
            conn = self._connect()
            try:
                conn.executemany(
                    """
                    INSERT INTO assist_events (user_id, session_id, event_type, text, event_json, created_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    [
                        (
                            user_id,
                            session_id,
                            str(event.get("type", "")),
                            str(event.get("text", "")),
                            json.dumps(event, ensure_ascii=True),
                            now,
                        )
                        for event in events
                    ],
                )
                conn.commit()
            finally:
                conn.close()

    def get_recent_event_types(self, user_id: str, session_id: str, limit: int = 5) -> list[str]:
        with self.lock:
            conn = self._connect()
            try:
                cursor = conn.execute(
                    """
                    SELECT event_type FROM assist_events
                    WHERE user_id = ? AND session_id = ?
                    ORDER BY created_at DESC, id DESC
                    LIMIT ?
                    """,
                    (user_id, session_id, limit),
                )
                rows = cursor.fetchall()
            finally:
                conn.close()
        return [str(row[0]) for row in rows]

    def save_pending_suggestion(
        self,
        user_id: str,
        session_id: str,
        suggestion: dict[str, Any],
    ) -> None:
        with self.lock:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    INSERT INTO playbook_suggestions (user_id, session_id, status, suggestion_json, created_at)
                    VALUES (?, ?, 'pending', ?, ?)
                    """,
                    (user_id, session_id, json.dumps(suggestion, ensure_ascii=True), time.time()),
                )
                conn.commit()
            finally:
                conn.close()

    def list_suggestions(
        self,
        user_id: str,
        *,
        status: str = "pending",
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        with self.lock:
            conn = self._connect()
            try:
                cursor = conn.execute(
                    """
                    SELECT id, session_id, status, suggestion_json, created_at
                    FROM playbook_suggestions
                    WHERE user_id = ? AND status = ?
                    ORDER BY created_at DESC, id DESC
                    LIMIT ?
                    """,
                    (user_id, status, limit),
                )
                rows = cursor.fetchall()
            finally:
                conn.close()
        suggestions = []
        for row in rows:
            try:
                payload = json.loads(row[3])
            except json.JSONDecodeError:
                payload = {"raw": row[3]}
            suggestions.append(
                {
                    "id": row[0],
                    "session_id": row[1],
                    "status": row[2],
                    "suggestion": payload,
                    "created_at": row[4],
                }
            )
        return suggestions

    def approve_suggestion(self, user_id: str, suggestion_id: int) -> dict[str, Any]:
        with self.lock:
            conn = self._connect()
            try:
                cursor = conn.execute(
                    """
                    SELECT suggestion_json FROM playbook_suggestions
                    WHERE user_id = ? AND id = ? AND status = 'pending'
                    """,
                    (user_id, suggestion_id),
                )
                row = cursor.fetchone()
                if not row:
                    return {"status": "not_found"}
                suggestion = json.loads(row[0])
                current = self.get_approved_playbook(user_id)
                merged = self._merge_playbook_suggestion(current, suggestion)
                conn.execute(
                    """
                    INSERT INTO playbooks (user_id, playbook_id, status, playbook_json, updated_at)
                    VALUES (?, 'default', 'approved', ?, ?)
                    ON CONFLICT(user_id, playbook_id) DO UPDATE SET
                        status = excluded.status,
                        playbook_json = excluded.playbook_json,
                        updated_at = excluded.updated_at
                    """,
                    (user_id, json.dumps(merged, ensure_ascii=True), time.time()),
                )
                conn.execute(
                    """
                    UPDATE playbook_suggestions
                    SET status = 'approved'
                    WHERE user_id = ? AND id = ?
                    """,
                    (user_id, suggestion_id),
                )
                conn.commit()
            finally:
                conn.close()
        return {"status": "approved", "playbook": merged}

    def reject_suggestion(self, user_id: str, suggestion_id: int) -> dict[str, str]:
        with self.lock:
            conn = self._connect()
            try:
                cursor = conn.execute(
                    """
                    UPDATE playbook_suggestions
                    SET status = 'rejected'
                    WHERE user_id = ? AND id = ? AND status = 'pending'
                    """,
                    (user_id, suggestion_id),
                )
                conn.commit()
                if cursor.rowcount == 0:
                    return {"status": "not_found"}
            finally:
                conn.close()
        return {"status": "rejected"}

    def _merge_playbook_suggestion(
        self,
        playbook: dict[str, Any],
        suggestion: dict[str, Any],
    ) -> dict[str, Any]:
        merged = dict(playbook)
        merged["source"] = "playbook"
        stages = list(merged.get("stages") or DEFAULT_STAGE_ORDER)
        observed_stage = suggestion.get("observed_stage")
        if observed_stage and observed_stage not in stages:
            stages.append(observed_stage)
        merged["stages"] = stages

        must_cover = dict(merged.get("must_cover_by_stage") or DEFAULT_MUST_COVER_BY_STAGE)
        checklist_by_stage = suggestion.get("checklist_status_by_stage") or {}
        for stage, status in checklist_by_stage.items():
            stage_items = list(must_cover.get(stage, []))
            if isinstance(status, dict):
                for item in status:
                    if item not in stage_items:
                        stage_items.append(item)
            must_cover[stage] = stage_items
        merged["must_cover_by_stage"] = must_cover

        # NOTE: was previously written to "recurring_topics", a key that
        # get_approved_playbook()/default_playbook() never expose or read.
        # graph.py reads playbook.get("topics"), so approved topic
        # suggestions were being silently discarded. Fixed to write "topics".
        topics = list(merged.get("topics") or [])
        for topic in suggestion.get("covered_topics", []) or []:
            if topic and topic not in topics:
                topics.append(topic)
        merged["topics"] = topics
        return merged


playbook_store = SQLitePlaybookStore()