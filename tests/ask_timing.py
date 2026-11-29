# Times POST /api/voice/ask on public URL for demo patient
import sys, time, requests
B = sys.argv[1].rstrip("/")
r = requests.post(f"{B}/api/auth/request-otp", json={"phone": "9900000002"}, timeout=20)
otp = r.json()["demo_otp"]
v = requests.post(f"{B}/api/auth/verify-otp", json={"phone": "9900000002", "code": otp, "otp": otp}, timeout=20).json()
tok = v.get("access_token") or v.get("token")
for q in ["When should I take Thyronorm?", "How many Paracetamol tablets are left?"]:
    t = time.time()
    a = requests.post(f"{B}/api/voice/ask", json={"question": q, "question_english": q, "language": "en"},
                      headers={"Authorization": f"Bearer {tok}"}, timeout=120)
    print(round(time.time() - t, 1), "s", a.status_code, a.text[:250])
