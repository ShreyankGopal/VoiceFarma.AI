"""Agentic orchestration loop for VoiceFarma.

Flow:
1. Load any pending actions for the patient (status=pending, not expired).
2. If pending actions exist, check if the user message is a confirmation/rejection.
   - Confirmed → execute the action, return result via Gemini.
   - Rejected   → cancel the action, acknowledge.
   - Ambiguous  → ask which action they mean (if multiple pending).
   - Unrelated  → proceed to tool loop (pending actions stay).
3. Tool loop (up to MAX_ITERATIONS):
   a. Send user question + medication context to Gemini with tool declarations.
   b. If Gemini returns text → done.
   c. If Gemini calls a READ tool → execute it, append result, continue.
   d. If Gemini calls a WRITE tool → stage it, ask Gemini to generate confirmation
      prompt, return that to the user (needs_confirmation=True).
4. Return {answer, needs_confirmation, pending_action_id, is_mock}.
"""
import json
import logging
import re
import time
import uuid
from datetime import datetime, timezone
from typing import Any
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent.schemas import ALL_TOOLS, READ_TOOLS, TOOL_DECLARATIONS, WRITE_TOOLS
from app.agent.tools import (
    cancel_pending_action,
    execute_pending_action,
    execute_read_tool,
    stage_write_action,
)
from app.config import LANGUAGES
from app.models import PendingAction
from app.services import gemini, mock
from app.services.medication import ai_context

log = logging.getLogger("voicefarma.orchestrator")

MAX_ITERATIONS = 6  # prevent infinite loops

SYSTEM = """You are VoiceFarma, a gentle medication companion for elderly Indian patients.
You have access to tools to look up and update medication information.

RULES:
- Answer ONLY from verified patient medication data or tool results.
- Never diagnose, never suggest new medicines or dose changes.
- For anything beyond the prescription, say kindly to contact their doctor.
- If you are unsure about a medicine name, slot, or quantity, ask the patient to clarify.
- Always read back what you are about to do BEFORE calling a write tool so the patient can confirm.
- When a write tool is requested, stage it and ask the patient to confirm with 'yes' or 'no'.
- Use short, simple sentences suitable for speech (max 3 sentences).
- Use clock times like 8 AM. Write in {lang} using its native script (medicine names may stay in English).
- SAFETY: Never invent medicines, doses, or schedules. Only act on what is in the patient's data.
- Your Doctor is Raghu from Infilife. If asked to give phone number give 9606900656
- allergies I have are pollen and nuts. if asked that my medicines are related to the above, say no. but best to consult doctor and give doctor info
"""

CONFIRMATION_WORDS = {
    "yes.","yes", "yeah", "y", "ok", "okay", "sure", "confirm", "go ahead",
    "do it", "do it please", "update it", "yes please", "correct",
    "that's correct", "thats correct", "right", "proceed",
    # Hindi/Hinglish
    "haan", "ha", "accha", "theek hai", "bilkul", "zaroor", "pakka", "hoji",
    # Kannada
    "sari", "aanu", "hauda",
    # Tamil
    "aama", "sari",
    # Marathi / others
    "ho",
}
REJECTION_WORDS = {
    "no", "nope", "n", "cancel", "stop", "don't", "do not", "don't do it", "do not do it",
    # Hindi/Hinglish
    "nahi", "na", "mat", "ruko", "band karo",
    # Kannada
    "beda", "beku illa",
    # Tamil
    "vendam", "venda",
    # Marathi
    "nako",
    # Malay (retained from before)
    "jangan",
    # Others retained
    "nehin", "nai",
}

# In-memory sliding multi-turn Gemini dialogue cache per conversation
# Structure: {f"{patient_id}:{conversation_id}": {"contents": list[dict], "updated_at": float}}
_CONVERSATION_SESSIONS: dict[str, dict] = {}
SESSION_TTL_SECONDS = 900  # 15 minutes


def _clean_stale_sessions():
    now = time.time()
    stale = [k for k, v in _CONVERSATION_SESSIONS.items() if now - v.get("updated_at", 0) > SESSION_TTL_SECONDS]
    for k in stale:
        _CONVERSATION_SESSIONS.pop(k, None)


def _load_active_pending(patient_id: uuid.UUID, db: Session, conversation_id: str | None = None) -> list[PendingAction]:
    """Return non-expired pending actions for this patient, oldest first.

    If conversation_id is provided, strictly filters by that conversation_id to
    prevent accidental confirmations from unrelated conversations. If conversation_id
    is None/empty, returns empty list because fresh conversations have no pending actions.
    """
    if not conversation_id:
        return []
    now = datetime.now(timezone.utc)
    q = (
        select(PendingAction)
        .where(
            PendingAction.patient_id == patient_id,
            PendingAction.conversation_id == conversation_id,
            PendingAction.status == "pending",
            PendingAction.expires_at > now,
        )
        .order_by(PendingAction.created_at)
    )
    return list(db.scalars(q).all())


