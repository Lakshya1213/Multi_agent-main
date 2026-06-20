from __future__ import annotations

from fastapi import APIRouter

from live_assist.core.config import get_settings
from live_assist.storage.playbook_store import playbook_store

router = APIRouter(prefix="/playbooks", tags=["Playbooks"])
settings = get_settings()


@router.get("/current")
async def current_playbook() -> dict:
    user_id = settings.live_feedback_user_id
    return {
        "user_id": user_id,
        "playbook": playbook_store.get_approved_playbook(user_id),
    }


@router.get("/suggestions")
async def list_suggestions(status: str = "pending", limit: int = 50) -> dict:
    user_id = settings.live_feedback_user_id
    return {
        "user_id": user_id,
        "suggestions": playbook_store.list_suggestions(
            user_id,
            status=status,
            limit=limit,
        ),
    }


@router.post("/suggestions/{suggestion_id}/approve")
async def approve_suggestion(suggestion_id: int) -> dict:
    return playbook_store.approve_suggestion(
        settings.live_feedback_user_id,
        suggestion_id,
    )


@router.post("/suggestions/{suggestion_id}/reject")
async def reject_suggestion(suggestion_id: int) -> dict:
    return playbook_store.reject_suggestion(
        settings.live_feedback_user_id,
        suggestion_id,
    )
