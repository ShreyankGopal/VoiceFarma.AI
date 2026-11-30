# # backend/app/services/reminder_worker.py
# """
# Runs every minute (via APScheduler in app/main.py).

# For each enabled Reminder whose time_of_day falls in the current minute:
#   1. Joins → MedicationSchedule → Medicine  (verify both active).
#   2. Finds today's pending ScheduledDose for that schedule.
#   3. Creates a NotificationEvent row (skips on duplicate – UniqueConstraint on
#      scheduled_dose_id prevents double-firing across restarts or coalesced runs).
# """
# import logging
# import uuid
# from datetime import datetime, timedelta
# from zoneinfo import ZoneInfo

# from sqlalchemy import select
# from sqlalchemy.exc import IntegrityError

# from app.db import SessionLocal
# from app.models import Medicine, MedicationSchedule, NotificationEvent, Reminder, ScheduledDose

# IST = ZoneInfo("Asia/Kolkata")
# log = logging.getLogger("voicefarma.reminder_worker")


# def _build_message(medicine_name: str, dosage: str, reminder_time: str) -> str:
#     return (
#         f"Time to take your {medicine_name} {dosage}. "
#         f"Your {reminder_time} dose is due now."
#     )


# def process_due_reminders() -> None:
#     now = datetime.now(IST)
#     minute_start = now.replace(second=0, microsecond=0)
#     minute_end = minute_start + timedelta(minutes=1)
#     today = minute_start.date()
#     time_lo = minute_start.time()
#     time_hi = minute_end.time()

#     log.info("[reminder_worker] Checking reminders for %s %s–%s", today, time_lo, time_hi)

#     db = SessionLocal()
#     try:
#         rows = db.execute(
#             select(Reminder, MedicationSchedule, Medicine, ScheduledDose)
#             .join(
#                 MedicationSchedule,
#                 (Reminder.schedule_id == MedicationSchedule.id)
#                 & (Reminder.patient_id == MedicationSchedule.patient_id),
#             )
#             .join(
#                 Medicine,
#                 (MedicationSchedule.medicine_id == Medicine.id)
#                 & (MedicationSchedule.patient_id == Medicine.patient_id),
#             )
#             .join(
#                 ScheduledDose,
#                 (ScheduledDose.schedule_id == MedicationSchedule.id)
#                 & (ScheduledDose.medicine_id == Medicine.id)
#                 & (ScheduledDose.patient_id == Reminder.patient_id)
#                 & (ScheduledDose.scheduled_date == today),
#             )
#             .where(
#                 Reminder.enabled.is_(True),
#                 MedicationSchedule.active.is_(True),
#                 Medicine.active.is_(True),
#                 # Use Reminder.time_of_day (user-editable) not schedule time_of_day
#                 Reminder.time_of_day >= time_lo,
#                 Reminder.time_of_day < time_hi,
#                 ScheduledDose.status == "pending",
#             )
#         ).all()

#         log.info("[reminder_worker] Found %d due reminder(s)", len(rows))

#         for reminder, schedule, medicine, dose in rows:
#             # Format time for the message  (e.g. "8:00 AM")
#             t = reminder.time_of_day
#             ampm = "AM" if t.hour < 12 else "PM"
#             hr = t.hour % 12 or 12
#             time_str = f"{hr}:{t.minute:02d} {ampm}"

#             title = f"Time for {medicine.name}"
#             message = _build_message(medicine.name, medicine.dosage, time_str)

#             event = NotificationEvent(
#                 id=uuid.uuid4(),
#                 patient_id=reminder.patient_id,
#                 reminder_id=reminder.id,
#                 scheduled_dose_id=dose.id,
#                 title=title,
#                 message=message,
#                 status="pending",
#             )
#             db.add(event)
#             try:
#                 db.commit()
#                 log.info(
#                     "[reminder_worker] Created notification_event for patient=%s medicine=%s dose=%s",
#                     reminder.patient_id, medicine.name, dose.id,
#                 )
#             except IntegrityError:
#                 # UniqueConstraint on scheduled_dose_id – already notified this dose
#                 db.rollback()
#                 log.debug(
#                     "[reminder_worker] Duplicate skipped for dose=%s", dose.id
#                 )

#     except Exception:
#         log.exception("[reminder_worker] Unexpected error")
#         db.rollback()
#     finally:
#         db.close()
