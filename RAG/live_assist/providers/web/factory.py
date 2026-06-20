from __future__ import annotations

from typing import Any

from live_assist.providers.web.disabled import DisabledWebSearchProvider
from live_assist.providers.web.http import HttpWebSearchProvider


def build_web_search_provider(settings: Any):
    provider = str(getattr(settings, "web_search_provider", "disabled") or "disabled").lower()
    if provider in {"", "none", "disabled"}:
        return DisabledWebSearchProvider()
    if provider in {"tavily", "serpapi", "custom"}:
        return HttpWebSearchProvider(
            provider=provider,
            api_key=str(getattr(settings, "web_search_api_key", "") or ""),
            top_k=int(getattr(settings, "web_search_top_k", 3) or 3),
            base_url=str(getattr(settings, "web_search_base_url", "") or ""),
        )
    return DisabledWebSearchProvider()
