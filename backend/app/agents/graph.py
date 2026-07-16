"""The research agent as a LangGraph state graph.

One graph handles all three triggers (initial_crawl, ask, refresh) — the plan
node decides which fields are in scope.

Flow: plan → crawl → extract → (gaps & budget? → search → extract) → persist
"""
from __future__ import annotations

import hashlib
import re
from typing import TypedDict

from langgraph.graph import END, StateGraph
from sqlalchemy import select

from app.config import get_settings
from app.db import SessionLocal
from app.models.orm import (
    AgentRun,
    ContentType,
    DataType,
    Fact,
    FactSource,
    RunStatus,
    SourceSnapshot,
    TemplateField,
    University,
    VerificationState,
    utcnow,
)
from app.services import crawl as crawl_service
from app.services.llm import get_llm_client
from app.services.search import search_available, web_search


class ResearchState(TypedDict, total=False):
    run_id: str
    university: dict          # id, name, official_url, homepage_domain, user_id
    trigger: str              # initial_crawl | ask | refresh
    question: str | None
    target_fields: list[dict]  # {key, label, description, data_type, content_type}
    pages: list[dict]          # {url, title, markdown, snapshot_id}
    extracted_from: int        # index into pages already extracted
    search_results: list[dict]
    extracted: list[dict]      # {field_key, value, confidence, source_url, excerpt, snapshot_id}
    budget: dict               # remaining pages / searches / llm_calls
    searched: bool


def _field_dict(tf: TemplateField) -> dict:
    return {
        "key": tf.key,
        "label": tf.label,
        "description": tf.description,
        "data_type": tf.data_type.value,
        "content_type": tf.content_type.value,
    }


def _slugify(text: str, max_len: int = 40) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")[:max_len]
    digest = hashlib.sha1(text.encode()).hexdigest()[:6]
    return f"ask_{slug}_{digest}"


def _extract_number(value: str | None) -> float | None:
    """First numeric magnitude in a value string ('USD 32,000/year' -> 32000)."""
    if not value:
        return None
    m = re.search(r"\d[\d,]*(?:\.\d+)?", value)
    if not m:
        return None
    try:
        return float(m.group(0).replace(",", ""))
    except ValueError:
        return None


def _numbers_conflict(values: list[str | None]) -> bool:
    """True only when extracted numbers differ by more than ~1% — so '$30,000'
    and '$30,000/year' agree, but $30,000 vs $45,000 is a real conflict."""
    nums = sorted({n for v in values if (n := _extract_number(v)) is not None})
    if len(nums) < 2:
        return False
    return any((b - a) / max(b, 1.0) > 0.01 for a, b in zip(nums, nums[1:]))


# ---------------- Nodes ----------------

def plan(state: ResearchState) -> ResearchState:
    """Determine target fields per trigger and initialize budgets."""
    if get_llm_client() is None:
        # Fail before spending any crawl budget.
        raise RuntimeError(
            "No LLM configured. Set GOOGLE_API_KEY (Gemini free tier) or OLLAMA_URL."
        )
    settings = get_settings()
    uni = state["university"]
    trigger = state["trigger"]

    with SessionLocal() as db:
        if trigger == "ask":
            question = state.get("question") or ""
            key = _slugify(question)
            tf = db.execute(
                select(TemplateField).where(TemplateField.key == key)
            ).scalar_one_or_none()
            if tf is None:
                tf = TemplateField(
                    user_id=uni["user_id"],
                    key=key,
                    label=question,
                    category="Q&A",
                    content_type=ContentType.brief,
                    description=f"Answer to the user's question: {question}",
                    is_base=False,
                    sort_order=999,
                )
                db.add(tf)
                db.commit()
                db.refresh(tf)
            targets = [_field_dict(tf)]
        elif trigger == "refresh":
            run = db.get(AgentRun, state["run_id"])
            tf = db.execute(
                select(TemplateField).where(TemplateField.key == run.target_field_key)
            ).scalar_one_or_none()
            targets = [_field_dict(tf)] if tf else []
        else:  # initial_crawl → unfilled base fields
            base_fields = db.execute(
                select(TemplateField)
                .where(TemplateField.user_id.is_(None), TemplateField.is_base.is_(True))
                .order_by(TemplateField.sort_order)
            ).scalars().all()
            filled = set(
                db.execute(
                    select(Fact.field_key).where(
                        Fact.university_id == uni["id"], Fact.value.is_not(None)
                    )
                ).scalars()
            )
            targets = [_field_dict(tf) for tf in base_fields if tf.key not in filled]

    return {
        "target_fields": targets,
        "pages": [],
        "extracted": [],
        "extracted_from": 0,
        "searched": False,
        "budget": {
            "pages": settings.crawl_max_pages,
            "searches": settings.run_max_searches,
            "llm_calls": settings.run_max_llm_calls,
        },
    }


