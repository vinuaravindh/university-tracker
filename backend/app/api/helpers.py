"""Shared helpers for the API layer: fact grouping, gaps, staleness."""
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.config import get_settings
from app.models.orm import DataType, Fact, TemplateField, VerificationState, utcnow
from app.models.schemas import CategoryGroup, FactOut, FieldSlot
from app.seed import CATEGORY_ORDER, TIME_SENSITIVE_KEYS


def apply_staleness(db: Session, facts: list[Fact], fields_by_key: dict[str, TemplateField]) -> None:
    """Mark time-sensitive facts stale once fetched_at passes the threshold.

    Computed lazily on read (no cron needed in the prototype); the state change
    is persisted so the review inbox picks it up.
    """
    threshold = utcnow() - timedelta(days=get_settings().stale_after_days)
    dirty = False
    for fact in facts:
        if fact.verification_state not in (VerificationState.unverified, VerificationState.verified):
            continue
        tf = fields_by_key.get(fact.field_key)
        time_sensitive = fact.field_key in TIME_SENSITIVE_KEYS or (
            tf is not None and tf.data_type in (DataType.currency, DataType.date)
        )
        anchor = fact.verified_at or fact.fetched_at
        if time_sensitive and anchor is not None:
            if anchor.tzinfo is None:
                from datetime import timezone

                anchor = anchor.replace(tzinfo=timezone.utc)
            if anchor < threshold:
                fact.verification_state = VerificationState.stale
                dirty = True
    if dirty:
        db.commit()


def load_fields_by_key(db: Session, user_id: str) -> dict[str, TemplateField]:
    fields = db.execute(
        select(TemplateField)
        .where((TemplateField.user_id.is_(None)) | (TemplateField.user_id == user_id))
        .order_by(TemplateField.sort_order)
    ).scalars().all()
    return {tf.key: tf for tf in fields}


def group_facts(db: Session, university_id: str, user_id: str) -> list[CategoryGroup]:
    """Facts grouped by template category, including gaps (fields with no fact)."""
    fields_by_key = load_fields_by_key(db, user_id)
    facts = db.execute(
        select(Fact)
        .options(selectinload(Fact.sources))
        .where(Fact.university_id == university_id)
    ).scalars().all()
    apply_staleness(db, facts, fields_by_key)
    facts_by_key = {f.field_key: f for f in facts}

    slots_by_category: dict[str, list[FieldSlot]] = {}
    for key, tf in fields_by_key.items():
        fact = facts_by_key.pop(key, None)
        # Custom/Q&A fields with no fact for this university are not gaps.
        if fact is None and not tf.is_base:
            continue
        slots_by_category.setdefault(tf.category, []).append(
            FieldSlot(
                key=tf.key,
                label=tf.label,
                category=tf.category,
                content_type=tf.content_type,
                data_type=tf.data_type,
                description=tf.description,
                is_base=tf.is_base,
                sort_order=tf.sort_order,
                fact=FactOut.model_validate(fact) if fact else None,
            )
        )

    # Facts whose field_key has no template row (edge case): show under Custom.
    for key, fact in facts_by_key.items():
        slots_by_category.setdefault("Custom", []).append(
            FieldSlot(
                key=key,
                label=key.replace("_", " ").title(),
                category="Custom",
                content_type=fact.content_type,
                data_type=DataType.text,
                is_base=False,
                sort_order=1000,
                fact=FactOut.model_validate(fact),
            )
        )

    def cat_rank(cat: str) -> int:
        return CATEGORY_ORDER.index(cat) if cat in CATEGORY_ORDER else len(CATEGORY_ORDER)

    return [
        CategoryGroup(category=cat, fields=sorted(slots, key=lambda s: s.sort_order))
        for cat, slots in sorted(slots_by_category.items(), key=lambda kv: cat_rank(kv[0]))
    ]
