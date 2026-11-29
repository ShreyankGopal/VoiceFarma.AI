"""Database engine + Row-Level-Security aware sessions.

Every transaction opened by a patient-scoped session sets the transaction-local
`app.patient_id` setting, which the PostgreSQL RLS policies check.
"""
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import Session, sessionmaker

from app.config import settings

engine = create_engine(settings.database_url, pool_pre_ping=True, pool_size=5, max_overflow=10)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


@event.listens_for(Session, "after_begin")
def _apply_rls_context(session, transaction, connection):  # noqa: ARG001
    connection.execute(
        text("SELECT set_config('app.patient_id', :pid, true)"),
        {"pid": session.info.get("patient_id") or ""},
    )


def session_for(patient_id: str | None) -> Session:
    db = SessionLocal()
    if patient_id:
        db.info["patient_id"] = str(patient_id)
    return db
