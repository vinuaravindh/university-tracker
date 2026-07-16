"""LLM adapters behind one interface: Gemini free tier first, Ollama fallback.

Free-tier guardrails implemented here:
- one extraction call per page (many fields per call), never one per field;
- exponential backoff (1s, 2s, 4s, 8s) on 429 RESOURCE_EXHAUSTED;
- only public university content is ever sent (callers pass page markdown).
"""
from __future__ import annotations

import json
import time
from typing import Protocol

import httpx

from app.agents.prompts import (
    EXTRACTION_PROMPT,
    EXTRACTION_SYSTEM,
    RECONCILE_PROMPT,
    RECONCILE_SYSTEM,
    format_fields_block,
    format_reconcile_block,
)
from app.agents.schema import ExtractedFact, PageExtraction, ReconciledField, Reconciliation
from app.config import get_settings

MAX_PAGE_CHARS = 14_000
BACKOFF_SCHEDULE = [1, 2, 4, 8]


class LLMClient(Protocol):
    def extract_facts(
        self, university_name: str, page_url: str, page_markdown: str, target_fields: list[dict]
    ) -> list[ExtractedFact]: ...

    def reconcile_values(
        self, university_name: str, items: list[dict]
    ) -> list[ReconciledField]: ...


def _build_prompt(university_name: str, page_url: str, page_markdown: str, target_fields: list[dict]) -> str:
    return EXTRACTION_PROMPT.format(
        university_name=university_name,
        page_url=page_url,
        fields_block=format_fields_block(target_fields),
        page_markdown=page_markdown[:MAX_PAGE_CHARS],
    )


def _postprocess(raw: PageExtraction, page_url: str, target_keys: set[str]) -> list[ExtractedFact]:
    """Enforce provenance: drop facts without an excerpt or with unknown keys."""
    out = []
    for f in raw.facts:
        if not f.excerpt.strip() or not f.value.strip():
            continue
        if f.field_key not in target_keys:
            continue
        if not f.source_url:
            f.source_url = page_url
        out.append(f)
    return out


class GeminiClient:
    """Gemini via the google-genai SDK, JSON mode with a Pydantic response schema."""

    def __init__(self, api_key: str, model: str):
        from google import genai  # imported lazily; optional dependency

        self._client = genai.Client(api_key=api_key)
        self._model = model

    def extract_facts(self, university_name, page_url, page_markdown, target_fields):
        prompt = _build_prompt(university_name, page_url, page_markdown, target_fields)
        last_err: Exception | None = None
        for attempt, delay in enumerate([0] + BACKOFF_SCHEDULE):
            if delay:
                time.sleep(delay)
            try:
                resp = self._client.models.generate_content(
                    model=self._model,
                    contents=prompt,
                    config={
                        "system_instruction": EXTRACTION_SYSTEM,
                        "response_mime_type": "application/json",
                        "response_schema": PageExtraction,
                    },
                )
                parsed = resp.parsed or PageExtraction.model_validate_json(resp.text or "{}")
                return _postprocess(parsed, page_url, {f["key"] for f in target_fields})
            except Exception as e:  # retry only on rate limiting
                last_err = e
                msg = str(e)
                if "429" not in msg and "RESOURCE_EXHAUSTED" not in msg:
                    raise
        raise RuntimeError(f"Gemini rate-limited after retries: {last_err}")

    def reconcile_values(self, university_name, items):
        prompt = RECONCILE_PROMPT.format(
            university_name=university_name, fields_block=format_reconcile_block(items)
        )
        for delay in [0] + BACKOFF_SCHEDULE:
            if delay:
                time.sleep(delay)
            try:
                resp = self._client.models.generate_content(
                    model=self._model,
                    contents=prompt,
                    config={
                        "system_instruction": RECONCILE_SYSTEM,
                        "response_mime_type": "application/json",
                        "response_schema": Reconciliation,
                    },
                )
                parsed = resp.parsed or Reconciliation.model_validate_json(resp.text or "{}")
                return parsed.fields
            except Exception as e:
                if "429" not in str(e) and "RESOURCE_EXHAUSTED" not in str(e):
                    raise
        return []


class OllamaClient:
    """Local open-model fallback (zero cost, offline experimentation)."""

    def __init__(self, base_url: str, model: str):
        self._base_url = base_url.rstrip("/")
        self._model = model

    def extract_facts(self, university_name, page_url, page_markdown, target_fields):
        prompt = _build_prompt(university_name, page_url, page_markdown, target_fields)
        resp = httpx.post(
            f"{self._base_url}/api/chat",
            json={
                "model": self._model,
                "messages": [
                    {"role": "system", "content": EXTRACTION_SYSTEM},
                    {"role": "user", "content": prompt},
                ],
                "format": PageExtraction.model_json_schema(),
                "stream": False,
            },
            timeout=120,
        )
        resp.raise_for_status()
        content = resp.json()["message"]["content"]
        parsed = PageExtraction.model_validate(json.loads(content))
        return _postprocess(parsed, page_url, {f["key"] for f in target_fields})

    def reconcile_values(self, university_name, items):
        prompt = RECONCILE_PROMPT.format(
            university_name=university_name, fields_block=format_reconcile_block(items)
        )
        resp = httpx.post(
            f"{self._base_url}/api/chat",
            json={
                "model": self._model,
                "messages": [
                    {"role": "system", "content": RECONCILE_SYSTEM},
                    {"role": "user", "content": prompt},
                ],
                "format": Reconciliation.model_json_schema(),
                "stream": False,
            },
            timeout=120,
        )
        resp.raise_for_status()
        content = resp.json()["message"]["content"]
        return Reconciliation.model_validate(json.loads(content)).fields


def get_llm_client() -> LLMClient | None:
    """Pick the configured adapter; None means no LLM is configured."""
    s = get_settings()
    if s.google_api_key:
        return GeminiClient(api_key=s.google_api_key, model=s.gemini_model)
    if s.ollama_url:
        return OllamaClient(base_url=s.ollama_url, model=s.ollama_model)
    return None
