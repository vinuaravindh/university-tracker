from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.models.orm import Note, University
from app.models.schemas import NoteCreate, NoteOut, NoteUpdate

router = APIRouter(tags=["notes"])


@router.get("/universities/{university_id}/notes", response_model=list[NoteOut])
def list_notes(university_id: str, db: Session = Depends(get_db)):
    notes = db.execute(
        select(Note).where(Note.university_id == university_id).order_by(Note.created_at.desc())
    ).scalars().all()
    return [NoteOut.model_validate(n) for n in notes]


@router.post("/universities/{university_id}/notes", response_model=NoteOut, status_code=201)
def create_note(university_id: str, payload: NoteCreate, db: Session = Depends(get_db)):
    if db.get(University, university_id) is None:
        raise HTTPException(404, "University not found")
    note = Note(
        user_id=get_settings().app_user_id,
        university_id=university_id,
        kind=payload.kind,
        body=payload.body,
        linked_field_key=payload.linked_field_key,
    )
    db.add(note)
    db.commit()
    return NoteOut.model_validate(note)


@router.patch("/notes/{note_id}", response_model=NoteOut)
def update_note(note_id: str, payload: NoteUpdate, db: Session = Depends(get_db)):
    note = db.get(Note, note_id)
    if note is None:
        raise HTTPException(404, "Note not found")
    if payload.body is not None:
        note.body = payload.body
    if payload.kind is not None:
        note.kind = payload.kind
    db.commit()
    return NoteOut.model_validate(note)


@router.delete("/notes/{note_id}", status_code=204)
def delete_note(note_id: str, db: Session = Depends(get_db)):
    note = db.get(Note, note_id)
    if note is None:
        raise HTTPException(404, "Note not found")
    db.delete(note)
    db.commit()
