"""ORM models mirroring the schema in the PDD (Section 10).

Design rules encoded here:
- Facts are EAV-style (keyed by field_key) because fields are dynamic and each
  needs its own provenance, timestamp, confidence, and verification state.
- One current fact per field per university; a fact can have many sources.
- Every owned row carries user_id (fixed UUID in the single-user prototype).

Enums are stored as plain strings (native_enum=False) so the same models run
on SQLite locally and Postgres in deployment; the Postgres migrations create
real enum types.
"""
import enum
import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    Enum,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


def _uuid() -> str:
    return str(uuid.uuid4())


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class PipelineStage(str, enum.Enum):
    researching = "researching"
    shortlisted = "shortlisted"
    applying = "applying"
    submitted = "submitted"
    decision = "decision"


class ContentType(str, enum.Enum):
    field = "field"
    brief = "brief"


class DataType(str, enum.Enum):
    text = "text"
    number = "number"
    currency = "currency"
    date = "date"
    boolean = "boolean"
    long_text = "long_text"


class VerificationState(str, enum.Enum):
    unverified = "unverified"
    verified = "verified"
    stale = "stale"
    conflicting = "conflicting"


class NoteKind(str, enum.Enum):
    note = "note"
    question = "question"


class ChecklistStatus(str, enum.Enum):
    todo = "todo"
    in_progress = "in_progress"
    done = "done"
    na = "na"


class RunTrigger(str, enum.Enum):
    initial_crawl = "initial_crawl"
    ask = "ask"
    refresh = "refresh"


class RunStatus(str, enum.Enum):
    queued = "queued"
    running = "running"
    succeeded = "succeeded"
    failed = "failed"


def _enum(e):  # portable string-backed enum column
    return Enum(e, native_enum=False, values_callable=lambda x: [i.value for i in x])