def crawl(state: ResearchState) -> ResearchState:
    """Crawl the official site and snapshot every page."""
    uni = state["university"]
    budget = state["budget"]
    max_pages = budget["pages"]

    pages = crawl_service.try_crawl4ai(uni["official_url"], max_pages) or crawl_service.crawl_site(
        uni["official_url"], max_pages=max_pages
    )

    stored = _snapshot_pages(pages, uni)
    budget["pages"] = max(0, max_pages - len(stored))
    return {"pages": stored, "budget": budget}


def _snapshot_pages(pages: list[crawl_service.Page], uni: dict) -> list[dict]:
    stored: list[dict] = []
    with SessionLocal() as db:
        for p in pages:
            existing = db.execute(
                select(SourceSnapshot).where(
                    SourceSnapshot.content_hash == p.content_hash,
                    SourceSnapshot.university_id == uni["id"],
                )
            ).scalar_one_or_none()
            if existing is None:
                snap = SourceSnapshot(
                    user_id=uni["user_id"],
                    university_id=uni["id"],
                    url=p.url,
                    title=p.title,
                    content_markdown=p.markdown,
                    content_hash=p.content_hash,
                )
                db.add(snap)
                db.commit()
                db.refresh(snap)
            else:
                snap = existing
            stored.append(
                {"url": p.url, "title": p.title, "markdown": p.markdown, "snapshot_id": snap.id}
            )
    return stored


def extract(state: ResearchState) -> ResearchState:
    """One LLM call per page (batching all target fields) — free-tier friendly."""
    llm = get_llm_client()
    if llm is None:
        raise RuntimeError(
            "No LLM configured. Set GOOGLE_API_KEY (Gemini free tier) or OLLAMA_URL."
        )

    uni = state["university"]
    budget = state["budget"]
    targets = state["target_fields"]
    extracted = list(state.get("extracted", []))
    start = state.get("extracted_from", 0)
    pages = state.get("pages", [])

    i = start
    while i < len(pages) and budget["llm_calls"] > 0:
        page = pages[i]
        budget["llm_calls"] -= 1
        try:
            facts = llm.extract_facts(uni["name"], page["url"], page["markdown"], targets)
        except Exception:
            i += 1
            continue
        for f in facts:
            # Provenance rule, enforced regardless of adapter: no citation ⇒ no fact.
            if not f.excerpt.strip() or not f.value.strip():
                continue
            extracted.append(
                {
                    "field_key": f.field_key,
                    "value": f.value,
                    "confidence": f.confidence,
                    "source_url": f.source_url or page["url"],
                    "excerpt": f.excerpt,
                    "snapshot_id": page["snapshot_id"],
                }
            )
        i += 1

    return {"extracted": extracted, "extracted_from": i, "budget": budget}


def _gap_fields(state: ResearchState) -> list[dict]:
    found = {e["field_key"] for e in state.get("extracted", [])}
    return [f for f in state["target_fields"] if f["key"] not in found]


def search(state: ResearchState) -> ResearchState:
    """Scoped search for still-empty fields; fetch + snapshot top results."""
    uni = state["university"]
    budget = state["budget"]
    gaps = _gap_fields(state)
    pages = list(state.get("pages", []))
    domain = uni.get("homepage_domain") or ""

    new_pages: list[crawl_service.Page] = []
    seen_urls = {p["url"] for p in pages}
    for field in gaps:
        if budget["searches"] <= 0:
            break
        budget["searches"] -= 1
        query = f'{uni["name"]} {field["label"]}'
        if domain:
            query = f"site:{domain} {query}"
        try:
            results = web_search(query, max_results=2)
        except Exception:
            continue
        for r in results:
            if r.url in seen_urls:
                continue
            try:
                page = crawl_service.fetch_page(r.url)
            except Exception:
                continue
            seen_urls.add(r.url)
            new_pages.append(page)

    stored = _snapshot_pages(new_pages, uni)
    return {"pages": pages + stored, "budget": budget, "searched": True}


