"""Unit tests for the coverage/reconcile internals (no network, no LLM)."""
from app.agents.graph import _numbers_conflict, _rank_pool_for_gaps
from app.services.crawl import Link, _extract_links, keyword_score


def test_keyword_score_uses_url_and_anchor_text():
    # anchor text carries the signal even when the URL is opaque
    link = Link(url="https://u.edu/p/12345", text="Tuition & Fees")
    assert keyword_score(link, ["tuition", "fees"]) == 2
    assert keyword_score(link, ["housing"]) == 0
    # URL path also counts
    assert keyword_score(Link(url="https://u.edu/housing/rates", text=""), ["housing"]) == 1


def test_rank_pool_prioritizes_links_matching_missing_fields():
    pool = [
        {"url": "https://u.edu/news", "text": "Latest News"},
        {"url": "https://u.edu/x", "text": "Housing & Residence"},
        {"url": "https://u.edu/tuition", "text": "Undergraduate Tuition"},
    ]
    gaps = [
        {"key": "housing", "label": "Housing / dorms"},
        {"key": "tuition_international", "label": "Tuition (international)"},
    ]
    ranked = _rank_pool_for_gaps(pool, gaps)
    ranked_urls = [e["url"] for e in ranked]
    # the news link matches nothing and is dropped; topical links come first
    assert "https://u.edu/news" not in ranked_urls
    assert set(ranked_urls) == {"https://u.edu/x", "https://u.edu/tuition"}


def test_extract_links_captures_anchor_text():
    html = """
    <html><body>
      <a href="/admissions">Admissions &amp; Apply</a>
      <a href="https://other.com/x">External</a>
      <a href="/housing#section">Housing</a>
    </body></html>
    """
    links = _extract_links(html, "https://u.edu/")
    by_url = {l.url: l.text for l in links}
    assert by_url["https://u.edu/admissions"] == "Admissions & Apply"
    assert by_url["https://u.edu/housing"] == "Housing"  # fragment stripped


def test_numbers_conflict_tolerance():
    assert _numbers_conflict(["$30,000", "$30,000/year", "$30,000 CAD"]) is False
    assert _numbers_conflict(["$32,000", "$45,000"]) is True
    assert _numbers_conflict(["research university", "public research university"]) is False
