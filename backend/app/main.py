import logging
import os

from fastapi import FastAPI
from sqlalchemy import text
from starlette.middleware.cors import CORSMiddleware

from app.config import settings
from app.db import engine
from app.routers import auth, medicines, prescriptions, profile, voice

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
# Never log request headers / bodies (patient data, tokens).
logging.getLogger("httpx").setLevel(logging.WARNING)

settings.validate()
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


for r in (auth.router, profile.router, prescriptions.router, medicines.router, voice.router):
    app.include_router(r)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in os.environ.get("CORS_ORIGINS", "*").split(",")],
    allow_methods=["*"],
    allow_headers=["Authorization", "Content-Type"],
)
