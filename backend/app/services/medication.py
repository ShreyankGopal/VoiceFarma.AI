"""Medication business logic: schedules, intake (transactional), snapshots."""
import uuid
from datetime import date, datetime, time, timedelta

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
import logging
from app.config import SLOT_TIMES
from app.models import (
    IntakeRecord,
    MedicationSchedule,
    Medicine,
    Prescription,
    Reminder,
    ScheduledDose,
)

SLOT_ORDER = {"morning": 0, "afternoon": 1, "evening": 2, "night": 3}
logger = logging.getLogger(__name__)

def medicine_out(m: Medicine) -> dict:
    return {
        "id": str(m.id), "prescription_id": str(m.prescription_id), "name": m.name, "dosage": m.dosage,
        "frequency": m.frequency, "duration_text": m.duration_text, "duration_days": m.duration_days,
        "food_instruction": m.food_instruction, "slots": sorted(m.slots, key=lambda s: SLOT_ORDER.get(s, 9)),
        "units_per_dose": m.units_per_dose, "stock_quantity": m.stock_quantity,
        "start_date": m.start_date.isoformat() if m.start_date else None,
        "end_date": (m.start_date + timedelta(days=m.duration_days - 1)).isoformat() if m.duration_days and m.start_date else None,
        "active": m.active,
    }


def create_medicine_with_schedule(db: Session, patient_id: uuid.UUID, prescription_id: uuid.UUID, data: dict) -> Medicine:
    """Create a new medicine and populate ScheduledDose occurrences for its entire duration."""
    logger.info(f"Creating medicine for patient {patient_id}")
    start_d = data.get("start_date") or date.today()
    med = Medicine(id=uuid.uuid4(), patient_id=patient_id, prescription_id=prescription_id,
                   name=data["name"], dosage=data["dosage"], frequency=data.get("frequency"),
                   duration_text=data.get("duration_text"), duration_days=data.get("duration_days"),
                   food_instruction=data.get("food_instruction"), slots=data["slots"],
                   units_per_dose=data.get("units_per_dose") or 1, stock_quantity=data.get("stock_quantity") or 0,
                   start_date=start_d)
    db.add(med)
    db.flush()

    duration_days = med.duration_days or 1
    for slot in data["slots"]:
        t = time.fromisoformat(SLOT_TIMES[slot])
        sched = MedicationSchedule(id=uuid.uuid4(), patient_id=patient_id, medicine_id=med.id, slot=slot, time_of_day=t)
        db.add(sched)
        db.flush()
        db.add(Reminder(id=uuid.uuid4(), patient_id=patient_id, schedule_id=sched.id, time_of_day=t))

        # Generate individual ScheduledDose occurrences for the entire prescription duration
        for day_offset in range(duration_days):
            dose_date = start_d + timedelta(days=day_offset)
            dose_occurrence = ScheduledDose(
                id=uuid.uuid4(),
                patient_id=patient_id,
                medicine_id=med.id,
                schedule_id=sched.id,
                scheduled_date=dose_date,
                scheduled_time=t,
                status="pending",
            )
            db.add(dose_occurrence)

    db.flush()
    return med


def _is_on(m: Medicine, day: date) -> bool:
    if not m.active or (m.start_date and day < m.start_date):
        return False
    return not (m.duration_days and m.start_date and day > m.start_date + timedelta(days=m.duration_days - 1))


def doses_for(db: Session, day: date, patient_id: uuid.UUID | None = None) -> list[dict]:
    pid = patient_id or (uuid.UUID(db.info["patient_id"]) if db.info.get("patient_id") else None)
    sched_query = (
        select(MedicationSchedule, Medicine)
        .join(Medicine, Medicine.id == MedicationSchedule.medicine_id)
        .where(MedicationSchedule.active.is_(True))
    )
    # Check both ScheduledDose (occurrence table) and IntakeRecord (for backwards compatibility)
    dose_query = select(ScheduledDose).where(ScheduledDose.scheduled_date == day)
    intake_query = select(IntakeRecord).where(IntakeRecord.scheduled_date == day)
    if pid:
        sched_query = sched_query.where(
            MedicationSchedule.patient_id == pid,
            Medicine.patient_id == pid,
        )
        dose_query = dose_query.where(ScheduledDose.patient_id == pid)
        intake_query = intake_query.where(IntakeRecord.patient_id == pid)

    rows = db.execute(sched_query).all()
    scheduled_doses = {d.schedule_id: d for d in db.scalars(dose_query)}
    intakes = {i.schedule_id: i for i in db.scalars(intake_query)}
    out = []
    for sched, med in rows:
        if not _is_on(med, day):
            continue
        # Status precedence: ScheduledDose status, fallback to IntakeRecord if present, else pending
        dose_occ = scheduled_doses.get(sched.id)
        rec = intakes.get(sched.id)
        if dose_occ and dose_occ.status != "pending":
            status = dose_occ.status
        elif rec:
            status = rec.status
        elif dose_occ:
            status = dose_occ.status
        else:
            status = "pending"

        out.append({
            "schedule_id": str(sched.id), "medicine_id": str(med.id), "medicine_name": med.name, "dosage": med.dosage,
            "food_instruction": med.food_instruction, "slot": sched.slot, "time": sched.time_of_day.strftime("%H:%M"),
            "status": status, "stock_quantity": med.stock_quantity,
            "units_per_dose": med.units_per_dose, "date": day.isoformat(),
        })
    return sorted(out, key=lambda d: (d["time"], d["medicine_name"]))


