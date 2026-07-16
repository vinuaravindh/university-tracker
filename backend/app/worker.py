"""Background-task runner for agent_runs.

Phase 0 keeps this simple: FastAPI BackgroundTasks (no extra infra). Swap in a
Redis-backed queue (RQ) when volume/concurrency justifies it — only this
module needs to change.
"""
from fastapi import BackgroundTasks

from app.agents.graph import run_research


def enqueue_run(background_tasks: BackgroundTasks, run_id: str) -> None:
    background_tasks.add_task(run_research, run_id)
