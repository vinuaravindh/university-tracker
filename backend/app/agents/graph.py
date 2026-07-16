"""The research agent as a LangGraph state graph.

One graph handles all three triggers (initial_crawl, ask, refresh) — the plan
node decides which fields are in scope.

Flow:
    plan → crawl → extract → route
    route ─┬─ gaps + on-site links left  → crawl_gaps → extract → route
           ├─ gaps + search provider     → search     → extract → route
           └─ done                        → reconcile  → finalize → END

Two things make coverage good without any external search provider:
- the crawler keeps a *pool* of every internal link it saw (with anchor text),
- the gap-driven crawl chases the links whose text/URL match the fields that are
  still missing (e.g. an anchor reading "Tuition & Fees" for `tuition_*`).

Facts are persisted per page as they're extracted, so the profile fills in
progressively while the run is still going (the UI polls).
"""
from __future__ import annotations

import hashlib
import re
from typing import TypedDict

import httpx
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
from app.services.crawl import Link
from app.services.llm import get_llm_client
from app.services.search import search_available, web_search

# Keywords that identify the page holding each base field, matched against link
# URL + anchor text by the gap-driven crawl. Custom/Q&A fields fall back to
# their label words.
FIELD_KEYWORDS: dict[str, list[str]] = {
    "official_name": ["about"],
    "institution_type": ["about", "profile"],
    "campus_life": ["student", "life", "campus", "activities", "clubs"],
    "country": ["about", "contact", "location", "visit"],
    "city": ["about", "contact", "location", "visit"],
    "nearest_airport": ["visit", "travel", "directions", "getting", "map", "location"],
    "programs_offered": ["program", "major", "academics", "study", "degree", "faculties"],
    "academic_calendar": ["calendar", "term", "semester", "dates", "academic"],
    "tuition_domestic": ["tuition", "fees", "cost", "undergraduate", "financial"],
    "tuition_international": ["tuition", "international", "fees", "cost"],
    "cost_of_living": ["cost", "living", "budget", "expenses", "fees"],
    "scholarships": ["scholarship", "financial", "aid", "award", "funding", "bursary"],
    "application_system": ["apply", "admission", "application", "how-to-apply"],
    "application_deadlines": ["deadline", "dates", "apply", "admission", "important"],
    "application_fee": ["fee", "apply", "application", "cost"],
    "gpa_requirements": ["requirement", "admission", "grades", "gpa", "academic", "eligibility"],
    "standardized_tests": ["sat", "act", "test", "requirement", "admission"],
    "english_tests": ["english", "ielts", "toefl", "language", "proficiency", "international"],
    "acceptance_rate": ["acceptance", "admission", "statistics", "profile", "facts", "rate"],
    "housing": ["housing", "residence", "dorm", "accommodation", "live"],
    "meal_plans": ["dining", "meal", "food", "residence"],
    "visa_basics": ["visa", "international", "immigration", "permit", "study-permit"],
    "international_support": ["international", "support", "services", "students"],
}

MAX_GAP_ROUNDS = 3
GAP_PAGES_PER_ROUND = 3


class ResearchState(TypedDict, total=False):
    run_id: str
    university: dict          # id, name, official_url, homepage_domain, user_id
    trigger: str              # initial_crawl | ask | refresh
    question: str | None
    target_fields: list[dict]  # {key, label, description, data_type, content_type}
    pages: list[dict]          # {url, title, markdown, snapshot_id}
    extracted_from: int        # index into pages already extracted
    extracted: list[dict]      # {field_key, value, confidence, source_url, excerpt, snapshot_id}
    link_pool: list[dict]      # {url, text} internal links discovered but not fetched
    budget: dict               # remaining pages / searches / llm_calls
    searched: bool
    gap_rounds: int


def _field_dict(tf: TemplateField) -> dict:
    return {
        "key": tf.key,
        "label": tf.label,
        "description": tf.description,
        "data_type": tf.data_type.value,
        "content_type": tf.content_type.value,
    }


def _field_keywords(field: dict) -> list[str]:
    kws = FIELD_KEYWORDS.get(field["key"])
    if kws:
        return kws
    # custom/Q&A field: fall back to meaningful words in its label
    return [w for w in re.findall(r"[a-z]{4,}", field["label"].lower())]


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


# ---------------- Snapshotting ----------------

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


def _merge_link_pool(pool: list[dict], pages: list[crawl_service.Page], uni: dict, fetched: set[str]) -> list[dict]:
    """Add newly discovered same-site links to the pool, de-duplicated."""
    domain = uni.get("homepage_domain") or crawl_service.normalize_domain(uni["official_url"])
    known = {p["url"] for p in pool} | fetched
    for page in pages:
        for link in page.links:
            norm = link.url.rstrip("/")
            if norm in known:
                continue
            if not crawl_service._same_site(link.url, domain):
                continue
            known.add(norm)
            pool.append({"url": link.url, "text": link.text})
    return pool


# ---------------- Persistence (shared, called progressively) ----------------