class TemplateField(Base):
    """Base template (user_id null) + crawler/user-discovered fields."""

    __tablename__ = "template_fields"
    __table_args__ = (UniqueConstraint("user_id", "key"),)

    id: Mapped[str] = mapped_column(Text, primary_key=True, default=_uuid)
    user_id: Mapped[str | None] = mapped_column(Text)  # null = global base field
    key: Mapped[str] = mapped_column(Text, nullable=False)
    label: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(Text, nullable=False)
    content_type: Mapped[ContentType] = mapped_column(_enum(ContentType), default=ContentType.field)
    data_type: Mapped[DataType] = mapped_column(_enum(DataType), default=DataType.text)
    description: Mapped[str | None] = mapped_column(Text)  # hint fed to the extraction prompt
    is_base: Mapped[bool] = mapped_column(Boolean, default=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class University(Base):
    __tablename__ = "universities"

    id: Mapped[str] = mapped_column(Text, primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    official_url: Mapped[str] = mapped_column(Text, nullable=False)
    homepage_domain: Mapped[str | None] = mapped_column(Text)
    pipeline_stage: Mapped[PipelineStage] = mapped_column(
        _enum(PipelineStage), default=PipelineStage.researching
    )
    tags: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)

    facts: Mapped[list["Fact"]] = relationship(back_populates="university", cascade="all, delete-orphan")
    notes: Mapped[list["Note"]] = relationship(back_populates="university", cascade="all, delete-orphan")


class SourceSnapshot(Base):
    """Cleaned markdown copy of a crawled page, so facts stay provable."""

    __tablename__ = "source_snapshots"
    __table_args__ = (Index("ix_source_snapshots_content_hash", "content_hash"),)

    id: Mapped[str] = mapped_column(Text, primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(Text, nullable=False)
    university_id: Mapped[str | None] = mapped_column(
        ForeignKey("universities.id", ondelete="CASCADE")
    )
    url: Mapped[str] = mapped_column(Text, nullable=False)
    title: Mapped[str | None] = mapped_column(Text)
    content_markdown: Mapped[str] = mapped_column(Text, nullable=False)
    content_hash: Mapped[str] = mapped_column(Text, nullable=False)
    fetched_at: Mapped[datetime] = mapped_column(default=utcnow)


class Fact(Base):
    """The current value for each field on a university."""

    __tablename__ = "facts"
    __table_args__ = (
        UniqueConstraint("university_id", "field_key"),
        Index("ix_facts_university", "university_id"),
        Index("ix_facts_university_state", "university_id", "verification_state"),
    )

    id: Mapped[str] = mapped_column(Text, primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(Text, nullable=False)
    university_id: Mapped[str] = mapped_column(
        ForeignKey("universities.id", ondelete="CASCADE"), nullable=False
    )
    field_key: Mapped[str] = mapped_column(Text, nullable=False)  # logical ref to template_fields.key
    content_type: Mapped[ContentType] = mapped_column(_enum(ContentType), default=ContentType.field)
    value: Mapped[str | None] = mapped_column(Text)  # field value, or brief markdown
    confidence: Mapped[float | None] = mapped_column(Numeric(3, 2))
    verification_state: Mapped[VerificationState] = mapped_column(
        _enum(VerificationState), default=VerificationState.unverified
    )
    fetched_at: Mapped[datetime | None] = mapped_column()
    verified_at: Mapped[datetime | None] = mapped_column()
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)

    university: Mapped[University] = relationship(back_populates="facts")
    sources: Mapped[list["FactSource"]] = relationship(
        back_populates="fact", cascade="all, delete-orphan"
    )


class FactSource(Base):
    """Provenance: many sources per fact; conflicts live here."""

    __tablename__ = "fact_sources"
    __table_args__ = (Index("ix_fact_sources_fact", "fact_id"),)

    id: Mapped[str] = mapped_column(Text, primary_key=True, default=_uuid)
    fact_id: Mapped[str] = mapped_column(ForeignKey("facts.id", ondelete="CASCADE"), nullable=False)
    snapshot_id: Mapped[str | None] = mapped_column(
        ForeignKey("source_snapshots.id", ondelete="SET NULL")
    )
    source_url: Mapped[str] = mapped_column(Text, nullable=False)
    excerpt: Mapped[str | None] = mapped_column(Text)  # the snippet the value came from
    extracted_value: Mapped[str | None] = mapped_column(Text)  # value this source implies
    agent_run_id: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)

    fact: Mapped[Fact] = relationship(back_populates="sources")


class Note(Base):
    """User's own notes & questions-to-ask — kept apart from collected facts."""

    __tablename__ = "notes"
    __table_args__ = (Index("ix_notes_university", "university_id"),)

    id: Mapped[str] = mapped_column(Text, primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(Text, nullable=False)
    university_id: Mapped[str] = mapped_column(
        ForeignKey("universities.id", ondelete="CASCADE"), nullable=False
    )
    kind: Mapped[NoteKind] = mapped_column(_enum(NoteKind), default=NoteKind.note)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    linked_field_key: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)

    university: Mapped[University] = relationship(back_populates="notes")


class Application(Base):
    __tablename__ = "applications"

    id: Mapped[str] = mapped_column(Text, primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(Text, nullable=False)
    university_id: Mapped[str] = mapped_column(
        ForeignKey("universities.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    application_system: Mapped[str | None] = mapped_column(Text)  # Common App / UCAS / direct
    portal_url: Mapped[str | None] = mapped_column(Text)
    application_fee: Mapped[float | None] = mapped_column(Numeric)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)


class ApplicationDeadline(Base):
    __tablename__ = "application_deadlines"

    id: Mapped[str] = mapped_column(Text, primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(Text, nullable=False)
    application_id: Mapped[str] = mapped_column(
        ForeignKey("applications.id", ondelete="CASCADE"), nullable=False
    )
    label: Mapped[str] = mapped_column(Text, nullable=False)  # 'Early Action','Regular',...
    due_date: Mapped[datetime] = mapped_column(Date, nullable=False)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class ChecklistItem(Base):
    __tablename__ = "checklist_items"

    id: Mapped[str] = mapped_column(Text, primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(Text, nullable=False)
    application_id: Mapped[str] = mapped_column(
        ForeignKey("applications.id", ondelete="CASCADE"), nullable=False
    )
    label: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[ChecklistStatus] = mapped_column(_enum(ChecklistStatus), default=ChecklistStatus.todo)
    due_date: Mapped[datetime | None] = mapped_column(Date)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)


class Attachment(Base):
    __tablename__ = "attachments"

    id: Mapped[str] = mapped_column(Text, primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(Text, nullable=False)
    university_id: Mapped[str] = mapped_column(
        ForeignKey("universities.id", ondelete="CASCADE"), nullable=False
    )
    storage_path: Mapped[str] = mapped_column(Text, nullable=False)
    filename: Mapped[str] = mapped_column(Text, nullable=False)
    mime_type: Mapped[str | None] = mapped_column(Text)
    size_bytes: Mapped[int | None] = mapped_column(Integer)
    kind: Mapped[str | None] = mapped_column(Text)  # 'sop','offer','screenshot','other'
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class Contact(Base):
    __tablename__ = "contacts"

    id: Mapped[str] = mapped_column(Text, primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(Text, nullable=False)
    university_id: Mapped[str] = mapped_column(
        ForeignKey("universities.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str | None] = mapped_column(Text)
    role: Mapped[str | None] = mapped_column(Text)
    email: Mapped[str | None] = mapped_column(Text)
    last_contacted_at: Mapped[datetime | None] = mapped_column()
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class AgentRun(Base):
    """Async agent jobs; feeds the review inbox."""

    __tablename__ = "agent_runs"
    __table_args__ = (Index("ix_agent_runs_university_status", "university_id", "status"),)

    id: Mapped[str] = mapped_column(Text, primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(Text, nullable=False)
    university_id: Mapped[str] = mapped_column(
        ForeignKey("universities.id", ondelete="CASCADE"), nullable=False
    )
    trigger: Mapped[RunTrigger] = mapped_column(_enum(RunTrigger), nullable=False)
    question: Mapped[str | None] = mapped_column(Text)  # for 'ask' runs
    target_field_key: Mapped[str | None] = mapped_column(Text)  # for 'refresh' runs
    status: Mapped[RunStatus] = mapped_column(_enum(RunStatus), default=RunStatus.queued)
    error: Mapped[str | None] = mapped_column(Text)
    result_summary: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    started_at: Mapped[datetime | None] = mapped_column()
    finished_at: Mapped[datetime | None] = mapped_column()
