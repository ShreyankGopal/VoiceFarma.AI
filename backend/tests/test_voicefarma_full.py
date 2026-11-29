"""VoiceFarma full regression (public URL). Includes LIVE Sarvam/Gemini calls (slow)."""
import os
import time
import uuid
from datetime import date
from pathlib import Path

import pytest
import requests

def _env():
    for line in Path("/app/frontend/.env").read_text().splitlines():
        if line.startswith("EXPO_PUBLIC_API_URL="):
            return line.split("=", 1)[1].strip().strip('"')
BASE = (os.environ.get("EXPO_PUBLIC_API_URL") or _env()).rstrip("/")
API = BASE + "/api"
TOK: dict = {}
NEW_PHONE = f"98{uuid.uuid4().int % 10**8:08d}"


def login(phone, language=None):
    if phone in TOK:
        return TOK[phone]
    for _ in range(3):
        r = requests.post(f"{API}/auth/request-otp", json={"phone": phone}, timeout=15)
        if r.status_code == 429:
            time.sleep(11); continue
        break
    assert r.status_code == 200, r.text
    code = r.json()["demo_otp"]
    r = requests.post(f"{API}/auth/verify-otp", json={"phone": phone, "code": code, "language": language}, timeout=15)
    assert r.status_code == 200, r.text
    TOK[phone] = {"Authorization": f"Bearer {r.json()['access_token']}", "_data": r.json()}
    return TOK[phone]


def H(phone):
    return {k: v for k, v in login(phone).items() if k != "_data"}


# Health
def test_health():
    r = requests.get(f"{API}/health", timeout=15).json()
    assert r["database"] == "connected"
    assert r["integrations"]["sarvam"] == "live" and r["integrations"]["gemini"] == "live", r


# Auth
def test_auth_new_user_flow_and_rate_limit():
    r = requests.post(f"{API}/auth/request-otp", json={"phone": NEW_PHONE}, timeout=15)
    assert r.status_code == 200 and r.json()["demo_mode"] is True and len(r.json()["demo_otp"]) == 6
    code = r.json()["demo_otp"]
    r2 = requests.post(f"{API}/auth/request-otp", json={"phone": NEW_PHONE}, timeout=15)
    assert r2.status_code == 429
    assert requests.post(f"{API}/auth/verify-otp", json={"phone": NEW_PHONE, "code": "000000" if code != "000000" else "111111"}, timeout=15).status_code == 401
    v = requests.post(f"{API}/auth/verify-otp", json={"phone": NEW_PHONE, "code": code, "language": "kn"}, timeout=15)
    assert v.status_code == 200, v.text
    d = v.json()
    assert d["is_new"] is True and d["profile_complete"] is False and d["access_token"]
    assert d["patient"]["language"] == "kn"
    TOK[NEW_PHONE] = {"Authorization": f"Bearer {d['access_token']}", "_data": d}


def test_demo_user_not_new():
    d = login("9900000001")["_data"]
    assert d["is_new"] is False and d["profile_complete"] is True


# Profile
def test_profile_update_and_validation():
    h = H(NEW_PHONE)
    r = requests.put(f"{API}/profile", headers=h, json={"name": "TEST_Patient", "age": 70, "language": "kn", "medical_history": "BP"}, timeout=15)
    assert r.status_code == 200, r.text
    g = requests.get(f"{API}/profile", headers=h, timeout=15).json()
    assert g["name"] == "TEST_Patient" and g["age"] == 70 and g["language"] == "kn"
    assert requests.put(f"{API}/profile", headers=h, json={"name": "X", "age": 130, "language": "kn"}, timeout=15).status_code == 422
    assert requests.put(f"{API}/profile", headers=h, json={"name": "X", "age": 50, "language": "fr"}, timeout=15).status_code == 422


# Medicines / schedule / snapshot
def test_snapshot_schedule_medicines():
    h = H("9900000001")
    s = requests.get(f"{API}/sync/snapshot", headers=h, timeout=15).json()
    for k in ("profile", "prescriptions", "medicines", "today", "history"):
        assert k in s
    meds = requests.get(f"{API}/medicines", headers=h, timeout=15).json()
    names = {m["name"].split()[0] for m in meds}
    assert {"Metformin", "Amlodipine", "Atorvastatin"} <= names, names
    sch = requests.get(f"{API}/schedule", headers=h, timeout=15).json()
    assert sch["doses"] and all(d["slot"] in ("morning", "afternoon", "evening", "night") for d in sch["doses"])


