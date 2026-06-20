from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass
class WebSearchResult:
    context: str = ""
    top_results: list[dict[str, Any]] = field(default_factory=list)
    duration_ms: float = 0.0
    metadata: dict[str, Any] = field(default_factory=dict)


class WebSearchProvider(Protocol):
    def search(self, query: str, *, user_id: str = "") -> WebSearchResult:
        """Return web context for manual questions."""
