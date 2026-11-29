"""Sarvam AI client: Vision (Document AI extract), Saaras STT, Bulbul TTS.

The API key is read from the backend environment and never logged.
"""
import asyncio
import json
import logging
import uuid

import httpx
from fastapi import HTTPException

from app.config import settings

SARVAM = "https://api.sarvam.ai"
log = logging.getLogger("voicefarma.sarvam")

PRESCRIPTION_SCHEMA = {
    "type": "object",
    "properties": {
        "doctor_name": {"type": "string", "description": "Name of the prescribing doctor exactly as written"},
        "hospital_name": {"type": "string", "description": "Hospital, clinic or pharmacy name exactly as written"},
        "prescription_date": {"type": "string", "description": "Date written on the prescription"},
        "medicines": {
            "type": "array",
            "description": "Every medicine prescribed, one entry per medicine line",
            "items": {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "Medicine brand or generic name exactly as written, including strength like 500mg"},
                    "dosage": {"type": "string", "description": "Amount per dose, e.g. 1 tablet, 5 ml, half tablet"},
                    "frequency": {"type": "string", "description": "How often, exactly as written, e.g. 1-0-1, twice daily, OD, BD, TDS, at bedtime"},
                    "duration": {"type": "string", "description": "How long to take it, e.g. 5 days, 1 month, continue"},
                    "food_instruction": {"type": "string", "description": "Before food, after food, with food, empty stomach, if written"},
                },
            },
        },
    },
}


def _headers() -> dict[str, str]:
    return {"api-subscription-key": settings.sarvam_api_key}


def _check(r: httpx.Response, what: str) -> None:
    if r.is_error:
        log.error("Sarvam %s failed: HTTP %s %s", what, r.status_code, r.text[:300])
        raise HTTPException(502, f"Sarvam {what} failed (HTTP {r.status_code})")


async def extract_prescription(data: bytes, filename: str, content_type: str) -> dict:
    """Run Sarvam Vision schema extraction. Returns {'result':..., 'annotations':...}."""
    files = {
        "file": (filename, data, content_type),
        "schema": (None, json.dumps(PRESCRIPTION_SCHEMA)),
        "language": (None, "en-IN"),
        "output_format": (None, "json"),
        "mode": (None, "basic"),
    }
    async with httpx.AsyncClient(timeout=120) as client:
        r = await client.post(f"{SARVAM}/doc-ai/v1/job/extract",
                              headers={**_headers(), "Idempotency-Key": str(uuid.uuid4())}, files=files)
        _check(r, "Vision submit")
        job_id = r.json()["job_id"]
        status = None
        for _ in range(90):
            await asyncio.sleep(2)
            s = await client.get(f"{SARVAM}/doc-ai/v1/job/{job_id}/status", headers=_headers())
            _check(s, "Vision status")
            status = s.json().get("status") or s.json().get("job_state")
            if status in {"completed", "partially_completed", "failed", "rejected", "Completed", "Failed"}:
                break
        if str(status).lower() not in {"completed", "partially_completed"}:
            raise HTTPException(502, f"Sarvam Vision could not read this image (status: {status})")
        out = await client.get(f"{SARVAM}/doc-ai/v1/job/{job_id}/results", headers=_headers())
        _check(out, "Vision results")
        return out.json()


async def _stt_call(client: httpx.AsyncClient, data: bytes, filename: str, ctype: str, mode: str) -> dict:
    files = {"file": (filename, data, ctype), "model": (None, "saaras:v4"), "mode": (None, mode)}
    r = await client.post(f"{SARVAM}/speech-to-text", headers=_headers(), files=files)
    if r.status_code in (400, 422) and "model" in r.text.lower():
        files["model"] = (None, "saaras:v3")
        r = await client.post(f"{SARVAM}/speech-to-text", headers=_headers(), files=files)
    _check(r, f"Saaras ({mode})")
    return r.json()


async def transcribe(data: bytes, filename: str, ctype: str) -> dict:
    """Saaras codemix transcript (original language) + translate mode (English) in parallel."""
    async with httpx.AsyncClient(timeout=60) as client:
        original, english = await asyncio.gather(
            _stt_call(client, data, filename, ctype, "codemix"),
            _stt_call(client, data, filename, ctype, "translate"),
        )
    return {
        "original_transcript": original.get("transcript", ""),
        "english_transcript": english.get("transcript", ""),
        "detected_language": original.get("language_code") or english.get("language_code"),
    }


async def speak(text: str, language_code: str) -> str:
    """Bulbul TTS of already-localised text. Returns base64 WAV."""
    payload = {
        "text": text[:2400],
        "target_language_code": language_code,
        "speaker": settings.tts_speaker,
        "model": settings.tts_model,
        "pace": 0.9,
    }
    async with httpx.AsyncClient(timeout=60) as client:
        r = await client.post(f"{SARVAM}/text-to-speech", headers={**_headers(), "Content-Type": "application/json"}, json=payload)
    _check(r, "Bulbul TTS")
    audios = r.json().get("audios") or []
    if not audios:
        raise HTTPException(502, "Sarvam Bulbul returned no audio")
    return audios[0]
