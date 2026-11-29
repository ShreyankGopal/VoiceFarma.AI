"""Iteration 2 retest: async scan + polling, verify bypass closed, returning-user language update (public URL)."""
import os
import time
import uuid
from pathlib import Path

import pytest
import requests


def _env():
    for line in Path("/app/frontend/.env").read_text().splitlines():
        if line.startswith("EXPO_PUBLIC_API_URL="):
            return line.split("=", 1)[1].strip().strip('"')


BASE = (os.environ.get("EXPO_PUBLIC_API_URL") or _env()).rstrip("/")
API = BASE + "/api"
PHONE = f"97{uuid.uuid4().int % 10**8:08d}"
LANG_PHONE = f"96{uuid.uuid4().int % 10**8:08d}"
S: dict = {}


def login(phone, language=None):
    for _ in range(3):
        r = requests.post(f"{API}/auth/request-otp", json={"phone": phone}, timeout=15)
        if r.status_code == 429:
            time.sleep(11)
            continue
        break
    assert r.status_code == 200, r.text
    r = requests.post(f"{API}/auth/verify-otp", json={"phone": phone, "code": r.json()["demo_otp"], "language": language}, timeout=15)
    assert r.status_code == 200, r.text
    return r.json()


def H():
    if "h" not in S:
        S["h"] = {"Authorization": f"Bearer {login(PHONE, 'en')['access_token']}"}
    return S["h"]


def _scan():
    with open("/app/tests/sample_prescription.jpg", "rb") as f:
        t = time.time()
        r = requests.post(f"{API}/prescriptions/scan", headers=H(), files={"file": ("rx.jpg", f, "image/jpeg")}, timeout=60)
    return r, time.time() - t


def _poll(pid, limit=240):
    end = time.time() + limit
    while time.time() < end:
        p = requests.get(f"{API}/prescriptions/{pid}", headers=H(), timeout=15).json()
        if p["draft"]["state"] in ("ready", "failed"):
            return p
        time.sleep(4)
    return p


# Scan: back-to-back scans return immediately (no 502) with state=processing
def test_two_back_to_back_scans():
    r1, t1 = _scan()
    r2, t2 = _scan()
    print("scan timings", t1, t2)
    assert r1.status_code == 200, r1.text
    assert r2.status_code == 200, r2.text
    assert t1 < 30 and t2 < 30
    for r in (r1, r2):
        assert r.json()["status"] == "draft" and r.json()["draft"]["state"] == "processing"
    S["p1"], S["p2"] = r1.json()["id"], r2.json()["id"]


# Verify while processing -> 409
def test_verify_while_processing_409():
    pid = S.get("p2") or pytest.skip("no scan")
    st = requests.get(f"{API}/prescriptions/{pid}", headers=H(), timeout=15).json()["draft"]["state"]
    if st != "processing":
        pytest.skip(f"already {st}")
    r = requests.post(f"{API}/prescriptions/{pid}/verify", headers=H(), timeout=15,
                      json={"medicines": [{"name": "TEST_x", "dosage": "1", "slots": ["morning"]}]})
    assert r.status_code == 409, r.text
    assert "still being read" in r.text


# Polling reaches ready for both
def test_poll_until_ready():
    for k in ("p1", "p2"):
        pid = S.get(k) or pytest.skip("no scan")
        t = time.time()
        p = _poll(pid)
        print(k, "state", p["draft"]["state"], "after", round(time.time() - t), "s", p["draft"].get("error"))
        assert p["draft"]["state"] == "ready", p["draft"]
        assert p["draft"]["medicines"]
        S[k + "_full"] = p


# Verify bypass: omitted / null draft_index -> 422 unaccounted; removed indexes accepted
def test_verify_bypass_closed():
    p = S.get("p1_full") or pytest.skip("not ready")
    meds = p["draft"]["medicines"]
    r = requests.post(f"{API}/prescriptions/{p['id']}/verify", headers=H(), timeout=15,
                      json={"medicines": [{"name": "TEST_manual", "dosage": "1 tab", "slots": ["morning"]}]})
    assert r.status_code == 422, r.text
    assert r.json()["detail"]["unaccounted"] == list(range(len(meds)))
    r = requests.post(f"{API}/prescriptions/{p['id']}/verify", headers=H(), timeout=15,
                      json={"medicines": [{"draft_index": None, "name": "TEST_manual", "dosage": "1 tab", "slots": ["morning"]}]})
    assert r.status_code == 422 and "unaccounted" in r.json()["detail"]
    if len(meds) > 1:
        r = requests.post(f"{API}/prescriptions/{p['id']}/verify", headers=H(), timeout=15,
                          json={"medicines": [{"draft_index": 0, "name": "TEST_m", "dosage": "1", "slots": ["morning"]}]})
        assert r.status_code == 422 and r.json()["detail"]["unaccounted"] == list(range(1, len(meds)))


def test_verify_with_removed_indexes_saves():
    p = S.get("p1_full") or pytest.skip("not ready")
    meds = p["draft"]["medicines"]
    m0 = meds[0]
    confirmed = [k for k, v in p["draft"].items() if isinstance(v, dict) and v.get("uncertain")]
    confirmed += [f"medicines.0.{k}" for k, v in m0.items() if isinstance(v, dict) and v.get("uncertain")]
    body = {"medicines": [{"draft_index": 0, "name": "TEST_" + (m0["name"]["value"] or "med"), "dosage": m0["dosage"]["value"] or "1 tab",
                           "slots": m0["slots"]["value"] or ["morning"], "stock_quantity": 5}],
            "confirmed_fields": confirmed, "removed_draft_indexes": list(range(1, len(meds)))}
    r = requests.post(f"{API}/prescriptions/{p['id']}/verify", headers=H(), json=body, timeout=30)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "verified" and len(r.json()["medicines"]) == 1
    g = requests.get(f"{API}/prescriptions/{p['id']}", headers=H(), timeout=15).json()
    assert g["status"] == "verified"


# Discard second draft -> 404 afterwards
def test_delete_second_draft():
    pid = S.get("p2") or pytest.skip("no scan")
    assert requests.delete(f"{API}/prescriptions/{pid}", headers=H(), timeout=15).json()["deleted"] is True
    assert requests.get(f"{API}/prescriptions/{pid}", headers=H(), timeout=15).status_code == 404


# verify-otp language updates a returning user
def test_returning_user_language_update():
    d = login(LANG_PHONE, "en")
    assert d["is_new"] is True and d["patient"]["language"] == "en"
    time.sleep(11)
    d = login(LANG_PHONE, "hi")
    assert d["is_new"] is False and d["patient"]["language"] == "hi"
    h = {"Authorization": f"Bearer {d['access_token']}"}
    prof = requests.get(f"{API}/profile", headers=h, timeout=15)
    print("profile", prof.status_code, prof.text[:200])
    assert prof.json()["language"] == "hi"
    time.sleep(11)
    d = login(LANG_PHONE, None)
    assert d["patient"]["language"] == "hi"  # no language -> unchanged
    time.sleep(11)
    d = login(LANG_PHONE, "xx")
    assert d["patient"]["language"] == "hi"  # invalid -> unchanged
