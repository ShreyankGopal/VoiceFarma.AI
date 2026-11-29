"""Synthetic demo data (clearly fake). Idempotent. Run as the owner role:

    python -m app.seed
"""
import os
import uuid
from datetime import date, timedelta

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.config import get_migrations_database_url, settings  # noqa: F401  (loads .env)
from app.models import Medicine, Patient, Prescription
from app.services.medication import create_medicine_with_schedule

DEMO = [
    {
        "phone": "+919900000001", "name": "Lakshmi Devi (Demo)", "age": 68, "language": "kn",
        "history": "Type 2 diabetes, high blood pressure (synthetic)",
        "doctor": "Dr. Ananya Rao (Demo)", "hospital": "Demo City Clinic, Bengaluru",
        "meds": [
            {"name": "Metformin 500mg", "dosage": "1 tablet", "frequency": "1-0-1", "duration_text": "30 days",
             "duration_days": 30, "food_instruction": "After food", "slots": ["morning", "night"], "stock_quantity": 40},
            {"name": "Amlodipine 5mg", "dosage": "1 tablet", "frequency": "1-0-0", "duration_text": "Continue",
             "food_instruction": "Before food", "slots": ["morning"], "stock_quantity": 12},
            {"name": "Atorvastatin 10mg", "dosage": "1 tablet", "frequency": "0-0-1", "duration_text": "30 days",
             "duration_days": 30, "food_instruction": "After food", "slots": ["night"], "stock_quantity": 25},
        ],
    },
    {
        "phone": "+919900000002", "name": "Ramesh Kumar (Demo)", "age": 72, "language": "hi",
        "history": "Hypothyroidism, knee pain (synthetic)",
        "doctor": "Dr. Vikram Singh (Demo)", "hospital": "Demo Health Centre, Delhi",
        "meds": [
            {"name": "Thyronorm 50mcg", "dosage": "1 tablet", "frequency": "1-0-0", "duration_text": "Continue",
             "food_instruction": "Empty stomach", "slots": ["morning"], "stock_quantity": 60},
            {"name": "Paracetamol 650mg", "dosage": "1 tablet", "frequency": "1-1-1", "duration_text": "5 days",
             "duration_days": 5, "food_instruction": "After food", "slots": ["morning", "afternoon", "night"], "stock_quantity": 15},
        ],
    },
]


def seed() -> None:
    engine = create_engine(get_migrations_database_url())  # owner role, bypasses RLS
    with Session(engine) as db, db.begin():
        for d in DEMO:
            if db.scalar(select(Patient).where(Patient.phone == d["phone"])):
                continue
            pid = uuid.uuid4()
            db.add(Patient(id=pid, phone=d["phone"], name=d["name"], age=d["age"], language=d["language"],
                           medical_history=d["history"]))
            db.flush()
            pres = Prescription(id=uuid.uuid4(), patient_id=pid, status="verified", source="seed",
                                doctor_name=d["doctor"], hospital_name=d["hospital"],
                                prescription_date=(date.today() - timedelta(days=2)).isoformat())
            db.add(pres)
            db.flush()
            for m in d["meds"]:
                create_medicine_with_schedule(db, pid, pres.id, {**m, "start_date": date.today() - timedelta(days=2)})
            print(f"Seeded demo patient {d['phone']}")
    print("Seed complete")


if __name__ == "__main__":
    seed()
