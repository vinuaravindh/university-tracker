import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["DATABASE_URL"] = "sqlite:///./test_unitrack.db"

import pytest
from fastapi.testclient import TestClient

from app.agents.schema import ExtractedFact
from app.db import Base, engine, init_db
from app.services.crawl import Page


FAKE_HOME = Page(
    url="https://example-university.edu/",
    title="Example University",
    markdown="# Example University\nA public research university in Springfield, Testland.",
)
FAKE_ADMISSIONS = Page(
    url="https://example-university.edu/admissions",
    title="Admissions",
    markdown="## Admissions\nApply via the Common App. International tuition is $32,000 per year.",
)


class FakeLLM:
    """Deterministic extractor for tests: returns canned facts per page."""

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
                # no excerpt => must be dropped by the graph's provenance rule
                ExtractedFact(
                    field_key="housing", value="Guaranteed for freshmen", confidence=0.5,
                    source_url=page_url, excerpt="",
                ),
                # a differing numeric tuition on the home page conflicts with the
                # admissions page's value below (45,000 vs 32,000)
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
                # a differently-worded country value — prose, NOT a conflict:
                # highest-confidence value wins, both kept as sources
                ExtractedFact(
                    field_key="country", value="Testland (Republic of)", confidence=0.6,
                    source_url=page_url, excerpt="Republic of Testland",
                ),
            ],
        }
        return [f for f in canned.get(page_url, []) if f.field_key in keys]


@pytest.fixture()
def client(monkeypatch):
    Base.metadata.drop_all(bind=engine)
    init_db()

    from app.agents import graph as graph_module
    from app.services import crawl as crawl_module

    monkeypatch.setattr(graph_module, "get_llm_client", lambda: FakeLLM())
    monkeypatch.setattr(crawl_module, "try_crawl4ai", lambda url, n: None)
    monkeypatch.setattr(
        crawl_module, "crawl_site", lambda url, max_pages=8: [FAKE_HOME, FAKE_ADMISSIONS]
    )
    monkeypatch.setattr(
        crawl_module, "fetch_page", lambda url, client=None: FAKE_ADMISSIONS
    )

    from app.main import app

    # TestClient runs BackgroundTasks synchronously after the response —
    # perfect for asserting on completed runs.
    with TestClient(app) as c:
        yield c
