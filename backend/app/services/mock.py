"""Clearly labelled MOCK responses used only when AI credentials are missing."""

MOCK_TAG = "[MOCK MODE]"


def mock_extraction() -> dict:
    return {
        "result": {
            "doctor_name": "Dr. Sample (mock)",
            "hospital_name": "Mock Clinic - not read from your photo",
            "prescription_date": None,
            "medicines": [
                {"name": "Metformin 500mg", "dosage": "1 tablet", "frequency": "1-0-1", "duration": "30 days", "food_instruction": "After food"},
                {"name": "Amlodpine 5mg", "dosage": "1 tablet", "frequency": "OD", "duration": None, "food_instruction": None},
            ],
        },
        "annotations": {
            "doctor_name": {"confidence": 0.9},
            "hospital_name": {"confidence": 0.95},
            "medicines": [
                {"name": {"confidence": 0.97}, "dosage": {"confidence": 0.95}, "frequency": {"confidence": 0.93},
                 "duration": {"confidence": 0.9}, "food_instruction": {"confidence": 0.9}},
                {"name": {"confidence": 0.55}, "dosage": {"confidence": 0.9}, "frequency": {"confidence": 0.6}},
            ],
        },
    }


def mock_timing(draft: dict) -> dict:
    meds = draft["medicines"]
    if meds:
        meds[0]["slots"] = {"value": ["morning", "night"], "uncertain": False, "reason": None}
        meds[0]["duration_days"] = 30
    return draft


def mock_answer(question: str, context: list[dict]) -> str:
    q = question.lower()
    hits = [m for m in context if m["name"].split()[0].lower() in q]
    rows = hits or context
    if not rows:
        return f"{MOCK_TAG} You have no verified medicines yet. Please add a prescription."
    lines = [f"{m['name']}: {m['dosage']}, {', '.join(m['slots'])}" + (f", {m['food_instruction']}" if m.get("food_instruction") else "")
             for m in rows]
    return f"{MOCK_TAG} Gemini key not configured. From your verified prescriptions: " + "; ".join(lines)
