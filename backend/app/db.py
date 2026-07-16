"""Engine / session setup. Works against SQLite (default) or Postgres."""
from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings


class Base(DeclarativeBase):
    pass


def _make_engine():
    settings = get_settings()
    kwargs: dict = {}
    if settings.database_url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
    return create_engine(settings.database_url, **kwargs)


engine = _make_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """Create tables and seed the base template. For Postgres deployments the
    SQL in migrations/ is the source of truth; create_all is a no-op there
    once migrations have been applied."""
    from app import models  # noqa: F401  (register mappings)
    from app.seed import seed_template_fields

    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        seed_template_fields(db)
        db.commit()
