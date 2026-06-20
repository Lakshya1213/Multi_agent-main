from __future__ import annotations

import re
from typing import Any

from live_assist.core.config import get_settings
from live_assist.providers.llm.groq import GroqLLM

DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")


def looks_like_hindi(text: str) -> bool:
    return bool(DEVANAGARI_RE.search(text or ""))


def translate_text_for_workflow(text: str) -> dict[str, Any]:
    raw = (text or "").strip()
    if not raw:
        return {
            "translated_text": "",
            "used_text": "",
            "translated": False,
            "source": "empty",
        }

    if not looks_like_hindi(raw):
        return {
            "translated_text": raw,
            "used_text": raw,
            "translated": False,
            "source": "original",
        }

    settings = get_settings()
    provider = (settings.translation_provider or "none").lower()
    if provider == "none":
        return {
            "translated_text": raw,
            "used_text": raw,
            "translated": False,
            "source": "translation_disabled",
        }

    translation_prompt = """
Translate the following Hindi transcript turn into natural English for downstream RAG and call-intelligence processing.

Rules:
- Preserve meaning exactly.
- Keep product names, numbers, amounts, and finance terms accurate.
- Do not summarize.
- Do not explain.
- Return translation text only.
""".strip()
    try:
        llm = GroqLLM(settings.workflow_config())
        translated = llm.invoke_model(
            system_prompt=translation_prompt,
            user_prompt=raw,
            variables={},
        ).strip()
        translated = translated or raw
        return {
            "translated_text": translated,
            "used_text": translated,
            "translated": translated != raw,
            "source": "llm_translation",
        }
    except Exception as exc:
        return {
            "translated_text": raw,
            "used_text": raw,
            "translated": False,
            "source": "translation_failed",
            "error_type": type(exc).__name__,
            "error_message": str(exc) or repr(exc),
        }