def _persist_extractions(batch: list[dict], uni: dict, run_id: str) -> None:
    """Upsert a batch of extractions as unverified proposals + provenance.

    Called after each page so facts appear progressively. Highest-confidence
    value wins across pages; numeric disagreements are flagged conflicting.
    """
    if not batch:
        return
    by_field: dict[str, list[dict]] = {}
    for e in batch:
        by_field.setdefault(e["field_key"], []).append(e)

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
            else:
                # keep the user's verified value; otherwise only overwrite when
                # this batch's best beats what we already had (best-wins).
                if fact.verification_state != VerificationState.verified:
                    if best["confidence"] >= float(fact.confidence or 0):
                        fact.value = best["value"]
                        fact.confidence = best["confidence"]
                        if fact.verification_state != VerificationState.conflicting:
                            fact.verification_state = VerificationState.unverified
                fact.fetched_at = utcnow()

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
            db.flush()

            # Cheap numeric conflict check (currency/number only); prose is
            # reconciled later by the LLM step.
            if data_type in (DataType.currency, DataType.number) and fact.verification_state != VerificationState.verified:
                all_values = [s.extracted_value for s in fact.sources]
                if _numbers_conflict(all_values):
                    fact.verification_state = VerificationState.conflicting
        db.commit()


# ---------------- Nodes ----------------

def plan(state: ResearchState) -> ResearchState:
    """Determine target fields per trigger and initialize budgets."""
    if get_llm_client() is None:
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
        "link_pool": [],
        "searched": False,
        "gap_rounds": 0,
        "budget": {
            "pages": settings.crawl_max_pages,
            "searches": settings.run_max_searches,
            "llm_calls": settings.run_max_llm_calls,
        },
    }


