"""Tests for ScheduledDose occurrences, duplicate prevention, and intake tracking."""
import uuid
from datetime import date, timedelta

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from app.models import (
    Base,
    MedicationSchedule,
    Medicine,
    Patient,
    Prescription,
    Reminder,
    ScheduledDose,
)
from app.services.medication import (
    create_medicine_with_schedule,
    doses_for,
    record_intake,
)


@pytest.fixture(scope="module")
def engine():
    eng = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=eng)
    return eng


@pytest.fixture()
def db(engine):
    Session = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    session = Session()
    yield session
    session.rollback()
    session.close()


@pytest.fixture()
def patient_id():
    return uuid.uuid4()


@pytest.fixture()
def patient(db, patient_id):
    p = Patient(id=patient_id, phone=f"+9177{uuid.uuid4().int % 10**8:08d}", name="Dose Patient", language="en")
    db.add(p)
    db.flush()
    return p


@pytest.fixture()
def prescription(db, patient, patient_id):
    rx = Prescription(id=uuid.uuid4(), patient_id=patient_id, status="verified", source="test")
    db.add(rx)
    db.flush()
    return rx


class TestScheduledDoseOccurrences:
    def test_occurrence_generation_7_days_2_slots(self, db, patient, prescription, patient_id):
        """7 days × 2 slots = 14 dose occurrences generated with pending status."""
        today = date.today()
        data = {
            "name": "Amoxicillin",
            "dosage": "500mg",
            "frequency": "twice daily",
            "duration_days": 7,
            "duration_text": "7 days",
            "food_instruction": "after food",
            "slots": ["morning", "night"],
            "units_per_dose": 1,
            "stock_quantity": 20,
            "start_date": today,
        }
        med = create_medicine_with_schedule(db, patient_id, prescription.id, data)
        db.commit()

        # Check MedicationSchedule count: 2 schedules (morning, night)
        schedules = db.scalars(
            select(MedicationSchedule).where(MedicationSchedule.medicine_id == med.id)
        ).all()
        assert len(schedules) == 2

        # Check Reminders count: 2 reminders preserved
        reminders = db.scalars(
            select(Reminder).where(Reminder.patient_id == patient_id)
        ).all()
        assert len(reminders) == 2

        # Check ScheduledDose count: 7 days * 2 slots = 14 occurrences
        doses = db.scalars(
            select(ScheduledDose).where(ScheduledDose.medicine_id == med.id)
        ).all()
        assert len(doses) == 14

        # Verify all statuses are pending initially
        assert all(d.status == "pending" for d in doses)

        # Verify date range matches start_date to start_date + 6 days
        dates = sorted({d.scheduled_date for d in doses})
        assert len(dates) == 7
        assert dates[0] == today
        assert dates[-1] == today + timedelta(days=6)

    def test_duplicate_occurrence_prevention(self, db, patient, prescription, patient_id):
        """Uniqueness constraint prevents duplicate occurrence for same schedule and date."""
        today = date.today()
        data = {
            "name": "Metformin",
            "dosage": "500mg",
            "duration_days": 1,
            "slots": ["morning"],
            "units_per_dose": 1,
            "stock_quantity": 10,
            "start_date": today,
        }
        med = create_medicine_with_schedule(db, patient_id, prescription.id, data)
        db.commit()

        sched = db.scalars(
            select(MedicationSchedule).where(MedicationSchedule.medicine_id == med.id)
        ).first()

        # Attempt to insert a duplicate ScheduledDose for the same schedule and date
        dup = ScheduledDose(
            id=uuid.uuid4(),
            patient_id=patient_id,
            medicine_id=med.id,
            schedule_id=sched.id,
            scheduled_date=today,
            scheduled_time=sched.time_of_day,
            status="pending",
        )
        db.add(dup)
        with pytest.raises(IntegrityError):
            db.flush()
        db.rollback()

    def test_doses_for_and_record_intake_updates_occurrence(self, db, patient, prescription, patient_id):
        """doses_for() reflects ScheduledDose and record_intake() transitions status + updates stock."""
        today = date.today()
        data = {
            "name": "Paracetamol",
            "dosage": "650mg",
            "duration_days": 3,
            "slots": ["morning"],
            "units_per_dose": 1,
            "stock_quantity": 10,
            "start_date": today,
        }
        med = create_medicine_with_schedule(db, patient_id, prescription.id, data)
        db.commit()

        # Before intake: doses_for shows pending
        day_doses = doses_for(db, today, patient_id)
        assert len(day_doses) == 1
        assert day_doses[0]["medicine_name"] == "Paracetamol"
        assert day_doses[0]["status"] == "pending"
        sched_id = uuid.UUID(day_doses[0]["schedule_id"])

        # Record intake as taken
        res = record_intake(db, patient_id, sched_id, today, "taken")
        db.commit()
        assert res["status"] == "taken"
        assert res["stock_quantity"] == 9  # 10 - 1
        assert res["idempotent"] is False

        # Verify ScheduledDose row in DB is updated to taken
        dose_row = db.execute(
            select(ScheduledDose).where(
                ScheduledDose.schedule_id == sched_id,
                ScheduledDose.scheduled_date == today,
            )
        ).scalar_one()
        assert dose_row.status == "taken"

        # doses_for() now returns taken
        updated_day_doses = doses_for(db, today, patient_id)
        assert updated_day_doses[0]["status"] == "taken"
        assert updated_day_doses[0]["stock_quantity"] == 9

        # Idempotent re-submission returns idempotent: True without deducting stock again
        idempotent_res = record_intake(db, patient_id, sched_id, today, "taken")
        assert idempotent_res["idempotent"] is True
        assert idempotent_res["stock_quantity"] == 9

        # Changing from taken to skipped restores stock
        skip_res = record_intake(db, patient_id, sched_id, today, "skipped")
        db.commit()
        assert skip_res["status"] == "skipped"
        assert skip_res["stock_quantity"] == 10
        db.refresh(dose_row)
        assert dose_row.status == "skipped"