def test_stock_patch_persists_and_validation():
    h = H("9900000002")
    m = requests.get(f"{API}/medicines", headers=h, timeout=15).json()[0]
    orig = m["stock_quantity"]
    r = requests.patch(f"{API}/medicines/{m['id']}/stock", headers=h, json={"stock_quantity": orig + 1}, timeout=15)
    assert r.status_code == 200 and r.json()["stock_quantity"] == orig + 1
    got = [x for x in requests.get(f"{API}/medicines", headers=h, timeout=15).json() if x["id"] == m["id"]][0]
    assert got["stock_quantity"] == orig + 1
    assert requests.patch(f"{API}/medicines/{m['id']}/stock", headers=h, json={"stock_quantity": -1}, timeout=15).status_code == 422
    requests.patch(f"{API}/medicines/{m['id']}/stock", headers=h, json={"stock_quantity": orig}, timeout=15)


def test_intake_taken_skip_restore():
    h = H("9900000002")
    d = requests.get(f"{API}/schedule", headers=h, timeout=15).json()["doses"][0]
    p = {"schedule_id": d["schedule_id"], "date": d["date"]}
    original = d["status"]
    base = requests.post(f"{API}/intake", headers=h, json={**p, "status": "skipped"}, timeout=15).json()["stock_quantity"]
    t = requests.post(f"{API}/intake", headers=h, json={**p, "status": "taken"}, timeout=15).json()
    assert t["stock_quantity"] == max(0, base - d["units_per_dose"])
    t2 = requests.post(f"{API}/intake", headers=h, json={**p, "status": "taken"}, timeout=15).json()
    assert t2["idempotent"] is True and t2["stock_quantity"] == t["stock_quantity"]
    s = requests.post(f"{API}/intake", headers=h, json={**p, "status": "skipped"}, timeout=15).json()
    assert s["stock_quantity"] == base
    assert requests.post(f"{API}/intake", headers=h, json={**p, "status": "maybe"}, timeout=15).status_code == 422
    if original == "taken":
        requests.post(f"{API}/intake", headers=h, json={**p, "status": "taken"}, timeout=15)


def test_patient_isolation():
    a, b = H("9900000001"), H("9900000002")
    ma = requests.get(f"{API}/medicines", headers=a, timeout=15).json()
    mb = requests.get(f"{API}/medicines", headers=b, timeout=15).json()
    assert not {m["id"] for m in ma} & {m["id"] for m in mb}
    assert requests.patch(f"{API}/medicines/{ma[0]['id']}/stock", headers=b, json={"stock_quantity": 1}, timeout=15).status_code == 404
    sched_a = requests.get(f"{API}/schedule", headers=a, timeout=15).json()["doses"][0]
    r = requests.post(f"{API}/intake", headers=b, json={"schedule_id": sched_a["schedule_id"], "date": sched_a["date"], "status": "taken"}, timeout=15)
    assert r.status_code == 404


# Prescription scan (LIVE Sarvam Vision) on a fresh TEST_ patient
SCAN = {}


def test_scan_real_prescription():
    h = H(NEW_PHONE)
    with open("/app/tests/sample_prescription.jpg", "rb") as f:
        r = requests.post(f"{API}/prescriptions/scan", headers=h, files={"file": ("rx.jpg", f, "image/jpeg")}, timeout=240)
    assert r.status_code == 200, r.text
    p = r.json()
    for _ in range(80):  # scan is processed in the background; poll until ready
        if p["draft"]["state"] != "processing":
            break
        time.sleep(3)
        p = requests.get(f"{API}/prescriptions/{p['id']}", headers=h, timeout=15).json()
    assert p["status"] == "draft" and p["draft"]["state"] == "ready" and p["draft"]["medicines"]
    SCAN["p"] = p
    m0 = p["draft"]["medicines"][0]
    for k in ("name", "dosage"):
        assert {"value", "confidence", "uncertain"} <= set(m0[k].keys())
    assert {"value", "uncertain"} <= set(m0["slots"].keys())  # slots are derived, no OCR confidence
    print("MEDS:", [(m["name"]["value"], m["slots"]["value"], {k: v["uncertain"] for k, v in m.items() if isinstance(v, dict) and "uncertain" in v}) for m in p["draft"]["medicines"]])


