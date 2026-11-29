"""Gemini REST client using the user's own GEMINI_API_KEY.

Only de-identified medication context is sent: no name, phone, age or ids.
Supports both simple generate() and multi-turn generate_with_tools() for
the agentic orchestration loop.
"""
import asyncio
import json
import re
import time
from typing import Any
import logging
import httpx

from app.config import settings
logger = logging.getLogger("voicefarma.gemini")
GEMINI_BASE = "https://generativelanguage.googleapis.com/v1beta/models"


async def _post(url: str, payload: dict) -> dict:
    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.post(url, params={"key": settings.gemini_api_key}, json=payload)
        if resp.status_code >= 400:
            raise RuntimeError(f"Gemini {resp.status_code}: {resp.text[:300]}")
        return resp.json()

## extract response to parse gemini responses

def _extract_response(data: dict) -> dict:
    """Parse Gemini response while preserving original model content."""
    candidates = data.get("candidates") or []

    if not candidates:
        return {
            "text": "",
            "function_call": None,
            "function_calls": [],
            "model_content": None,
            "finish_reason": "STOP",
        }

    cand = candidates[0]
    finish_reason = cand.get("finishReason", "STOP")

    # Preserve the COMPLETE original Gemini response content.
    # This includes thoughtSignature and any other metadata.
    model_content = cand.get("content")
    parts = (model_content or {}).get("parts") or []

    function_calls = []
    text_parts = []

    for p in parts:
        if "functionCall" in p:
            function_calls.append({
                "name": p["functionCall"]["name"],
                "args": p["functionCall"].get("args", {}),
            })
        elif "text" in p:
            text_parts.append(p["text"])

    text = "".join(text_parts).strip()

    return {
        "text": text or None,
        "function_calls": function_calls,
        "function_call": function_calls[0] if function_calls else None,
        "model_content": model_content,
        "finish_reason": finish_reason,
    }



async def _generate_once(system: str, prompt: str, model: str) -> str:
    url = f"{GEMINI_BASE}/{model}:generateContent"
    payload = {
        "system_instruction": {"parts": [{"text": system}]},
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
    }
    data = await _post(url, payload)
    result = _extract_response(data)
    return result["text"] or ""


async def generate(system: str, prompt: str) -> str:
    """Primary model with one retry, then the fallback model on transient errors (503/429)."""
    plan = [settings.gemini_model, settings.gemini_model, settings.gemini_fallback_model]
    for i, model in enumerate(plan):
        try:
            return await asyncio.wait_for(_generate_once(system, prompt, model), timeout=30)
        except Exception as exc:
            transient = isinstance(exc, asyncio.TimeoutError) or any(
                s in str(exc) for s in ("503", "UNAVAILABLE", "429", "RESOURCE_EXHAUSTED", "high demand"))
            if not transient or i == len(plan) - 1:
                raise
            await asyncio.sleep(1.0)
    raise RuntimeError("unreachable")


# async def generate_with_tools(
#     system: str,
#     contents: list[dict],
#     tools: list[dict],
#     model: str | None = None,
# ) -> dict:
#     """Multi-turn Gemini call with function declarations.

#     Args:
#         system:   System instruction text.
#         contents: Gemini-format contents array (role/parts entries).
#         tools:    List of function_declarations dicts.
#         model:    Override model name (uses settings.gemini_model by default).

#     Returns:
#         {text, function_call, function_calls, finish_reason}
#         where function_call is the first FC (or None) and function_calls is the full list.
#     """
#     model = model or settings.gemini_model
#     url = f"{GEMINI_BASE}/{model}:generateContent"
#     payload: dict[str, Any] = {
#         "system_instruction": {"parts": [{"text": system}]},
#         "contents": contents,
#     }
#     if tools:
#         payload["tools"] = [{"function_declarations": tools}]
#         payload["tool_config"] = {"function_calling_config": {"mode": "AUTO"}}

#     plan = [model, model, settings.gemini_fallback_model]
#     for i, m in enumerate(plan):
#         u = f"{GEMINI_BASE}/{m}:generateContent"
#         try:
#             data = await asyncio.wait_for(_post(u, payload), timeout=30)
#             return _extract_response(data)
#         except Exception as exc:
#             transient = isinstance(exc, asyncio.TimeoutError) or any(
#                 s in str(exc) for s in ("503", "UNAVAILABLE", "429", "RESOURCE_EXHAUSTED", "high demand"))
#             if not transient or i == len(plan) - 1:
#                 raise
#             await asyncio.sleep(1.0)
#     raise RuntimeError("unreachable")