def crawl(state: ResearchState) -> ResearchState:
    """Initial crawl of the official site. Uses roughly half the page budget so
    the gap-driven crawl has room to chase specific missing fields afterward."""
    uni = state["university"]
    budget = state["budget"]
    total = budget["pages"]
    initial = max(3, (total + 1) // 2)

    pages = crawl_service.try_crawl4ai(uni["official_url"], initial) or crawl_service.crawl_site(
        uni["official_url"], max_pages=initial
    )

    stored = _snapshot_pages(pages, uni)
    fetched = {p["url"].rstrip("/") for p in stored}
    pool = _merge_link_pool(list(state.get("link_pool", [])), pages, uni, fetched)
    budget["pages"] = max(0, total - len(stored))
    return {"pages": stored, "budget": budget, "link_pool": pool}


def extract(state: ResearchState) -> ResearchState:
    """One LLM call per unextracted page (batching all target fields), persisting
    each page's facts immediately for progressive fill."""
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
        batch = []
        for f in facts:
            # Provenance rule, enforced regardless of adapter: no citation ⇒ no fact.
            if not f.excerpt.strip() or not f.value.strip():
                continue
            row = {
                "field_key": f.field_key,
                "value": f.value,
                "confidence": f.confidence,
                "source_url": f.source_url or page["url"],
                "excerpt": f.excerpt,
                "snapshot_id": page["snapshot_id"],
            }
            batch.append(row)
            extracted.append(row)
        _persist_extractions(batch, uni, state["run_id"])  # progressive
        i += 1

    return {"extracted": extracted, "extracted_from": i, "budget": budget}


def _gap_fields(state: ResearchState) -> list[dict]:
    found = {e["field_key"] for e in state.get("extracted", [])}
    return [f for f in state["target_fields"] if f["key"] not in found]


def _rank_pool_for_gaps(pool: list[dict], gaps: list[dict]) -> list[dict]:
    """Score each pooled link by how well it matches the still-missing fields."""
    keywords: list[str] = []
    for g in gaps:
        keywords.extend(_field_keywords(g))
    scored = []
    for entry in pool:
        link = Link(url=entry["url"], text=entry["text"])
        score = crawl_service.keyword_score(link, keywords)
        if score > 0:
            scored.append((score, entry))
    scored.sort(key=lambda t: t[0], reverse=True)
    return [entry for _, entry in scored]


def crawl_gaps(state: ResearchState) -> ResearchState:
    """Fetch the pooled internal links most likely to hold the missing fields."""
    uni = state["university"]
    budget = state["budget"]
    pool = list(state.get("link_pool", []))
    gaps = _gap_fields(state)

    ranked = _rank_pool_for_gaps(pool, gaps)
    to_fetch = ranked[: min(GAP_PAGES_PER_ROUND, budget["pages"])]
    fetch_urls = {e["url"] for e in to_fetch}

    new_pages: list[crawl_service.Page] = []
    with httpx.Client(
        headers={"User-Agent": crawl_service.USER_AGENT}, follow_redirects=True, timeout=20
    ) as client:
        for entry in to_fetch:
            try:
                page = crawl_service.fetch_page(entry["url"], client=client)
            except Exception:
                continue
            if page.markdown:
                new_pages.append(page)

    stored = _snapshot_pages(new_pages, uni)
    budget["pages"] = max(0, budget["pages"] - len(stored))
    remaining_pool = [e for e in pool if e["url"] not in fetch_urls]
    remaining_pool = _merge_link_pool(remaining_pool, new_pages, uni, {p["url"].rstrip("/") for p in state.get("pages", [])} | {p["url"].rstrip("/") for p in stored})

    return {
        "pages": state.get("pages", []) + stored,
        "budget": budget,
        "link_pool": remaining_pool,
        "gap_rounds": state.get("gap_rounds", 0) + 1,
    }


def search(state: ResearchState) -> ResearchState:
    """Scoped web search for still-empty fields; fetch + snapshot top results.
    Only runs when a search provider (SearXNG/Tavily) is configured."""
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


def reconcile(state: ResearchState) -> ResearchState:
    """One bounded LLM call reconciles fields whose sources disagree: it merges
    equivalent phrasings and flags only genuine conflicts. Improves accuracy and
    resolves 'research university' vs 'public research university'-style noise."""
    settings = get_settings()
    budget = state["budget"]
    if not settings.enable_llm_reconcile or budget["llm_calls"] <= 0:
        return {}

    uni = state["university"]
    target_keys = {f["key"] for f in state["target_fields"]}

    items: list[dict] = []
    fact_ids: dict[str, str] = {}
    with SessionLocal() as db:
        facts = db.execute(
            select(Fact).where(Fact.university_id == uni["id"])
        ).scalars().all()
        for fact in facts:
            if fact.field_key not in target_keys:
                continue
            if fact.verification_state == VerificationState.verified:
                continue
            distinct = {
                (s.extracted_value or "").strip()
                for s in fact.sources
                if (s.extracted_value or "").strip()
            }
            if len(distinct) < 2:
                continue  # nothing to reconcile
            tf = db.execute(
                select(TemplateField).where(TemplateField.key == fact.field_key)
            ).scalar_one_or_none()
            items.append(
                {
                    "field_key": fact.field_key,
                    "label": tf.label if tf else fact.field_key,
                    "data_type": tf.data_type.value if tf else "text",
                    "candidates": sorted(distinct),
                }
            )
            fact_ids[fact.field_key] = fact.id

    if not items:
        return {}

    llm = get_llm_client()
    budget["llm_calls"] -= 1
    try:
        results = llm.reconcile_values(uni["name"], items)
    except Exception:
        return {"budget": budget}

    with SessionLocal() as db:
        for r in results:
            fact_id = fact_ids.get(r.field_key)
            if not fact_id:
                continue
            fact = db.get(Fact, fact_id)
            if fact is None or fact.verification_state == VerificationState.verified:
                continue
            if r.resolved_value.strip():
                fact.value = r.resolved_value.strip()
            fact.verification_state = (
                VerificationState.conflicting if r.is_conflict else VerificationState.unverified
            )
        db.commit()

    return {"budget": budget}


def finalize(state: ResearchState) -> ResearchState:
    """Write the run summary from what actually landed in the DB."""
    uni = state["university"]
    run_id = state["run_id"]
    gaps = _gap_fields(state)

    with SessionLocal() as db:
        touched = set(
            db.execute(
                select(FactSource.fact_id).where(FactSource.agent_run_id == run_id)
            ).scalars()
        )
        conflicts = 0
        if touched:
            conflicts = len(
                db.execute(
                    select(Fact.id).where(
                        Fact.id.in_(touched),
                        Fact.verification_state == VerificationState.conflicting,
                    )
                ).scalars().all()
            )
        run = db.get(AgentRun, run_id)
        run.status = RunStatus.succeeded
        run.finished_at = utcnow()
        run.result_summary = (
            f"{len(touched)} facts collected, {conflicts} flagged as conflicting, "
            f"{len(gaps)} still unfilled ({len(state.get('pages', []))} pages examined)."
        )
        db.commit()

    return {}


# ---------------- Graph wiring ----------------

def _route(state: ResearchState) -> str:
    budget = state["budget"]
    gaps = _gap_fields(state)
    if not gaps or budget["llm_calls"] <= 0:
        return "reconcile"
    # 1) chase on-site links matching the missing fields (no provider needed)
    if (
        budget["pages"] > 0
        and state.get("gap_rounds", 0) < MAX_GAP_ROUNDS
        and _rank_pool_for_gaps(state.get("link_pool", []), gaps)
    ):
        return "crawl_gaps"
    # 2) fall back to scoped web search when a provider is configured
    if not state.get("searched") and budget["searches"] > 0 and search_available():
        return "search"
    return "reconcile"


def build_graph():
    g = StateGraph(ResearchState)
    g.add_node("plan", plan)
    g.add_node("crawl", crawl)
    g.add_node("extract", extract)
    g.add_node("crawl_gaps", crawl_gaps)
    g.add_node("search", search)
    g.add_node("reconcile", reconcile)
    g.add_node("finalize", finalize)

    g.set_entry_point("plan")
    g.add_edge("plan", "crawl")
    g.add_edge("crawl", "extract")
    g.add_conditional_edges(
        "extract",
        _route,
        {"crawl_gaps": "crawl_gaps", "search": "search", "reconcile": "reconcile"},
    )
    g.add_edge("crawl_gaps", "extract")
    g.add_edge("search", "extract")
    g.add_edge("reconcile", "finalize")
    g.add_edge("finalize", END)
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
