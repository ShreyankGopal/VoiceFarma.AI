"""Gemini function declarations for VoiceFarma's 6 tools.

READ_TOOLS execute immediately.
WRITE_TOOLS are staged in pending_actions and require explicit patient confirmation.
"""

TOOL_DECLARATIONS = [
    {
        "name": "list_medicines",
        "description": (
            "List the patient's active, verified medicines including dosage, slots, "
            "stock and food instructions. Use this to answer questions like 'what medicines "
            "do I take' or 'show me my medications'."
        ),
        "parameters": {
            "type": "object",
            "properties": {},
            "required": [],
        },
    },
    {
        "name": "list_today_doses",
        "description": (
            "Get today's complete medication schedule: each dose slot, its time, and "
            "whether it has been taken, skipped or is still pending. Use for 'did I take "
            "my morning medicine', 'what do I still need to take today', etc."
        ),
        "parameters": {
            "type": "object",
            "properties": {},
            "required": [],
        },
    },
    {
        "name": "get_inventory",
        "description": (
            "Check medicine stock levels. If medicine_name is given, return stock for that "
            "medicine; otherwise return stock for all active medicines."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "medicine_name": {
                    "type": "string",
                    "description": "Partial or full name of the medicine to look up.",
                },
            },
            "required": [],
        },
    },
    {
        "name": "record_dose",
        "description": (
            "Mark a dose as taken or skipped. REQUIRES patient confirmation before "
            "execution. Use when the patient says they took or missed a medicine."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "medicine_name": {
                    "type": "string",
                    "description": "Name (or partial name) of the medicine.",
                },
                "slot": {
                    "type": "string",
                    "enum": ["morning", "afternoon", "evening", "night"],
                    "description": "Dose slot for today.",
                },
                "status": {
                    "type": "string",
                    "enum": ["taken", "skipped"],
                    "description": "Whether the dose was taken or skipped.",
                },
            },
            "required": ["medicine_name", "slot", "status"],
        },
    },
    {
        "name": "update_stock",
        "description": (
            "Update the stock quantity for a medicine. REQUIRES patient confirmation. "
            "Use when the patient says they refilled their medicine or wants to set the "
            "quantity to a specific number."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "medicine_name": {
                    "type": "string",
                    "description": "Name (or partial name) of the medicine.",
                },
                "new_quantity": {
                    "type": "integer",
                    "description": "New stock quantity (number of tablets/units). Must be >= 0.",
                    "minimum": 0,
                },
            },
            "required": ["medicine_name", "new_quantity"],
        },
    },
    {
        "name": "set_reminder_time",
        "description": (
            "Set or update the notification time for a medication schedule. "
            "Use when the patient asks to change when they receive a medication reminder. "
            "This changes only the notification time, NOT the actual medication intake time. "
            "REQUIRES patient confirmation before execution."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "medicine_name": {
                    "type": "string",
                    "description": "Full or partial name of the medicine."
                },
                "slot": {
                    "type": "string",
                    "enum": ["morning", "afternoon", "evening", "night"],
                    "description": "Medication schedule slot."
                },
                "new_time": {
                    "type": "string",
                    "description": "Notification time in 24-hour HH:MM format, e.g. 07:45."
                }
            },
            "required": ["medicine_name", "slot", "new_time"]
        }
    }   

]

READ_TOOLS: set[str] = {"list_medicines", "list_today_doses", "get_inventory"}
WRITE_TOOLS: set[str] = {"record_dose", "update_stock", "set_reminder_time"}
ALL_TOOLS: set[str] = READ_TOOLS | WRITE_TOOLS