async def generate_with_tools(
    system: str,
    contents: list[dict],
    tools: list[dict],
    model: str | None = None,
) -> dict:
    """Multi-turn Gemini call with detailed debugging."""

    model = model or settings.gemini_model

    logger.info(
        "[gemini.py] generate_with_tools START | model=%s | "
        "contents_count=%d | tools_count=%d",
        model, len(contents), len(tools)
    )

    payload: dict[str, Any] = {
        "system_instruction": {"parts": [{"text": system}]},
        "contents": contents,
    }

    if tools:
        payload["tools"] = [{"function_declarations": tools}]
        payload["tool_config"] = {
            "function_calling_config": {"mode": "AUTO"}
        }

    # Debug request structure without dumping sensitive patient information.
    logger.debug(
        "[gemini.py] REQUEST STRUCTURE | keys=%s | "
        "tool_mode=%s | declared_tools=%s",
        list(payload.keys()),
        payload.get("tool_config", {}).get(
            "function_calling_config", {}
        ).get("mode"),
        [t.get("name") for t in tools],
    )

    logger.debug(
        "[gemini.py] CONTENTS SUMMARY | %s",
        [
            {
                "role": item.get("role"),
                "parts": [
                    {
                        "type": (
                            "functionCall" if "functionCall" in p
                            else "functionResponse" if "functionResponse" in p
                            else "text" if "text" in p
                            else "other"
                        ),
                        "function_name": (
                            p.get("functionCall", {}).get("name")
                            or p.get("functionResponse", {}).get("name")
                        ),
                        "has_thought_signature": (
                            "thoughtSignature" in p
                            or "thought_signature" in p
                        ),
                        "text_length": len(p.get("text", "")),
                    }
                    for p in item.get("parts", [])
                ],
            }
            for item in contents
        ],
    )

    plan = [model, model, settings.gemini_fallback_model]

    for i, m in enumerate(plan):
        u = f"{GEMINI_BASE}/{m}:generateContent"
        attempt_start = time.monotonic()

        logger.info(
            "[gemini.py] ATTEMPT %d/%d | model=%s",
            i + 1, len(plan), m
        )

        try:
            logger.debug(
                "[gemini.py] Sending POST request | model=%s",
                m
            )

            data = await asyncio.wait_for(
                _post(u, payload),
                timeout=30
            )

            elapsed = time.monotonic() - attempt_start

            logger.info(
                "[gemini.py] RESPONSE RECEIVED | model=%s | "
                "elapsed=%.2fs | candidate_count=%d",
                m,
                elapsed,
                len(data.get("candidates", [])),
            )

            # Log original Gemini response structure.
            candidates = data.get("candidates") or []

            if candidates:
                parts = (
                    candidates[0]
                    .get("content", {})
                    .get("parts", [])
                )

                for idx, part in enumerate(parts):
                    fc = part.get("functionCall", {})

                    logger.debug(
                        "[gemini.py] RESPONSE PART %d | "
                        "keys=%s | function_name=%s | "
                        "has_thoughtSignature=%s | "
                        "has_thought_signature=%s",
                        idx,
                        list(part.keys()),
                        fc.get("name"),
                        "thoughtSignature" in part,
                        "thought_signature" in part,
                    )

            result = _extract_response(data)

            logger.info(
                "[gemini.py] RESPONSE PARSED | "
                "text_present=%s | function_calls=%d | "
                "finish_reason=%s | model_content_preserved=%s",
                bool(result.get("text")),
                len(result.get("function_calls", [])),
                result.get("finish_reason"),
                bool(result.get("model_content")),
            )

            logger.info(
                "[gemini.py] FUNCTION CALLS | %s",
                [
                    {
                        "name": fc.get("name"),
                        "args": fc.get("args"),
                    }
                    for fc in result.get("function_calls", [])
                ],
            )

            logger.info(
                "[gemini.py] generate_with_tools SUCCESS | "
                "model=%s | total_elapsed=%.2fs",
                m,
                time.monotonic() - attempt_start,
            )

            return result

        except Exception as exc:
            elapsed = time.monotonic() - attempt_start

            transient = (
                isinstance(exc, asyncio.TimeoutError)
                or any(
                    s in str(exc)
                    for s in (
                        "503",
                        "UNAVAILABLE",
                        "429",
                        "RESOURCE_EXHAUSTED",
                        "high demand",
                    )
                )
            )

            logger.exception(
                "[gemini.py] REQUEST FAILED | "
                "attempt=%d/%d | model=%s | "
                "elapsed=%.2fs | transient=%s | error=%s",
                i + 1,
                len(plan),
                m,
                elapsed,
                transient,
                str(exc),
            )

            if not transient or i == len(plan) - 1:
                logger.error(
                    "[gemini.py] ALL RETRIES EXHAUSTED OR NON-RETRYABLE | "
                    "model=%s",
                    m,
                )
                raise

            wait_time = 1.0

            logger.warning(
                "[gemini.py] RETRYING | next_attempt=%d | "
                "wait=%.1fs",
                i + 2,
                wait_time,
            )

            await asyncio.sleep(wait_time)

    raise RuntimeError("[gemini.py] Unreachable retry state")

def parse_json(text: str) -> Any:
    cleaned = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.MULTILINE).strip()
    match = re.search(r"[\[{].*[\]}]", cleaned, flags=re.DOTALL)
    return json.loads(match.group(0) if match else cleaned)
