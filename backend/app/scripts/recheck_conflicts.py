"""One-time cleanup: re-evaluate existing 'conflicting' facts under the current
(numeric-only) conflict rule, using the sources already stored — no re-crawl,
no LLM cost.

Facts whose disagreement was only prose (a differently-worded name, a
paraphrased "how to apply") are downgraded back to 'unverified'; genuine
numeric disagreements (tuition, fees) keep the flag.

Run once after upgrading:  python -m app.scripts.recheck_conflicts
"""
from sqlalchemy import select

from app.agents.graph import _numbers_conflict
from app.db import SessionLocal
from app.models.orm import DataType, Fact, TemplateField, VerificationState


def main() -> None:
    cleared = kept = 0
    with SessionLocal() as db:
        facts = db.execute(
            select(Fact).where(Fact.verification_state == VerificationState.conflicting)
        ).scalars().all()

        for fact in facts:
            tf = db.execute(
                select(TemplateField).where(TemplateField.key == fact.field_key)
            ).scalar_one_or_none()
            data_type = tf.data_type if tf else DataType.text
            values = [s.extracted_value for s in fact.sources]

            if data_type in (DataType.currency, DataType.number) and _numbers_conflict(values):
                kept += 1
            else:
                fact.verification_state = VerificationState.unverified
                cleared += 1

        db.commit()

    print(f"Rechecked {cleared + kept} conflicting facts: cleared {cleared}, kept {kept}.")


if __name__ == "__main__":
    main()