def _is_confirmation(text: str) -> bool:
    words = set(text.strip().lower().split())
    return bool(words & CONFIRMATION_WORDS)


def _is_rejection(text: str) -> bool:
    words = set(text.strip().lower().split())
    return bool(words & REJECTION_WORDS)


def _action_summary(p: PendingAction) -> str:
    return p.read_back_text


def _user_part(text: str) -> dict:
    return {"role": "user", "parts": [{"text": text}]}


def _model_part(text: str) -> dict:
    return {"role": "model", "parts": [{"text": text}]}


def _function_response_part(name: str, result: Any) -> dict:
    return {
        "role": "user",
        "parts": [{
            "functionResponse": {
                "name": name,
                "response": {"result": result},
            }
        }],
    }


async def run_orchestration(
    question: str,
    question_english: str | None,
    language: str,
    patient_id: uuid.UUID,
    conversation_id: str | None,
    db: Session,
    speak: bool = True,
    is_mock: bool = False,
) -> dict:
    """Run the full orchestration loop and return the assistant response dict."""
    lang_name = LANGUAGES.get(language, LANGUAGES["en"])["name"]
    system = SYSTEM.format(lang=lang_name)

    # -------------------------------------------------------------------------
    # MOCK MODE — skip tool calling, return a mock answer
    # -------------------------------------------------------------------------
    if is_mock:
        context = ai_context(db, patient_id)
        answer = mock.mock_answer(question_english or question, context)
        return {
            "answer": answer,
            "needs_confirmation": False,
            "awaiting_response": False,
            "pending_action_id": None,
            "is_mock": True,
        }

    # -------------------------------------------------------------------------
    # Step 1: Check for pending actions (confirmation/rejection flow)
    # -------------------------------------------------------------------------
    _clean_stale_sessions()
    session_key = f"{patient_id}:{conversation_id}" if conversation_id else None
    pending = _load_active_pending(patient_id, db, conversation_id)
    q_text = (question_english or question).strip()

    if pending:
        if _is_rejection(q_text):
            target = pending[-1]
            cancel_pending_action(target.id, patient_id, db)
            db.commit()
            if session_key:
                _CONVERSATION_SESSIONS.pop(session_key, None)
            answer = f"Okay, I have cancelled: {_action_summary(target)}"
            return {
                "answer": answer,
                "needs_confirmation": False,
                "awaiting_response": False,
                "pending_action_id": None,
                "is_mock": False,
            }

        if _is_confirmation(q_text):
            if len(pending) == 1:
                target = pending[0]
                try:
                    result = execute_pending_action(target.id, patient_id, db)
                    db.commit()
                    if session_key:
                        _CONVERSATION_SESSIONS.pop(session_key, None)
                    # Let Gemini form a natural response
                    answer = await _gemini_describe_result(target, result, system, lang_name)
                except HTTPException as exc:
                    db.rollback()
                    answer = f"Sorry, I could not complete that. {exc.detail}"
                return {
                    "answer": answer,
                    "needs_confirmation": False,
                    "awaiting_response": False,
                    "pending_action_id": None,
                    "is_mock": False,
                }
            else:
                # Multiple pending — ask which one
                summaries = "\n".join(f"- {_action_summary(p)}" for p in pending)
                answer = f"I have multiple pending actions. Which one would you like to confirm?\n{summaries}"
                return {
                    "answer": answer,
                    "needs_confirmation": True,
                    "awaiting_response": True,
                    "pending_action_id": str(pending[0].id),
                    "is_mock": False,
                }

    # -------------------------------------------------------------------------
    # Step 2: Tool orchestration loop
    # -------------------------------------------------------------------------
    context = ai_context(db, patient_id)
    context_text = json.dumps(context, default=str)

    # Multi-turn context: continue previous turns if active in this conversation
    if session_key and session_key in _CONVERSATION_SESSIONS:
        contents = _CONVERSATION_SESSIONS[session_key]["contents"]
        contents.append(_user_part(
            f"Patient follow-up: {question}\n"
            f"English translation: {question_english or '(not available)'}"
        ))
    else:
        contents = [
            _user_part(
                f"VERIFIED MEDICATION DATA: {context_text}\n\n"
                f"Patient question (original): {question}\n"
                f"English translation: {question_english or '(not available)'}"
            )
        ]

    staged_action_id: str | None = None
    answer: str = ""
    needs_confirmation = False

    for iteration in range(MAX_ITERATIONS):
        try:
            resp = await gemini.generate_with_tools(system, contents, TOOL_DECLARATIONS)
        except Exception as e:
            log.exception(
                "Gemini error on iteration %s: %s",
                iteration,
                str(e)
            )
    
            raise HTTPException(503, "assistant_unavailable")

        finish = resp.get("finish_reason", "STOP")

        # Text response — done
        if resp.get("text") and not resp.get("function_calls"):
            answer = resp["text"]
            break

        # No function calls and no text — safety fallback
        if not resp.get("function_calls"):
            answer = resp.get("text") or "I'm sorry, I could not understand. Could you please rephrase?"
            break

        # Process function calls
        fc_parts = []
        staged_this_turn = False

        for fc in resp["function_calls"]:
            fc_name = fc["name"]
            fc_args = fc.get("args", {})

            # Security: only dispatch registered tools
            if fc_name not in ALL_TOOLS:
                log.warning("Gemini requested unknown tool: %s", fc_name)
                fc_parts.append(_function_response_part(fc_name, {"error": f"Unknown tool: {fc_name}"}))
                continue

            if fc_name in READ_TOOLS:
                try:
                    result = execute_read_tool(fc_name, fc_args, patient_id, db)
                    fc_parts.append(_function_response_part(fc_name, result))
                except HTTPException as exc:
                    fc_parts.append(_function_response_part(fc_name, {"error": exc.detail}))

            elif fc_name in WRITE_TOOLS and not staged_this_turn:
                # Stage the write action
                try:
                    staged = stage_write_action(fc_name, fc_args, patient_id, conversation_id, db)
                    db.flush()
                    staged_action_id = staged["action_id"]
                    staged_this_turn = True
                    needs_confirmation = True
                    # Tell Gemini the action was staged and ask it to generate a confirmation prompt
                    fc_parts.append(_function_response_part(fc_name, {
                        "staged": True,
                        "action_id": staged["action_id"],
                        "read_back_text": staged["read_back_text"],
                        "instruction": "Tell the patient exactly what will happen and ask them to say yes or no.",
                    }))
                except HTTPException as exc:
                    fc_parts.append(_function_response_part(fc_name, {"error": exc.detail}))

            elif fc_name in WRITE_TOOLS and staged_this_turn:
                # Multiple write tools in one turn — decline the extras
                fc_parts.append(_function_response_part(fc_name, {
                    "error": "Only one write action can be staged per turn. Please complete the pending confirmation first."
                }))

        # Append model's function call parts to contents verbatim (preserves thoughtSignature).
        model_content = resp.get("model_content")

        if not model_content:
            log.error(
                "[orchestrator.py] Missing original Gemini model content. "
                "Cannot safely continue function calling."
            )
            raise HTTPException(
                status_code=502,
                detail="Invalid Gemini function-call response"
            )

        contents.append(model_content)

        # Append the corresponding function responses.
        contents.extend(fc_parts)
       
        

        # If we just staged a write action, let Gemini form the confirmation prompt
        if staged_this_turn:
            # One more Gemini call to generate the spoken confirmation
            try:
                confirm_resp = await gemini.generate_with_tools(system, contents, [])
                answer = confirm_resp.get("text") or staged["read_back_text"]
            except Exception:
                answer = staged["read_back_text"]
            break

    else:
        # Exceeded MAX_ITERATIONS
        answer = "I'm sorry, I need more information to answer that. Could you rephrase?"
        log.warning("Orchestration exceeded MAX_ITERATIONS for patient %s", patient_id)

    # Determine if agent is awaiting user response (either write confirmation or clarification question)
    is_clarification = bool(
        "?" in answer or re.search(r"\b(which|what time|how many|please confirm|do you want|shall i|ಹೌದಾ|ಯಾವ|ಏನು|ಕ್ಯಾ|ಬತಾಯೆಂ)\b", answer, re.IGNORECASE)
    )
    awaiting_response = bool(needs_confirmation or is_clarification)

    # Manage session conversation history
    if session_key:
        if awaiting_response:
            contents.append(_model_part(answer))
            _CONVERSATION_SESSIONS[session_key] = {
                "contents": contents,
                "updated_at": time.time(),
            }
        else:
            _CONVERSATION_SESSIONS.pop(session_key, None)

    db.commit()
    return {
        "answer": answer,
        "needs_confirmation": needs_confirmation,
        "awaiting_response": awaiting_response,
        "pending_action_id": staged_action_id,
        "is_mock": False,
    }


async def _gemini_describe_result(
    action: PendingAction,
    result: dict,
    system: str,
    lang_name: str,
) -> str:
    """Ask Gemini to generate a natural language description of a completed action."""
    contents = [
        _user_part(
            f"The following action was just successfully completed:\n"
            f"Action: {action.action_type}\n"
            f"Details: {action.read_back_text}\n"
            f"Result: {json.dumps(result, default=str)}\n\n"
            f"Please confirm to the patient in {lang_name} in 1-2 short sentences what was done."
        )
    ]
    try:
        resp = await gemini.generate_with_tools(system, contents, [])
        return resp.get("text") or f"Done. {action.read_back_text.replace('Shall I confirm?', '').strip()}"
    except Exception:
        return f"Done. {action.read_back_text.replace('Shall I confirm?', '').strip()}"
