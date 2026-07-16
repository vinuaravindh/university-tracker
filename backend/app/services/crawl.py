"""Crawl service: fetch pages, clean to markdown, follow relevant internal links.

Uses crawl4ai when installed; otherwise a lightweight httpx + BeautifulSoup +
markdownify pipeline (same output shape, zero heavy dependencies). Cleaned
markdown is what gets stored as a source snapshot.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup
from markdownify import markdownify

USER_AGENT = "UniTrackBot/0.1 (personal research tool)"

# Link keywords that matter for the undergraduate base template, in priority order.
RELEVANT_LINK_KEYWORDS = [
    "admission", "apply", "undergraduate", "tuition", "fees", "cost",
    "financial-aid", "financial_aid", "financialaid", "scholarship",
    "housing", "residence", "dorm", "dining", "meal",
    "international", "visa", "student-life", "campus-life", "about",
    "deadline", "requirements", "majors", "programs", "academics",
]


@dataclass
class Link:
    url: str
    text: str  # anchor text — often names the topic ("Tuition & Fees", "Housing")


@dataclass
class Page:
    url: str
    title: str
    markdown: str
    links: list[Link] = field(default_factory=list)

    @property
    def content_hash(self) -> str:
        return hashlib.sha256(self.markdown.encode()).hexdigest()


def normalize_domain(url: str) -> str:
    netloc = urlparse(url).netloc.lower()
    return netloc.removeprefix("www.")


def _same_site(url: str, domain: str) -> bool:
    return normalize_domain(url).endswith(domain)


def _clean_html_to_markdown(html: str) -> tuple[str, str]:
    """Return (title, cleaned markdown)."""
    soup = BeautifulSoup(html, "html.parser")
    title = (soup.title.string or "").strip() if soup.title and soup.title.string else ""
    for tag in soup(["script", "style", "noscript", "iframe", "svg", "form", "nav", "footer", "header"]):
        tag.decompose()
    main = soup.find("main") or soup.find("article") or soup.body or soup
    md = markdownify(str(main), heading_style="ATX", strip=["img"])
    # collapse blank-line runs and trim very long link-only noise
    md = re.sub(r"\n{3,}", "\n\n", md).strip()
    return title, md


def _extract_links(html: str, base_url: str) -> list[Link]:
    soup = BeautifulSoup(html, "html.parser")
    links = []
    for a in soup.find_all("a", href=True):
        href = urljoin(base_url, a["href"].split("#")[0])
        if href.startswith(("http://", "https://")):
            text = " ".join(a.get_text(" ", strip=True).split())[:120]
            links.append(Link(url=href, text=text))
    return links


def fetch_page(url: str, client: httpx.Client | None = None) -> Page:
    own_client = client is None
    client = client or httpx.Client(
        headers={"User-Agent": USER_AGENT}, follow_redirects=True, timeout=20
    )
    try:
        resp = client.get(url)
        resp.raise_for_status()
        ctype = resp.headers.get("content-type", "")
        if "html" not in ctype and "<html" not in resp.text[:500].lower():
            raise ValueError(f"Not an HTML page: {ctype}")
        title, md = _clean_html_to_markdown(resp.text)
        links = _extract_links(resp.text, str(resp.url))
        return Page(url=str(resp.url), title=title, markdown=md, links=links)
    finally:
        if own_client:
            client.close()


def _score_link(link: Link) -> int:
    """Generic relevance for the initial BFS (URL path + anchor text)."""
    haystack = f"{urlparse(link.url).path.lower()} {link.text.lower()}"
    for i, kw in enumerate(RELEVANT_LINK_KEYWORDS):
        if kw in haystack:
            return len(RELEVANT_LINK_KEYWORDS) - i
    return 0


def keyword_score(link: Link, keywords: list[str]) -> int:
    """How well a link matches a specific field's keywords — used by the
    gap-driven crawl to chase the pages that hold the still-missing fields."""
    haystack = f"{urlparse(link.url).path.lower()} {link.text.lower()}"
    return sum(1 for kw in keywords if kw in haystack)


def crawl_site(start_url: str, max_pages: int = 8) -> list[Page]:
    """BFS from the homepage, prioritizing admissions/fees/housing-style links,
    staying on the university's own domain."""
    domain = normalize_domain(start_url)
    pages: list[Page] = []
    seen: set[str] = set()
    queue: list[Link] = [Link(url=start_url, text="")]

    with httpx.Client(headers={"User-Agent": USER_AGENT}, follow_redirects=True, timeout=20) as client:
        while queue and len(pages) < max_pages:
            link = queue.pop(0)
            norm = link.url.rstrip("/")
            if norm in seen:
                continue
            seen.add(norm)
            try:
                page = fetch_page(link.url, client=client)
            except Exception:
                continue
            if not page.markdown:
                continue
            pages.append(page)

            candidates = [
                l for l in page.links
                if _same_site(l.url, domain) and l.url.rstrip("/") not in seen and _score_link(l) > 0
            ]
            candidates.sort(key=_score_link, reverse=True)
            queue.extend(candidates[: max_pages * 2])

    return pages


def try_crawl4ai(start_url: str, max_pages: int) -> list[Page] | None:
    """Use crawl4ai when available (optional extra); return None to fall back."""
    try:
        import asyncio

        from crawl4ai import AsyncWebCrawler  # type: ignore

        async def _run() -> list[Page]:
            out: list[Page] = []
            async with AsyncWebCrawler() as crawler:
                result = await crawler.arun(url=start_url)
                if result.markdown:
                    out.append(Page(url=start_url, title=result.metadata.get("title", "") if result.metadata else "", markdown=str(result.markdown)))
            return out

        return asyncio.run(_run())
    except ImportError:
        return None
    except Exception:
        return None
