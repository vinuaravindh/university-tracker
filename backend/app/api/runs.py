from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.models.orm import AgentRun, Fact, RunTrigger, University
from app.models.schemas import AskRequest, RunOut
from app.worker import enqueue_run

router = APIRouter(tags=["research"])


@router.post("/universities/{university_id}/ask", response_model=RunOut, status_code=202)
def ask(
    university_id: str,
    payload: AskRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    """Ask box: the answer arrives as a new sourced field/brief on the profile."""
    uni = db.get(University, university_id)
    if uni is None:
        raise HTTPException(404, "University not found")
    run = AgentRun(
        user_id=get_settings().app_user_id,
        university_id=university_id,
        trigger=RunTrigger.ask,
        question=payload.question,
    )
    db.add(run)
    db.commit()
    enqueue_run(background_tasks, run.id)
    return RunOut.model_validate(run)


@router.post("/facts/{fact_id}/refresh", response_model=RunOut, status_code=202)
def refresh_fact(fact_id: str, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    """Re-run an agent on a stale field instead of researching from scratch."""
    fact = db.get(Fact, fact_id)
    if fact is None:
        raise HTTPException(404, "Fact not found")
    run = AgentRun(
        user_id=get_settings().app_user_id,
        university_id=fact.university_id,
        trigger=RunTrigger.refresh,
        target_field_key=fact.field_key,
    )
    db.add(run)
    db.commit()
    enqueue_run(background_tasks, run.id)
    return RunOut.model_validate(run)


@router.get("/universities/{university_id}/runs", response_model=list[RunOut])
def list_runs(university_id: str, db: Session = Depends(get_db)):
    runs = db.execute(
        select(AgentRun)
        .where(AgentRun.university_id == university_id)
        .order_by(AgentRun.created_at.desc())
    ).scalars().all()
    return [RunOut.model_validate(r) for r in runs]


@router.get("/runs/{run_id}", response_model=RunOut)
def get_run(run_id: str, db: Session = Depends(get_db)):
    run = db.get(AgentRun, run_id)
    if run is None:
        raise HTTPException(404, "Run not found")
    return RunOut.model_validate(run)
