"""Notification endpoints.

GET  /api/notifications/pending        → list pending notification events for the patient
POST /api/notifications/{id}/acknowledge → mark one event as acknowledged
"""
import logging
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import NotificationEvent, Patient
from app.security import current_patient, patient_db

router = APIRouter(prefix="/api/notifications", tags=["notifications"])
log = logging.getLogger("voicefarma.notifications")


class NotificationOut(BaseModel):
    id: str
    reminder_id: str
    scheduled_dose_id: str
    title: str
    message: str
    status: str
    created_at: str

    class Config:
        from_attributes = True


@router.get("/pending", response_model=list[NotificationOut])
def get_pending(
    patient: Patient = Depends(current_patient),
    db: Session = Depends(patient_db),
):
    """Return all pending (unacknowledged) notification events for the authenticated patient."""
    rows = db.scalars(
        select(NotificationEvent)
        .where(
            NotificationEvent.patient_id == patient.id,
            NotificationEvent.status == "pending",
        )
        .order_by(NotificationEvent.created_at)
    ).all()

    return [
        NotificationOut(
            id=str(r.id),
            reminder_id=str(r.reminder_id),
            scheduled_dose_id=str(r.scheduled_dose_id),
            title=r.title,
            message=r.message,
            status=r.status,
            created_at=r.created_at.isoformat(),
        )
        for r in rows
    ]


@router.post("/{notification_id}/acknowledge")
def acknowledge(
    notification_id: uuid.UUID,
    patient: Patient = Depends(current_patient),
    db: Session = Depends(patient_db),
):
    """Mark a notification event as acknowledged. Idempotent."""
    event = db.scalar(
        select(NotificationEvent).where(
            NotificationEvent.id == notification_id,
            NotificationEvent.patient_id == patient.id,  # ownership check
        )
    )
    if not event:
        raise HTTPException(404, "Notification not found")

    if event.status != "acknowledged":
        event.status = "acknowledged"
        event.acknowledged_at = datetime.now(timezone.utc)
        db.commit()
        log.info("[notifications] Acknowledged event=%s patient=%s", notification_id, patient.id)

    return {"id": str(event.id), "status": event.status}
