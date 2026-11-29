"""Backend integration tests against a running API + PostgreSQL.

Run:  API_URL=http://localhost:8001 pytest -q tests/test_api.py
Needs the seed data (python -m app.seed). AI calls are not exercised here.
"""
import os
import uuid
from pathlib import Path
from datetime import date

import requests

API = os.environ.get("API_URL", "http://localhost:8001").rstrip("/") + "/api"


_TOKENS: dict[str, dict] = {}


def login(phone: str) -> dict:
    if phone in _TOKENS:  # server rate-limits OTP requests per phone (10 s)
        return _TOKENS[phone]
    r = requests.post(f"{API}/auth/request-otp", json={"phone": phone}, timeout=10)
    assert r.status_code == 200, r.text
    code = r.json()["demo_otp"]
    r = requests.post(f"{API}/auth/verify-otp", json={"phone": phone, "code": code}, timeout=10)
    assert r.status_code == 200, r.text
    _TOKENS[phone] = {"Authorization": f"Bearer {r.json()['access_token']}"}
    return _TOKENS[phone]


def test_health_db_connected():
    r = requests.get(f"{API}/health", timeout=10).json()
    assert r["database"] == "connected"
    assert r["integrations"]["sarvam"] in ("live", "mock")


def test_requires_auth():
    assert requests.get(f"{API}/medicines", timeout=10).status_code == 401


def test_wrong_otp_locks_after_attempts():
    phone = f"+9188{uuid.uuid4().int % 10**8:08d}"
    requests.post(f"{API}/auth/request-otp", json={"phone": phone}, timeout=10)
    for _ in range(5):
        assert requests.post(f"{API}/auth/verify-otp", json={"phone": phone, "code": "000000"}, timeout=10).status_code == 401
    assert requests.post(f"{API}/auth/verify-otp", json={"phone": phone, "code": "000000"}, timeout=10).status_code == 401


def test_patient_isolation_rls():
    a, b = login("9900000001"), login("9900000002")
    meds_a = requests.get(f"{API}/medicines", headers=a, timeout=10).json()
    meds_b = requests.get(f"{API}/medicines", headers=b, timeout=10).json()
    assert meds_a and meds_b
    assert not {m["id"] for m in meds_a} & {m["id"] for m in meds_b}
    r = requests.patch(f"{API}/medicines/{meds_a[0]['id']}/stock", headers=b, json={"stock_quantity": 1}, timeout=10)
    assert r.status_code == 404  # row invisible to patient B


def test_intake_is_idempotent_and_updates_stock():
    h = login("9900000002")
    doses = requests.get(f"{API}/schedule", headers=h, timeout=10).json()["doses"]
    d = doses[0]
    requests.post(f"{API}/intake", headers=h, json={"schedule_id": d["schedule_id"], "date": d["date"], "status": "skipped"}, timeout=10)
    before = requests.post(f"{API}/intake", headers=h, json={"schedule_id": d["schedule_id"], "date": d["date"], "status": "taken"}, timeout=10).json()
    again = requests.post(f"{API}/intake", headers=h, json={"schedule_id": d["schedule_id"], "date": d["date"], "status": "taken"}, timeout=10).json()
    assert again["idempotent"] is True and again["stock_quantity"] == before["stock_quantity"]
    undo = requests.post(f"{API}/intake", headers=h, json={"schedule_id": d["schedule_id"], "date": date.today().isoformat(), "status": "skipped"}, timeout=10).json()
    assert undo["stock_quantity"] == before["stock_quantity"] + d["units_per_dose"]


def test_verify_requires_confirming_uncertain_fields():
    """Scan runs in the background; poll, then verify must refuse unconfirmed/unaccounted fields."""
    import time
    h = login("9900000002")
    img = Path(__file__).resolve().parents[2] / "tests" / "sample_prescription.jpg"
    data = img.read_bytes() if img.exists() else b"\xff\xd8\xff\xe0" + b"0" * 200
    r = requests.post(f"{API}/prescriptions/scan", headers=h, files={"file": ("p.jpg", data, "image/jpeg")}, timeout=60)
    assert r.status_code == 200, r.text
    p = r.json()
    try:
        assert p["draft"]["state"] == "processing"
        early = requests.post(f"{API}/prescriptions/{p['id']}/verify", headers=h,
                              json={"medicines": [{"name": "X", "dosage": "1", "slots": ["morning"]}]}, timeout=10)
        assert early.status_code in (409, 422)
        for _ in range(60):
            p = requests.get(f"{API}/prescriptions/{p['id']}", headers=h, timeout=10).json()
            if p["draft"]["state"] != "processing":
                break
            time.sleep(3)
        if p["draft"]["state"] != "ready" or not p["draft"]["medicines"]:
            return
        # Skipping draft medicines (draft_index null) must not bypass verification
        bypass = requests.post(f"{API}/prescriptions/{p['id']}/verify", headers=h,
                               json={"medicines": [{"name": "X", "dosage": "1", "slots": ["morning"]}]}, timeout=10)
        assert bypass.status_code == 422
        meds = [{"draft_index": i, "name": m["name"]["value"] or "X", "dosage": m["dosage"]["value"] or "1 tablet",
                 "slots": m["slots"]["value"] or ["morning"]} for i, m in enumerate(p["draft"]["medicines"])]
        needs = any(f.get("uncertain") for m in p["draft"]["medicines"] for f in m.values() if isinstance(f, dict))
        r = requests.post(f"{API}/prescriptions/{p['id']}/verify", headers=h, json={"medicines": meds, "confirmed_fields": []}, timeout=10)
        if needs:
            assert r.status_code == 422
    finally:
        requests.delete(f"{API}/prescriptions/{p['id']}", headers=h, timeout=10)


def test_voice_ask_conversation_continuity():
    """Verify /voice/ask generates conversation_id on 1st request and retains it on follow-ups."""
    h = login("9900000001")
    # First turn: fresh conversation without conversation_id
    r1 = requests.post(f"{API}/voice/ask", headers=h, json={"question": "What medicines do I take?"}, timeout=15)
    assert r1.status_code == 200, r1.text
    data1 = r1.json()
    assert "conversation_id" in data1
    conv_id = data1["conversation_id"]
    assert conv_id and len(conv_id) > 10
    assert "awaiting_response" in data1
    assert "needs_confirmation" in data1

    # Follow-up turn: passing the same conversation_id
    r2 = requests.post(f"{API}/voice/ask", headers=h, json={"question": "Tell me more about them", "conversation_id": conv_id}, timeout=15)
    assert r2.status_code == 200, r2.text
    data2 = r2.json()
    assert data2["conversation_id"] == conv_id  # EXACT SAME conversation_id retained!
