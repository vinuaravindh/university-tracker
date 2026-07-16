import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["DATABASE_URL"] = "sqlite:///./test_unitrack.db"

import pytest
from fastapi.testclient import TestClient

from app.agents.schema import ExtractedFact, ReconciledField
from app.db import Base, engine, init_db
from app.services.crawl import Link, Page

# The homepage only links out — the specific fields live on pages the gap-driven
# crawl must chase via the anchor text ("Housing & Residence", "Admissions").
FAKE_HOME = Page(
    url="https://example-university.edu/",
    title="Example University",
    markdown="# Example University\nA public research university in Springfield, Testland.",
    links=[
        Link(url="https://example-university.edu/admissions", text="Admissions & Apply"),
        Link(url="https://example-university.edu/housing", text="Housing & Residence"),
    ],
)
FAKE_ADMISSIONS = Page(
    url="https://example-university.edu/admissions",
    title="Admissions",
    markdown="## Admissions\nApply via the Common App. International tuition is $32,000 per year.",
)
FAKE_HOUSING = Page(
    url="https://example-university.edu/housing",
    title="Housing",
    markdown="## Housing\nOn-campus housing is guaranteed for first-year students.",
)

PAGES_BY_URL = {p.url: p for p in (FAKE_HOME, FAKE_ADMISSIONS, FAKE_HOUSING)}


class FakeLLM:
    """Deterministic LLM stand-in: canned extractions per page + reconciliation."""

    def extract_facts(self, university_name, page_url, page_markdown, target_fields):
        keys = {f["key"] for f in target_fields}
        canned = {
            "https://example-university.edu/": [
                ExtractedFact(
                    field_key="country", value="Testland", confidence=0.95,
                    source_url=page_url, excerpt="in Springfield, Testland",
                ),
                ExtractedFact(
                    field_key="city", value="Springfield", confidence=0.9,
                    source_url=page_url, excerpt="in Springfield, Testland",
                ),
                ExtractedFact(
                    field_key="institution_type", value="research university", confidence=0.8,
                    source_url=page_url, excerpt="A public research university",
                ),
                # no excerpt => must be dropped by the provenance rule
                ExtractedFact(
                    field_key="meal_plans", value="Several plans", confidence=0.5,
                    source_url=page_url, excerpt="",
                ),
                # differing numeric tuition — conflicts with the admissions page (45k vs 32k)
                ExtractedFact(
                    field_key="tuition_international", value="USD 45,000 per year", confidence=0.7,
                    source_url=page_url, excerpt="International students pay $45,000 per year",
                ),
            ],
            "https://example-university.edu/admissions": [
                ExtractedFact(
                    field_key="application_system", value="Common App", confidence=0.95,
                    source_url=page_url, excerpt="Apply via the Common App",
                ),
                ExtractedFact(
                    field_key="tuition_international", value="USD 32,000/year", confidence=0.9,
                    source_url=page_url, excerpt="International tuition is $32,000 per year",
                ),
                # a differently-worded, more complete type — reconciled, not conflicting
                ExtractedFact(
                    field_key="institution_type", value="public research university", confidence=0.7,
                    source_url=page_url, excerpt="a leading public research university",
                ),
                ExtractedFact(
                    field_key="country", value="Testland (Republic of)", confidence=0.6,
                    source_url=page_url, excerpt="Republic of Testland",
                ),
            ],
            "https://example-university.edu/housing": [
                ExtractedFact(
                    field_key="housing", value="Guaranteed for first-years", confidence=0.85,
                    source_url=page_url, excerpt="housing is guaranteed for first-year students",
                ),
            ],
        }
        return [f for f in canned.get(page_url, []) if f.field_key in keys]

    def reconcile_values(self, university_name, items):
        out = []
        for it in items:
            fk = it["field_key"]
            if fk == "tuition_international":
                out.append(ReconciledField(field_key=fk, resolved_value="USD 32,000/year",
                                           is_conflict=True, reason="different amounts"))
            elif fk == "institution_type":
                out.append(ReconciledField(field_key=fk, resolved_value="public research university",
                                           is_conflict=False, reason="same thing, more complete"))
            elif fk == "country":
                out.append(ReconciledField(field_key=fk, resolved_value="Testland",
                                           is_conflict=False, reason="same place"))
            else:
                out.append(ReconciledField(field_key=fk, resolved_value=it["candidates"][0],
                                           is_conflict=False, reason="ok"))
        return out


@pytest.fixture()
def client(monkeypatch):
    Base.metadata.drop_all(bind=engine)
    init_db()

    from app.agents import graph as graph_module
    from app.services import crawl as crawl_module

    monkeypatch.setattr(graph_module, "get_llm_client", lambda: FakeLLM())
    monkeypatch.setattr(crawl_module, "try_crawl4ai", lambda url, n: None)
    # initial crawl reaches only the homepage; detail pages come from gap crawl
    monkeypatch.setattr(crawl_module, "crawl_site", lambda url, max_pages=8: [FAKE_HOME])
    monkeypatch.setattr(
        crawl_module, "fetch_page",
        lambda url, client=None: PAGES_BY_URL.get(url.rstrip("/"), FAKE_HOME),
    )

    from app.main import app

    # TestClient runs BackgroundTasks synchronously after the response —
    # perfect for asserting on completed runs.
    with TestClient(app) as c:
        yield c