def persist(state: ResearchState) -> ResearchState:
    """Upsert facts as unverified proposals + provenance; flag conflicts."""
    uni = state["university"]
    run_id = state["run_id"]

    # Best extraction per field wins the current value; every extraction
    # becomes a provenance row.
    by_field: dict[str, list[dict]] = {}
    for e in state.get("extracted", []):
        by_field.setdefault(e["field_key"], []).append(e)

    new_count = updated_count = conflict_count = 0
    with SessionLocal() as db:
        for field_key, candidates in by_field.items():
            best = max(candidates, key=lambda c: c["confidence"])
            tf = db.execute(
                select(TemplateField).where(TemplateField.key == field_key)
            ).scalar_one_or_none()
            content_type = tf.content_type if tf else ContentType.field
            data_type = tf.data_type if tf else DataType.text

            fact = db.execute(
                select(Fact).where(
                    Fact.university_id == uni["id"], Fact.field_key == field_key
                )
            ).scalar_one_or_none()

            if fact is None:
                fact = Fact(
                    user_id=uni["user_id"],
                    university_id=uni["id"],
                    field_key=field_key,
                    content_type=content_type,
                    value=best["value"],
                    confidence=best["confidence"],
                    verification_state=VerificationState.unverified,
                    fetched_at=utcnow(),
                )
                db.add(fact)
                db.flush()
                new_count += 1
            else:
                if fact.verification_state != VerificationState.verified:
                    fact.value = best["value"]
                    fact.confidence = best["confidence"]
                    fact.verification_state = VerificationState.unverified
                fact.fetched_at = utcnow()
                updated_count += 1

            for c in candidates:
                db.add(
                    FactSource(
                        fact_id=fact.id,
                        snapshot_id=c.get("snapshot_id"),
                        source_url=c["source_url"],
                        excerpt=c["excerpt"],
                        extracted_value=c["value"],
                        agent_run_id=run_id,
                    )
                )

            # Conflict detection is limited to comparable numeric values
            # (currency, number) — tuition, fees, acceptance rate. Prose fields
            # (a university's name, "how to apply") and briefs legitimately vary
            # in wording from page to page, so differing text is expected, not a
            # conflict: the highest-confidence value wins and the rest are kept
            # as provenance. This keeps the conflict flag meaningful.
            if data_type in (DataType.currency, DataType.number) and fact.verification_state != VerificationState.verified:
                all_values = [c["value"] for c in candidates] + [
                    s.extracted_value for s in fact.sources
                ]
                if _numbers_conflict(all_values):
                    fact.verification_state = VerificationState.conflicting
                    conflict_count += 1

        run = db.get(AgentRun, run_id)
        run.status = RunStatus.succeeded
        run.finished_at = utcnow()
        gaps = _gap_fields(state)
        run.result_summary = (
            f"{new_count} new facts, {updated_count} updated, "
            f"{conflict_count} conflicts, {len(gaps)} fields still unfilled "
            f"({len(state.get('pages', []))} pages examined)."
        )
        db.commit()

    return {}


# ---------------- Graph wiring ----------------

def _after_extract(state: ResearchState) -> str:
    budget = state["budget"]
    if (
        _gap_fields(state)
        and not state.get("searched")
        and budget["searches"] > 0
        and budget["llm_calls"] > 0
        and search_available()
    ):
        return "search"
    return "persist"


def build_graph():
    g = StateGraph(ResearchState)
    g.add_node("plan", plan)
    g.add_node("crawl", crawl)
    g.add_node("extract", extract)
    g.add_node("search", search)
    g.add_node("persist", persist)

    g.set_entry_point("plan")
    g.add_edge("plan", "crawl")
    g.add_edge("crawl", "extract")
    g.add_conditional_edges("extract", _after_extract, {"search": "search", "persist": "persist"})
    g.add_edge("search", "extract")
    g.add_edge("persist", END)
    return g.compile()


research_graph = build_graph()


def run_research(run_id: str) -> None:
    """Entry point used by the worker: load the run, execute the graph, and
    record success/failure on the agent_runs row."""
    with SessionLocal() as db:
        run = db.get(AgentRun, run_id)
        if run is None:
            return
        uni = db.get(University, run.university_id)
        run.status = RunStatus.running
        run.started_at = utcnow()
        db.commit()
        state: ResearchState = {
            "run_id": run_id,
            "trigger": run.trigger.value,
            "question": run.question,
            "university": {
                "id": uni.id,
                "user_id": uni.user_id,
                "name": uni.name,
                "official_url": uni.official_url,
                "homepage_domain": uni.homepage_domain,
            },
        }

    try:
        research_graph.invoke(state)
    except Exception as e:
        with SessionLocal() as db:
            run = db.get(AgentRun, run_id)
            run.status = RunStatus.failed
            run.error = str(e)[:2000]
            run.finished_at = utcnow()
            db.commit()
