"""Unit tests for agent tool implementations.

Runs against in-memory SQLite (with Postgres ARRAY/JSONB processor shims in conftest.py).
"""
import uuid
from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.models import (
    Base, IntakeRecord, MedicationSchedule, Medicine, Patient, PendingAction, Prescription,
)

PATIENT_ID = uuid.uuid4()
OTHER_PATIENT_ID = uuid.uuid4()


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
def patient(db):
    p = Patient(id=PATIENT_ID, phone="+919900000001", name="Test Patient", language="en")
    db.add(p)
    db.flush()
    return p


@pytest.fixture()
def other_patient(db):
    p = Patient(id=OTHER_PATIENT_ID, phone="+919900000002", name="Other Patient", language="en")
    db.add(p)
    db.flush()
    return p


@pytest.fixture()
def prescription(db, patient):
    rx = Prescription(
        id=uuid.uuid4(),
        patient_id=PATIENT_ID,
        status="verified",
        source="seed",
    )
    db.add(rx)
    db.flush()
    return rx


@pytest.fixture()
def medicine(db, prescription):
    med = Medicine(
        id=uuid.uuid4(),
        patient_id=PATIENT_ID,
        prescription_id=prescription.id,
        name="Metformin",
        dosage="500mg",
        slots=["morning", "night"],
        units_per_dose=1,
        stock_quantity=30,
        start_date=date.today(),
        active=True,
    )
    db.add(med)
    db.flush()
    return med


@pytest.fixture()
def schedule_morning(db, medicine):
    from datetime import time
    sched = MedicationSchedule(
        id=uuid.uuid4(),
        patient_id=PATIENT_ID,
        medicine_id=medicine.id,
        slot="morning",
        time_of_day=time(8, 0),
        active=True,
    )
    db.add(sched)
    db.flush()
    return sched


# ---------------------------------------------------------------------------
# Tests: read tools
# ---------------------------------------------------------------------------

class TestReadTools:
    def test_exec_list_medicines_returns_active(self, db, medicine, prescription, patient):
        from app.agent.tools import exec_list_medicines
        result = exec_list_medicines(PATIENT_ID, db)
        assert len(result) == 1
        assert result[0]["name"] == "Metformin"

    def test_exec_list_medicines_excludes_inactive(self, db, medicine, prescription, patient):
        from app.agent.tools import exec_list_medicines
        medicine.active = False
        db.flush()
        result = exec_list_medicines(PATIENT_ID, db)
        assert result == []

    def test_exec_list_today_doses_no_schedules(self, db, patient):
        from app.agent.tools import exec_list_today_doses
        result = exec_list_today_doses(PATIENT_ID, db)
        assert isinstance(result, list)

    def test_exec_list_today_doses_with_schedule(self, db, medicine, schedule_morning, patient, prescription):
        from app.agent.tools import exec_list_today_doses
        result = exec_list_today_doses(PATIENT_ID, db)
        names = [d["medicine_name"] for d in result]
        assert "Metformin" in names

    def test_exec_get_inventory_all(self, db, medicine, prescription, patient):
        from app.agent.tools import exec_get_inventory
        result = exec_get_inventory(None, PATIENT_ID, db)
        assert any(r["name"] == "Metformin" for r in result)

    def test_exec_get_inventory_filtered(self, db, medicine, prescription, patient):
        from app.agent.tools import exec_get_inventory
        result = exec_get_inventory("Metform", PATIENT_ID, db)
        assert len(result) == 1
        assert result[0]["stock_quantity"] == 30

    def test_exec_get_inventory_other_patient_empty(self, db, medicine, prescription, patient, other_patient):
        from app.agent.tools import exec_get_inventory
        result = exec_get_inventory(None, OTHER_PATIENT_ID, db)
        assert result == []

    def test_execute_read_tool_dispatch(self, db, medicine, prescription, patient):
        from app.agent.tools import execute_read_tool
        result = execute_read_tool("list_medicines", {}, PATIENT_ID, db)
        assert isinstance(result, list)

    def test_execute_read_tool_unknown_raises(self, db, patient):
        from app.agent.tools import execute_read_tool
        with pytest.raises(HTTPException) as exc_info:
            execute_read_tool("delete_everything", {}, PATIENT_ID, db)
        assert exc_info.value.status_code == 422


# ---------------------------------------------------------------------------
# Tests: stage_write_action
# ---------------------------------------------------------------------------

