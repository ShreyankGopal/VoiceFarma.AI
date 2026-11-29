"""Environment-based configuration. Secrets live only on the backend."""
import logging
import os
from pathlib import Path
from urllib.parse import quote_plus

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env", override=False)  # .env fills unset vars; explicit shell env vars win

log = logging.getLogger("voicefarma.config")


def build_database_url() -> str:
    """Return DATABASE_URL from env, or construct it from DB_HOST/PORT/NAME/USER/PASSWORD."""
    explicit = os.getenv("DATABASE_URL", "").strip()
    if explicit:
        return explicit
    host = os.getenv("DB_HOST", "localhost").strip()
    port = int(os.getenv("DB_PORT", "5432"))
    name = os.getenv("DB_NAME", "vf_db").strip()
    user = quote_plus(os.getenv("DB_USER", "postgres").strip())
    password = quote_plus(os.getenv("DB_PASSWORD", "Sghu*560"))
    return f"postgresql+psycopg://{user}:{password}@{host}:{port}/{name}"


def get_migrations_database_url() -> str:
    """Return MIGRATIONS_DATABASE_URL from env, falling back to build_database_url()."""
    explicit = os.getenv("MIGRATIONS_DATABASE_URL", "").strip()
    return explicit or build_database_url()


LANGUAGES = {
    "en": {"code": "en-IN", "name": "English"},
    "hi": {"code": "hi-IN", "name": "Hindi"},
    "kn": {"code": "kn-IN", "name": "Kannada"},
    "ta": {"code": "ta-IN", "name": "Tamil"},
    "te": {"code": "te-IN", "name": "Telugu"},
}

SLOT_TIMES = {"morning": "08:00", "afternoon": "13:00", "evening": "18:00", "night": "21:00"}


class Settings:
    def __init__(self) -> None:
        self.database_url = build_database_url()
        self.jwt_secret = os.getenv("JWT_SECRET", "")
        self.otp_pepper = os.getenv("OTP_PEPPER", "")
        self.jwt_expire_minutes = int(os.getenv("JWT_EXPIRE_MINUTES", "43200"))
        self.demo_otp_mode = os.getenv("DEMO_OTP_MODE", "true").lower() == "true"
        self.gemini_model = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")
        self.gemini_fallback_model = os.getenv("GEMINI_FALLBACK_MODEL", "gemini-3.1-flash-lite")
        self.tts_model = os.getenv("SARVAM_TTS_MODEL", "bulbul:v3")
        self.tts_speaker = os.getenv("SARVAM_TTS_SPEAKER", "ishita")
        storage_raw = os.getenv("STORAGE_DIR", str(ROOT / "storage"))
        storage_path = Path(storage_raw)
        self.storage_dir = storage_path if storage_path.is_absolute() else (ROOT / storage_path).resolve()
        self.storage_dir.mkdir(parents=True, exist_ok=True)

    # AI keys are read at call time so a newly injected key needs only a restart.
    @property
    def sarvam_api_key(self) -> str:
        return os.environ.get("SARVAM_API_KEY", "").strip()

    @property
    def gemini_api_key(self) -> str:
        return os.environ.get("GEMINI_API_KEY", "").strip()

    @property
    def sarvam_mock(self) -> bool:
        return not self.sarvam_api_key

    @property
    def gemini_mock(self) -> bool:
        return not self.gemini_api_key

    def validate(self) -> None:
        if len(self.jwt_secret) < 32:
            raise RuntimeError("JWT_SECRET must be at least 32 characters")
        if self.sarvam_mock:
            log.warning("SARVAM_API_KEY missing -> Sarvam Vision/Saaras/Bulbul run in MOCK MODE")
        if self.gemini_mock:
            log.warning("GEMINI_API_KEY missing -> Gemini runs in MOCK MODE")
        if self.demo_otp_mode:
            log.warning("DEMO OTP MODE is ON: OTP codes are returned to the client, no SMS is sent")


settings = Settings()