def test_scan_rejects_non_image():
    r = requests.post(f"{API}/prescriptions/scan", headers=H(NEW_PHONE), files={"file": ("a.txt", b"hello", "text/plain")}, timeout=30)
    assert r.status_code == 415


def test_verify_requires_confirmation_then_saves():
    p = SCAN.get("p") or pytest.skip("scan failed")
    h = H(NEW_PHONE)
    meds, uncertain = [], []
    for k, v in p["draft"].items():
        if isinstance(v, dict) and v.get("uncertain"):
            uncertain.append(k)
    for i, m in enumerate(p["draft"]["medicines"]):
        for k, v in m.items():
            if isinstance(v, dict) and v.get("uncertain"):
                uncertain.append(f"medicines.{i}.{k}")
        meds.append({"draft_index": i, "name": m["name"]["value"] or "TEST_med", "dosage": m["dosage"]["value"] or "1 tablet",
                     "slots": m["slots"]["value"] or ["morning"], "stock_quantity": 10})
    print("UNCERTAIN:", uncertain)
    assert any(u.endswith(".slots") for u in uncertain), "expected uncertain slots (Pantoprazole OD)"
    r = requests.post(f"{API}/prescriptions/{p['id']}/verify", headers=h, json={"medicines": meds, "confirmed_fields": []}, timeout=30)
    assert r.status_code == 422 and r.json()["detail"]["unconfirmed"]
    r = requests.post(f"{API}/prescriptions/{p['id']}/verify", headers=h, json={"medicines": meds, "confirmed_fields": uncertain}, timeout=30)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "verified" and len(r.json()["medicines"]) == len(meds)
    assert len(requests.get(f"{API}/medicines", headers=h, timeout=15).json()) >= len(meds)
    assert requests.get(f"{API}/schedule", headers=h, timeout=15).json()["doses"]
    assert requests.delete(f"{API}/prescriptions/{p['id']}", headers=h, timeout=15).status_code == 409


def test_delete_draft():
    h = H(NEW_PHONE)
    with open("/app/tests/sample_prescription.jpg", "rb") as f:
        data = f.read()
    # build a tiny valid PNG-signature draft would still call Sarvam; reuse real image (slow)
    r = requests.post(f"{API}/prescriptions/scan", headers=h, files={"file": ("rx.jpg", data, "image/jpeg")}, timeout=240)
    assert r.status_code == 200
    pid = r.json()["id"]
    time.sleep(1)
    assert requests.delete(f"{API}/prescriptions/{pid}", headers=h, timeout=15).json()["deleted"] is True
    assert requests.get(f"{API}/prescriptions/{pid}", headers=h, timeout=15).status_code == 404


# Voice (LIVE Sarvam STT/TTS + Gemini)
def test_transcribe_kannada():
    with open("/app/tests/sample_question_kn.wav", "rb") as f:
        r = requests.post(f"{API}/voice/transcribe", headers=H("9900000001"), files={"file": ("q.wav", f, "audio/wav")}, timeout=120)
    assert r.status_code == 200, r.text
    d = r.json()
    print("STT:", d)
    assert d["original_transcript"] and d["english_transcript"]
    assert (d["detected_language"] or "").startswith("kn")


def test_ask_kannada_answer():
    r = requests.post(f"{API}/voice/ask", headers=H("9900000001"), json={"question": "When should I take Amlodipine?", "language": "kn"}, timeout=120)
    assert r.status_code == 200, r.text
    d = r.json()
    print("ASK:", d["answer"], d["needs_confirmation"])
    assert any("\u0C80" <= c <= "\u0CFF" for c in d["answer"]), "answer not in Kannada script"
    assert d["audio_base64"], d.get("audio_error")


def test_ask_mismatch_needs_confirmation():
    r = requests.post(f"{API}/voice/ask", headers=H("9900000001"), json={"question": "Should I take Metformin 1000 at lunch?", "language": "en", "speak": False}, timeout=120)
    assert r.status_code == 200, r.text
    print("MISMATCH:", r.json()["answer"])
    assert r.json()["needs_confirmation"] is True


def test_speak():
    r = requests.post(f"{API}/voice/speak", headers=H("9900000001"), json={"text": "ನಮಸ್ಕಾರ", "language": "kn"}, timeout=60)
    assert r.status_code == 200 and r.json()["audio_base64"]
