"""Scoped web search: SearXNG (self-hosted, free) or Tavily free tier.

Search is optional in Phase 0 — when neither provider is configured the agent
simply skips the gap-filling search round.
"""
from __future__ import annotations

from dataclasses import dataclass

import httpx

from app.config import get_settings


@dataclass
class SearchResult:
    title: str
    url: str
    snippet: str


def search_available() -> bool:
    s = get_settings()
    return bool(s.searxng_url or s.tavily_api_key)


def web_search(query: str, max_results: int = 3) -> list[SearchResult]:
    s = get_settings()
    if s.search_provider == "tavily" and s.tavily_api_key:
        return _tavily(query, max_results)
    if s.searxng_url:
        return _searxng(query, max_results)
    if s.tavily_api_key:
        return _tavily(query, max_results)
    return []


def _searxng(query: str, max_results: int) -> list[SearchResult]:
    s = get_settings()
    resp = httpx.get(
        f"{s.searxng_url.rstrip('/')}/search",
        params={"q": query, "format": "json"},
        timeout=15,
    )
    resp.raise_for_status()
    return [
        SearchResult(title=r.get("title", ""), url=r["url"], snippet=r.get("content", ""))
        for r in resp.json().get("results", [])[:max_results]
    ]


def _tavily(query: str, max_results: int) -> list[SearchResult]:
    s = get_settings()
    resp = httpx.post(
        "https://api.tavily.com/search",
        json={"api_key": s.tavily_api_key, "query": query, "max_results": max_results},
        timeout=20,
    )
    resp.raise_for_status()
    return [
        SearchResult(title=r.get("title", ""), url=r["url"], snippet=r.get("content", ""))
        for r in resp.json().get("results", [])[:max_results]
    ]
