"""VoiceFarma agent tool implementations.

Read tools execute immediately and return data.
Write tools are staged in pending_actions (with a backend-generated UUID) and
only executed after the patient confirms.
"""
import re
import uuid
from datetime import date, datetime, time, timedelta, timezone
from typing import Any

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import IntakeRecord, MedicationSchedule, Medicine, PendingAction, Prescription, Reminder
from app.services.medication import doses_for, record_intake

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _normalize(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip().lower()


def _find_medicine(name_hint: str, patient_id: uuid.UUID, db: Session) -> Medicine:
    """Resolve a medicine by partial name match for the given patient."""
    meds = db.scalars(
        select(Medicine)
        .join(Prescription, Prescription.id == Medicine.prescription_id)
        .where(
            Medicine.patient_id == patient_id,
            Prescription.patient_id == patient_id,
            Prescription.status == "verified",
            Medicine.active.is_(True),
        )
    ).all()
    hint = _normalize(name_hint)
    # Exact match first, then prefix, then substring
    for med in meds:
        if _normalize(med.name) == hint:
            return med
    for med in meds:
        if _normalize(med.name).startswith(hint) or hint.startswith(_normalize(med.name)):
            return med
    for med in meds:
        if hint in _normalize(med.name) or _normalize(med.name) in hint:
            return med
    raise HTTPException(422, f"Medicine '{name_hint}' not found in your prescriptions.")


def _find_schedule(medicine_id: uuid.UUID, slot: str, patient_id: uuid.UUID, db: Session) -> MedicationSchedule:
    sched = db.execute(
        select(MedicationSchedule).where(
            MedicationSchedule.medicine_id == medicine_id,
            MedicationSchedule.patient_id == patient_id,
            MedicationSchedule.slot == slot,
            MedicationSchedule.active.is_(True),
        )
    ).scalar_one_or_none()
    if not sched:
        raise HTTPException(422, f"No active '{slot}' schedule found for this medicine.")
    return sched


# ---------------------------------------------------------------------------
# Read tools — execute immediately
# ---------------------------------------------------------------------------

def exec_list_medicines(patient_id: uuid.UUID, db: Session) -> list[dict]:
    meds = db.scalars(
        select(Medicine)
        .join(Prescription, Prescription.id == Medicine.prescription_id)
        .where(
            Medicine.patient_id == patient_id,
            Prescription.patient_id == patient_id,
            Prescription.status == "verified",
            Medicine.active.is_(True),
        )
    ).all()
    return [
        {
            "name": m.name,
            "dosage": m.dosage,
            "slots": m.slots,
            "stock_quantity": m.stock_quantity,
            "food_instruction": m.food_instruction,
            "frequency": m.frequency,
            "duration_text": m.duration_text,
        }
        for m in meds
    ]


def exec_list_today_doses(patient_id: uuid.UUID, db: Session) -> list[dict]:
    return doses_for(db, date.today(), patient_id)


def exec_get_inventory(medicine_name: str | None, patient_id: uuid.UUID, db: Session) -> list[dict]:
    q = (
        select(Medicine)
        .join(Prescription, Prescription.id == Medicine.prescription_id)
        .where(
            Medicine.patient_id == patient_id,
            Prescription.patient_id == patient_id,
            Prescription.status == "verified",
            Medicine.active.is_(True),
        )
    )
    meds = db.scalars(q).all()
    if medicine_name:
        hint = _normalize(medicine_name)
        meds = [m for m in meds if hint in _normalize(m.name) or _normalize(m.name) in hint]
    return [{"name": m.name, "stock_quantity": m.stock_quantity, "units_per_dose": m.units_per_dose} for m in meds]


def execute_read_tool(name: str, args: dict, patient_id: uuid.UUID, db: Session) -> Any:
    """Dispatch a read tool by name and return its result."""
    if name == "list_medicines":
        return exec_list_medicines(patient_id, db)
    if name == "list_today_doses":
        return exec_list_today_doses(patient_id, db)
    if name == "get_inventory":
        return exec_get_inventory(args.get("medicine_name"), patient_id, db)
    raise HTTPException(422, f"Unknown read tool: {name}")


# ---------------------------------------------------------------------------
# Write tools — stage in DB, require confirmation
# ---------------------------------------------------------------------------

def _validate_record_dose_args(args: dict, patient_id: uuid.UUID, db: Session) -> tuple[dict, str]:
    """Validate args, resolve IDs, return (clean_args, read_back_text)."""
    medicine_name = args.get("medicine_name", "").strip()
    slot = args.get("slot", "").strip().lower()
    status = args.get("status", "").strip().lower()
    if not medicine_name:
        raise HTTPException(422, "medicine_name is required for record_dose")
    if slot not in ("morning", "afternoon", "evening", "night"):
        raise HTTPException(422, f"Invalid slot: '{slot}'")
    if status not in ("taken", "skipped"):
        raise HTTPException(422, f"Invalid status: '{status}'")
    med = _find_medicine(medicine_name, patient_id, db)
    sched = _find_schedule(med.id, slot, patient_id, db)
    action_word = "taken" if status == "taken" else "skipped"
    read_back = f"Mark {med.name} {slot} dose as {action_word}. Shall I confirm?"
    return {"schedule_id": str(sched.id), "medicine_name": med.name, "slot": slot, "status": status}, read_back


def _validate_update_stock_args(args: dict, patient_id: uuid.UUID, db: Session) -> tuple[dict, str]:
    print("updating stock validation)")
    medicine_name = args.get("medicine_name", "").strip()
    new_quantity = args.get("new_quantity")
    if not medicine_name:
        raise HTTPException(422, "medicine_name is required for update_stock")
    if new_quantity is None or not isinstance(new_quantity, int) or new_quantity < 0:
        raise HTTPException(422, "new_quantity must be a non-negative integer")
    med = _find_medicine(medicine_name, patient_id, db)
    print("found medineince ", med)
    read_back = f"Update {med.name} stock to {new_quantity} tablets. Shall I confirm?"
    return {"medicine_id": str(med.id), "medicine_name": med.name, "new_quantity": new_quantity}, read_back


def _validate_set_reminder_time_args(args: dict, patient_id: uuid.UUID, db: Session) -> tuple[dict, str]:
    medicine_name = args.get("medicine_name", "").strip()
    slot = args.get("slot", "").strip().lower()
    new_time_str = args.get("new_time", "").strip()
    if not medicine_name:
        raise HTTPException(422, "medicine_name is required for set_reminder_time")
    if slot not in ("morning", "afternoon", "evening", "night"):
        raise HTTPException(422, f"Invalid slot: '{slot}'")
    # Validate HH:MM
    try:
        t = time.fromisoformat(new_time_str)
    except ValueError:
        raise HTTPException(422, f"new_time must be HH:MM, got '{new_time_str}'")
    med = _find_medicine(medicine_name, patient_id, db)
    sched = _find_schedule(med.id, slot, patient_id, db)
    # Format nicely for voice
    hour, minute = t.hour, t.minute
    ampm = "AM" if hour < 12 else "PM"
    display_hour = hour if hour <= 12 else hour - 12
    if display_hour == 0:
        display_hour = 12
    display_time = f"{display_hour}:{minute:02d} {ampm}"
    read_back = f"Change {med.name} {slot} reminder to {display_time}. Shall I confirm?"
    return {"schedule_id": str(sched.id), "medicine_name": med.name, "slot": slot, "new_time": new_time_str}, read_back


def stage_write_action(
    name: str,
    args: dict,
    patient_id: uuid.UUID,
    conversation_id: str | None,
    db: Session,
) -> dict:
    """Validate args, INSERT a pending_action row, return {action_id, read_back_text}."""
    if name == "record_dose":
        clean_args, read_back = _validate_record_dose_args(args, patient_id, db)
    elif name == "update_stock":
        clean_args, read_back = _validate_update_stock_args(args, patient_id, db)
    elif name == "set_reminder_time":
        clean_args, read_back = _validate_set_reminder_time_args(args, patient_id, db)
    else:
        raise HTTPException(422, f"Unknown write tool: {name}")

    action_id = uuid.uuid4()
    now = datetime.now(timezone.utc)
    pending = PendingAction(
        id=action_id,
        patient_id=patient_id,
        conversation_id=conversation_id,
        action_type=name,
        args=clean_args,
        status="pending",
        read_back_text=read_back,
        created_at=now,
        expires_at=now + timedelta(minutes=10),
    )
    db.add(pending)
    db.flush()
    return {"action_id": str(action_id), "read_back_text": read_back}


# ---------------------------------------------------------------------------
# Execute a confirmed pending action
# ---------------------------------------------------------------------------

def _exec_record_dose(args: dict, patient_id: uuid.UUID, db: Session) -> dict:
    schedule_id = uuid.UUID(args["schedule_id"])
    return record_intake(db, patient_id, schedule_id, date.today(), args["status"])


def _exec_update_stock(args: dict, patient_id: uuid.UUID, db: Session) -> dict:
    print("updating stock")
    medicine_id = uuid.UUID(args["medicine_id"])
    med = db.execute(
        select(Medicine).where(
            Medicine.id == medicine_id,
            Medicine.patient_id == patient_id,
        ).with_for_update()
    ).scalar_one_or_none()
    if not med:
        raise HTTPException(404, "Medicine not found")
    med.stock_quantity = args["new_quantity"]
    return {"medicine_name": med.name, "stock_quantity": med.stock_quantity}



def _exec_set_reminder_time(
    args: dict,
    patient_id: uuid.UUID,
    db: Session
) -> dict:

    new_time = time.fromisoformat(args["new_time"])

    # Find the patient's medication schedule
    sched = db.execute(
        select(MedicationSchedule)
        .join(
            Medicine,
            MedicationSchedule.medicine_id == Medicine.id
        )
        .where(
            MedicationSchedule.patient_id == patient_id,
            Medicine.patient_id == patient_id,
            Medicine.name.ilike(args["medicine_name"]),
            MedicationSchedule.slot == args["slot"],
            MedicationSchedule.active.is_(True),
            Medicine.active.is_(True),
        )
        .with_for_update()
    ).scalar_one_or_none()

    if not sched:
        raise HTTPException(404, "Medication schedule not found")

    # Find the reminder associated with this schedule
    reminder = db.execute(
        select(Reminder)
        .where(
            Reminder.schedule_id == sched.id,
            Reminder.patient_id == patient_id,
        )
        .with_for_update()
    ).scalar_one_or_none()

    if not reminder:
        reminder = Reminder(
            id=uuid.uuid4(),
            patient_id=patient_id,
            schedule_id=sched.id,
            time_of_day=new_time,
            channel="local",
            enabled=True,
        )
        db.add(reminder)
    else:
        reminder.time_of_day = new_time
        reminder.enabled = True

    return {
        "medicine_name": args["medicine_name"],
        "slot": args["slot"],
        "medication_time": sched.time_of_day.strftime("%H:%M"),
        "reminder_time": new_time.strftime("%H:%M"),
        "status": "reminder_updated",
    }



def execute_pending_action(action_id: uuid.UUID, patient_id: uuid.UUID, db: Session) -> dict:
    """SELECT FOR UPDATE the pending action, validate ownership and status, execute it."""
    now = datetime.now(timezone.utc)
    pending = db.execute(
        select(PendingAction).where(
            PendingAction.id == action_id,
            PendingAction.patient_id == patient_id,  # ownership check
        ).with_for_update()
    ).scalar_one_or_none()
    if not pending:
        raise HTTPException(404, "Pending action not found or does not belong to you")
    if pending.status != "pending":
        raise HTTPException(409, f"Action is already '{pending.status}', cannot execute again")
    if pending.expires_at.replace(tzinfo=timezone.utc) < now:
        pending.status = "expired"
        db.flush()
        raise HTTPException(410, "Action has expired. Please make a new request.")

    try:
        if pending.action_type == "record_dose":
            result = _exec_record_dose(pending.args, patient_id, db)
        elif pending.action_type == "update_stock":
            result = _exec_update_stock(pending.args, patient_id, db)
        elif pending.action_type == "set_reminder_time":
            result = _exec_set_reminder_time(pending.args, patient_id, db)
        else:
            raise HTTPException(500, f"Unknown action type: {pending.action_type}")
        pending.status = "executed"
        pending.executed_at = now
        db.flush()
        return result
    except HTTPException:
        pending.status = "failed"
        pending.error_text = "execution_error"
        db.flush()
        raise
    except Exception as e:
        pending.status = "failed"
        pending.error_text = str(e)[:500]
        db.flush()
        raise HTTPException(500, "Action execution failed") from e


def cancel_pending_action(action_id: uuid.UUID, patient_id: uuid.UUID, db: Session) -> None:
    """Mark a pending action as cancelled (no-op if already terminal)."""
    pending = db.execute(
        select(PendingAction).where(
            PendingAction.id == action_id,
            PendingAction.patient_id == patient_id,
        ).with_for_update()
    ).scalar_one_or_none()
    if not pending:
        raise HTTPException(404, "Pending action not found")
    if pending.status == "pending":
        pending.status = "cancelled"
        db.flush()


# ---------------------------------------------------------------------------
# Backward-compat stubs (used by existing tests in test_api.py)
# ---------------------------------------------------------------------------

def list_today_doses(db: Session, patient_id: uuid.UUID | None = None) -> list[dict]:
    return doses_for(db, date.today(), patient_id)


def record_dose(db: Session, patient_id: uuid.UUID, schedule_id: uuid.UUID, status: str) -> dict:
    out = record_intake(db, patient_id, schedule_id, date.today(), status)
    db.commit()
    return out
