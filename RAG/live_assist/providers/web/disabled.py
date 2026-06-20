from __future__ import annotations

from live_assist.providers.web.base import WebSearchResult


class DisabledWebSearchProvider:
    def search(self, query: str, *, user_id: str = "") -> WebSearchResult:
        del query, user_id
        return WebSearchResult(
            metadata={
                "provider": "disabled",
                "reason": "WEB_SEARCH_PROVIDER is disabled or not configured.",
            }
        )
