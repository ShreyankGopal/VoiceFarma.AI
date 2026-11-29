import hmac
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select, text

from app.config import LANGUAGES, settings
from app.db import session_for
from app.models import OtpChallenge, Patient
from app.routers.profile import profile_out
from app.security import (OTP_MAX_ATTEMPTS, OTP_TTL_SECONDS, make_token, new_otp, normalize_phone,
                          otp_digest)

router = APIRouter(prefix="/api/auth", tags=["auth"])


class PhoneIn(BaseModel):
    phone: str = Field(min_length=7, max_length=20)


class VerifyIn(PhoneIn):
    code: str = Field(pattern=r"^\d{6}$")
    language: str | None = None


@router.post("/request-otp")
def request_otp(body: PhoneIn):
    phone = normalize_phone(body.phone)
    code = new_otp()
    with session_for(None) as db, db.begin():
        recent = db.scalar(select(OtpChallenge).where(
            OtpChallenge.phone == phone,
            OtpChallenge.created_at > datetime.now(timezone.utc) - timedelta(seconds=10)))
        if recent:
            raise HTTPException(429, "Please wait a few seconds before requesting a new code")
        db.add(OtpChallenge(phone=phone, code_hash=otp_digest(phone, code),
                            expires_at=datetime.now(timezone.utc) + timedelta(seconds=OTP_TTL_SECONDS)))
    # DEMO OTP MODE: the code is returned so it can be shown on screen. No SMS is sent.
    return {"phone": phone, "demo_mode": settings.demo_otp_mode,
            "demo_otp": code if settings.demo_otp_mode else None, "expires_in": OTP_TTL_SECONDS}


@router.post("/verify-otp")
def verify_otp(body: VerifyIn):
    phone = normalize_phone(body.phone)
    bad = HTTPException(401, "Incorrect or expired code. Try again.")
    with session_for(None) as db:
        ch = db.scalars(select(OtpChallenge).where(OtpChallenge.phone == phone, OtpChallenge.consumed.is_(False))
                        .order_by(OtpChallenge.id.desc()).with_for_update()).first()
        if not ch or ch.expires_at < datetime.now(timezone.utc) or ch.attempts >= OTP_MAX_ATTEMPTS:
            raise bad
        ch.attempts += 1  # counted atomically (row lock) even when the code is wrong
        ok = hmac.compare_digest(ch.code_hash, otp_digest(phone, body.code))
        ch.consumed = ok
        pid = db.execute(text("SELECT vf_patient_id_by_phone(:p)"), {"p": phone}).scalar() if ok else None
        db.commit()
        if not ok:
            raise bad

    is_new = pid is None
    pid = pid or uuid.uuid4()
    lang = body.language if body.language in LANGUAGES else "en"
    with session_for(str(pid)) as db, db.begin():
        patient = db.get(Patient, pid)
        if not patient:
            patient = Patient(id=pid, phone=phone, language=lang)
            db.add(patient)
            db.flush()
        elif body.language in LANGUAGES and patient.language != body.language:
            patient.language = body.language  # language picked on this device's onboarding wins
        out = profile_out(patient)
    return {"access_token": make_token(pid), "token_type": "bearer", "is_new": is_new,
            "profile_complete": bool(out["name"] and out["age"]), "patient": out}
