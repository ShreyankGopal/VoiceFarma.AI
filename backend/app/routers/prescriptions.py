import asyncio
import logging
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.db import session_for
from app.models import Medicine, Patient, Prescription
from app.security import current_patient, patient_db
from app.services import extraction, mock, sarvam
from app.services.medication import create_medicine_with_schedule, medicine_out

router = APIRouter(prefix="/api/prescriptions", tags=["prescriptions"])
log = logging.getLogger("voicefarma.prescriptions")
ALLOWED = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp", "application/pdf": ".pdf"}
MAX_BYTES = 10 * 1024 * 1024


def _sniff(data: bytes) -> str | None:
    print("image data ", data[:3])
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data[:4] == b"%PDF":
        return "application/pdf"
    return None


def prescription_out(p: Prescription, meds: list[Medicine] | None = None) -> dict:
    return {"id": str(p.id), "status": p.status, "source": p.source, "doctor_name": p.doctor_name,
            "hospital_name": p.hospital_name, "prescription_date": p.prescription_date,
            "has_image": bool(p.image_path), "created_at": p.created_at.isoformat() if p.created_at else None,
            "verified_at": p.verified_at.isoformat() if p.verified_at else None,
            "draft": p.extraction if p.status == "draft" else None,
            "medicines": [medicine_out(m) for m in meds] if meds is not None else None}


@router.post("/scan")
async def scan(background: BackgroundTasks, file: UploadFile = File(...), patient: Patient = Depends(current_patient),
               db: Session = Depends(patient_db)):
    data = await file.read()
    print("scan route")
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "Photo is too large (max 10 MB)")
    ctype = _sniff(data)
    if ctype not in ALLOWED:
        raise HTTPException(415, "Please upload a JPG, PNG, WEBP photo or a PDF")
    pid = uuid.uuid4()
    folder = settings.storage_dir / "prescriptions" / str(patient.id)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{pid}{ALLOWED[ctype]}"
    path.write_bytes(data)

    p = Prescription(id=pid, patient_id=patient.id, status="draft", source="mock" if settings.sarvam_mock else "sarvam",
                     image_path=str(path.relative_to(settings.storage_dir)),
                     extraction={"state": "processing", "source": "mock" if settings.sarvam_mock else "sarvam", "medicines": []})
    db.add(p)
    db.commit()
    # Reading can take 20-60 s: run it in the background; the app polls GET /prescriptions/{id}.
    background.add_task(_run_extraction, p.id, patient.id, data, f"prescription{ALLOWED[ctype]}", ctype)
    return prescription_out(p)


async def _run_extraction(pid: uuid.UUID, patient_id: uuid.UUID, data: bytes, filename: str, ctype: str) -> None:
    print("running extraction")
    try:

        if settings.sarvam_mock:
            draft = mock.mock_timing(extraction.build_draft(mock.mock_extraction(), "mock"))
        else:
            raw = await asyncio.wait_for(sarvam.extract_prescription(data, filename, ctype), timeout=120)
            draft = extraction.build_draft(raw, "sarvam")
            try:
                draft = await asyncio.wait_for(extraction.interpret_timing(draft), timeout=40)
            except asyncio.TimeoutError:
                log.error("Gemini timing interpretation timed out; using notation parser")
                draft = extraction.apply_fallback_timing(draft)
        if not draft["medicines"]:
            draft["warning"] = "No medicines could be read. Retake the photo in good light, or add medicines by hand."
        draft["state"] = "ready"
    except Exception as exc:
        detail = exc.detail if isinstance(exc, HTTPException) else "Reading took too long or failed"
        log.error("Prescription extraction failed: %s", detail if isinstance(detail, str) else exc)
        draft = {"state": "failed", "error": str(detail), "source": "sarvam", "medicines": []}
    with session_for(str(patient_id)) as db:
        p = db.get(Prescription, pid)
        if p and p.status == "draft":
            p.extraction = draft
            p.source = draft.get("source", p.source)
            db.commit()


class MedicineIn(BaseModel):
    draft_index: int | None = None
    name: str = Field(min_length=1, max_length=160)
    dosage: str = Field(min_length=1, max_length=120)
    frequency: str | None = Field(default=None, max_length=120)
    duration_text: str | None = Field(default=None, max_length=80)
    duration_days: int | None = Field(default=None, ge=1, le=3650)
    food_instruction: str | None = Field(default=None, max_length=120)
    slots: list[str] = Field(min_length=1)
    units_per_dose: int = Field(default=1, ge=1, le=20)
    stock_quantity: int = Field(default=0, ge=0, le=10000)


class VerifyIn(BaseModel):
    doctor_name: str | None = None
    hospital_name: str | None = None
    prescription_date: str | None = None
    medicines: list[MedicineIn] = Field(min_length=1)
    confirmed_fields: list[str] = []
    removed_draft_indexes: list[int] = []  # draft medicines the patient deleted (wrongly read)