class TestStageWriteAction:
    def test_stage_record_dose(self, db, medicine, schedule_morning, patient, prescription):
        from app.agent.tools import stage_write_action
        result = stage_write_action(
            "record_dose",
            {"medicine_name": "Metformin", "slot": "morning", "status": "taken"},
            PATIENT_ID,
            "conv-001",
            db,
        )
        assert "action_id" in result
        assert "Metformin" in result["read_back_text"]
        pa = db.get(PendingAction, uuid.UUID(result["action_id"]))
        assert pa is not None
        assert pa.status == "pending"
        assert pa.args["schedule_id"] == str(schedule_morning.id)

    def test_stage_update_stock(self, db, medicine, prescription, patient):
        from app.agent.tools import stage_write_action
        result = stage_write_action(
            "update_stock",
            {"medicine_name": "Metformin", "new_quantity": 60},
            PATIENT_ID,
            None,
            db,
        )
        assert "action_id" in result
        pa = db.get(PendingAction, uuid.UUID(result["action_id"]))
        assert pa.args["new_quantity"] == 60

    def test_stage_set_reminder_time(self, db, medicine, schedule_morning, patient, prescription):
        from app.agent.tools import stage_write_action
        result = stage_write_action(
            "set_reminder_time",
            {"medicine_name": "Metformin", "slot": "morning", "new_time": "09:00"},
            PATIENT_ID,
            None,
            db,
        )
        assert "action_id" in result

    def test_stage_unknown_tool_raises(self, db, patient):
        from app.agent.tools import stage_write_action
        with pytest.raises(HTTPException) as exc_info:
            stage_write_action("do_surgery", {}, PATIENT_ID, None, db)
        assert exc_info.value.status_code == 422

    def test_stage_medicine_not_found_raises(self, db, prescription, patient):
        from app.agent.tools import stage_write_action
        with pytest.raises(HTTPException) as exc_info:
            stage_write_action(
                "record_dose",
                {"medicine_name": "NonExistent", "slot": "morning", "status": "taken"},
                PATIENT_ID,
                None,
                db,
            )
        assert exc_info.value.status_code == 422

    def test_stage_invalid_slot_raises(self, db, medicine, prescription, patient):
        from app.agent.tools import stage_write_action
        with pytest.raises(HTTPException) as exc_info:
            stage_write_action(
                "record_dose",
                {"medicine_name": "Metformin", "slot": "midnight", "status": "taken"},
                PATIENT_ID,
                None,
                db,
            )
        assert exc_info.value.status_code == 422

    def test_stage_negative_stock_raises(self, db, medicine, prescription, patient):
        from app.agent.tools import stage_write_action
        with pytest.raises(HTTPException) as exc_info:
            stage_write_action(
                "update_stock",
                {"medicine_name": "Metformin", "new_quantity": -5},
                PATIENT_ID,
                None,
                db,
            )
        assert exc_info.value.status_code == 422

    def test_multiple_pending_actions_each_get_own_row(self, db, medicine, schedule_morning, patient, prescription):
        from app.agent.tools import stage_write_action
        r1 = stage_write_action("update_stock", {"medicine_name": "Metformin", "new_quantity": 10}, PATIENT_ID, None, db)
        r2 = stage_write_action("update_stock", {"medicine_name": "Metformin", "new_quantity": 20}, PATIENT_ID, None, db)
        assert r1["action_id"] != r2["action_id"]


# ---------------------------------------------------------------------------
# Tests: execute_pending_action
# ---------------------------------------------------------------------------

