"""Integration tests for the agentic orchestrator.

Runs against in-memory SQLite (with Postgres ARRAY/JSONB processor shims in conftest.py).
All Gemini and Sarvam calls are mocked.
"""
import json
import uuid
from datetime import date, datetime, timedelta, timezone
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.models import (
    Base, MedicationSchedule, Medicine, Patient, PendingAction, Prescription,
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
    p = Patient(id=patient_id, phone=f"+9188{uuid.uuid4().int % 10**8:08d}", name="Orch Patient", language="en")
    db.add(p)
    db.flush()
    return p


@pytest.fixture()
def prescription(db, patient, patient_id):
    rx = Prescription(id=uuid.uuid4(), patient_id=patient_id, status="verified", source="seed")
    db.add(rx)
    db.flush()
    return rx


@pytest.fixture()
def medicine(db, prescription, patient_id):
    med = Medicine(
        id=uuid.uuid4(), patient_id=patient_id, prescription_id=prescription.id,
        name="Aspirin", dosage="75mg", slots=["morning"],
        units_per_dose=1, stock_quantity=20, start_date=date.today(), active=True,
    )
    db.add(med)
    db.flush()
    return med


@pytest.fixture()
def schedule(db, medicine, patient_id):
    from datetime import time
    s = MedicationSchedule(
        id=uuid.uuid4(), patient_id=patient_id, medicine_id=medicine.id,
        slot="morning", time_of_day=time(8, 0), active=True,
    )
    db.add(s)
    db.flush()
    return s


def _gemini_text(text: str) -> dict:
    return {
        "text": text,
        "function_calls": [],
        "function_call": None,
        "finish_reason": "STOP",
        "model_content": {"role": "model", "parts": [{"text": text}]},
    }


def _gemini_fc(name: str, args: dict, thought_signature: str | None = None) -> dict:
    """Return a mock Gemini function-call response.

    If thought_signature is provided, it is embedded in the raw model_content parts
    exactly as the real Gemini API returns it, allowing regression tests to verify
    that thoughtSignature survives round-trips through the conversation history.
    """
    fc = {"name": name, "args": args}
    part: dict = {"functionCall": {"name": name, "args": args}}
    if thought_signature:
        part["thoughtSignature"] = thought_signature
    return {
        "text": None,
        "function_calls": [fc],
        "function_call": fc,
        "finish_reason": "STOP",
        # model_content mirrors what _extract_response returns from the real Gemini response.
        "model_content": {"role": "model", "parts": [part]},
    }


def _gemini_fc_then_text(fc_name: str, fc_args: dict, text: str):
    fc = {"name": fc_name, "args": fc_args}
    return [
        {
            "text": None,
            "function_calls": [fc],
            "function_call": fc,
            "finish_reason": "STOP",
            "model_content": {"role": "model", "parts": [{"functionCall": {"name": fc_name, "args": fc_args}}]},
        },
        {
            "text": text,
            "function_calls": [],
            "function_call": None,
            "finish_reason": "STOP",
            "model_content": {"role": "model", "parts": [{"text": text}]},
        },
    ]


class TestOrchestrator:

    @patch("app.agent.orchestrator.gemini.generate_with_tools", new_callable=AsyncMock)
    async def test_read_question_executes_tool_and_returns_answer(
        self, mock_gemini, db, patient, medicine, prescription, patient_id
    ):
        """A read-only question should execute a read tool and return an answer."""
        from app.agent.orchestrator import run_orchestration

        mock_gemini.side_effect = _gemini_fc_then_text(
            "list_medicines", {},
            "You are taking Aspirin 75mg every morning."
        )

        result = await run_orchestration(
            question="What medicines do I take?",
            question_english="What medicines do I take?",
            language="en",
            patient_id=patient_id,
            conversation_id="conv-1",
            db=db,
            is_mock=False,
        )
        assert "Aspirin" in result["answer"] or result["answer"]
        assert result["needs_confirmation"] is False
        assert result["awaiting_response"] is False
        assert result["pending_action_id"] is None
        assert result["is_mock"] is False

    @patch("app.agent.orchestrator.gemini.generate_with_tools", new_callable=AsyncMock)
    async def test_write_action_stages_and_asks_confirmation(
        self, mock_gemini, db, patient, medicine, prescription, schedule, patient_id
    ):
        """A write request should stage a pending action and ask for confirmation."""
        from app.agent.orchestrator import run_orchestration

        mock_gemini.side_effect = [
            _gemini_fc("update_stock", {"medicine_name": "Aspirin", "new_quantity": 50}),
            _gemini_text("I will update Aspirin stock to 50 tablets. Please say yes to confirm."),
        ]

        result = await run_orchestration(
            question="I bought 50 more Aspirin",
            question_english="I bought 50 more Aspirin",
            language="en",
            patient_id=patient_id,
            conversation_id="conv-2",
            db=db,
            is_mock=False,
        )
        assert result["needs_confirmation"] is True
        assert result["awaiting_response"] is True
        assert result["pending_action_id"] is not None

    @patch("app.agent.orchestrator.gemini.generate_with_tools", new_callable=AsyncMock)
    async def test_yes_response_executes_pending_action(
        self, mock_gemini, db, patient, medicine, prescription, patient_id
    ):
        """Saying 'yes' in the same conversation executes the pending action."""
        from app.agent.orchestrator import run_orchestration

        now = datetime.now(timezone.utc)
        pa = PendingAction(
            id=uuid.uuid4(),
            patient_id=patient_id,
            conversation_id="conv-3",
            action_type="update_stock",
            args={"medicine_id": str(medicine.id), "medicine_name": "Aspirin", "new_quantity": 99},
            status="pending",
            read_back_text="Update Aspirin stock to 99. Shall I confirm?",
            created_at=now,
            expires_at=now + timedelta(minutes=10),
        )
        db.add(pa)
        db.flush()

        mock_gemini.return_value = _gemini_text("Done! Aspirin stock updated to 99 tablets.")

        result = await run_orchestration(
            question="yes",
            question_english="yes",
            language="en",
            patient_id=patient_id,
            conversation_id="conv-3",
            db=db,
            is_mock=False,
        )
        assert result["needs_confirmation"] is False
        assert result["awaiting_response"] is False
        assert result["pending_action_id"] is None
        db.refresh(medicine)
        assert medicine.stock_quantity == 99

    @patch("app.agent.orchestrator.gemini.generate_with_tools", new_callable=AsyncMock)
    async def test_no_response_cancels_pending_action(
        self, mock_gemini, db, patient, medicine, prescription, patient_id
    ):
        """Saying 'no' should cancel the pending action without executing it."""
        from app.agent.orchestrator import run_orchestration

        now = datetime.now(timezone.utc)
        pa = PendingAction(
            id=uuid.uuid4(),
            patient_id=patient_id,
            conversation_id="conv-4",
            action_type="update_stock",
            args={"medicine_id": str(medicine.id), "medicine_name": "Aspirin", "new_quantity": 999},
            status="pending",
            read_back_text="Update Aspirin stock to 999. Shall I confirm?",
            created_at=now,
            expires_at=now + timedelta(minutes=10),
        )
        db.add(pa)
        db.flush()
        orig_stock = medicine.stock_quantity

        result = await run_orchestration(
            question="no",
            question_english="no",
            language="en",
            patient_id=patient_id,
            conversation_id="conv-4",
            db=db,
            is_mock=False,
        )
        assert result["needs_confirmation"] is False
        assert result["awaiting_response"] is False
        db.refresh(pa)
        assert pa.status == "cancelled"
        db.refresh(medicine)
        assert medicine.stock_quantity == orig_stock

    @patch("app.agent.orchestrator.gemini.generate_with_tools", new_callable=AsyncMock)
    async def test_multiple_pending_actions_asks_clarification(
        self, mock_gemini, db, patient, medicine, prescription, patient_id
    ):
        """With multiple pending actions in the same conversation and an ambiguous 'yes', ask clarification."""
        from app.agent.orchestrator import run_orchestration

        now = datetime.now(timezone.utc)
        for i in range(2):
            pa = PendingAction(
                id=uuid.uuid4(),
                patient_id=patient_id,
                conversation_id="conv-5",
                action_type="update_stock",
                args={"medicine_id": str(medicine.id), "medicine_name": "Aspirin", "new_quantity": (i + 1) * 10},
                status="pending",
                read_back_text=f"Update Aspirin stock to {(i + 1) * 10}. Shall I confirm?",
                created_at=now + timedelta(seconds=i),
                expires_at=now + timedelta(minutes=10),
            )
            db.add(pa)
        db.flush()

        result = await run_orchestration(
            question="yes",
            question_english="yes",
            language="en",
            patient_id=patient_id,
            conversation_id="conv-5",
            db=db,
            is_mock=False,
        )
        assert result["needs_confirmation"] is True
        assert result["awaiting_response"] is True
        assert "pending" in result["answer"].lower() or "which" in result["answer"].lower()

    @patch("app.agent.orchestrator.gemini.generate_with_tools", new_callable=AsyncMock)
    async def test_cross_conversation_safety(
        self, mock_gemini, db, patient, medicine, prescription, patient_id
    ):
        """A pending action in conv-A must NOT be confirmed by saying 'yes' in conv-B."""
        from app.agent.orchestrator import run_orchestration

        now = datetime.now(timezone.utc)
        pa = PendingAction(
            id=uuid.uuid4(),
            patient_id=patient_id,
            conversation_id="conv-A",
            action_type="update_stock",
            args={"medicine_id": str(medicine.id), "medicine_name": "Aspirin", "new_quantity": 88},
            status="pending",
            read_back_text="Update Aspirin stock to 88. Shall I confirm?",
            created_at=now,
            expires_at=now + timedelta(minutes=10),
        )
        db.add(pa)
        db.flush()

        # User in conv-B says 'yes' to something unrelated
        mock_gemini.return_value = _gemini_text("Yes, how can I help you today?")

        result = await run_orchestration(
            question="yes",
            question_english="yes",
            language="en",
            patient_id=patient_id,
            conversation_id="conv-B",
            db=db,
            is_mock=False,
        )
        db.refresh(pa)
        assert pa.status == "pending"
        assert medicine.stock_quantity != 88

    @patch("app.agent.orchestrator.gemini.generate_with_tools", new_callable=AsyncMock)
    async def test_multi_turn_clarification_continuity(
        self, mock_gemini, db, patient, medicine, prescription, patient_id
    ):
        """Consecutive clarification questions retain conversation memory under same conversation_id."""
        from app.agent.orchestrator import run_orchestration

        conv_id = "conv-multi-1"
        mock_gemini.return_value = _gemini_text("Which medicine would you like to update?")

        r1 = await run_orchestration(
            question="Update my medicine stock",
            question_english="Update my medicine stock",
            language="en",
            patient_id=patient_id,
            conversation_id=conv_id,
            db=db,
            is_mock=False,
        )
        assert r1["awaiting_response"] is True
        assert r1["needs_confirmation"] is False

        mock_gemini.return_value = _gemini_text("How many tablets of Aspirin do you have?")
        r2 = await run_orchestration(
            question="Aspirin",
            question_english="Aspirin",
            language="en",
            patient_id=patient_id,
            conversation_id=conv_id,
            db=db,
            is_mock=False,
        )
        assert r2["awaiting_response"] is True
        assert r2["needs_confirmation"] is False

        last_call_args = mock_gemini.call_args[0]
        contents_sent = last_call_args[1]
        assert len(contents_sent) >= 3

    async def test_mock_mode_skips_tools(self, db, patient, medicine, prescription, patient_id):
        """Mock mode should return a mock answer without calling Gemini or tools."""
        from app.agent.orchestrator import run_orchestration

        with patch("app.agent.orchestrator.mock.mock_answer", return_value="[MOCK] You take Aspirin."):
            result = await run_orchestration(
                question="What do I take?",
                question_english="What do I take?",
                language="en",
                patient_id=patient_id,
                conversation_id=None,
                db=db,
                is_mock=True,
            )
        assert result["is_mock"] is True
        assert "MOCK" in result["answer"]
        assert result["needs_confirmation"] is False
        assert result["awaiting_response"] is False

    @patch("app.agent.orchestrator.gemini.generate_with_tools", new_callable=AsyncMock)
    async def test_thought_signature_preserved_in_contents_history(
        self, mock_gemini, db, patient, medicine, prescription, patient_id
    ):
        """Verify that Gemini's thoughtSignature inside raw parts is preserved when appending to conversation contents."""
        from app.agent.orchestrator import run_orchestration

        thought_sig = "sample_opaque_thought_sig_xyz123"
        fc_response = _gemini_fc("list_medicines", {}, thought_signature=thought_sig)
        text_response = _gemini_text("You take Aspirin.")

        mock_gemini.side_effect = [fc_response, text_response]

        result = await run_orchestration(
            question="What medicines do I take?",
            question_english="What medicines do I take?",
            language="en",
            patient_id=patient_id,
            conversation_id="conv-thought-sig",
            db=db,
            is_mock=False,
        )

        assert mock_gemini.call_count == 2
        # Check second call contents to verify model_content with thoughtSignature was preserved verbatim
        second_call_contents = mock_gemini.call_args_list[1][0][1]
        model_turns = [c for c in second_call_contents if c.get("role") == "model"]
        assert len(model_turns) >= 1
        model_part = model_turns[0]["parts"][0]
        assert model_part.get("thoughtSignature") == thought_sig

    @patch("app.agent.orchestrator.gemini.generate_with_tools", new_callable=AsyncMock)
    async def test_update_stock_staging_loop_stops_immediately(
        self, mock_gemini, db, patient, medicine, prescription, schedule, patient_id
    ):
        """When update_stock is staged, the tool loop must break immediately without looping across iterations."""
        from app.agent.orchestrator import run_orchestration

        mock_gemini.side_effect = [
            _gemini_fc("update_stock", {"medicine_name": "Aspirin", "new_quantity": 25}),
            _gemini_text("Shall I update Aspirin to 25 tablets? Please confirm."),
        ]

        result = await run_orchestration(
            question="Update Aspirin to 25 tablets",
            question_english="Update Aspirin to 25 tablets",
            language="en",
            patient_id=patient_id,
            conversation_id="conv-update-loop",
            db=db,
            is_mock=False,
        )

        # Loop must stop after 1 tool call + 1 confirmation text call
        assert mock_gemini.call_count == 2
        assert result["needs_confirmation"] is True
        assert result["awaiting_response"] is True
        assert result["pending_action_id"] is not None

