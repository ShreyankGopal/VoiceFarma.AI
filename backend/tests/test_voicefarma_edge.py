"""VoiceFarma edge cases: auth lock, token, intake date, ask length, profile persistence."""
import time
import uuid
from datetime import date, timedelta

import requests

from tests.test_voicefarma_full import API, H


# Auth lock: correct code rejected after 5 wrong attempts
def test_correct_code_rejected_after_lock():
    phone = f"96{uuid.uuid4().int % 10**8:08d}"
    code = requests.post(f"{API}/auth/request-otp", json={"phone": phone}, timeout=15).json()["demo_otp"]
    wrong = "000000" if code != "000000" else "111111"
    for _ in range(5):
        assert requests.post(f"{API}/auth/verify-otp", json={"phone": phone, "code": wrong}, timeout=15).status_code == 401
    assert requests.post(f"{API}/auth/verify-otp", json={"phone": phone, "code": code}, timeout=15).status_code == 401


def test_invalid_token_401():
    r = requests.get(f"{API}/profile", headers={"Authorization": "Bearer abc.def.ghi"}, timeout=15)
    assert r.status_code == 401


def test_bad_otp_format_422():
    assert requests.post(f"{API}/auth/verify-otp", json={"phone": "9900000001", "code": "12ab"}, timeout=15).status_code == 422


# Intake: future dates rejected, unknown schedule 404
def test_intake_future_and_unknown():
    h = H("9900000002")
    d = requests.get(f"{API}/schedule", headers=h, timeout=15).json()["doses"][0]
    fut = (date.today() + timedelta(days=3)).isoformat()
    assert requests.post(f"{API}/intake", headers=h, json={"schedule_id": d["schedule_id"], "date": fut, "status": "taken"}, timeout=15).status_code == 422
    assert requests.post(f"{API}/intake", headers=h, json={"schedule_id": str(uuid.uuid4()), "date": d["date"], "status": "taken"}, timeout=15).status_code == 404


# Ask: confirm follow-up built by the frontend can exceed max_length=1000
def test_ask_long_question_rejected():
    r = requests.post(f"{API}/voice/ask", headers=H("9900000001"), json={"question": "a" * 1001, "speak": False}, timeout=30)
    assert r.status_code == 422


def test_prescriptions_list_isolated():
    a = requests.get(f"{API}/prescriptions", headers=H("9900000001"), timeout=15).json()
    b = requests.get(f"{API}/prescriptions", headers=H("9900000002"), timeout=15).json()
    assert a and b and not {p["id"] for p in a} & {p["id"] for p in b}
    assert requests.get(f"{API}/prescriptions/{a[0]['id']}", headers=H("9900000002"), timeout=15).status_code == 404
    assert requests.get(f"{API}/prescriptions/{a[0]['id']}/image", headers=H("9900000002"), timeout=15).status_code == 404