class TestExecutePendingAction:
    def _make_pending(self, db, patient_id, action_type, args, minutes_until_expiry=10):
        now = datetime.now(timezone.utc)
        pa = PendingAction(
            id=uuid.uuid4(),
            patient_id=patient_id,
            action_type=action_type,
            args=args,
            status="pending",
            read_back_text="Confirm?",
            created_at=now,
            expires_at=now + timedelta(minutes=minutes_until_expiry),
        )
        db.add(pa)
        db.flush()
        return pa

    def test_execute_update_stock(self, db, medicine, prescription, patient):
        from app.agent.tools import execute_pending_action
        pa = self._make_pending(db, PATIENT_ID, "update_stock", {
            "medicine_id": str(medicine.id),
            "medicine_name": "Metformin",
            "new_quantity": 55,
        })
        result = execute_pending_action(pa.id, PATIENT_ID, db)
        assert result["stock_quantity"] == 55
        db.refresh(pa)
        assert pa.status == "executed"

    def test_execute_record_dose(self, db, medicine, schedule_morning, patient, prescription):
        from app.agent.tools import execute_pending_action
        pa = self._make_pending(db, PATIENT_ID, "record_dose", {
            "schedule_id": str(schedule_morning.id),
            "medicine_name": "Metformin",
            "slot": "morning",
            "status": "taken",
        })
        result = execute_pending_action(pa.id, PATIENT_ID, db)
        assert result["status"] == "taken"
        db.refresh(pa)
        assert pa.status == "executed"

    def test_execute_twice_raises_409(self, db, medicine, prescription, patient):
        from app.agent.tools import execute_pending_action
        pa = self._make_pending(db, PATIENT_ID, "update_stock", {
            "medicine_id": str(medicine.id),
            "medicine_name": "Metformin",
            "new_quantity": 10,
        })
        execute_pending_action(pa.id, PATIENT_ID, db)
        db.flush()
        with pytest.raises(HTTPException) as exc_info:
            execute_pending_action(pa.id, PATIENT_ID, db)
        assert exc_info.value.status_code == 409

    def test_cross_patient_raises_404(self, db, medicine, prescription, patient, other_patient):
        from app.agent.tools import execute_pending_action
        pa = self._make_pending(db, PATIENT_ID, "update_stock", {
            "medicine_id": str(medicine.id),
            "medicine_name": "Metformin",
            "new_quantity": 99,
        })
        with pytest.raises(HTTPException) as exc_info:
            execute_pending_action(pa.id, OTHER_PATIENT_ID, db)
        assert exc_info.value.status_code == 404

    def test_expired_action_raises_410(self, db, medicine, prescription, patient):
        from app.agent.tools import execute_pending_action
        pa = self._make_pending(db, PATIENT_ID, "update_stock", {
            "medicine_id": str(medicine.id),
            "medicine_name": "Metformin",
            "new_quantity": 1,
        }, minutes_until_expiry=-1)
        with pytest.raises(HTTPException) as exc_info:
            execute_pending_action(pa.id, PATIENT_ID, db)
        assert exc_info.value.status_code == 410

    def test_not_found_raises_404(self, db, patient):
        from app.agent.tools import execute_pending_action
        with pytest.raises(HTTPException) as exc_info:
            execute_pending_action(uuid.uuid4(), PATIENT_ID, db)
        assert exc_info.value.status_code == 404


# ---------------------------------------------------------------------------
# Tests: cancel_pending_action
# ---------------------------------------------------------------------------

class TestCancelPendingAction:
    def _make_pending(self, db, patient_id):
        now = datetime.now(timezone.utc)
        pa = PendingAction(
            id=uuid.uuid4(),
            patient_id=patient_id,
            action_type="update_stock",
            args={"medicine_id": str(uuid.uuid4()), "medicine_name": "X", "new_quantity": 5},
            status="pending",
            read_back_text="Confirm?",
            created_at=now,
            expires_at=now + timedelta(minutes=10),
        )
        db.add(pa)
        db.flush()
        return pa

    def test_cancel_pending(self, db, patient):
        from app.agent.tools import cancel_pending_action
        pa = self._make_pending(db, PATIENT_ID)
        cancel_pending_action(pa.id, PATIENT_ID, db)
        db.refresh(pa)
        assert pa.status == "cancelled"

    def test_cancel_cross_patient_raises(self, db, patient, other_patient):
        from app.agent.tools import cancel_pending_action
        pa = self._make_pending(db, PATIENT_ID)
        with pytest.raises(HTTPException) as exc_info:
            cancel_pending_action(pa.id, OTHER_PATIENT_ID, db)
        assert exc_info.value.status_code == 404

    def test_cancel_already_executed_no_op(self, db, patient):
        from app.agent.tools import cancel_pending_action
        pa = self._make_pending(db, PATIENT_ID)
        pa.status = "executed"
        db.flush()
        cancel_pending_action(pa.id, PATIENT_ID, db)
        db.refresh(pa)
        assert pa.status == "executed"


# ---------------------------------------------------------------------------
# Tests: tool schemas
# ---------------------------------------------------------------------------

class TestSchemas:
    def test_all_tools_declared(self):
        from app.agent.schemas import ALL_TOOLS, READ_TOOLS, TOOL_DECLARATIONS, WRITE_TOOLS
        declared_names = {t["name"] for t in TOOL_DECLARATIONS}
        assert declared_names == ALL_TOOLS

    def test_read_write_disjoint(self):
        from app.agent.schemas import READ_TOOLS, WRITE_TOOLS
        assert READ_TOOLS & WRITE_TOOLS == set()

    def test_declarations_have_required_fields(self):
        from app.agent.schemas import TOOL_DECLARATIONS
        for decl in TOOL_DECLARATIONS:
            assert "name" in decl
            assert "description" in decl
            assert "parameters" in decl
            assert decl["parameters"]["type"] == "object"
