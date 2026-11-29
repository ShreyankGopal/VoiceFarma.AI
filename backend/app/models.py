"""SQLAlchemy models. Schema (and RLS policies) are created by Alembic migrations."""
import uuid
from datetime import date, datetime, time

from sqlalchemy import (Boolean, Date, DateTime, ForeignKey, Integer, String, Text, Time,
                        UniqueConstraint, func)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# timedelta needed for PendingAction.expires_at default
from datetime import timedelta


class Base(DeclarativeBase):
    pass


def _uuid() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)


class Patient(Base):
    __tablename__ = "patients"
    id: Mapped[uuid.UUID] = _uuid()
    phone: Mapped[str] = mapped_column(String(20), unique=True)
    name: Mapped[str | None] = mapped_column(String(120))
    age: Mapped[int | None] = mapped_column(Integer)
    language: Mapped[str] = mapped_column(String(5), default="en")
    medical_history: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class OtpChallenge(Base):
    __tablename__ = "otp_challenges"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    phone: Mapped[str] = mapped_column(String(20), index=True)
    code_hash: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    consumed: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Prescription(Base):
    __tablename__ = "prescriptions"
    id: Mapped[uuid.UUID] = _uuid()
    patient_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("patients.id", ondelete="CASCADE"))
    status: Mapped[str] = mapped_column(String(16), default="draft")  # draft | verified
    source: Mapped[str] = mapped_column(String(16), default="sarvam")  # sarvam | mock | seed
    doctor_name: Mapped[str | None] = mapped_column(String(160))
    hospital_name: Mapped[str | None] = mapped_column(String(200))
    prescription_date: Mapped[str | None] = mapped_column(String(40))
    image_path: Mapped[str | None] = mapped_column(String(300))
    extraction: Mapped[dict | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Medicine(Base):
    __tablename__ = "medicines"
    id: Mapped[uuid.UUID] = _uuid()
    patient_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("patients.id", ondelete="CASCADE"))
    prescription_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("prescriptions.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(160))
    dosage: Mapped[str] = mapped_column(String(120))
    frequency: Mapped[str | None] = mapped_column(String(120))
    duration_text: Mapped[str | None] = mapped_column(String(80))
    duration_days: Mapped[int | None] = mapped_column(Integer)
    food_instruction: Mapped[str | None] = mapped_column(String(120))
    slots: Mapped[list[str]] = mapped_column(ARRAY(String(16)))
    units_per_dose: Mapped[int] = mapped_column(Integer, default=1)
    stock_quantity: Mapped[int] = mapped_column(Integer, default=0)
    start_date: Mapped[date] = mapped_column(Date, server_default=func.current_date())
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class MedicationSchedule(Base):
    __tablename__ = "medication_schedules"
    id: Mapped[uuid.UUID] = _uuid()
    patient_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("patients.id", ondelete="CASCADE"))
    medicine_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("medicines.id", ondelete="CASCADE"))
    slot: Mapped[str] = mapped_column(String(16))
    time_of_day: Mapped[time] = mapped_column(Time)
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class ScheduledDose(Base):
    """Individual dose occurrence for a specific date and time based on prescription duration."""
    __tablename__ = "scheduled_doses"
    __table_args__ = (
        UniqueConstraint("schedule_id", "scheduled_date", name="uq_scheduled_dose_occurrence"),
    )
    id: Mapped[uuid.UUID] = _uuid()
    patient_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("patients.id", ondelete="CASCADE"))
    medicine_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("medicines.id", ondelete="CASCADE"))
    schedule_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("medication_schedules.id", ondelete="CASCADE"))
    scheduled_date: Mapped[date] = mapped_column(Date, index=True)
    scheduled_time: Mapped[time] = mapped_column(Time)
    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending | taken | skipped
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class IntakeRecord(Base):
    __tablename__ = "intake_records"
    __table_args__ = (UniqueConstraint("schedule_id", "scheduled_date", name="uq_intake_schedule_date"),)
    id: Mapped[uuid.UUID] = _uuid()
    patient_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("patients.id", ondelete="CASCADE"))
    schedule_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("medication_schedules.id", ondelete="CASCADE"))
    medicine_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("medicines.id", ondelete="CASCADE"))
    scheduled_date: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(10))  # taken | skipped
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Reminder(Base):
    __tablename__ = "reminders"
    id: Mapped[uuid.UUID] = _uuid()
    patient_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("patients.id", ondelete="CASCADE"))
    schedule_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("medication_schedules.id", ondelete="CASCADE"),
        unique=True
    )
    time_of_day: Mapped[time] = mapped_column(Time)
    channel: Mapped[str] = mapped_column(String(16), default="local")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)


class VoiceQuery(Base):
    """Kept for Level 3 conversational memory / rolling summaries."""
    __tablename__ = "voice_queries"
    id: Mapped[uuid.UUID] = _uuid()
    patient_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("patients.id", ondelete="CASCADE"))
    language: Mapped[str] = mapped_column(String(5))
    question_original: Mapped[str] = mapped_column(Text)
    question_english: Mapped[str | None] = mapped_column(Text)
    answer_text: Mapped[str] = mapped_column(Text)
    needs_confirmation: Mapped[bool] = mapped_column(Boolean, default=False)
    mock: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class NotificationEvent(Base):
    """One notification per scheduled dose occurrence – created by the reminder worker."""
    __tablename__ = "notification_events"
    __table_args__ = (
        # Prevent the worker from creating two rows for the same dose in a minute
        UniqueConstraint("scheduled_dose_id", name="uq_notification_scheduled_dose"),
    )
    id: Mapped[uuid.UUID] = _uuid()
    patient_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("patients.id", ondelete="CASCADE"), index=True)
    reminder_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("reminders.id", ondelete="CASCADE"))
    scheduled_dose_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("scheduled_doses.id", ondelete="CASCADE"), unique=True)
    title: Mapped[str] = mapped_column(String(200))
    message: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending | acknowledged
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PendingAction(Base):
    """Staged write action awaiting explicit patient confirmation.

    Each proposed write (record_dose / update_stock / set_reminder_time) gets its
    own row with a backend-generated UUID.  Multiple actions may be pending at the
    same time; the orchestrator asks Gemini to disambiguate.
    """
    __tablename__ = "pending_actions"
    id: Mapped[uuid.UUID] = _uuid()
    patient_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("patients.id", ondelete="CASCADE"))
    conversation_id: Mapped[str | None] = mapped_column(String(128))
    action_type: Mapped[str] = mapped_column(String(64))          # record_dose | update_stock | set_reminder_time
    args: Mapped[dict] = mapped_column(JSONB)                     # fully validated, ready to execute
    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending|executed|cancelled|expired|failed
    read_back_text: Mapped[str] = mapped_column(Text)             # human-readable confirmation prompt
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    executed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error_text: Mapped[str | None] = mapped_column(Text)


