"""Read-only diagnostic: dump every conflicting fact with the evidence that made
it a conflict, and a best guess at *why* it was flagged.

Nothing is modified. Use this to understand conflicts before changing any logic.

    cd backend
    python -m app.scripts.dump_conflicts                  # all conflicts, text report
    python -m app.scripts.dump_conflicts --university Calgary
    python -m app.scripts.dump_conflicts --json > conflicts.json

Two code paths can set verification_state='conflicting':
  - numeric heuristic (currency/number fields, first number differs > 1%)
  - the LLM reconcile step (can flag any field, including text)
This tool classifies each conflict into one of those so we can see the cause.
"""
from __future__ import annotations

import argparse
import json
import sys

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.agents.graph import _extract_number
from app.db import SessionLocal
from app.models.orm import (
    AgentRun,
    DataType,
    Fact,
    TemplateField,
    University,
    VerificationState,
)

# Ratio between the largest and smallest parsed number above which the values
# almost certainly describe different things/units (per-credit vs per-year,
# per-program tuition) rather than a genuine disagreement about one number.
UNIT_MISMATCH_RATIO = 3.0


def _classify(data_type: DataType | None, source_values: list[str | None]) -> dict:
    """Return {cause, detail, numbers} for one conflicting fact."""
    numeric = data_type in (DataType.currency, DataType.number)
    nums = sorted({n for v in source_values if (n := _extract_number(v)) is not None})

    if numeric and len(nums) >= 2:
        lo, hi = nums[0], nums[-1]
        ratio = hi / lo if lo > 0 else float("inf")
        if ratio >= UNIT_MISMATCH_RATIO:
            detail = (
                f"parsed numbers span {lo:g}–{hi:g} ({ratio:.1f}x) — likely different "
                f"units/context (e.g. per-credit vs per-year, per-program), not a real conflict"
            )
        else:
            detail = f"parsed numbers differ: {', '.join(f'{n:g}' for n in nums)}"
        return {"cause": "numeric-heuristic", "detail": detail, "numbers": nums}

    if numeric:
        # numeric field but we couldn't parse >1 number → reconcile must have flagged it
        return {"cause": "llm-reconcile", "detail": "numeric field, but the flag came from reconcile", "numbers": nums}

    return {"cause": "llm-reconcile", "detail": "text/brief field — only the LLM reconcile step flags these", "numbers": nums}


def _collect(university_filter: str | None) -> dict:
    with SessionLocal() as db:
        q = (
            select(Fact)
            .options(selectinload(Fact.sources), selectinload(Fact.university))
            .where(Fact.verification_state == VerificationState.conflicting)
            .order_by(Fact.university_id, Fact.field_key)
        )
        facts = db.execute(q).scalars().all()

        labels = {
            tf.key: tf for tf in db.execute(select(TemplateField)).scalars().all()
        }

        conflicts = []
        uni_ids: set[str] = set()
        for fact in facts:
            uni = fact.university
            if university_filter and university_filter.lower() not in (uni.name or "").lower():
                continue
            uni_ids.add(uni.id)
            tf = labels.get(fact.field_key)
            data_type = tf.data_type if tf else None
            sources = [
                {
                    "extracted_value": s.extracted_value,
                    "excerpt": (s.excerpt or "")[:200],
                    "source_url": s.source_url,
                    "created_at": s.created_at.isoformat() if s.created_at else None,
                }
                for s in fact.sources
            ]
            classification = _classify(data_type, [s["extracted_value"] for s in sources])
            conflicts.append(
                {
                    "university": uni.name,
                    "university_id": uni.id,
                    "field_key": fact.field_key,
                    "label": tf.label if tf else fact.field_key,
                    "data_type": data_type.value if data_type else "unknown",
                    "content_type": fact.content_type.value,
                    "current_value": fact.value,
                    "confidence": float(fact.confidence) if fact.confidence is not None else None,
                    "updated_at": fact.updated_at.isoformat() if fact.updated_at else None,
                    "suspected_cause": classification["cause"],
                    "cause_detail": classification["detail"],
                    "sources": sources,
                }
            )

        # latest run per university (result_summary is a build fingerprint)
        runs = []
        for uid in uni_ids:
            run = db.execute(
                select(AgentRun)
                .where(AgentRun.university_id == uid)
                .order_by(AgentRun.created_at.desc())
                .limit(1)
            ).scalar_one_or_none()
            if run:
                runs.append(
                    {
                        "university_id": uid,
                        "trigger": run.trigger.value,
                        "status": run.status.value,
                        "created_at": run.created_at.isoformat() if run.created_at else None,
                        "result_summary": run.result_summary,
                    }
                )

    return {"conflicts": conflicts, "latest_runs": runs}


def _summarize(conflicts: list[dict]) -> dict:
    by_field: dict[str, int] = {}
    by_type: dict[str, int] = {}
    by_cause: dict[str, int] = {}
    for c in conflicts:
        by_field[c["field_key"]] = by_field.get(c["field_key"], 0) + 1
        by_type[c["data_type"]] = by_type.get(c["data_type"], 0) + 1
        by_cause[c["suspected_cause"]] = by_cause.get(c["suspected_cause"], 0) + 1
    return {"total": len(conflicts), "by_field": by_field, "by_data_type": by_type, "by_cause": by_cause}


def _print_text(data: dict) -> None:
    conflicts = data["conflicts"]
    if not conflicts:
        print("No conflicting facts found. ✓")
        return

    for c in conflicts:
        print("=" * 78)
        print(f"{c['university']}  ·  {c['label']}  ({c['field_key']}, {c['data_type']})")
        print(f"  current value : {c['current_value']!r}")
        print(f"  suspected     : {c['suspected_cause']} — {c['cause_detail']}")
        print(f"  sources ({len(c['sources'])}):")
        for s in c["sources"]:
            print(f"    • value  : {s['extracted_value']!r}")
            if s["excerpt"]:
                print(f"      excerpt: “{s['excerpt']}”")
            print(f"      from   : {s['source_url']}")
    print("=" * 78)

    s = _summarize(conflicts)
    print("\nSUMMARY")
    print(f"  total conflicts : {s['total']}")
    print(f"  by suspected cause : {s['by_cause']}")
    print(f"  by data_type       : {s['by_data_type']}")
    print("  by field           :")
    for field, n in sorted(s["by_field"].items(), key=lambda kv: kv[1], reverse=True):
        print(f"    {n:>3}  {field}")

    if data["latest_runs"]:
        print("\nLATEST RUN PER UNIVERSITY (result_summary reveals the build):")
        for r in data["latest_runs"]:
            print(f"  [{r['status']}] {r['trigger']} @ {r['created_at']}")
            print(f"        {r['result_summary']}")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Dump conflicting facts with their evidence and suspected cause.")
    parser.add_argument("--university", help="only conflicts whose university name contains this substring")
    parser.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    args = parser.parse_args(argv)

    data = _collect(args.university)
    if args.json:
        json.dump({**data, "summary": _summarize(data["conflicts"])}, sys.stdout, indent=2)
        sys.stdout.write("\n")
    else:
        _print_text(data)


if __name__ == "__main__":
    main()