@router.post("/{prescription_id}/verify")
def verify(prescription_id: uuid.UUID, body: VerifyIn, patient: Patient = Depends(current_patient), db: Session = Depends(patient_db)):
    p = db.execute(
        select(Prescription).where(
            Prescription.id == prescription_id,
            Prescription.patient_id == patient.id,
        )
    ).scalar_one_or_none()
    if not p:
        raise HTTPException(404, "Prescription not found")
    if p.status != "draft":
        raise HTTPException(409, "Prescription already verified")
    if (p.extraction or {}).get("state", "ready") != "ready":
        raise HTTPException(409, "Prescription is still being read")
    confirmed = set(body.confirmed_fields)
    needed = extraction.uncertain_paths(p.extraction or {})
    draft_count = len((p.extraction or {}).get("medicines", []))
    sent = [m.draft_index for m in body.medicines if m.draft_index is not None]
    if len(sent) != len(set(sent)) or any(not 0 <= i < draft_count for i in sent):
        raise HTTPException(422, "Invalid medicine reference")
    # Every medicine read from the photo must be either kept (and checked) or explicitly removed.
    unaccounted = set(range(draft_count)) - set(sent) - set(body.removed_draft_indexes)
    if unaccounted:
        raise HTTPException(422, {"message": "Please check every medicine read from the photo", "unaccounted": sorted(unaccounted)})
    missing = [f for f in needed[None] if f not in confirmed]
    for m in body.medicines:
        if any(s not in extraction.SLOTS for s in m.slots):
            raise HTTPException(422, "Invalid time slot")
        if m.draft_index is not None:
            missing += [f"medicines.{m.draft_index}.{f}" for f in needed.get(m.draft_index, set())
                        if f"medicines.{m.draft_index}.{f}" not in confirmed]
    if missing:
        raise HTTPException(422, {"message": "Please check every highlighted field before saving", "unconfirmed": missing})

    p.doctor_name, p.hospital_name, p.prescription_date = body.doctor_name, body.hospital_name, body.prescription_date
    meds = [create_medicine_with_schedule(db, patient.id, p.id, m.model_dump()) for m in body.medicines]
    p.status = "verified"
    p.verified_at = datetime.now(timezone.utc)
    db.commit()
    return prescription_out(p, meds)


@router.get("")
def list_prescriptions(patient: Patient = Depends(current_patient), db: Session = Depends(patient_db)):
    items = db.scalars(
        select(Prescription)
        .where(Prescription.patient_id == patient.id)
        .order_by(Prescription.created_at.desc())
    ).all()
    meds = db.scalars(
        select(Medicine).where(Medicine.patient_id == patient.id)
    ).all()
    return [prescription_out(p, [m for m in meds if m.prescription_id == p.id]) for p in items]


@router.get("/{prescription_id}")
def get_prescription(
    prescription_id: uuid.UUID,
    patient: Patient = Depends(current_patient),
    db: Session = Depends(patient_db),
):
    p = db.execute(
        select(Prescription).where(
            Prescription.id == prescription_id,
            Prescription.patient_id == patient.id,
        )
    ).scalar_one_or_none()
    if not p:
        raise HTTPException(404, "Prescription not found")
    meds = db.scalars(
        select(Medicine).where(
            Medicine.prescription_id == p.id,
            Medicine.patient_id == patient.id,
        )
    ).all()
    return prescription_out(p, meds)


@router.get("/{prescription_id}/image")
def get_image(
    prescription_id: uuid.UUID,
    patient: Patient = Depends(current_patient),
    db: Session = Depends(patient_db),
):
    p = db.execute(
        select(Prescription).where(
            Prescription.id == prescription_id,
            Prescription.patient_id == patient.id,
        )
    ).scalar_one_or_none()
    if not p or not p.image_path:
        raise HTTPException(404, "Image not found")
    path = (settings.storage_dir / p.image_path).resolve()
    if not str(path).startswith(str(settings.storage_dir.resolve())) or not Path(path).exists():
        raise HTTPException(404, "Image not found")
    return FileResponse(path, headers={"Cache-Control": "private, no-store"})


@router.delete("/{prescription_id}")
def delete_draft(
    prescription_id: uuid.UUID,
    patient: Patient = Depends(current_patient),
    db: Session = Depends(patient_db),
):
    p = db.execute(
        select(Prescription).where(
            Prescription.id == prescription_id,
            Prescription.patient_id == patient.id,
        )
    ).scalar_one_or_none()
    if not p:
        raise HTTPException(404, "Prescription not found")
    if p.status != "draft":
        raise HTTPException(409, "Only unverified drafts can be discarded")
    if p.image_path:
        (settings.storage_dir / p.image_path).unlink(missing_ok=True)
    db.delete(p)
    db.commit()
    return {"deleted": True}
