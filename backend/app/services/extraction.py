"""Turn Sarvam Vision output into a reviewable draft with uncertainty flags.

Rules: never invent values. Anything missing or below the confidence
threshold is flagged `uncertain` and must be confirmed by the patient.
"""
import logging
import re

from app.config import settings
from app.services import gemini

log = logging.getLogger("voicefarma.extraction")
THRESHOLD = 0.85
MED_FIELDS = ["name", "dosage", "frequency", "duration", "food_instruction"]
REQUIRED = {"name", "dosage", "frequency"}
SLOTS = ["morning", "afternoon", "evening", "night"]


def _conf(note) -> float | None:
    if isinstance(note, dict) and isinstance(note.get("confidence"), (int, float)):
        return float(note["confidence"])
    return None


def _field(value, note, required: bool) -> dict:
    value = (str(value).strip() if value not in (None, "") else None)
    conf = _conf(note)
    reason = None
    if value is None:
        reason = "Not found on prescription" if required else None
    elif conf is None:
        reason = "Confidence not reported"
    elif conf < THRESHOLD:
        reason = f"Low confidence ({round(conf * 100)}%)"
    return {"value": value, "confidence": conf, "uncertain": reason is not None, "reason": reason}


def _med_notes(annotations: dict, i: int) -> dict:
    meds = annotations.get("medicines") if isinstance(annotations, dict) else None
    if isinstance(meds, list) and i < len(meds) and isinstance(meds[i], dict):
        return meds[i]
    if isinstance(meds, dict) and isinstance(meds.get("items"), list) and i < len(meds["items"]):
        return meds["items"][i]
    return {}


def build_draft(raw: dict, source: str) -> dict:
    result = raw.get("result") or {}
    ann = raw.get("annotations") or {}
    draft = {
        "source": source,
        "doctor_name": _field(result.get("doctor_name"), ann.get("doctor_name"), False),
        "hospital_name": _field(result.get("hospital_name"), ann.get("hospital_name"), False),
        "prescription_date": _field(result.get("prescription_date"), ann.get("prescription_date"), False),
        "medicines": [],
    }
    for i, med in enumerate(result.get("medicines") or []):
        if not isinstance(med, dict):
            continue
        notes = _med_notes(ann, i)
        entry = {f: _field(med.get(f), notes.get(f), f in REQUIRED) for f in MED_FIELDS}
        entry["slots"] = {"value": [], "uncertain": True, "reason": "Please choose when to take it"}
        entry["duration_days"] = None
        draft["medicines"].append(entry)
    return draft


def _fallback_slots(freq: str | None) -> list[str]:
    """Deterministic parser for common notation, used when Gemini is unavailable. Never used for OD."""
    if not freq:
        return []
    f = freq.strip().upper().replace(" ", "")
    m = re.fullmatch(r"([0-9½]+)-([0-9½]+)-([0-9½]+)(?:-([0-9½]+))?", f)
    if m:
        parts = [p for p in m.groups() if p is not None]
        names = ["morning", "afternoon", "night"] if len(parts) == 3 else ["morning", "afternoon", "evening", "night"]
        return [n for n, p in zip(names, parts) if p not in ("0",)]
    table = {"BD": ["morning", "night"], "BID": ["morning", "night"], "TDS": ["morning", "afternoon", "night"],
             "TID": ["morning", "afternoon", "night"], "HS": ["night"], "QID": ["morning", "afternoon", "evening", "night"]}
    return table.get(f.rstrip("."), [])


def apply_fallback_timing(draft: dict) -> dict:
    """Pre-fill obvious slots but keep them highlighted so the patient still confirms them."""
    for med in draft["medicines"]:
        if not med["slots"]["value"]:
            slots = _fallback_slots(med["frequency"]["value"])
            if slots:
                med["slots"] = {"value": slots, "uncertain": True, "reason": "Please confirm the timing"}
    return draft


async def interpret_timing(draft: dict) -> dict:
    """Ask Gemini to map frequency text to time slots. De-identified input only."""
    meds = draft["medicines"]
    if not meds or settings.gemini_mock:
        return apply_fallback_timing(draft)
    items = [{"index": i, "frequency": m["frequency"]["value"], "duration": m["duration"]["value"],
              "food_instruction": m["food_instruction"]["value"]} for i, m in enumerate(meds)]
    system = ("You convert Indian prescription timing notation into daily time slots. "
              "Slots: morning, afternoon, evening, night. '1-0-1' = morning,night; '1-1-1' = morning,afternoon,night; "
              "OD = once daily (ambiguous time); BD = twice daily (morning,night); TDS = morning,afternoon,night; HS = night. "
              "NEVER guess. If the text is missing or ambiguous set ambiguous=true. Reply with JSON only.")
    prompt = ("Return a JSON array, one object per item: {\"index\": int, \"slots\": [..], \"duration_days\": int|null, "
              "\"ambiguous\": bool, \"reason\": string|null}. duration_days only if duration states an exact number of days/weeks/months "
              f"(month=30). Items: {items}")
    try:
        parsed = gemini.parse_json(await gemini.generate(system, prompt))
        for row in parsed:
            i = int(row.get("index", -1))
            if not 0 <= i < len(meds):
                continue
            slots = [s for s in row.get("slots") or [] if s in SLOTS]
            freq_uncertain = meds[i]["frequency"]["uncertain"]
            ambiguous = bool(row.get("ambiguous")) or not slots or freq_uncertain
            meds[i]["slots"] = {"value": slots, "uncertain": ambiguous,
                                "reason": (row.get("reason") or "Please confirm the timing") if ambiguous else None}
            if isinstance(row.get("duration_days"), int) and row["duration_days"] > 0:
                meds[i]["duration_days"] = row["duration_days"]
    except Exception as exc:  # timing stays unconfirmed; the patient picks it in review
        log.error("Gemini timing interpretation failed: %s", exc)
    return apply_fallback_timing(draft)


def uncertain_paths(draft: dict) -> dict[int | None, set[str]]:
    """Map medicine draft index (None for top level) -> fields needing confirmation."""
    out: dict[int | None, set[str]] = {None: set()}
    for key in ("doctor_name", "hospital_name", "prescription_date"):
        if draft.get(key, {}).get("uncertain"):
            out[None].add(key)
    for i, med in enumerate(draft.get("medicines", [])):
        out[i] = {f for f in MED_FIELDS + ["slots"] if med.get(f, {}).get("uncertain")}
    return out
