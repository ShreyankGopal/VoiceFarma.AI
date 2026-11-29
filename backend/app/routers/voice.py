"""Voice pipeline: Saaras STT -> (patient corrects) -> Orchestrator -> Bulbul TTS."""
import logging
import uuid

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.config import LANGUAGES, settings
from app.models import Patient, VoiceQuery
from app.security import current_patient, patient_db
from app.services import sarvam
from app.agent.orchestrator import run_orchestration

router = APIRouter(prefix="/api/voice", tags=["voice"])
log = logging.getLogger("voicefarma.voice")


@router.post("/transcribe")
async def transcribe(file: UploadFile = File(...), patient: Patient = Depends(current_patient)):
    data = await file.read()
    if not data:
        raise HTTPException(422, "No audio received")
    if len(data) > 8 * 1024 * 1024:
        raise HTTPException(413, "Recording is too long. Keep questions under 30 seconds.")
    if settings.sarvam_mock:
        from app.services import mock
        return {"mock": True, "original_transcript": "", "english_transcript": "", "detected_language": None,
                "message": f"{mock.MOCK_TAG} Sarvam key not configured, speech was not transcribed. Please type your question."}
    ctype = (file.content_type or "audio/m4a").split(";")[0].strip()
    out = await sarvam.transcribe(data, file.filename or "question.m4a", ctype)
    return {"mock": False, **out}


class AskIn(BaseModel):
    question: str = Field(min_length=1, max_length=2000)   # original (possibly corrected) transcript
    question_english: str | None = Field(default=None, max_length=2000)
    language: str | None = None
    speak: bool = True
    conversation_id: str | None = None   # optional client-supplied conversation identifier


@router.post("/ask")
async def ask(body: AskIn, patient: Patient = Depends(current_patient), db: Session = Depends(patient_db)):
    lang = body.language if body.language in LANGUAGES else patient.language
    is_mock = settings.gemini_mock
    # For every new request, backend assigns a conversation_id if not provided
    conv_id = body.conversation_id.strip() if (body.conversation_id and body.conversation_id.strip()) else str(uuid.uuid4())

    try:
        result = await run_orchestration(
            question=body.question,
            question_english=body.question_english,
            language=lang,
            patient_id=patient.id,
            conversation_id=conv_id,
            db=db,
            speak=body.speak,
            is_mock=is_mock,
        )
    except HTTPException:
        raise
    except Exception as exc:
        log.error("Orchestration failed: %s", exc)
        raise HTTPException(503, "assistant_unavailable")

    answer = result["answer"]
    needs_confirmation = result["needs_confirmation"]
    awaiting_response = result.get("awaiting_response", needs_confirmation)
    pending_action_id = result.get("pending_action_id")

    # TTS
    audio, audio_error = None, None
    if body.speak and not settings.sarvam_mock:
        try:
            audio = await sarvam.speak(answer, LANGUAGES[lang]["code"])
        except HTTPException as exc:
            audio_error = exc.detail

    # Log to voice_queries history
    db.add(VoiceQuery(
        id=uuid.uuid4(),
        patient_id=patient.id,
        language=lang,
        question_original=body.question,
        question_english=body.question_english,
        answer_text=answer,
        needs_confirmation=needs_confirmation,
        mock=result["is_mock"],
    ))
    db.commit()

    return {
        "answer": answer,
        "language": lang,
        "conversation_id": conv_id,
        "awaiting_response": awaiting_response,
        "needs_confirmation": needs_confirmation,
        "pending_action_id": pending_action_id,
        "mock": result["is_mock"],
        "audio_base64": audio,
        "audio_mime": "audio/wav" if audio else None,
        "tts_mock": settings.sarvam_mock,
        "audio_error": audio_error,
    }


class SpeakIn(BaseModel):
    text: str = Field(min_length=1, max_length=2400)   # already in the patient's language
    language: str | None = None


@router.post("/speak")
async def speak(body: SpeakIn, patient: Patient = Depends(current_patient)):
    lang = body.language if body.language in LANGUAGES else patient.language
    if settings.sarvam_mock:
        return {"mock": True, "audio_base64": None, "audio_mime": None}
    return {"mock": False, "audio_base64": await sarvam.speak(body.text, LANGUAGES[lang]["code"]), "audio_mime": "audio/wav"}