def record_intake(db: Session, patient_id: uuid.UUID, schedule_id: uuid.UUID, day: date, status: str) -> dict:
    """Idempotent, transactional dose confirmation. Locks the medicine row for stock updates."""
    sched = db.execute(
        select(MedicationSchedule).where(
            MedicationSchedule.id == schedule_id,
            MedicationSchedule.patient_id == patient_id,
        )
    ).scalar_one_or_none()
    if not sched:
        raise HTTPException(404, "Dose not found")
    med = db.execute(
        select(Medicine).where(
            Medicine.id == sched.medicine_id,
            Medicine.patient_id == patient_id,
        ).with_for_update()
    ).scalar_one_or_none()
    if not med:
        raise HTTPException(404, "Medicine not found")

    # Lock and check ScheduledDose occurrence
    dose_occ = db.execute(
        select(ScheduledDose).where(
            ScheduledDose.schedule_id == schedule_id,
            ScheduledDose.patient_id == patient_id,
            ScheduledDose.scheduled_date == day,
        ).with_for_update()
    ).scalar_one_or_none()

    existing = db.execute(
        select(IntakeRecord).where(
            IntakeRecord.schedule_id == schedule_id,
            IntakeRecord.patient_id == patient_id,
            IntakeRecord.scheduled_date == day,
        ).with_for_update()
    ).scalar_one_or_none()

    # Determine previous status from dose_occ or existing intake record
    previous = None
    if dose_occ and dose_occ.status != "pending":
        previous = dose_occ.status
    elif existing:
        previous = existing.status
    elif dose_occ:
        previous = dose_occ.status

    if previous == status:
        return {"status": status, "stock_quantity": med.stock_quantity, "idempotent": True}
    if previous == "taken":
        med.stock_quantity += med.units_per_dose
    if status == "taken":
        med.stock_quantity = max(0, med.stock_quantity - med.units_per_dose)

    # Update ScheduledDose occurrence
    if dose_occ:
        dose_occ.status = status
    else:
        # Create ScheduledDose if it didn't exist for this date
        db.add(ScheduledDose(
            id=uuid.uuid4(),
            patient_id=patient_id,
            medicine_id=med.id,
            schedule_id=schedule_id,
            scheduled_date=day,
            scheduled_time=sched.time_of_day,
            status=status,
        ))

    # Maintain IntakeRecord for backwards compatibility and history queries
    if existing:
        existing.status = status
        existing.recorded_at = datetime.now().astimezone()
    else:
        db.add(IntakeRecord(id=uuid.uuid4(), patient_id=patient_id, schedule_id=schedule_id,
                            medicine_id=med.id, scheduled_date=day, status=status))

    return {"status": status, "stock_quantity": med.stock_quantity, "idempotent": False}


def ai_context(db: Session, patient_id: uuid.UUID | None = None) -> list[dict]:
    """De-identified verified medication facts for Gemini (no names/phone/age/ids)."""
    pid = patient_id or (uuid.UUID(db.info["patient_id"]) if db.info.get("patient_id") else None)
    today = date.today()
    doses = doses_for(db, today, pid)
    med_query = (
        select(Medicine)
        .join(Prescription, Prescription.id == Medicine.prescription_id)
        .where(Prescription.status == "verified", Medicine.active.is_(True))
    )
    if pid:
        med_query = med_query.where(
            Medicine.patient_id == pid,
            Prescription.patient_id == pid,
        )
    meds = db.scalars(med_query).all()
    out = []
    for m in meds:
        mine = [d for d in doses if d["medicine_id"] == str(m.id)]
        out.append({
            "name": m.name, "dosage": m.dosage, "frequency": m.frequency, "slots": m.slots,
            "times": {s: SLOT_TIMES[s] for s in m.slots}, "food_instruction": m.food_instruction,
            "duration": m.duration_text, "stock_left": m.stock_quantity, "units_per_dose": m.units_per_dose,
            "today": {d["slot"]: d["status"] for d in mine},
        })
    return out

# ### function to set / change reminders. this will behave as a calendar for the patient reminders

# def set_reminder(
#     db: Session,
#     patient_id: uuid.UUID,
#     medicine_name: str,
#     slot: str,
#     scheduled_date: date,
#     reminder_at: datetime,
#     channel: str = "local",
#     enabled: bool = True,
# ) -> Reminder:
#     # Resolve medicine belonging to this patient.
#     med = db.execute(
#         select(Medicine).where(
#             Medicine.patient_id == patient_id,
#             Medicine.name.ilike(medicine_name),
#             Medicine.active.is_(True),
#         )
#     ).scalar_one_or_none()

#     if not med:
#         raise HTTPException(404, "Medicine not found")

#     # Resolve the specific scheduled dose.
#     dose = db.execute(
#         select(ScheduledDose).where(
#             ScheduledDose.patient_id == patient_id,
#             ScheduledDose.medicine_id == med.id,
#             ScheduledDose.scheduled_date == scheduled_date,
#             ScheduledDose.schedule_id.in_(
#                 select(MedicationSchedule.id).where(
#                     MedicationSchedule.slot == slot
#                 )
#             ),
#         ).with_for_update()
#     ).scalar_one_or_none()

#     if not dose:
#         raise HTTPException(404, "Scheduled dose not found")

#     reminder = db.execute(
#         select(Reminder).where(
#             Reminder.scheduled_dose_id == dose.id,
#             Reminder.patient_id == patient_id,
#         ).with_for_update()
#     ).scalar_one_or_none()

#     if reminder:
#         reminder.reminder_at = reminder_at
#         reminder.channel = channel
#         reminder.enabled = enabled
#     else:
#         reminder = Reminder(
#             id=uuid.uuid4(),
#             patient_id=patient_id,
#             scheduled_dose_id=dose.id,
#             reminder_at=reminder_at,
#             channel=channel,
#             enabled=enabled,
#         )
#         db.add(reminder)

#     db.flush()
#     return reminder
