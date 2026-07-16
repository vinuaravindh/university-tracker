"""Pydantic request/response models for the REST API."""
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.orm import (
    ContentType,
    DataType,
    NoteKind,
    PipelineStage,
    RunStatus,
    RunTrigger,
    VerificationState,
)


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------- Universities ----------

class UniversityCreate(BaseModel):
    official_url: str
    name: str | None = None  # optional; derived from the domain if omitted


class UniversityUpdate(BaseModel):
    name: str | None = None
    pipeline_stage: PipelineStage | None = None
    tags: list[str] | None = None


class UniversityOut(ORMModel):
    id: str
    name: str
    official_url: str
    homepage_domain: str | None
    pipeline_stage: PipelineStage
    tags: list[str]
    created_at: datetime
    updated_at: datetime


class UniversityListItem(UniversityOut):
    facts_total: int = 0
    facts_unverified: int = 0


class UniversityCreated(BaseModel):
    university: UniversityOut
    run_id: str


# ---------- Facts ----------

class FactSourceOut(ORMModel):
    id: str
    snapshot_id: str | None
    source_url: str
    excerpt: str | None
    extracted_value: str | None
    agent_run_id: str | None
    created_at: datetime


class FactOut(ORMModel):
    id: str
    field_key: str
    content_type: ContentType
    value: str | None
    confidence: float | None
    verification_state: VerificationState
    fetched_at: datetime | None
    verified_at: datetime | None
    updated_at: datetime
    sources: list[FactSourceOut] = []


class FieldSlot(BaseModel):
    """A template field slot: the field definition plus its fact (or a gap)."""

    key: str
    label: str
    category: str
    content_type: ContentType
    data_type: DataType
    description: str | None = None
    is_base: bool = True
    sort_order: int = 0
    fact: FactOut | None = None  # None => gap


class CategoryGroup(BaseModel):
    category: str
    fields: list[FieldSlot]


class FactUpdate(BaseModel):
    value: str


class FactCreate(BaseModel):
    field_key: str | None = None  # omit to create a custom field from label
    label: str | None = None
    category: str = "Custom"
    content_type: ContentType = ContentType.field
    value: str


class ConflictResolution(BaseModel):
    source_id: str | None = None  # accept this source's extracted_value…
    value: str | None = None      # …or set a value directly


# ---------- Notes ----------

class NoteCreate(BaseModel):
    body: str
    kind: NoteKind = NoteKind.note
    linked_field_key: str | None = None


class NoteUpdate(BaseModel):
    body: str | None = None
    kind: NoteKind | None = None


class NoteOut(ORMModel):
    id: str
    kind: NoteKind
    body: str
    linked_field_key: str | None
    created_at: datetime
    updated_at: datetime


# ---------- Runs / research ----------

class AskRequest(BaseModel):
    question: str = Field(min_length=3)


class RunOut(ORMModel):
    id: str
    university_id: str
    trigger: RunTrigger
    question: str | None
    target_field_key: str | None
    status: RunStatus
    error: str | None
    result_summary: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None


# ---------- Inbox ----------

class InboxItem(BaseModel):
    fact: FactOut
    university_id: str
    university_name: str
    field_label: str
    category: str


# ---------- Profile ----------

class UniversityProfile(BaseModel):
    university: UniversityOut
    categories: list[CategoryGroup]
    notes: list[NoteOut]
    latest_run: RunOut | None = None
