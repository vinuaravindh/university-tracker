from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.helpers import group_facts
from app.config import get_settings
from app.db import get_db
from app.models.orm import (
    AgentRun,
    Fact,
    PipelineStage,
    RunTrigger,
    University,
    VerificationState,
)
from app.models.schemas import (
    NoteOut,
    RunOut,
    UniversityCreate,
    UniversityCreated,
    UniversityListItem,
    UniversityOut,
    UniversityProfile,
    UniversityUpdate,
)
from app.services.crawl import normalize_domain
from app.worker import enqueue_run

router = APIRouter(tags=["universities"])


def _derive_name(url: str) -> str:
    domain = normalize_domain(url)
    stem = domain.split(".")[0] if domain else url
    return stem.replace("-", " ").title() or url


@router.post("/universities", response_model=UniversityCreated, status_code=201)
def create_university(
    payload: UniversityCreate, background_tasks: BackgroundTasks, db: Session = Depends(get_db)
):
    """Create the profile and enqueue the initial_crawl agent run."""
    url = payload.official_url.strip()
    if not url.startswith(("http://", "https://")):
        url = f"https://{url}"
    settings = get_settings()

    uni = University(
        user_id=settings.app_user_id,
        name=payload.name or _derive_name(url),
        official_url=url,
        homepage_domain=normalize_domain(url),
    )
    db.add(uni)
    db.flush()

    run = AgentRun(
        user_id=settings.app_user_id,
        university_id=uni.id,
        trigger=RunTrigger.initial_crawl,
    )
    db.add(run)
    db.commit()

    enqueue_run(background_tasks, run.id)
    return UniversityCreated(university=UniversityOut.model_validate(uni), run_id=run.id)


@router.get("/universities", response_model=list[UniversityListItem])
def list_universities(
    stage: PipelineStage | None = None,
    tag: str | None = None,
    db: Session = Depends(get_db),
):
    q = select(University).order_by(University.created_at.desc())
    if stage:
        q = q.where(University.pipeline_stage == stage)
    unis = db.execute(q).scalars().all()
    if tag:
        unis = [u for u in unis if tag in (u.tags or [])]

    # per-university fact counts (portable across SQLite/Postgres)
    totals = dict(
        db.execute(select(Fact.university_id, func.count(Fact.id)).group_by(Fact.university_id)).all()
    )
    pending = dict(
        db.execute(
            select(Fact.university_id, func.count(Fact.id))
            .where(Fact.verification_state != VerificationState.verified)
            .group_by(Fact.university_id)
        ).all()
    )
    out = []
    for u in unis:
        item = UniversityListItem.model_validate(u)
        item.facts_total = totals.get(u.id, 0)
        item.facts_unverified = pending.get(u.id, 0)
        out.append(item)
    return out


@router.get("/universities/{university_id}", response_model=UniversityProfile)
def get_university(university_id: str, db: Session = Depends(get_db)):
    uni = db.get(University, university_id)
    if uni is None:
        raise HTTPException(404, "University not found")
    latest_run = db.execute(
        select(AgentRun)
        .where(AgentRun.university_id == university_id)
        .order_by(AgentRun.created_at.desc())
        .limit(1)
    ).scalar_one_or_none()
    return UniversityProfile(
        university=UniversityOut.model_validate(uni),
        categories=group_facts(db, university_id, uni.user_id),
        notes=[NoteOut.model_validate(n) for n in sorted(uni.notes, key=lambda n: n.created_at, reverse=True)],
        latest_run=RunOut.model_validate(latest_run) if latest_run else None,
    )


@router.patch("/universities/{university_id}", response_model=UniversityOut)
def update_university(university_id: str, payload: UniversityUpdate, db: Session = Depends(get_db)):
    uni = db.get(University, university_id)
    if uni is None:
        raise HTTPException(404, "University not found")
    if payload.name is not None:
        uni.name = payload.name
    if payload.pipeline_stage is not None:
        uni.pipeline_stage = payload.pipeline_stage
    if payload.tags is not None:
        uni.tags = payload.tags
    db.commit()
    return UniversityOut.model_validate(uni)


@router.delete("/universities/{university_id}", status_code=204)
def delete_university(university_id: str, db: Session = Depends(get_db)):
    uni = db.get(University, university_id)
    if uni is None:
        raise HTTPException(404, "University not found")
    db.delete(uni)
    db.commit()
