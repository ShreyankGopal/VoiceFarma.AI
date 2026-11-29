import uuid
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import IntakeRecord, Medicine, Patient, Prescription
from app.routers.prescriptions import prescription_out
from app.routers.profile import profile_out
from app.security import current_patient, patient_db
from app.services.medication import doses_for, medicine_out, record_intake

router = APIRouter(prefix="/api", tags=["medication"])


@router.get("/medicines")
def list_medicines(patient: Patient = Depends(current_patient), db: Session = Depends(patient_db)):
    return [
        medicine_out(m)
        for m in db.scalars(
            select(Medicine)
            .where(Medicine.patient_id == patient.id, Medicine.active.is_(True))
            .order_by(Medicine.name)
        )
    ]


class StockIn(BaseModel):
    stock_quantity: int = Field(ge=0, le=10000)


@router.patch("/medicines/{medicine_id}/stock")
def update_stock(
    medicine_id: uuid.UUID,
    body: StockIn,
    patient: Patient = Depends(current_patient),
    db: Session = Depends(patient_db),
):
    med = db.execute(
        select(Medicine)
        .where(Medicine.id == medicine_id, Medicine.patient_id == patient.id)
        .with_for_update()
    ).scalar_one_or_none()
    if not med:
        raise HTTPException(404, "Medicine not found")
    med.stock_quantity = body.stock_quantity
    db.commit()
    return medicine_out(med)


@router.get("/schedule")
def schedule(
    day: date | None = None,
    patient: Patient = Depends(current_patient),
    db: Session = Depends(patient_db),
):
    day = day or date.today()
    return {"date": day.isoformat(), "doses": doses_for(db, day, patient.id)}


class IntakeIn(BaseModel):
    schedule_id: uuid.UUID
    date: date
    status: str = Field(pattern="^(taken|skipped)$")


@router.post("/intake")
def intake(body: IntakeIn, patient: Patient = Depends(current_patient), db: Session = Depends(patient_db)):
    if body.date > date.today() + timedelta(days=1):
        raise HTTPException(422, "Cannot confirm future doses")
    result = record_intake(db, patient.id, body.schedule_id, body.date, body.status)
    db.commit()
    return result


@router.get("/sync/snapshot")
def snapshot(patient: Patient = Depends(current_patient), db: Session = Depends(patient_db)):
    """Everything the phone caches for offline viewing."""
    today = date.today()
    meds = db.scalars(select(Medicine).where(Medicine.patient_id == patient.id)).all()
    pres = db.scalars(
        select(Prescription)
        .where(Prescription.patient_id == patient.id, Prescription.status == "verified")
        .order_by(Prescription.created_at.desc())
    ).all()
    history = db.scalars(
        select(IntakeRecord)
        .where(
            IntakeRecord.patient_id == patient.id,
            IntakeRecord.scheduled_date >= today - timedelta(days=14),
        )
        .order_by(IntakeRecord.scheduled_date.desc())
    ).all()
    names = {m.id: m.name for m in meds}
    return {
        "generated_at": today.isoformat(),
        "profile": profile_out(patient),
        "prescriptions": [prescription_out(p, [m for m in meds if m.prescription_id == p.id]) for p in pres],
        "medicines": [medicine_out(m) for m in meds if m.active],
        "today": {"date": today.isoformat(), "doses": doses_for(db, today, patient.id)},
        "history": [{"date": h.scheduled_date.isoformat(), "medicine_name": names.get(h.medicine_id), "status": h.status}
                    for h in history],
    }
