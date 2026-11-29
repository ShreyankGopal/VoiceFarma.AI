"""JWT + demo OTP helpers and the patient-scoped DB dependency."""
import hashlib
import hmac
import re
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Iterator

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.config import settings
from app.db import session_for
from app.models import Patient

OTP_TTL_SECONDS = 300
OTP_MAX_ATTEMPTS = 5
bearer = HTTPBearer(auto_error=False)


def normalize_phone(raw: str) -> str:
    digits = re.sub(r"[^\d+]", "", raw or "")
    if re.fullmatch(r"\d{10}", digits):
        digits = "+91" + digits
    elif re.fullmatch(r"91\d{10}", digits):
        digits = "+" + digits
    if not re.fullmatch(r"\+\d{8,15}", digits):
        raise HTTPException(422, "Enter a valid mobile number")
    return digits


def new_otp() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def otp_digest(phone: str, code: str) -> str:
    return hmac.new(settings.otp_pepper.encode(), f"{phone}:{code}".encode(), hashlib.sha256).hexdigest()


def make_token(patient_id: uuid.UUID) -> str:
    now = datetime.now(timezone.utc)
    return jwt.encode(
        {"sub": str(patient_id), "iat": now, "exp": now + timedelta(minutes=settings.jwt_expire_minutes)},
        settings.jwt_secret, algorithm="HS256",
    )


def current_patient_id(creds: HTTPAuthorizationCredentials | None = Depends(bearer)) -> str:
    if not creds:
        raise HTTPException(401, "Not authenticated")
    try:
        payload = jwt.decode(creds.credentials, settings.jwt_secret, algorithms=["HS256"])
        return str(uuid.UUID(payload["sub"]))
    except (jwt.InvalidTokenError, KeyError, ValueError):
        raise HTTPException(401, "Invalid or expired session")


def patient_db(pid: str = Depends(current_patient_id)) -> Iterator[Session]:
    """Session whose every transaction carries app.patient_id for RLS."""
    db = session_for(pid)
    try:
        yield db
    finally:
        db.close()


def current_patient(db: Session = Depends(patient_db), pid: str = Depends(current_patient_id)) -> Patient:
    patient = db.get(Patient, uuid.UUID(pid))
    if not patient:
        raise HTTPException(401, "Account not found")
    return patient
