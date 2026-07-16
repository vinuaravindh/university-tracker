from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.helpers import group_facts, load_fields_by_key
from app.config import get_settings
from app.db import get_db
from app.models.orm import (
    ContentType,
    Fact,
    FactSource,
    TemplateField,
    University,
    VerificationState,
    utcnow,
)
from app.models.schemas import (
    CategoryGroup,
    ConflictResolution,
    FactCreate,
    FactOut,
    FactSourceOut,
    FactUpdate,
    InboxItem,
)

router = APIRouter(tags=["facts"])


def _get_fact(db: Session, fact_id: str) -> Fact:
    fact = db.execute(
        select(Fact).options(selectinload(Fact.sources)).where(Fact.id == fact_id)
    ).scalar_one_or_none()
    if fact is None:
        raise HTTPException(404, "Fact not found")
    return fact


@router.get("/universities/{university_id}/facts", response_model=list[CategoryGroup])
def list_facts(university_id: str, db: Session = Depends(get_db)):
    uni = db.get(University, university_id)
    if uni is None:
        raise HTTPException(404, "University not found")
    return group_facts(db, university_id, uni.user_id)


@router.post("/universities/{university_id}/facts", response_model=FactOut, status_code=201)
def create_fact(university_id: str, payload: FactCreate, db: Session = Depends(get_db)):
    """Manual capture: add a field value by hand (verified — the user typed it)."""
    uni = db.get(University, university_id)
    if uni is None:
        raise HTTPException(404, "University not found")
    settings = get_settings()

    field_key = payload.field_key
    if field_key is None:
        if not payload.label:
            raise HTTPException(422, "Provide field_key or a label for a new custom field")
        field_key = payload.label.lower().strip().replace(" ", "_")[:60]

    tf = db.execute(select(TemplateField).where(TemplateField.key == field_key)).scalar_one_or_none()
    if tf is None:
        tf = TemplateField(
            user_id=uni.user_id,
            key=field_key,
            label=payload.label or field_key.replace("_", " ").title(),
            category=payload.category,
            content_type=payload.content_type,
            is_base=False,
            sort_order=500,
        )
        db.add(tf)

    existing = db.execute(
        select(Fact).where(Fact.university_id == university_id, Fact.field_key == field_key)
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(409, f"A fact for '{field_key}' already exists — edit it instead")

    fact = Fact(
        user_id=settings.app_user_id,
        university_id=university_id,
        field_key=field_key,
        content_type=tf.content_type if tf else payload.content_type,
        value=payload.value,
        verification_state=VerificationState.verified,
        verified_at=utcnow(),
    )
    db.add(fact)
    db.commit()
    return FactOut.model_validate(_get_fact(db, fact.id))


@router.patch("/facts/{fact_id}", response_model=FactOut)
def update_fact(fact_id: str, payload: FactUpdate, db: Session = Depends(get_db)):
    """User edit of a value counts as verification — they typed what they trust."""
    fact = _get_fact(db, fact_id)
    fact.value = payload.value
    fact.verification_state = VerificationState.verified
    fact.verified_at = utcnow()
    db.commit()
    return FactOut.model_validate(fact)


@router.post("/facts/{fact_id}/verify", response_model=FactOut)
def verify_fact(fact_id: str, db: Session = Depends(get_db)):
    fact = _get_fact(db, fact_id)
    fact.verification_state = VerificationState.verified
    fact.verified_at = utcnow()
    db.commit()
    return FactOut.model_validate(fact)


@router.post("/facts/{fact_id}/resolve-conflict", response_model=FactOut)
def resolve_conflict(fact_id: str, payload: ConflictResolution, db: Session = Depends(get_db)):
    fact = _get_fact(db, fact_id)
    if payload.source_id:
        source = next((s for s in fact.sources if s.id == payload.source_id), None)
        if source is None:
            raise HTTPException(404, "Source not found on this fact")
        fact.value = source.extracted_value or fact.value
    elif payload.value is not None:
        fact.value = payload.value
    else:
        raise HTTPException(422, "Provide source_id or value")
    fact.verification_state = VerificationState.verified
    fact.verified_at = utcnow()
    db.commit()
    return FactOut.model_validate(fact)


@router.delete("/facts/{fact_id}", status_code=204)
def delete_fact(fact_id: str, db: Session = Depends(get_db)):
    fact = _get_fact(db, fact_id)
    db.delete(fact)
    db.commit()


@router.get("/facts/{fact_id}/sources", response_model=list[FactSourceOut])
def list_sources(fact_id: str, db: Session = Depends(get_db)):
    fact = _get_fact(db, fact_id)
    return [FactSourceOut.model_validate(s) for s in fact.sources]


@router.get("/inbox", response_model=list[InboxItem])
def review_inbox(db: Session = Depends(get_db)):
    """Facts needing attention across all universities, newest first."""
    settings = get_settings()
    facts = db.execute(
        select(Fact)
        .options(selectinload(Fact.sources), selectinload(Fact.university))
        .where(
            Fact.verification_state.in_(
                [VerificationState.unverified, VerificationState.conflicting, VerificationState.stale]
            )
        )
        .order_by(Fact.updated_at.desc())
    ).scalars().all()
    fields_by_key = load_fields_by_key(db, settings.app_user_id)
    items = []
    for f in facts:
        tf = fields_by_key.get(f.field_key)
        items.append(
            InboxItem(
                fact=FactOut.model_validate(f),
                university_id=f.university_id,
                university_name=f.university.name,
                field_label=tf.label if tf else f.field_key,
                category=tf.category if tf else "Custom",
            )
        )
    return items
