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


RECONCILE_SYSTEM = """You reconcile multiple candidate values that were extracted for the same \
field of a university from different web pages. You merge values that mean the same thing and only \
flag genuine factual disagreements."""

RECONCILE_PROMPT = """University: {university_name}

For each field you are given several candidate values found on different pages. For each field decide:
- `resolved_value`: the single best value. Merge equivalent phrasings and prefer the most complete, \
specific, and correct one. For example "research university" and "public research university" mean \
the same thing → choose "public research university".
- `is_conflict`: true ONLY if the candidates state materially different facts that a human must \
resolve (e.g. tuition of $32,000 vs $50,000, or two different countries or deadlines). Differently \
worded but compatible values are NOT conflicts.
- `reason`: one short sentence explaining the decision.

FIELDS:
{fields_block}

Return JSON: {{"fields": [{{"field_key", "resolved_value", "is_conflict", "reason"}}]}}."""


def format_reconcile_block(items: list[dict]) -> str:
    lines = []
    for it in items:
        cands = "; ".join(f'"{c}"' for c in it["candidates"])
        lines.append(f"- {it['field_key']} ({it.get('data_type', 'text')}) — {it['label']}\n    candidates: {cands}")
    return "\n".join(lines)
