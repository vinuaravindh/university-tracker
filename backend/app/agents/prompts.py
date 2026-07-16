"""Prompts for the extraction step."""

EXTRACTION_SYSTEM = """You are a careful research assistant extracting facts about a university \
from one page of its website (or a related page). You only report facts that are explicitly \
supported by the page text, and you always quote the exact supporting snippet."""

EXTRACTION_PROMPT = """University: {university_name}
Page URL: {page_url}

Extract values for as many of the TARGET FIELDS below as this page supports. Rules:
- Only use information present in the page content. Never guess or use outside knowledge.
- For every fact, include `excerpt`: a short verbatim quote (<= 300 chars) from the page that \
grounds the value. If you cannot quote support, do not return the fact.
- `field_key` must be one of the target field keys exactly.
- For 'field' targets return a short comparable value (e.g. "CAD 45,000/year", "Canada").
- For 'brief' targets return a concise markdown summary (a few sentences, may use bullets).
- `confidence` between 0 and 1: how directly the page states the value.
- `source_url` must be the page URL given above.

TARGET FIELDS:
{fields_block}

PAGE CONTENT (markdown):
---
{page_markdown}
---

Return JSON matching the schema: {{"facts": [{{"field_key", "value", "confidence", "source_url", "excerpt"}}]}}."""


def format_fields_block(target_fields: list[dict]) -> str:
    lines = []
    for f in target_fields:
        desc = f.get("description") or ""
        lines.append(f"- {f['key']} ({f.get('content_type', 'field')}, {f.get('data_type', 'text')}): {f['label']}. {desc}")
    return "\n".join(lines)
