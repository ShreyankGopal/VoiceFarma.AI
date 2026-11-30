import logging
import os
from contextlib import asynccontextmanager
from fastapi import FastAPI
from sqlalchemy import text
from starlette.middleware.cors import CORSMiddleware
from apscheduler.schedulers.asyncio import AsyncIOScheduler

#from app.services.reminder_worker import process_due_reminders
from app.config import settings
from app.db import engine
from app.routers import auth, medicines, notifications, prescriptions, profile, voice

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
# Never log request headers / bodies (patient data, tokens).
logging.getLogger("httpx").setLevel(logging.WARNING)
#scheduler = AsyncIOScheduler(timezone="Asia/Kolkata")
settings.validate()
""" Setting the background worker for reminder : function defined in sevrices/reminder_worker.py. APS scheduler is used for this"""
# async def lifespan(app: FastAPI):
#     scheduler.add_job(
#         process_due_reminders,
#         trigger="cron",
#         minute="*",
#         id="medication_reminders",
#         replace_existing=True,
#         max_instances=1,
#         coalesce=True,
#     )

#     scheduler.start()
#     print("Reminder scheduler started")

#     yield

#     scheduler.shutdown(wait=False)
#     print("Reminder scheduler stopped")
app = FastAPI(title="VoiceFarma.AI API", version="1.0.0")







@app.get("/health", include_in_schema=False)
@app.head("/health", include_in_schema=False)
def root_health():
    return {"status": "ok"}


@app.get("/api/health")
def health():
    db_ok = True
    try:
        with engine.connect() as c:
            c.execute(text("SELECT 1"))
    except Exception:
        db_ok = False
    return {
        "status": "ok" if db_ok else "degraded",
        "database": "connected" if db_ok else "unreachable",
        "integrations": {
            "sarvam": "mock" if settings.sarvam_mock else "live",
            "gemini": "mock" if settings.gemini_mock else "live",
        },
        "demo_otp_mode": settings.demo_otp_mode,
    }


for r in (auth.router, profile.router, prescriptions.router, medicines.router, voice.router, notifications.router):
    app.include_router(r)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        o.strip()
        for o in os.environ.get(
            "CORS_ORIGINS",
            "http://localhost:8081,http://127.0.0.1:8081"
        ).split(",")
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
