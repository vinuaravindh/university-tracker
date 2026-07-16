"""Structured extraction schema (Pydantic → LLM JSON mode).

The provenance rule is enforced here: a fact with an empty excerpt is dropped
(no citation ⇒ no fact).
"""
from pydantic import BaseModel, Field


class ExtractedFact(BaseModel):
    field_key: str
    value: str
    confidence: float = Field(ge=0, le=1)
    source_url: str = ""
    excerpt: str = ""  # short quote the value is grounded in; empty => drop the fact


class PageExtraction(BaseModel):
    facts: list[ExtractedFact] = []


class ReconciledField(BaseModel):
    """One field's reconciliation across differing candidate values."""

    field_key: str
    resolved_value: str
    is_conflict: bool = False  # true only when values materially disagree
    reason: str = ""


class Reconciliation(BaseModel):
    fields: list[ReconciledField] = []
