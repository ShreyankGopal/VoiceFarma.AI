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
    """Set app.patient_id at the start of every transaction.

    Reads from session.info so that session_for() controls the value.
    If patient_id was never set on session.info (e.g. reminder worker using
    SessionLocal directly), the setting is left as an empty string which
    causes RLS to block access — that is intentional for the worker; it
    uses a privileged connection (postgres role) that bypasses RLS.
    """
    pid = session.info.get("patient_id") or ""
    connection.execute(
        text("SELECT set_config('app.patient_id', :pid, true)"),
        {"pid": str(pid)},
    )


def session_for(patient_id: str | None) -> Session:
    """Return a Session with app.patient_id pre-wired into session.info.

    Storing the value in session.info means the after_begin event listener
    will correctly inject it into every new transaction on this session,
    including those opened by lazy-loaded relationships or implicit flushes.
    """
    db = SessionLocal()
    if patient_id:
        db.info["patient_id"] = str(patient_id)
    return db
