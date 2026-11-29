# Recovery verification: health + seeded demo data survived container reset (public URL)
import os
import time
import pytest
import requests

BASE_URL = os.environ.get("API_URL", "").rstrip("/")


def login(phone):
    for _ in range(3):
        r = requests.post(f"{BASE_URL}/api/auth/request-otp", json={"phone": phone}, timeout=20)
        if r.status_code == 429:
            time.sleep(11)
            continue
        break
    assert r.status_code == 200, r.text
    otp = r.json().get("demo_otp")
    assert otp
    v = requests.post(f"{BASE_URL}/api/auth/verify-otp", json={"phone": phone, "code": otp, "otp": otp}, timeout=20)
    assert v.status_code == 200, v.text
    d = v.json()
    tok = d.get("access_token") or d.get("token")
    assert tok, d
    return tok


def test_health():
    r = requests.get(f"{BASE_URL}/api/health", timeout=20)
    assert r.status_code == 200
    d = r.json()
    assert d["database"] == "connected"
    assert d["integrations"]["sarvam"] == "live" and d["integrations"]["gemini"] == "live"


@pytest.mark.parametrize("phone,expected", [
    ("9900000001", {"metformin", "amlodipine", "atorvastatin"}),
    ("9900000002", {"thyronorm", "paracetamol"}),
])
def test_seeded_medicines(phone, expected):
    tok = login(phone)
    r = requests.get(f"{BASE_URL}/api/medicines", headers={"Authorization": f"Bearer {tok}"}, timeout=20)
    assert r.status_code == 200, r.text
    data = r.json()
    items = data if isinstance(data, list) else (data.get("medicines") or data.get("items") or [])
    names = " ".join(str(m.get("name") or m.get("brand_name") or m).lower() for m in items)
    assert len(items) == len(expected), items
    for e in expected:
        assert e in names, (e, names)
