from __future__ import annotations

import json
import time
from typing import Any
from urllib import parse, request

from live_assist.providers.web.base import WebSearchResult


class HttpWebSearchProvider:
    def __init__(
        self,
        *,
        provider: str,
        api_key: str,
        top_k: int = 3,
        base_url: str = "",
        timeout_seconds: float = 8.0,
    ) -> None:
        self.provider = provider
        self.api_key = api_key
        self.top_k = top_k
        self.base_url = base_url
        self.timeout_seconds = timeout_seconds

    def search(self, query: str, *, user_id: str = "") -> WebSearchResult:
        started = time.perf_counter()
        if not self.api_key:
            return WebSearchResult(
                metadata={
                    "provider": self.provider,
                    "reason": "web_search_api_key_missing",
                }
            )
        try:
            if self.provider == "tavily":
                results = self._search_tavily(query)
            elif self.provider == "serpapi":
                results = self._search_serpapi(query)
            else:
                results = self._search_custom(query, user_id=user_id)
            context = self._format_context(results)
            return WebSearchResult(
                context=context,
                top_results=results,
                duration_ms=(time.perf_counter() - started) * 1000,
                metadata={"provider": self.provider, "results": len(results)},
            )
        except Exception as exc:
            return WebSearchResult(
                duration_ms=(time.perf_counter() - started) * 1000,
                metadata={
                    "provider": self.provider,
                    "error_type": type(exc).__name__,
                    "error": str(exc) or repr(exc),
                },
            )

    def _post_json(self, url: str, payload: dict[str, Any], headers: dict[str, str] | None = None) -> dict[str, Any]:
        data = json.dumps(payload).encode("utf-8")
        req = request.Request(
            url,
            data=data,
            headers={
                "Content-Type": "application/json",
                **(headers or {}),
            },
            method="POST",
        )
        with request.urlopen(req, timeout=self.timeout_seconds) as response:
            return json.loads(response.read().decode("utf-8"))

    def _get_json(self, url: str, params: dict[str, Any]) -> dict[str, Any]:
        full_url = f"{url}?{parse.urlencode(params)}"
        req = request.Request(full_url, method="GET")
        with request.urlopen(req, timeout=self.timeout_seconds) as response:
            return json.loads(response.read().decode("utf-8"))

    def _search_tavily(self, query: str) -> list[dict[str, Any]]:
        payload = {
            "api_key": self.api_key,
            "query": query,
            "max_results": self.top_k,
            "search_depth": "basic",
            "include_answer": False,
        }
        data = self._post_json("https://api.tavily.com/search", payload)
        return [
            {
                "title": item.get("title", ""),
                "url": item.get("url", ""),
                "snippet": item.get("content", ""),
                "score": item.get("score"),
            }
            for item in data.get("results", [])[: self.top_k]
        ]

    def _search_serpapi(self, query: str) -> list[dict[str, Any]]:
        data = self._get_json(
            "https://serpapi.com/search.json",
            {
                "engine": "google",
                "q": query,
                "api_key": self.api_key,
                "num": self.top_k,
            },
        )
        return [
            {
                "title": item.get("title", ""),
                "url": item.get("link", ""),
                "snippet": item.get("snippet", ""),
                "position": item.get("position"),
            }
            for item in data.get("organic_results", [])[: self.top_k]
        ]

    def _search_custom(self, query: str, *, user_id: str) -> list[dict[str, Any]]:
        if not self.base_url:
            raise ValueError("WEB_SEARCH_BASE_URL is required for custom web search")
        data = self._post_json(
            self.base_url,
            {"query": query, "top_k": self.top_k, "user_id": user_id},
            headers={"Authorization": f"Bearer {self.api_key}"},
        )
        raw_results = data.get("results", data if isinstance(data, list) else [])
        return [
            {
                "title": item.get("title", ""),
                "url": item.get("url", item.get("link", "")),
                "snippet": item.get("snippet", item.get("content", "")),
                "score": item.get("score"),
            }
            for item in raw_results[: self.top_k]
            if isinstance(item, dict)
        ]

    def _format_context(self, results: list[dict[str, Any]]) -> str:
        parts = []
        for index, item in enumerate(results, start=1):
            title = str(item.get("title", "")).strip()
            url = str(item.get("url", "")).strip()
            snippet = str(item.get("snippet", "")).strip()
            if not (title or snippet):
                continue
            parts.append(f"[Web {index}] {title}\nURL: {url}\n{snippet}".strip())
        return "\n\n".join(parts)
