from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.config import LANGUAGES
from app.models import Patient
from app.security import current_patient, patient_db

router = APIRouter(prefix="/api/profile", tags=["profile"])


def profile_out(p: Patient) -> dict:
    return {"id": str(p.id), "phone": p.phone, "name": p.name, "age": p.age,
            "language": p.language, "medical_history": p.medical_history}


class ProfileIn(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    age: int | None = Field(default=None, ge=1, le=129)
    language: str | None = None
    medical_history: str | None = Field(default=None, max_length=2000)


@router.get("")
def get_profile(patient: Patient = Depends(current_patient)):
    return profile_out(patient)


@router.put("")
def update_profile(body: ProfileIn, patient: Patient = Depends(current_patient), db: Session = Depends(patient_db)):
    data = body.model_dump(exclude_unset=True)
    if "language" in data and data["language"] not in LANGUAGES:
        raise HTTPException(422, "Unsupported language")
    if "name" in data and data["name"] is not None and not data["name"].strip():
        raise HTTPException(422, "Name cannot be empty")
    for k, v in data.items():
        setattr(patient, k, v.strip() if isinstance(v, str) else v)
    db.commit()
    return profile_out(patient)
